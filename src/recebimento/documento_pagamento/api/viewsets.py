import uuid as uuid_lib

from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from src.dados_comuns.fluxo_status import CronogramaSemanalWorkflow
from src.dados_comuns.permissions import UsuarioEhFornecedor
from src.pre_recebimento.cronograma_entrega.models import Cronograma
from src.recebimento.documento_pagamento.api.serializers.serializer_create import (
    DocumentoDePagamentoCreateSerializer,
    obter_tipo_cronograma,
)
from src.recebimento.documento_pagamento.api.serializers.serializers import (
    CronogramaParaDocumentoPagamentoSerializer,
    CronogramaSemanalPagamentoSerializer,
    DocumentoDePagamentoSerializer,
    EtapaCronogramaPagamentoSerializer,
)
from src.recebimento.documento_pagamento.models import DocumentoDePagamento


def _uuid_valido(valor) -> bool:
    """Verifica se o parâmetro recebido é um UUID válido."""
    if not valor:
        return False
    try:
        uuid_lib.UUID(str(valor))
        return True
    except (ValueError, AttributeError, TypeError):
        return False


class DocumentoDePagamentoModelViewSet(
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """ViewSet para cadastro de Documentos de Pagamento pelo fornecedor.

    Exposto em ``/documentos-de-pagamento/``, restrito aos usuários de
    empresas fornecedoras (perfis ``ADMINISTRADOR_EMPRESA`` e
    ``USUARIO_EMPRESA`` via ``UsuarioEhFornecedor``).

    Endpoints disponíveis:
    - ``POST /documentos-de-pagamento/`` — Cadastra um novo documento de pagamento.
    - ``GET /documentos-de-pagamento/cronogramas/`` — Lista os cronogramas da empresa.
    - ``GET /documentos-de-pagamento/opcoes-cronograma/?cronograma_uuid=<uuid>`` —
      Retorna as etapas/partes (cronograma A) ou cronogramas semanais (cronograma P)
      vinculados ao cronograma informado.
    """

    lookup_field = "uuid"
    serializer_class = DocumentoDePagamentoCreateSerializer
    permission_classes = (UsuarioEhFornecedor,)

    def get_queryset(self):
        """Retorna os documentos de pagamento da empresa do fornecedor autenticado."""
        empresa = self.request.user.vinculo_atual.instituicao
        return (
            DocumentoDePagamento.objects.filter(cronograma__empresa=empresa)
            .select_related(
                "cronograma",
                "cronograma__ficha_tecnica__produto",
                "etapa_cronograma",
                "cronograma_semanal",
            )
            .prefetch_related("notas_fiscais", "tipos_de_documentos__arquivos")
            .order_by("-criado_em")
        )

    def create(self, request, *args, **kwargs):
        """Cadastra um novo Documento de Pagamento e retorna o registro salvo."""
        serializer = DocumentoDePagamentoCreateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        documento = serializer.save()
        return Response(
            DocumentoDePagamentoSerializer(documento).data,
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=False,
        methods=["GET"],
        url_path="cronogramas",
        url_name="cronogramas",
    )
    def cronogramas(self, request):
        """Lista todos os cronogramas vinculados à empresa do fornecedor autenticado."""
        empresa = request.user.vinculo_atual.instituicao
        queryset = (
            Cronograma.objects.filter(empresa=empresa)
            .select_related("ficha_tecnica__produto")
            .order_by("-criado_em")
        )
        serializer = CronogramaParaDocumentoPagamentoSerializer(queryset, many=True)
        return Response({"results": serializer.data})

    @action(
        detail=False,
        methods=["GET"],
        url_path="opcoes-cronograma",
        url_name="opcoes_cronograma",
    )
    def opcoes_cronograma(self, request):
        """Retorna as opções dependentes (Etapas/Partes ou Cronogramas Semanais)."""
        cronograma_uuid = request.query_params.get("cronograma_uuid")
        if not _uuid_valido(cronograma_uuid):
            return Response(
                {"detail": "UUID do cronograma é obrigatório e deve ser válido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        empresa = request.user.vinculo_atual.instituicao
        cronograma = (
            Cronograma.objects.filter(uuid=cronograma_uuid, empresa=empresa)
            .select_related("ficha_tecnica__produto")
            .first()
        )
        if not cronograma:
            return Response(
                {"detail": "Cronograma não encontrado."},
                status=status.HTTP_404_NOT_FOUND,
            )

        tipo = obter_tipo_cronograma(cronograma)
        etapas = (
            EtapaCronogramaPagamentoSerializer(
                cronograma.etapas.all().order_by("etapa", "parte"), many=True
            ).data
            if tipo == "A"
            else []
        )
        cronogramas_semanais = (
            CronogramaSemanalPagamentoSerializer(
                cronograma.cronogramas_semanais.exclude(
                    status=CronogramaSemanalWorkflow.RASCUNHO
                ).order_by("numero"),
                many=True,
            ).data
            if tipo == "P"
            else []
        )

        return Response(
            {
                "tipo": tipo,
                "nome_produto": (
                    cronograma.ficha_tecnica.produto.nome
                    if cronograma.ficha_tecnica and cronograma.ficha_tecnica.produto
                    else None
                ),
                "programa_leve_leite": bool(
                    cronograma.ficha_tecnica
                    and cronograma.ficha_tecnica.programa == "LEVE_LEITE"
                ),
                "etapas": etapas,
                "cronogramas_semanais": cronogramas_semanais,
            }
        )
