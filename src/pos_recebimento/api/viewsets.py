from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Prefetch, Q
from django.http import QueryDict
from django_filters import rest_framework as filters
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from src.core.models import Escola
from src.dados_comuns.api.paginations import DefaultPagination
from src.dados_comuns.constants import (
    COORDENADOR_CODAE_DILOG_LOGISTICA,
    DILOG_QUALIDADE,
)
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.pre_recebimento.cronograma_entrega.models import Cronograma
from src.relatorios.relatorios import get_pdf_termo_recebimento_provisorio

from ..models import (
    AssinaturaTermoRecebimentoProvisorio,
    CronogramaTermoRecebimentoProvisorio,
    MemorandoOcorrencia,
    OcorrenciaMemorando,
    TermoRecebimentoProvisorio,
)
from ..regras_memorando_ocorrencia import (
    CATEGORIAS_SEM_LOTE,
    MOTIVOS_POR_CATEGORIA_E_TIPO,
    MOTIVOS_QUE_EXIGEM_DESCRICAO,
    QUANTIDADE_MINIMA_RETIRADA_KG,
    TIPOS_POR_CATEGORIA,
    TIPOS_QUE_EXIGEM_QUANTIDADE_MINIMA,
)
from .filters import MemorandoOcorrenciaFilter, TermoRecebimentoProvisorioFilter
from .permissions import (
    PermissaoParaAcessarPainelAssinaturas,
    PermissaoParaAssinarTermoRecebimentoProvisorio,
    PermissaoParaCadastrarTermoRecebimentoProvisorio,
    PermissaoParaGerarPdfTermoRecebimentoProvisorio,
    PermissaoParaRegistrarMemorandoOcorrencia,
    PermissaoParaVisualizarMemorandoOcorrencia,
    PermissaoParaVisualizarTermoRecebimentoProvisorio,
)
from .serializers.serializers import (
    MemorandoOcorrenciaListagemSerializer,
    MemorandoOcorrenciaSerializer,
    TermoRecebimentoProvisorioListagemSerializer,
    TermoRecebimentoProvisorioPainelAssinaturaSerializer,
    TermoRecebimentoProvisorioSerializer,
)
from .serializers.serializers_create import (
    MemorandoOcorrenciaCreateSerializer,
    TermoRecebimentoProvisorioCreateSerializer,
)
from .services import TermoRecebimentoProvisorioService


class TermoRecebimentoProvisorioViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Criação e listagem do Termo de Recebimento Provisório.

    Endpoints:
    - ``POST /`` — Cria o termo (Salvar e Enviar).
    - ``GET /`` — Lista os termos (paginado, com filtros por produto,
      empresa, número de cronograma, status e período de cadastro).
    - ``GET /<uuid>/`` — Detalhe do termo.
    - ``GET /pendentes-assinatura/`` — Painel: termos aguardando assinatura.
    - ``GET /assinados/`` — Painel: termos já assinados.
    - ``PATCH /<uuid>/fiscal-assina-termo/`` — Registra a assinatura de um
      dos três Fiscais do Contrato (assinatura eletrônica com senha).
    """

    lookup_field = "uuid"
    serializer_class = TermoRecebimentoProvisorioCreateSerializer
    queryset = TermoRecebimentoProvisorio.objects.all().order_by("-criado_em")
    permission_classes = (PermissaoParaCadastrarTermoRecebimentoProvisorio,)
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = TermoRecebimentoProvisorioFilter
    pagination_class = DefaultPagination

    ACTIONS_PAINEL_ASSINATURA = ("pendentes_assinatura", "assinados")

    def get_queryset(self):
        """Termos ordenados por data de criação (decrescente).

        Na listagem, os relacionamentos exibidos no grid são
        pré-carregados para evitar N+1.
        """
        queryset = TermoRecebimentoProvisorio.objects.all().order_by("-criado_em")

        if self.action == "gerar_pdf_termo":
            return queryset.select_related(
                "empresa",
                "contrato",
                "fiscal_1",
                "fiscal_2",
                "fiscal_3",
            )

        if self.action in ("list", *self.ACTIONS_PAINEL_ASSINATURA):
            return queryset.select_related("empresa", "contrato").prefetch_related(
                Prefetch(
                    "cronogramas",
                    queryset=Cronograma.objects.select_related(
                        "ficha_tecnica__produto"
                    ),
                )
            )

        return queryset

    def get_permissions(self):
        """Visualização é liberada para mais perfis do que o cadastro."""
        if self.action == "gerar_pdf_termo":
            return [PermissaoParaGerarPdfTermoRecebimentoProvisorio()]
        if self.action in ("list", "retrieve"):
            return [PermissaoParaVisualizarTermoRecebimentoProvisorio()]
        if self.action in self.ACTIONS_PAINEL_ASSINATURA:
            return [PermissaoParaAcessarPainelAssinaturas()]
        if self.action == "fiscal_assina_termo":
            return [PermissaoParaAssinarTermoRecebimentoProvisorio()]

        return [PermissaoParaCadastrarTermoRecebimentoProvisorio()]

    def get_serializer_class(self):
        """Retorna o serializer adequado conforme a ação."""
        if self.action == "list":
            return TermoRecebimentoProvisorioListagemSerializer
        if self.action == "retrieve":
            return TermoRecebimentoProvisorioSerializer
        if self.action in self.ACTIONS_PAINEL_ASSINATURA:
            return TermoRecebimentoProvisorioPainelAssinaturaSerializer

        return TermoRecebimentoProvisorioCreateSerializer

    def list(self, request, *args, **kwargs):
        """
        Endpoint: GET /pos-recebimento/termos/

        """
        queryset = self.filter_queryset(self.get_queryset())
        queryset = queryset.order_by("-criado_em").distinct()

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def _termos_do_fiscal(self, request):
        """Termos em que o usuário da requisição é um dos três fiscais,
        já com os filtros do painel (``numero_contrato``, ``nome_produto``
        e ``nome_empresa``) aplicados.
        """
        usuario = request.user
        return (
            self.filter_queryset(self.get_queryset())
            .filter(Q(fiscal_1=usuario) | Q(fiscal_2=usuario) | Q(fiscal_3=usuario))
            .order_by("-criado_em")
            .distinct()
        )

    def _resposta_paginada(self, queryset):
        """Resposta paginada com o serializer da ação corrente."""
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @action(
        detail=False,
        methods=["GET"],
        url_path="pendentes-assinatura",
        url_name="pendentes_assinatura",
    )
    def pendentes_assinatura(self, request):
        """Termos com assinatura pendente do fiscal logado.

        Endpoint: ``GET /pos-recebimento/termos/pendentes-assinatura/``
        """
        queryset = self._termos_do_fiscal(request).filter(
            status=TermoRecebimentoProvisorio.ENVIADO_FISCAIS
        )
        queryset = queryset.exclude(assinaturas__usuario=request.user)
        return self._resposta_paginada(queryset)

    def _assinatura_do_fiscal(self, campo_fiscal):
        """Exists da assinatura de Fiscal registrada pelo usuário do campo.

        Cada papel de fiscal é verificado individualmente, o que trata
        naturalmente o mesmo usuário repetido em mais de um papel.
        """
        return Exists(
            AssinaturaTermoRecebimentoProvisorio.objects.filter(
                termo=OuterRef("pk"),
                usuario=OuterRef(campo_fiscal),
            )
        )

    @action(
        detail=False,
        methods=["GET"],
        url_path="assinados",
        url_name="assinados",
    )
    def assinados(self, request):
        """Termos dos quais o usuário logado é fiscal, com a etapa dos
        fiscais concluída (todos os fiscais distintos assinaram).

        Endpoint: ``GET /pos-recebimento/termos/assinados/``
        """
        queryset = self._termos_do_fiscal(request)
        for campo_fiscal in ("fiscal_1", "fiscal_2", "fiscal_3"):
            queryset = queryset.annotate(
                **{f"assinou_{campo_fiscal}": self._assinatura_do_fiscal(campo_fiscal)}
            )
        queryset = queryset.filter(
            assinou_fiscal_1=True, assinou_fiscal_2=True, assinou_fiscal_3=True
        )
        return self._resposta_paginada(queryset)

    def perform_create(self, serializer):
        """Persiste o termo, cria as linhas do modelo intermediário
        (cronograma + quantidade total recebida) para cada cronograma do
        payload e inicia o fluxo de assinaturas (``ENVIADO_FISCAIS``)."""
        cronogramas = serializer.validated_data.pop("cronogramas")
        instance = serializer.save(
            criado_por=self.request.user,
            alterado_por=self.request.user,
        )
        for item in cronogramas:
            CronogramaTermoRecebimentoProvisorio.objects.create(
                termo=instance,
                cronograma=item["cronograma"],
                quantidade_total_recebida=item["quantidade_total_recebida"],
            )
        instance.inicia_fluxo(user=self.request.user)
        transaction.on_commit(
            lambda: TermoRecebimentoProvisorioService.envia_email_assinatura_fiscais(
                instance
            ),
            robust=True,
        )

    def _valida_assinatura_fiscal(self, termo, usuario):
        """Valida se o usuário pode assinar o termo como Fiscal do Contrato.

        Retorna a ``Response`` de erro quando a assinatura não é permitida
        ou ``None`` quando a assinatura pode prosseguir.
        """
        if not termo.eh_fiscal(usuario):
            return Response(
                dict(detail="Apenas os Fiscais do Contrato podem assinar o termo."),
                status=status.HTTP_403_FORBIDDEN,
            )
        if termo.status != TermoRecebimentoProvisorio.ENVIADO_FISCAIS:
            return Response(
                dict(
                    detail="O termo não está pendente de assinatura dos Fiscais do Contrato."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )
        if termo.usuario_ja_assinou_fiscal(usuario):
            return Response(
                dict(detail="O fiscal já assinou este termo."),
                status=status.HTTP_400_BAD_REQUEST,
            )
        return None

    def _registra_assinatura_fiscal(self, termo, usuario):
        """Cria a assinatura do fiscal e conclui a etapa dos fiscais
        quando o último fiscal distinto assina."""
        AssinaturaTermoRecebimentoProvisorio.objects.create(
            termo=termo,
            usuario=usuario,
        )
        termo.salvar_log_transicao(
            status_evento=(
                LogSolicitacoesUsuario.TERMO_RECEBIMENTO_PROVISORIO_ASSINADO_PELO_FISCAL
            ),
            usuario=usuario,
        )
        if termo.etapa_fiscais_concluida:
            termo.fiscais_assinam(user=usuario)

    @transaction.atomic
    @action(
        detail=True,
        methods=["patch"],
        permission_classes=(PermissaoParaAssinarTermoRecebimentoProvisorio,),
        url_path="fiscal-assina-termo",
        url_name="fiscal_assina_termo",
    )
    def fiscal_assina_termo(self, request, uuid=None):
        """Registra a assinatura de um dos três Fiscais do Contrato.

        A senha do usuário é validada (assinatura eletrônica) e a etapa dos
        fiscais é concluída quando a terceira assinatura é registrada,
        encaminhando o termo para a DILOG Diretoria.

        Endpoint: ``PATCH /pos-recebimento/termos/<uuid>/fiscal-assina-termo/``
        """
        usuario = request.user
        if not usuario.verificar_autenticidade(request.data.get("password")):
            return Response(
                dict(
                    detail="Assinatura do termo não foi validada. Verifique sua senha."
                ),
                status=status.HTTP_401_UNAUTHORIZED,
            )

        termo = self.get_object()
        erro = self._valida_assinatura_fiscal(termo, usuario)
        if erro:
            return erro

        try:
            with transaction.atomic():
                self._registra_assinatura_fiscal(termo, usuario)
        except IntegrityError:
            return Response(
                dict(detail="O fiscal já assinou este termo."),
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = TermoRecebimentoProvisorioSerializer(
            termo, context={"request": request}
        )
        return Response(serializer.data)

    @action(
        detail=True,
        methods=["GET"],
        url_path="gerar-pdf-termo",
        url_name="gerar_pdf_termo",
    )
    def gerar_pdf_termo(self, request, uuid=None):
        """Gera o PDF do Termo de Recebimento Provisório.

        Disponível apenas após a conclusão das assinaturas dos três Fiscais
        do Contrato (``etapa_fiscais_concluida``), quando o termo passa ao
        status ``TERMO_ASSINADO``.

        Endpoint: ``GET /pos-recebimento/termos/<uuid>/gerar-pdf-termo/``
        """
        termo = self.get_object()
        if not termo.etapa_fiscais_concluida:
            return Response(
                dict(
                    detail=(
                        "O PDF só está disponível após as assinaturas dos "
                        "três Fiscais do Contrato."
                    )
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )

        return get_pdf_termo_recebimento_provisorio(termo)

    def create(self, request, *args, **kwargs):
        """Cria o termo (valida, persiste e retorna 201 com o serializador
        de saída)."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        instance = serializer.instance

        output_serializer = TermoRecebimentoProvisorioSerializer(instance)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)


class MemorandoOcorrenciaViewSet(
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Cadastro e listagem de ocorrências do Memorando de Ocorrências."""

    lookup_field = "uuid"
    queryset = MemorandoOcorrencia.objects.all()
    serializer_class = MemorandoOcorrenciaCreateSerializer
    permission_classes = (PermissaoParaRegistrarMemorandoOcorrencia,)
    pagination_class = DefaultPagination

    PERFIS_ANALISE = (DILOG_QUALIDADE, COORDENADOR_CODAE_DILOG_LOGISTICA)

    def get_permissions(self):
        """Usa mensagem adequada para ações de leitura e escrita."""
        if self.action in ("listagem", "opcoes"):
            return [PermissaoParaVisualizarMemorandoOcorrencia()]
        return [PermissaoParaRegistrarMemorandoOcorrencia()]

    def get_queryset(self):
        """Retorna apenas os memorandos da escola do vínculo atual do usuário."""
        vinculo = getattr(self.request.user, "vinculo_atual", None)
        if not vinculo:
            return MemorandoOcorrencia.objects.none()
        return MemorandoOcorrencia.objects.filter(escola=vinculo.instituicao).order_by(
            "-criado_em", "-id"
        )

    def create(self, request, *args, **kwargs):
        """Cria o memorando, persiste suas ocorrências, lotes e anexos e retorna 201."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()

        output_serializer = MemorandoOcorrenciaSerializer(instance)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="listagem")
    def listagem(self, request):
        """Lista memorandos filtrando pelo body JSON (paginado).

        - Perfis Escola: ``dre`` e ``unidades_educacionais`` do body são
          ignorados e a listagem é restrita à escola do vínculo.
        - Perfis da Análise (DILOG_QUALIDADE, COORDENADOR_CODAE_DILOG_LOGISTICA):
          ``dre`` e ``unidades_educacionais`` (lista não vazia) são obrigatórios.
        """
        body = request.data if isinstance(request.data, dict) else {}
        vinculo = request.user.vinculo_atual
        eh_analise = vinculo.perfil.nome in self.PERFIS_ANALISE

        if eh_analise:
            self._validar_body_analise(body)
        queryset = self._queryset_base_listagem(vinculo, eh_analise)

        filterset = MemorandoOcorrenciaFilter(
            data=self._body_to_querydict(body, aplicar_dre_ue=eh_analise),
            queryset=queryset,
            request=request,
        )
        if not filterset.is_valid():
            raise ValidationError(filterset.errors)
        queryset = filterset.qs.distinct()

        contexto = {"eh_analise": eh_analise}
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = MemorandoOcorrenciaListagemSerializer(
                page, many=True, context=contexto
            )
            return self.get_paginated_response(serializer.data)

        serializer = MemorandoOcorrenciaListagemSerializer(
            queryset, many=True, context=contexto
        )
        return Response(serializer.data)

    @staticmethod
    def _validar_body_analise(body):
        """Garante ``dre`` e ``unidades_educacionais`` para perfis da Análise."""
        if not body.get("dre"):
            raise ValidationError({"dre": "Campo obrigatório."})
        ue_uuids = body.get("unidades_educacionais")
        if not isinstance(ue_uuids, list) or not ue_uuids:
            raise ValidationError(
                {
                    "unidades_educacionais": (
                        "Campo obrigatório: informe ao menos uma unidade."
                    )
                }
            )

    @staticmethod
    def _queryset_base_listagem(vinculo, eh_analise):
        """Queryset inicial da listagem conforme o perfil do usuário."""
        if eh_analise:
            queryset = MemorandoOcorrencia.objects.all()
        elif isinstance(vinculo.instituicao, Escola):
            queryset = MemorandoOcorrencia.objects.filter(escola=vinculo.instituicao)
        else:
            queryset = MemorandoOcorrencia.objects.none()
        return (
            queryset.order_by("-criado_em", "-id")
            .select_related("escola__diretoria_regional")
            .prefetch_related("ocorrencias")
        )

    @classmethod
    def _body_to_querydict(cls, body, aplicar_dre_ue):
        """Converte um body JSON em QueryDict compatível com o FilterSet."""
        qd = QueryDict(mutable=True)
        for key in ("categoria", "tipo_ocorrencia", "status"):
            valor = body.get(key)
            if valor is not None:
                qd.setlist(key, valor if isinstance(valor, list) else [valor])
        for key in ("produto", "data_inicial", "data_final"):
            valor = body.get(key)
            if valor is not None:
                qd[key] = valor
        if aplicar_dre_ue:
            qd["dre"] = body["dre"]
            qd["unidades_educacionais"] = ",".join(
                str(uuid) for uuid in body["unidades_educacionais"]
            )
        return qd

    @action(detail=False, methods=["get"], url_path="opcoes")
    def opcoes(self, request):
        """Opções e regras de dependência para popular formulário e filtros."""

        def to_list(choices):
            return [{"valor": v, "label": label} for v, label in choices]

        matriz_motivos = {}
        for (categoria, tipo), motivos in MOTIVOS_POR_CATEGORIA_E_TIPO.items():
            matriz_motivos.setdefault(categoria, {})[tipo] = list(motivos)

        return Response(
            {
                "categorias": to_list(OcorrenciaMemorando.CATEGORIA_CHOICES),
                "tipos_ocorrencia": to_list(
                    OcorrenciaMemorando.TIPO_OCORRENCIA_CHOICES
                ),
                "motivos": to_list(OcorrenciaMemorando.MOTIVO_CHOICES),
                "status": to_list(MemorandoOcorrencia.STATUS_CHOICES),
                "tipos_por_categoria": {
                    c: list(ts) for c, ts in TIPOS_POR_CATEGORIA.items()
                },
                "motivos_por_categoria_e_tipo": matriz_motivos,
                "motivos_que_exigem_descricao": sorted(MOTIVOS_QUE_EXIGEM_DESCRICAO),
                "tipos_que_exigem_quantidade_minima": sorted(
                    TIPOS_QUE_EXIGEM_QUANTIDADE_MINIMA
                ),
                "quantidade_minima_retirada_kg": QUANTIDADE_MINIMA_RETIRADA_KG,
                "categorias_sem_lote": sorted(CATEGORIAS_SEM_LOTE),
            }
        )
