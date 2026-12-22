from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.http import Http404
from django.shortcuts import get_object_or_404
from django_filters import rest_framework as filters
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import (
    PermissionDenied,
)
from rest_framework.exceptions import ValidationError as ErroValidacaoAPI
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from src.dados_comuns.api.paginations import DefaultPagination
from src.dados_comuns.permissions import (
    PermissaoObjetoFormularioSupervisao,
    PermissaoParaVisualizarRelatorioFiscalizacaoNutri,
    UsuarioCODAEGestaoAlimentacaoTerceirizada,
    UsuarioCODAENutriSupervisao,
    UsuarioEscolaTercTotal,
)
from src.medicao_inicial.models import SolicitacaoMedicaoInicial
from src.terceirizada.models import Edital, Terceirizada

from ...core.models import DiretoriaRegional, Escola
from ...dados_comuns.constants import (
    ADMINISTRADOR_SUPERVISAO_NUTRICAO,
    MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO,
    TIPO_UNIDADE_CEI_DIRET,
    TIPOS_UNIDADE_ESCOLAR,
    StringsValidationErrors,
)
from ...dados_comuns.fluxo_status import FormularioSupervisaoWorkflow
from ..models import (
    Equipamento,
    FormularioDiretor,
    FormularioSupervisao,
    Insumo,
    Mobiliario,
    PeriodoVisita,
    ReparoEAdaptacao,
    TipoOcorrencia,
    UtensilioCozinha,
    UtensilioMesa,
)
from ..tasks import (
    gera_pdf_relatorio_formulario_supervisao_async,
    gerar_relatorio_notificacao_pdf_async,
)
from .filters import FormularioSupervisaoFilter
from .serializers.serializers import (
    ComentarioRelatorioFiscalizacaoSerializer,
    ConsultaOcorrenciaDiretorSerializer,
    ConsultaOcorrenciasDiretorSerializer,
    EquipamentoSerializer,
    FormularioDiretorListagemSerializer,
    FormularioSupervisaoRetrieveSerializer,
    FormularioSupervisaoSerializer,
    FormularioSupervisaoSimplesSerializer,
    InsumoSerializer,
    MobiliarioSerializer,
    OcorrenciaDiretorRetrieveSerializer,
    OcorrenciaNaoSeAplicaSerializer,
    PeriodoVisitaSerializer,
    ReparoEAdaptacaoSerializer,
    TipoOcorrenciaSerializer,
    TipoPerguntaParametrizacaoOcorrencia,
    UtensilioCozinhaSerializer,
    UtensilioMesaSerializer,
    ConsultaMaiorFrequenciaSerializer,
)
from .serializers.serializers_create import (
    AtualizacaoOcorrenciaDiretorSerializer,
    FormularioDiretorManyCreateSerializer,
    FormularioSupervisaoCreateSerializer,
    FormularioSupervisaoRascunhoCreateSerializer,
)
from .services import (
    excluir_ocorrencia_diretor,
    listar_ocorrencias_diretor,
    obter_ocorrencia_diretor,
)

from src.medicao_inicial.services.maior_frequencia import (
    buscar_maior_frequencia,
    buscar_ultima_medicao_aprovada,
    escola_permite_busca_frequencia
)

ROTULO_TODOS_OS_RELATORIOS = "Todos os Relatórios"


class PeriodoVisitaModelViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    lookup_field = "uuid"
    queryset = PeriodoVisita.objects.all().order_by("-criado_em")
    permission_classes = (IsAuthenticated,)
    serializer_class = PeriodoVisitaSerializer
    pagination_class = DefaultPagination


class FormularioSupervisaoRascunhoModelViewSet(
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
    mixins.DestroyModelMixin,
):
    lookup_field = "uuid"
    queryset = FormularioSupervisao.objects.all().order_by("-criado_em")
    permission_classes = (
        UsuarioCODAENutriSupervisao,
        PermissaoObjetoFormularioSupervisao,
    )
    serializer_class = FormularioSupervisaoRascunhoCreateSerializer
    pagination_class = DefaultPagination

    def update(self, request, *args, **kwargs):
        formulario_nutrisupervisao = self.get_object()
        if formulario_nutrisupervisao.em_preenchimento:
            return super(FormularioSupervisaoRascunhoModelViewSet, self).update(
                request, *args, **kwargs
            )
        else:
            return Response(
                {"detail": "Rascunho já foi enviado e não pode mais ser alterado."},
                status=status.HTTP_403_FORBIDDEN,
            )

    def destroy(self, request, *args, **kwargs):
        formulario_nutrisupervisao = self.get_object()
        if formulario_nutrisupervisao.em_preenchimento:
            return super().destroy(request, *args, **kwargs)
        else:
            return Response(
                dict(
                    detail="Você só pode excluir quando o status for EM PREENCHIMENTO."
                ),
                status=status.HTTP_403_FORBIDDEN,
            )


class FormularioSupervisaoModelViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
):
    lookup_field = "uuid"
    queryset = FormularioSupervisao.objects.all().order_by("-criado_em")
    permission_classes = (PermissaoParaVisualizarRelatorioFiscalizacaoNutri,)
    serializer_class = FormularioSupervisaoSerializer
    pagination_class = DefaultPagination
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = FormularioSupervisaoFilter
    permission_action_classes = {
        "create": [UsuarioCODAENutriSupervisao],
        "update": [UsuarioCODAENutriSupervisao],
        "delete": [UsuarioCODAENutriSupervisao],
    }

    def get_queryset(self):
        usuario = self.request.user
        instituicao = usuario.vinculo_atual.instituicao
        queryset = super().get_queryset()

        if self.action == "list":
            queryset = queryset.select_related(
                "escola__diretoria_regional", "escola__tipo_unidade", "formulario_base"
            )

        if usuario.vinculo_atual.perfil.nome == ADMINISTRADOR_SUPERVISAO_NUTRICAO:
            return queryset.filter(formulario_base__usuario=usuario)

        if isinstance(instituicao, DiretoriaRegional):
            return queryset.filter(escola__diretoria_regional=instituicao)

        if isinstance(instituicao, Terceirizada):
            return queryset.filter(escola__lote__terceirizada=instituicao)

        return queryset

    def get_serializer_class(self):
        return {
            "list": FormularioSupervisaoSimplesSerializer,
            "retrieve": FormularioSupervisaoRetrieveSerializer,
        }.get(self.action, FormularioSupervisaoCreateSerializer)

    def _get_categorias_nao_permitidas(self, tipo_escola):
        categorias_excluir = []

        if tipo_escola not in [
            TIPOS_UNIDADE_ESCOLAR.CEI.value,
            TIPO_UNIDADE_CEI_DIRET,
            TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value,
            TIPOS_UNIDADE_ESCOLAR.CEU_CEI.value,
            TIPOS_UNIDADE_ESCOLAR.CCI_CIPS.value,
            TIPOS_UNIDADE_ESCOLAR.CCI.value,
            TIPOS_UNIDADE_ESCOLAR.CEMEI.value,
            TIPOS_UNIDADE_ESCOLAR.CEU_CEMEI.value,
        ]:
            categorias_excluir.append("LACTÁRIO")
        if tipo_escola in [
            TIPOS_UNIDADE_ESCOLAR.CEI.value,
            TIPO_UNIDADE_CEI_DIRET,
            TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value,
            TIPOS_UNIDADE_ESCOLAR.CEU_CEI.value,
            TIPOS_UNIDADE_ESCOLAR.CCI_CIPS.value,
            TIPOS_UNIDADE_ESCOLAR.CCI.value,
        ]:
            categorias_excluir.append("RESÍDUO DE ÓLEO UTILIZADO NA FRITURA")

        return categorias_excluir

    @action(
        detail=False,
        url_path="tipos-ocorrencias",
    )
    def tipos_ocorrencias(self, request):
        edital_uuid = request.query_params.get("edital_uuid")
        escola_uuid = request.query_params.get("escola_uuid")

        try:
            edital = Edital.objects.get(uuid=edital_uuid)
            tipo_unidade = Escola.objects.get(uuid=escola_uuid).tipo_unidade.iniciais
        except Edital.DoesNotExist:
            return Response(
                {
                    "detail": "Edital do tipo IMR com o UUID informado não foi encontrado."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Escola.DoesNotExist:
            return Response(
                {"detail": "Escola com o UUID informado não foi encontrada."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ValidationError as error:
            return Response({"detail": error}, status=status.HTTP_400_BAD_REQUEST)

        queryset = TipoOcorrencia.para_nutrisupervisores.filter(edital=edital).exclude(
            categoria__nome__in=self._get_categorias_nao_permitidas(tipo_unidade)
        )

        serializer = TipoOcorrenciaSerializer(queryset, many=True)

        return Response(serializer.data)

    def get_lista_status(self, novo_painel: bool = True) -> list[str]:
        if not novo_painel:
            return [
                FormularioSupervisaoWorkflow.EM_PREENCHIMENTO,
                FormularioSupervisaoWorkflow.NUTRIMANIFESTACAO_A_VALIDAR,
                FormularioSupervisaoWorkflow.COM_COMENTARIOS_DE_CODAE,
                FormularioSupervisaoWorkflow.VALIDADO_POR_CODAE,
                FormularioSupervisaoWorkflow.APROVADO,
                "TODOS_OS_RELATORIOS",
            ]

        return [
            FormularioSupervisaoWorkflow.EM_PREENCHIMENTO,
            FormularioSupervisaoWorkflow.NUTRIMANIFESTACAO_A_VALIDAR,
            FormularioSupervisaoWorkflow.COM_COMENTARIOS_DE_CODAE,
            FormularioSupervisaoWorkflow.CORRIGIDO_PELA_SUPERVISAO,
            FormularioSupervisaoWorkflow.VALIDADO_POR_CODAE,
            "TODOS_OS_RELATORIOS",
        ]

    def get_label(self, workflow: str, novo_painel: bool = True) -> str:
        if not novo_painel:
            try:
                return (
                    "Aprovados"
                    if workflow == FormularioSupervisaoWorkflow.APROVADO
                    else FormularioSupervisaoWorkflow.states[workflow].title
                )
            except KeyError:
                return ROTULO_TODOS_OS_RELATORIOS

        rotulos = {
            FormularioSupervisaoWorkflow.EM_PREENCHIMENTO: "Em preenchimento pela Supervisão",
            FormularioSupervisaoWorkflow.NUTRIMANIFESTACAO_A_VALIDAR: "Enviados pela Supervisão",
            FormularioSupervisaoWorkflow.COM_COMENTARIOS_DE_CODAE: "Devolvidos com comentários",
            FormularioSupervisaoWorkflow.CORRIGIDO_PELA_SUPERVISAO: "Corrigidos pela Supervisão",
            FormularioSupervisaoWorkflow.VALIDADO_POR_CODAE: "Validados pela CODAE",
            FormularioSupervisaoWorkflow.APROVADO: "Aprovados",
            "TODOS_OS_RELATORIOS": ROTULO_TODOS_OS_RELATORIOS,
        }
        return rotulos.get(workflow, ROTULO_TODOS_OS_RELATORIOS)

    def dados_dashboard(self, query_set: QuerySet, novo_painel: bool = True) -> list:
        sumario = []

        for workflow in self.get_lista_status(novo_painel=novo_painel):
            relatorios = (
                query_set
                if workflow == "TODOS_OS_RELATORIOS"
                else query_set.filter(status=workflow)
            )
            sumario.append(
                {
                    "status": workflow,
                    "label": self.get_label(workflow, novo_painel=novo_painel),
                    "total": relatorios.count(),
                }
            )
        return sumario

    @action(
        detail=False,
        methods=["GET"],
        url_path="dashboard",
    )
    def dashboard(self, request):
        novo_painel = request.query_params.get("novo_painel", "true").lower() == "true"
        query_set = (
            self._filtrar_relatorios_dashboard(request)
            if novo_painel
            else self.get_queryset()
        )
        response = {
            "results": self.dados_dashboard(
                query_set=query_set,
                novo_painel=novo_painel,
            )
        }
        return Response(response)

    @action(
        detail=True,
        url_path="respostas",
    )
    def respostas(self, request, uuid):
        formulario = self.get_object()

        respostas = []
        tipos_perguntas = TipoPerguntaParametrizacaoOcorrencia.objects.all()

        for tipo_pergunta in tipos_perguntas:
            modelo_reposta = tipo_pergunta.get_model_tipo_resposta()
            _respostas = modelo_reposta.objects.filter(
                formulario_base=formulario.formulario_base,
            )

            for _resposta in _respostas:
                resposta_serializer_name = f"{modelo_reposta.__name__}Serializer"
                get_resposta_serializer = (
                    FormularioSupervisaoRetrieveSerializer.get_serializer_class_by_name(
                        resposta_serializer_name
                    )
                )

                respostas.append(get_resposta_serializer(_resposta).data)

        return Response(respostas)

    @action(
        detail=True,
        url_path="respostas_nao_se_aplica",
    )
    def respostas_nao_se_aplica(self, request, uuid):
        formulario = self.get_object()

        serializer = OcorrenciaNaoSeAplicaSerializer(
            formulario.formulario_base.respostas_nao_se_aplica.all(), many=True
        )
        return Response(serializer.data)

    @action(detail=True, methods=["GET"], url_path="relatorio-pdf")
    def relatorio_pdf(self, request, uuid):
        try:
            user = request.user.get_username()
            formulario_supervisao = get_object_or_404(self.get_queryset(), uuid=uuid)
            gera_pdf_relatorio_formulario_supervisao_async.delay(
                user=user,
                nome_arquivo=f"Relatório de Fiscalização - {formulario_supervisao.escola.nome}.pdf",
                uuid=uuid,
            )
            return Response(
                dict(detail=MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO),
                status=status.HTTP_200_OK,
            )
        except Http404:
            return Response(
                {
                    "detail": "FormularioSupervisao com o UUID informado não foi encontrado."
                },
                status=status.HTTP_404_NOT_FOUND,
            )

    @action(
        detail=False,
        url_path="lista_nomes_nutricionistas",
    )
    def lista_nomes_nutricionistas(self, request):
        queryset = (
            self.get_queryset()
            .values_list("formulario_base__usuario__nome", flat=True)
            .distinct()
        )
        response = {"results": queryset}
        return Response(response)

    @action(detail=False, methods=["GET"], url_path="meses-anos")
    def meses_anos(self, request):
        datas = self._filtrar_relatorios_dashboard(request).dates(
            "formulario_base__data", "month", order="DESC"
        )
        meses_anos = []
        for data in datas:
            meses_anos.append({"mes": data.month, "ano": data.year})

        return Response({"results": meses_anos})

    @action(
        detail=True,
        methods=["GET", "POST"],
        url_path="comentarios",
        permission_classes=(PermissaoParaVisualizarRelatorioFiscalizacaoNutri,),
    )
    def comentarios(self, request, uuid):
        if request.method == "POST":
            self._valida_permissao_comentario(request)
            return self._criar_comentario(request)
        return self._listar_comentarios(uuid)

    def _valida_permissao_comentario(self, request):
        permissao = UsuarioCODAEGestaoAlimentacaoTerceirizada()
        if not permissao.has_permission(request, self):
            raise PermissionDenied(
                "Apenas a CODAE - Gestão de Alimentação pode comentar."
            )

    def _listar_comentarios(self, uuid):
        formulario = self.get_object()
        comentarios = formulario.comentarios.select_related(
            "tipo_ocorrencia", "usuario"
        ).order_by("-criado_em")
        serializer = ComentarioRelatorioFiscalizacaoSerializer(comentarios, many=True)
        return Response(serializer.data)

    def _criar_comentario(self, request):
        formulario = self.get_object()
        self._valida_status_para_comentario(formulario)
        serializer = ComentarioRelatorioFiscalizacaoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comentario = serializer.save(
            formulario_supervisao=formulario, usuario=request.user
        )
        return Response(
            ComentarioRelatorioFiscalizacaoSerializer(comentario).data,
            status=status.HTTP_201_CREATED,
        )

    def _valida_status_para_comentario(self, formulario):
        self._valida_status_relatorio_em_analise(
            formulario,
            "O relatório só aceita comentários quando está no status "
            "'Enviado para CODAE'.",
        )

    def _valida_status_relatorio_em_analise(self, formulario, mensagem):
        if (
            formulario.status
            != FormularioSupervisaoWorkflow.NUTRIMANIFESTACAO_A_VALIDAR
        ):
            raise ErroValidacaoAPI(mensagem)

    @action(
        detail=True,
        methods=["POST"],
        url_path="finalizar-analise",
        permission_classes=(UsuarioCODAEGestaoAlimentacaoTerceirizada,),
    )
    def finalizar_analise(self, request, uuid):
        formulario = self.get_object()
        self._valida_status_relatorio_em_analise(
            formulario,
            "O relatório só pode ser finalizado quando está no status "
            "'Enviado para CODAE'.",
        )

        with transaction.atomic():
            if formulario.comentarios.exists():
                formulario.codae_devolve_com_comentarios(usuario=request.user)
            else:
                formulario.codae_valida_relatorio(usuario=request.user)

        return Response(
            {"uuid": str(formulario.uuid), "status": str(formulario.status)},
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        url_path="gerar-relatorio-notificacoes",
    )
    def gerar_relatorio_notificacao(self, request, uuid):
        user = request.user.get_username()
        instance = self.get_object()

        gerar_relatorio_notificacao_pdf_async.delay(
            user=user,
            nome_arquivo=f"Relatório de Notificação - {instance.escola.nome}.pdf",
            formulario_supervisao_uuid=instance.uuid,
        )

        return Response(
            {"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO},
            status=status.HTTP_200_OK,
        )

    def _filtrar_relatorios_dashboard(self, request):
        parametros = {
            "diretoria_regional": request.query_params.get("diretoria_regional"),
            "mes": request.query_params.get("mes"),
            "ano": request.query_params.get("ano"),
        }
        filtro = FormularioSupervisaoFilter(
            data=parametros,
            queryset=self.get_queryset(),
            request=request,
        )

        if not filtro.is_valid():
            raise ErroValidacaoAPI(filtro.errors)

        return filtro.qs

    @action(
        detail=False,
        methods=["GET"],
        url_path="maior-frequencia",
        permission_classes=[UsuarioCODAENutriSupervisao]
    )
    def maior_frequencia(self, request) -> Response:
        parametros = ConsultaMaiorFrequenciaSerializer(
            data=request.query_params
        )
        parametros.is_valid(raise_exception=True)

        escola = get_object_or_404(
            Escola,
            uuid=parametros.validated_data["escola_uuid"]
        )

        if not escola_permite_busca_frequencia(escola):
            return Response(
                {
                    "detail": (
                        "A frequência desta Unidade Educacional "
                        "deve ser preenchida manualmente."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        medicao = buscar_ultima_medicao_aprovada(escola)

        if medicao is None:
            return Response(
                {
                    "maior_frequencia_no_periodo": None,
                    "mensagem": (
                        "Não foi localizada Medição Inicial aprovada "
                        "pela CODAE para esta Unidade Educacional."
                    )
                }
            )

        maior_frequencia = buscar_maior_frequencia(medicao)
        mensagem = ""

        if maior_frequencia is None:
            mensagem = (
                "Não foram encontrados apontamentos de frequência "
                "na Medição Inicial aprovada pela CODAE."
            )

        return Response(
            {
                "maior_frequencia_no_periodo": maior_frequencia,
                "medicao_uuid": str(medicao.uuid),
                "mes": medicao.mes,
                "ano": medicao.ano,
                "mensagem": mensagem
            }
        )


class FormularioDiretorModelViewSet(
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    lookup_field = "uuid"
    queryset = FormularioSupervisao.objects.all().order_by("-criado_em")
    permission_classes = (UsuarioEscolaTercTotal,)
    serializer_class = FormularioSupervisaoSerializer
    pagination_class = DefaultPagination

    def get_serializer_class(self):
        return {
            "list": FormularioSupervisaoSerializer,
            "retrieve": FormularioSupervisaoSerializer,
        }.get(self.action, FormularioDiretorManyCreateSerializer)

    def list(self, request, *args, **kwargs):
        consulta = ConsultaOcorrenciasDiretorSerializer(data=request.query_params)
        consulta.is_valid(raise_exception=True)
        solicitacao = get_object_or_404(
            SolicitacaoMedicaoInicial,
            uuid=consulta.validated_data["solicitacao_medicao_inicial"],
            escola=request.user.vinculo_atual.instituicao,
        )
        formularios = (
            FormularioDiretor.objects.filter(
                solicitacao_medicao_inicial=solicitacao,
                formulario_base__data__month=int(solicitacao.mes),
                formulario_base__data__year=int(solicitacao.ano),
            )
            .select_related("formulario_base")
            .order_by("-criado_em")
        )
        ocorrencias = listar_ocorrencias_diretor(formularios)
        pagina = self.paginate_queryset(ocorrencias)
        if pagina is not None:
            serializer = FormularioDiretorListagemSerializer(pagina, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = FormularioDiretorListagemSerializer(ocorrencias, many=True)
        return Response(serializer.data)

    def retrieve(self, request, *args, **kwargs):
        formulario, consulta = self._obter_formulario_por_consulta(
            request, request.query_params.dict(), kwargs["uuid"]
        )

        tipo_ocorrencia = get_object_or_404(
            TipoOcorrencia, uuid=consulta["tipo_ocorrencia"]
        )
        ocorrencia = obter_ocorrencia_diretor(
            formulario, tipo_ocorrencia, consulta["grupo"]
        )
        if ocorrencia is None:
            raise Http404

        serializer = OcorrenciaDiretorRetrieveSerializer(ocorrencia)
        return Response(serializer.data)

    def _valida_escola_da_ocorrencia(self, request, formulario):
        escola = request.user.vinculo_atual.instituicao
        if formulario.solicitacao_medicao_inicial.escola != escola:
            raise PermissionDenied(StringsValidationErrors.PERMISSAO_NEGADA.value)

    def _obter_formulario_por_consulta(self, request, dados, uuid):
        consulta = ConsultaOcorrenciaDiretorSerializer(data={**dados, "uuid": uuid})
        consulta.is_valid(raise_exception=True)

        formulario = get_object_or_404(
            FormularioDiretor, uuid=consulta.validated_data["uuid"]
        )
        self._valida_escola_da_ocorrencia(request, formulario)

        return formulario, consulta.validated_data

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        formulario, consulta = self._obter_formulario_por_consulta(
            request,
            {
                "tipo_ocorrencia": request.data.get("tipo_ocorrencia"),
                "grupo": request.data.get("grupo"),
            },
            kwargs["uuid"],
        )

        atualizacao = AtualizacaoOcorrenciaDiretorSerializer(
            formulario,
            data=request.data,
            context={"formulario": formulario},
        )
        atualizacao.is_valid(raise_exception=True)

        tipo_ocorrencia = atualizacao.validated_data["tipo_ocorrencia"]
        grupo = atualizacao.validated_data["grupo"]

        if obter_ocorrencia_diretor(formulario, tipo_ocorrencia, grupo) is None:
            raise Http404

        atualizacao.save()

        ocorrencia = obter_ocorrencia_diretor(formulario, tipo_ocorrencia, grupo)
        serializer = OcorrenciaDiretorRetrieveSerializer(ocorrencia)
        return Response(serializer.data)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        formulario, consulta = self._obter_formulario_por_consulta(
            request,
            {
                "tipo_ocorrencia": request.query_params.get("tipo_ocorrencia"),
                "grupo": request.query_params.get("grupo"),
            },
            kwargs["uuid"],
        )

        tipo_ocorrencia = get_object_or_404(
            TipoOcorrencia, uuid=consulta["tipo_ocorrencia"]
        )

        if (
            obter_ocorrencia_diretor(formulario, tipo_ocorrencia, consulta["grupo"])
            is None
        ):
            raise Http404

        excluir_ocorrencia_diretor(formulario, tipo_ocorrencia, consulta["grupo"])

        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=False,
        url_path="tipos-ocorrencias",
    )
    def tipos_ocorrencias(self, request):
        edital_uuid = request.query_params.get("edital_uuid")

        try:
            edital = Edital.objects.get(uuid=edital_uuid)
        except Edital.DoesNotExist:
            return Response(
                {
                    "detail": "Edital do tipo IMR com o UUID informado não foi encontrado."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ValidationError as error:
            return Response({"detail": error}, status=status.HTTP_400_BAD_REQUEST)

        queryset = TipoOcorrencia.para_diretores.filter(edital=edital)

        serializer = TipoOcorrenciaSerializer(queryset, many=True)

        return Response(serializer.data)


class UtensilioCozinhaViewSet(viewsets.ModelViewSet):
    queryset = UtensilioCozinha.objects.all()
    serializer_class = UtensilioCozinhaSerializer
    http_method_names = ["get"]
    lookup_field = "uuid"

    def list(self, request, *args, **kwargs):
        self.queryset = UtensilioCozinha.ativos.all()

        edital_uuid = request.query_params.get("edital_uuid")

        if edital_uuid:
            self.queryset = self.queryset.filter(
                editalutensiliocozinha__edital__uuid=edital_uuid
            ).distinct("nome")

        serializer = self.get_serializer(self.queryset, many=True)
        return Response({"results": serializer.data})


class UtensilioMesaViewSet(viewsets.ModelViewSet):
    queryset = UtensilioMesa.objects.all()
    serializer_class = UtensilioMesaSerializer
    http_method_names = ["get"]
    lookup_field = "uuid"

    def list(self, request, *args, **kwargs):
        self.queryset = UtensilioMesa.ativos.all()

        edital_uuid = request.query_params.get("edital_uuid")

        if edital_uuid:
            self.queryset = self.queryset.filter(
                editalutensiliomesa__edital__uuid=edital_uuid
            ).distinct("nome")

        serializer = self.get_serializer(self.queryset, many=True)
        return Response({"results": serializer.data})


class EquipamentoViewSet(viewsets.ModelViewSet):
    queryset = Equipamento.objects.all()
    serializer_class = EquipamentoSerializer
    http_method_names = ["get"]
    lookup_field = "uuid"

    def list(self, request, *args, **kwargs):
        self.queryset = Equipamento.ativos.all()

        edital_uuid = request.query_params.get("edital_uuid")

        if edital_uuid:
            self.queryset = self.queryset.filter(
                editalequipamento__edital__uuid=edital_uuid
            ).distinct("nome")

        serializer = self.get_serializer(self.queryset, many=True)
        return Response({"results": serializer.data})


class MobiliarioViewSet(viewsets.ModelViewSet):
    queryset = Mobiliario.objects.all()
    serializer_class = MobiliarioSerializer
    http_method_names = ["get"]
    lookup_field = "uuid"

    def list(self, request, *args, **kwargs):
        self.queryset = Mobiliario.ativos.all()

        edital_uuid = request.query_params.get("edital_uuid")

        if edital_uuid:
            self.queryset = self.queryset.filter(
                editalmobiliario__edital__uuid=edital_uuid
            ).distinct("nome")

        serializer = self.get_serializer(self.queryset, many=True)
        return Response({"results": serializer.data})


class ReparoEAdaptacaoViewSet(viewsets.ModelViewSet):
    queryset = ReparoEAdaptacao.objects.all()
    serializer_class = ReparoEAdaptacaoSerializer
    http_method_names = ["get"]
    lookup_field = "uuid"

    def list(self, request, *args, **kwargs):
        self.queryset = ReparoEAdaptacao.ativos.all()

        edital_uuid = request.query_params.get("edital_uuid")

        if edital_uuid:
            self.queryset = self.queryset.filter(
                editalreparoeadaptacao__edital__uuid=edital_uuid
            ).distinct("nome")

        serializer = self.get_serializer(self.queryset, many=True)
        return Response({"results": serializer.data})


class InsumoViewSet(viewsets.ModelViewSet):
    queryset = Insumo.objects.all()
    serializer_class = InsumoSerializer
    http_method_names = ["get"]
    lookup_field = "uuid"

    def list(self, request, *args, **kwargs):
        self.queryset = Insumo.ativos.all()

        edital_uuid = request.query_params.get("edital_uuid")

        if edital_uuid:
            self.queryset = self.queryset.filter(
                editalinsumo__edital__uuid=edital_uuid
            ).distinct("nome")

        serializer = self.get_serializer(self.queryset, many=True)
        return Response({"results": serializer.data})
