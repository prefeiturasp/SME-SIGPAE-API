import calendar
import datetime
import json

from dateutil.relativedelta import relativedelta
from django.core.exceptions import ValidationError
from django.core.paginator import EmptyPage, Paginator
from django.db import transaction
from django.db.models import Exists, F, IntegerField, OuterRef, Q, QuerySet
from django.db.models.functions import Cast
from django.http import QueryDict
from django.shortcuts import get_object_or_404
from django_filters import rest_framework as filters
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.utils.urls import replace_query_param
from rest_framework.viewsets import GenericViewSet, ModelViewSet, ViewSet
from workalendar.america import BrazilSaoPauloCity
from xworkflows import InvalidTransitionError

from src.cardapio.utils import ordem_periodos
from src.imr.api.services import excluir_ocorrencias_diretor_da_solicitacao
from src.medicao_inicial.recreio_nas_ferias.models import RecreioNasFerias
from src.medicao_inicial.services.pendencias_acao_dre import (
    anotar_pendencia_acao_dre,
)
from src.medicao_inicial.services.periodo_medicao import (
    filtrar_valores_medicao_no_periodo,
)
from src.medicao_inicial.services.relatorio_adesao import (
    existe_resultado_disponivel,
    obtem_dias_com_dados,
    obtem_escolas_ordenadas,
    obtem_nome_arquivo_relatorio_adesao,
    obtem_resultados,
    obtem_resultados_para_dia,
    obtem_resultados_para_escola,
    obtem_resultados_por_data,
    obtem_resultados_por_data_e_tipo_unidade,
    obtem_resultados_por_escola,
    valida_parametros_periodo_lancamento,
    valida_parametros_resultado_individual_por_data,
)
from src.medicao_inicial.services.relatorio_alimentacoes_servidas import (
    filtros_exportacao_relatorio_alimentacoes_servidas,
    meses_anos_relatorio_alimentacoes_servidas,
)
from src.medicao_inicial.services.relatorio_alimentacoes_servidas_dados import (
    obtem_nome_arquivo_relatorio_alimentacoes_servidas,
    recreios_dos_filtros,
)
from src.medicao_inicial.services.relatorio_ateste_financeiro import (
    montar_relatorio_calculado,
    obter_parametrizacao_vigente,
    parametrizacao_possui_reajuste,
)
from src.medicao_inicial.services.relatorio_folha_medicao_final import (
    nome_arquivo_folha_medicao_final,
    obter_dados_contratuais,
)
from src.medicao_inicial.utils import process_anexos_from_request
from src.terceirizada.models import Terceirizada

from ...cardapio.base.models import TipoAlimentacao
from ...core.api.permissions import (
    PodeCriarAdministradoresDaCODAEGestaoAlimentacaoTerceirizada,
)
from ...core.models import (
    DiretoriaRegional,
    Escola,
    FaixaEtaria,
    GrupoUnidadeEscolar,
    HistoricoEscola,
    LogAlunosMatriculadosPeriodoEscola,
    Lote,
    TipoTurma,
)
from ...dados_comuns import constants
from ...dados_comuns.api.serializers import LogSolicitacoesUsuarioSerializer
from ...dados_comuns.constants import (
    MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO,
    TRADUCOES_FERIADOS,
    PayloadVariaveis,
)
from ...dados_comuns.models import LogSolicitacoesUsuario
from ...dados_comuns.permissions import (
    UsuarioAdministradorEmpresaTerceirizada,
    UsuarioCODAEGabinete,
    UsuarioCODAEGestaoAlimentacao,
    UsuarioCODAENutriManifestacao,
    UsuarioCODAERelatorios,
    UsuarioDinutreDiretoria,
    UsuarioDiretorEscolaTercTotal,
    UsuarioDiretoriaRegional,
    UsuarioEmpresaTerceirizada,
    UsuarioEscolaTercTotal,
    UsuarioEscolaTercTotalPFOM,
    UsuarioEscolaTercTotalSemAlunosRegulares,
    UsuarioMedicao,
    UsuarioSupervisaoNutricao,
    ViewSetActionPermissionMixin,
)
from ...dados_comuns.utils import convert_dict_to_querydict, get_ultimo_dia_mes
from ..models import (
    AlimentacaoLancamentoEspecial,
    CategoriaMedicao,
    ClausulaDeDesconto,
    DataFinalizaMedicaoDezembro,
    DescontoFinanceiro,
    DiaParaCorrigir,
    DiaSobremesaDoce,
    GrupoMedicao,
    LancheEmergencialDiario,
    Medicao,
    OcorrenciaMedicaoInicial,
    ParametrizacaoFinanceira,
    ParametrizacaoFinanceiraTabela,
    ParametrizacaoFinanceiraTabelaValor,
    PermissaoLancamentoEspecial,
    RelatorioFinanceiro,
    SolicitacaoMedicaoInicial,
    TipoContagemAlimentacao,
    TipoSobremesaDoce,
    ValorMedicao,
)
from ..tasks import (
    exporta_relatorio_adesao_para_pdf,
    exporta_relatorio_adesao_para_xlsx,
    exporta_relatorio_alimentacoes_servidas_para_xlsx,
    exporta_relatorio_consolidado_xlsx,
    exporta_relatorio_historico_correcoes_pdf,
    gera_pdf_historico_ocorrencias_medicao_inicial_async,
    gera_pdf_relatorio_financeiro_async,
    gera_pdf_relatorio_solicitacao_medicao_por_escola_async,
    gera_pdf_relatorio_unificado_async,
)
from ..utils import (
    atualizar_anexos_ocorrencia,
    busca_dias_zerados,
    calcula_totais_consumo_por_grupo,
    criar_log_aprovar_periodos_corrigidos,
    criar_log_solicitar_correcao_periodos,
    get_campos_a_desconsiderar,
    get_dict_alimentacoes_lancamentos_especiais,
    get_valor_total,
    log_alteracoes_escola_corrige_periodo,
    mapear_dados_existentes,
    obter_instancia_dados,
    processa_reabrir_lancamentos,
    tratar_valores,
)
from .constants import (
    ORDEM_NAME_LANCAMENTOS_ESPECIAIS,
    STATUS_RELACAO_DRE,
    STATUS_RELACAO_DRE_CODAE,
    STATUS_RELACAO_DRE_MEDICAO,
    STATUS_RELACAO_DRE_UE,
    USUARIOS_VISAO_CODAE,
)
from .filters import (
    ClausulaDeDescontoFilter,
    DiaParaCorrecaoFilter,
    LancheEmergencialDiarioFilter,
    ParametrizacaoFinanceiraFilter,
    RelatorioFinanceiroFilter,
    SolicitacaoMedicaoInicialFilter,
    ValorMedicaoFilter,
)
from .permissions import (
    EhAdministradorMedicaoInicialOuGestaoAlimentacao,
    UsuarioEscola,
)
from .serializers import (
    AlimentacaoLancamentoEspecialSerializer,
    CategoriaMedicaoSerializer,
    ClausulaDeDescontoSerializer,
    DadosParametrizacaoFinanceiraSerializer,
    DataFinalizaMedicaoDezembroSerializer,
    DescontoFinanceiroSerializer,
    DiaParaCorrigirSerializer,
    DiaSobremesaDoceSerializer,
    LancheEmergencialDiarioSerializer,
    MedicaoSerializer,
    OcorrenciaMedicaoInicialSerializer,
    ParametrizacaoFinanceiraSerializer,
    PermissaoLancamentoEspecialSerializer,
    RelatorioFinanceiroSerializer,
    SolicitacaoMedicaoInicialDashboardSerializer,
    SolicitacaoMedicaoInicialLancadaSerializer,
    SolicitacaoMedicaoInicialSerializer,
    TipoContagemAlimentacaoSerializer,
    TipoSobremesaDoceSerializer,
    ValorMedicaoSerializer,
)
from .serializers_create import (
    ClausulaDeDescontoCreateUpdateSerializer,
    DescontoFinanceiroUpdateSerializer,
    DiaSobremesaDoceCreateManySerializer,
    GerarMedicaoFinalSerializer,
    InformacoesBasicasMedicaoInicialUpdateSerializer,
    MedicaoCreateUpdateSerializer,
    ParametrizacaoFinanceiraWriteModelSerializer,
    PermissaoLancamentoEspecialCreateUpdateSerializer,
    SolicitacaoMedicaoInicialCreateSerializer,
)

from src.medicao_inicial.services.anexos_ocorrencia import (
    escola_possui_imr,
    validar_anexos_ocorrencia,
)

calendario = BrazilSaoPauloCity()

DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 10

MSG_ERROR_VERIFIQUE_PARAMETROS = "Verifique os parâmetros e tente novamente"

CAMPOS_POR_GRUPO_SOLICITACOES = {
    GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO: {
        "kit_lanche",
        "lanche_emergencial",
        "observacoes",
    },
    GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS: {
        "lanche_emergencial",
        "observacoes",
    },
}


def valida_periodo_relatorio_consolidado(
    mes: str,
    ano: str,
    data_inicial_str: str | None,
    data_final_str: str | None,
) -> None:
    if not data_inicial_str and not data_final_str:
        return

    if not data_inicial_str or not data_final_str:
        raise ValidationError("Informe data_inicial e data_final juntos.")

    data_inicial, data_final = _parse_datas_relatorio_consolidado(
        data_inicial_str, data_final_str
    )

    if data_inicial > data_final:
        raise ValidationError("data_inicial não pode ser maior que data_final.")

    if not _datas_pertencem_ao_mes_referencia(data_inicial, data_final, mes, ano):
        raise ValidationError(
            "data_inicial e data_final devem pertencer ao mês/ano de referência informado."
        )


def _parse_datas_relatorio_consolidado(
    data_inicial_str: str, data_final_str: str
) -> tuple[datetime.date, datetime.date]:
    try:
        return (
            datetime.date.fromisoformat(data_inicial_str),
            datetime.date.fromisoformat(data_final_str),
        )
    except ValueError as error:
        raise ValidationError(
            "data_inicial e data_final devem estar no formato YYYY-MM-DD."
        ) from error


def _datas_pertencem_ao_mes_referencia(
    data_inicial: datetime.date, data_final: datetime.date, mes: str, ano: str
) -> bool:
    mes_ano_referencia = (int(mes), int(ano))
    return all(
        (data.month, data.year) == mes_ano_referencia
        for data in (data_inicial, data_final)
    )


def _chave_periodo(solicitacao: SolicitacaoMedicaoInicial) -> tuple[int, int]:
    return (int(solicitacao.ano), int(solicitacao.mes))


def _data_ultima_atualizacao(
    solicitacao: SolicitacaoMedicaoInicial, logs_map: dict
) -> datetime.datetime:
    logs = logs_map.get(solicitacao.uuid)
    return logs[0].criado_em if logs else datetime.datetime.min


class CustomPagination(PageNumberPagination):
    page = DEFAULT_PAGE
    page_size = DEFAULT_PAGE_SIZE
    page_size_query_param = "page_size"

    def get_paginated_response(self, data):
        return Response(
            {
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "count": self.page.paginator.count,
                "page_size": int(self.request.GET.get("page_size", self.page_size)),
                "results": data,
            }
        )


class DiaSobremesaDoceViewSet(ViewSetActionPermissionMixin, ModelViewSet):
    permission_action_classes = {
        "list": [EhAdministradorMedicaoInicialOuGestaoAlimentacao],
        "create": [PodeCriarAdministradoresDaCODAEGestaoAlimentacaoTerceirizada],
        "delete": [PodeCriarAdministradoresDaCODAEGestaoAlimentacaoTerceirizada],
    }
    queryset = (
        DiaSobremesaDoce.objects.select_related("tipo_unidade", "criado_por", "edital")
        .annotate(edital_numero=F("edital__numero"))
        .all()
    )
    lookup_field = "uuid"
    pagination_class = None

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return DiaSobremesaDoceCreateManySerializer
        return DiaSobremesaDoceSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if "mes" in self.request.query_params and "ano" in self.request.query_params:
            queryset = queryset.filter(
                data__month=self.request.query_params.get("mes"),
                data__year=self.request.query_params.get("ano"),
            )
        if "escola_uuid" in self.request.query_params:
            escola = Escola.objects.get(
                uuid=self.request.query_params.get("escola_uuid")
            )
            queryset = queryset.filter(
                tipo_unidade=escola.tipo_unidade,
                edital__uuid__in=escola.editais,
            )
        return queryset

    def create(self, request, *args, **kwargs):
        try:
            return super(DiaSobremesaDoceViewSet, self).create(request, *args, **kwargs)
        except AssertionError as error:
            if str(error) == "`create()` did not return an object instance.":
                return Response(status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        DiaSobremesaDoce.objects.filter(
            data=instance.data,
            tipo_unidade=instance.tipo_unidade,
            tipo=instance.tipo,
        ).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["GET"], url_path="lista-dias")
    def lista_dias(self, request):
        """Retorna os dias de sobremesa doce.

        Query Parameters:
            mes (int): Mês de referência.
            ano (int): Ano de referência.
            tipo (str, optional): Nome do tipo de sobremesa doce para filtrar.
                Caso não informado, o filtro padrão é ``"Sobremesa Doce"``.

        Returns:
            Response: Lista de datas distintas no formato ISO 8601.

        Raises:
            Escola.DoesNotExist: Se o ``escola_uuid`` informado não existir.
        """
        try:
            queryset = self.get_queryset()
            tipo_nome = request.query_params.get("tipo", "Sobremesa Doce")
            queryset = queryset.filter(tipo__nome=tipo_nome)
            lista_dias = queryset.values_list("data", flat=True).distinct()
            return Response(lista_dias, status=status.HTTP_200_OK)
        except Escola.DoesNotExist as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class RestringeMedicoesDaTerceirizadaMixin:
    """Impede a Terceirizada de acessar medições de outra empresa."""

    campo_solicitacao = "solicitacao_medicao_inicial"

    def _eh_terceirizada(self):
        return self.request.user.tipo_usuario == "terceirizada"

    def _solicitacoes_acessiveis(self):
        queryset = SolicitacaoMedicaoInicial.objects.all()
        if not self._eh_terceirizada():
            return queryset
        return queryset.visiveis_para_terceirizada(
            self.request.user.vinculo_atual.instituicao
        )

    def get_queryset(self):
        queryset = super().get_queryset()
        if not self._eh_terceirizada():
            return queryset
        return queryset.filter(
            **{f"{self.campo_solicitacao}__in": self._solicitacoes_acessiveis()}
        )


class SolicitacaoMedicaoInicialViewSet(
    RestringeMedicoesDaTerceirizadaMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    GenericViewSet,
):
    lookup_field = "uuid"
    permission_classes = [
        UsuarioEscolaTercTotal
        | UsuarioDiretoriaRegional
        | UsuarioCODAEGestaoAlimentacao
        | UsuarioCODAENutriManifestacao
        | UsuarioCODAEGabinete
        | UsuarioDinutreDiretoria
        | UsuarioEmpresaTerceirizada
        | UsuarioSupervisaoNutricao
    ]
    queryset = SolicitacaoMedicaoInicial.objects.all()
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = SolicitacaoMedicaoInicialFilter

    def get_queryset(self):
        return self.filter_queryset(self._solicitacoes_acessiveis())

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return SolicitacaoMedicaoInicialCreateSerializer
        return SolicitacaoMedicaoInicialSerializer

    def update(self, request, *args, **kwargs):
        try:
            return super(SolicitacaoMedicaoInicialViewSet, self).update(
                request, *args, **kwargs
            )
        except ValidationError as lista_erros:
            list_response = []
            for indice, erro in enumerate(lista_erros):
                param = "erro" if "Restam dias" in erro else "periodo_escolar"
                if indice % 2 == 0:
                    obj = {param: erro}
                else:
                    obj[param] = erro
                    list_response.append(obj)
            return Response(list_response, status=status.HTTP_400_BAD_REQUEST)

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def _get_lista_status(self):
        usuario = self.request.user

        if usuario.tipo_usuario == "medicao":
            return STATUS_RELACAO_DRE_MEDICAO + ["TODOS_OS_LANCAMENTOS"]
        elif usuario.tipo_usuario == "diretoriaregional":
            return STATUS_RELACAO_DRE + ["TODOS_OS_LANCAMENTOS"]
        elif usuario.tipo_usuario in USUARIOS_VISAO_CODAE + [
            "terceirizada",
            "supervisao_nutricao",
        ]:
            return STATUS_RELACAO_DRE_CODAE + ["TODOS_OS_LANCAMENTOS"]
        else:
            return (
                STATUS_RELACAO_DRE_UE
                + STATUS_RELACAO_DRE_CODAE
                + ["TODOS_OS_LANCAMENTOS"]
            )

    def _condicao_por_usuario(self, queryset):
        usuario = self.request.user

        if usuario.tipo_usuario in USUARIOS_VISAO_CODAE + [
            "terceirizada",
            "supervisao_nutricao",
        ]:
            return queryset.filter(status__in=STATUS_RELACAO_DRE_CODAE)
        if not (
            usuario.tipo_usuario == "diretoriaregional"
            or usuario.tipo_usuario == "medicao"
        ):
            queryset = queryset.exclude(
                status="MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE"
            )
        if usuario.tipo_usuario == "diretoriaregional":
            return queryset.filter(
                escola__diretoria_regional=usuario.vinculo_atual.instituicao
            )
        elif usuario.tipo_usuario == "escola":
            return queryset.filter(escola=usuario.vinculo_atual.instituicao)
        elif usuario.tipo_usuario == "medicao":
            return queryset.filter(status__in=STATUS_RELACAO_DRE_MEDICAO)
        return queryset

    def _get_label(self, workflow: str) -> str:
        try:
            return SolicitacaoMedicaoInicial.workflow_class.states[workflow].title
        except (ValidationError, KeyError):
            return "TODOS_OS_LANCAMENTOS"

    def _get_totalizadores(self, query_set: QuerySet, kwargs: dict) -> list:
        sumario = []
        status_corrigido_para_codae = (
            SolicitacaoMedicaoInicial.workflow_class.MEDICAO_CORRIGIDA_PARA_CODAE
        )

        for workflow in self._get_lista_status():
            todos_lancamentos = workflow == "TODOS_OS_LANCAMENTOS"
            qs = (
                query_set.filter(status=workflow)
                if not todos_lancamentos
                else query_set
            )
            qs = self._condicao_por_usuario(qs)
            qs = self._filtrar_por_terceirizada_do_seletor(qs.filter(**kwargs))
            total_pendentes_acao_dre = 0
            if workflow == status_corrigido_para_codae:
                total_pendentes_acao_dre = (
                    anotar_pendencia_acao_dre(qs).filter(pendente_acao_dre=True).count()
                )
            sumario.append(
                {
                    "status": workflow,
                    "label": self._get_label(workflow),
                    "total": len(qs),
                    "total_pendentes_acao_dre": total_pendentes_acao_dre,
                    "possui_pendencias_acao_dre": (total_pendentes_acao_dre > 0),
                }
            )
        return sumario

    def _get_resultados(
        self, request: Request, query_set: QuerySet, kwargs: dict
    ) -> dict:
        limit = int(request.query_params.get("limit", 10))
        offset = int(request.query_params.get("offset", 0))
        workflow = request.query_params.get("status")
        qs = self._condicao_por_usuario(query_set)
        qs = self._filtrar_por_terceirizada_do_seletor(qs.filter(**kwargs))
        qs = anotar_pendencia_acao_dre(qs)
        somente_pendentes_acao_dre = (
            request.query_params.get("somente_pendentes_acao_dre", "").lower() == "true"
        )
        if somente_pendentes_acao_dre:
            qs = qs.filter(pendente_acao_dre=True)

        periodo_lancamento = self._periodo_lancamento(request, qs)
        qs_ordenado = self._ordenar_resultados(qs)
        total = len(qs_ordenado)
        paginated = qs_ordenado[offset : offset + limit]
        return {
            "total": total,
            "periodo_lancamento": periodo_lancamento,
            "dados": SolicitacaoMedicaoInicialDashboardSerializer(
                paginated,
                context={"request": self.request, "workflow": workflow},
                many=True,
            ).data,
        }

    def _periodo_lancamento(self, request: Request, qs: QuerySet) -> dict | None:
        """Limites do período de lançamento do Relatório Consolidado"""
        if not request.query_params.get("mes_ano") or request.query_params.get(
            "recreio_nas_ferias"
        ):
            return None
        periodo = qs.periodo_de_apontamento()
        if periodo is None:
            return None
        inicio, fim = periodo
        return {"data_inicial": inicio.isoformat(), "data_final": fim.isoformat()}

    def _filtrar_por_terceirizada_do_seletor(self, qs: QuerySet) -> QuerySet:
        terceirizada_uuid = self.request.query_params.get(
            "terceirizada_medicao_dividida"
        )
        if not terceirizada_uuid:
            return qs
        terceirizada = Terceirizada.objects.filter(uuid=terceirizada_uuid).first()
        if not terceirizada:
            return qs.none()
        return qs.nao_divididas_ou_da_terceirizada(terceirizada)

    def _ordenar_resultados(self, queryset: QuerySet) -> list:
        """Ordena os resultados do Acompanhamento de Lançamentos.

        Para usuários de Unidade Educacional (escola), os períodos de
        lançamento são ordenados do mais recente para o mais antigo,
        considerando o mês e o ano de referência da Medição Inicial.
        Para os demais perfis, mantém-se a ordenação pela data da última
        atualização (log mais recente).
        """
        if self.request.user.tipo_usuario == constants.TIPO_USUARIO_ESCOLA:
            return sorted(queryset, key=_chave_periodo, reverse=True)

        logs_map = {}
        for log in LogSolicitacoesUsuario.objects.filter(
            uuid_original__in=queryset.values_list("uuid", flat=True)
        ).order_by("uuid_original", "-criado_em"):
            logs_map.setdefault(log.uuid_original, []).append(log)

        return sorted(
            queryset,
            key=lambda obj: _data_ultima_atualizacao(obj, logs_map),
        )

    def _formatar_filtros(self, query_params):
        kwargs = {}

        mapping = {
            "tipo_unidade": lambda params: {
                "escola__tipo_unidade__uuid": params.get("tipo_unidade")
            },
            "dre": lambda params: {
                "escola__diretoria_regional__uuid": params.get("dre")
            },
            "recreio_nas_ferias": lambda params: {
                "recreio_nas_ferias__uuid": params.get("recreio_nas_ferias")
            },
            "ocorrencias": lambda params: {
                "com_ocorrencias": params.get("ocorrencias").lower() == "true"
            },
            "mes_ano": lambda params: dict(
                zip(["mes", "ano"], params["mes_ano"].split("_"))
            ),
            PayloadVariaveis.LOTES_SELECIONADOS.value: lambda params: {
                "escola__lote__uuid__in": params.getlist(
                    PayloadVariaveis.LOTES_SELECIONADOS.value
                )
            },
            "escola": lambda params: {
                "escola__codigo_eol": params.get("escola").split(" - ")[0]
            },
        }

        if query_params.get("status") != "TODOS_OS_LANCAMENTOS":
            mapping["status"] = lambda params: {"status": params.get("status")}

        for param, parser in mapping.items():
            if query_params.get(param) or query_params.getlist(param):
                kwargs.update(parser(query_params))

        if query_params.get("mes_ano") and not query_params.get("recreio_nas_ferias"):
            kwargs["recreio_nas_ferias__isnull"] = True

        return kwargs

    @action(
        detail=False,
        methods=["GET"],
        url_path="dashboard-totalizadores",
        permission_classes=[
            UsuarioEscolaTercTotal
            | UsuarioDiretoriaRegional
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioCODAENutriManifestacao
            | UsuarioCODAEGabinete
            | UsuarioDinutreDiretoria
            | UsuarioEmpresaTerceirizada
            | UsuarioSupervisaoNutricao
        ],
    )
    def dashboard_totalizadores(self, request):
        query_set = self.get_queryset()
        kwargs = self._formatar_filtros(request.query_params)
        response = {
            "results": self._get_totalizadores(query_set=query_set, kwargs=kwargs)
        }
        return Response(response)

    @action(
        detail=False,
        methods=["GET"],
        url_path="dashboard-resultados",
        permission_classes=[
            UsuarioEscolaTercTotal
            | UsuarioDiretoriaRegional
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioCODAENutriManifestacao
            | UsuarioCODAEGabinete
            | UsuarioDinutreDiretoria
            | UsuarioEmpresaTerceirizada
            | UsuarioSupervisaoNutricao
        ],
    )
    def dashboard_resultados(self, request):
        query_set = self.get_queryset()
        kwargs = self._formatar_filtros(request.query_params)
        response = {
            "results": self._get_resultados(
                request=request, query_set=query_set, kwargs=kwargs
            )
        }
        return Response(response)

    @action(
        detail=False,
        methods=["GET"],
        url_path="meses-anos",
        permission_classes=[
            UsuarioEscolaTercTotal
            | UsuarioDiretoriaRegional
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioCODAENutriManifestacao
            | UsuarioCODAEGabinete
            | UsuarioCODAERelatorios
            | UsuarioDinutreDiretoria
            | UsuarioEmpresaTerceirizada
            | UsuarioSupervisaoNutricao
        ],
    )
    def meses_anos(self, request):
        """
        Meses e anos com solicitação de medição.

        ``eh_relatorio_alimentacoes_servidas=true`` devolve apenas meses com
        medição aprovada pela CODAE no escopo do usuário (DRE ou empresa).
        ``status`` e ``eh_relatorio_adesao`` não mudam quando esse parâmetro
        está ausente.
        """
        if request.query_params.get("eh_relatorio_alimentacoes_servidas"):
            return Response(
                {"results": meses_anos_relatorio_alimentacoes_servidas(request.user)},
                status=status.HTTP_200_OK,
            )
        qs_solicitacao_medicao = self._montar_queryset_meses_anos(request)
        separar_por_terceirizada = (
            request.query_params.get("separar_medicoes_divididas", "").lower() == "true"
        )

        meses_anos = qs_solicitacao_medicao.values_list(
            "mes", "ano", "recreio_nas_ferias__titulo", "recreio_nas_ferias__uuid"
        ).distinct()
        meses_anos_unicos = []

        for mes_ano in meses_anos:
            status_ = (
                qs_solicitacao_medicao.filter(
                    mes=mes_ano[0], ano=mes_ano[1], recreio_nas_ferias__uuid=mes_ano[3]
                )
                .values_list("status", flat=True)
                .distinct()
            )
            mes_ano_obj = {
                "mes": mes_ano[0],
                "ano": mes_ano[1],
                "recreio_nas_ferias": (
                    {"titulo": mes_ano[2], "uuid": mes_ano[3]}
                    if mes_ano[2] and mes_ano[3]
                    else None
                ),
                "status": status_,
            }
            if separar_por_terceirizada and not mes_ano_obj["recreio_nas_ferias"]:
                meses_anos_unicos.extend(
                    self._separar_mes_ano_por_terceirizada(
                        qs_solicitacao_medicao, mes_ano_obj
                    )
                )
            else:
                meses_anos_unicos.append(mes_ano_obj)
        return Response(
            {
                "results": sorted(
                    meses_anos_unicos,
                    key=lambda k: (
                        k["ano"],
                        k["mes"],
                        1 if k["recreio_nas_ferias"] is None else 0,
                    ),
                    reverse=True,
                )
            },
            status=status.HTTP_200_OK,
        )

    def _separar_mes_ano_por_terceirizada(self, qs_solicitacao_medicao, mes_ano_obj):
        qs_mes = qs_solicitacao_medicao.filter(
            mes=mes_ano_obj["mes"],
            ano=mes_ano_obj["ano"],
            recreio_nas_ferias__isnull=True,
        )
        divididas = sorted(
            qs_mes.divididas().select_related("rastro_terceirizada"),
            key=lambda solicitacao: solicitacao.data_inicio_apontamento,
            reverse=True,
        )
        terceirizadas = list(
            dict.fromkeys(
                solicitacao.rastro_terceirizada
                for solicitacao in divididas
                if solicitacao.rastro_terceirizada
            )
        )
        if not terceirizadas:
            return [mes_ano_obj]

        return [
            {
                **mes_ano_obj,
                "terceirizada": {
                    "uuid": str(terceirizada.uuid),
                    "nome_fantasia": terceirizada.nome_fantasia,
                },
                "status": qs_mes.nao_divididas_ou_da_terceirizada(terceirizada)
                .values_list("status", flat=True)
                .distinct(),
            }
            for terceirizada in terceirizadas
        ]

    def _montar_queryset_meses_anos(self, request):
        qs_solicitacao_medicao = SolicitacaoMedicaoInicial.objects.all()
        query_set = self._condicao_por_usuario(self.get_queryset())

        if (
            isinstance(request.user.vinculo_atual.instituicao, DiretoriaRegional)
            or request.user.tipo_usuario
            in USUARIOS_VISAO_CODAE + ["terceirizada", "supervisao_nutricao"]
            or (
                request.query_params.get("eh_relatorio_adesao")
                and request.user.tipo_usuario == constants.TIPO_USUARIO_ESCOLA
            )
        ):
            qs_solicitacao_medicao = query_set

        if request.query_params.get("eh_relatorio_adesao"):
            qs_solicitacao_medicao = qs_solicitacao_medicao.exclude(
                recreio_nas_ferias__isnull=False
            )

        filtros = {}

        if request.query_params.get("status"):
            filtros["status"] = request.query_params.get("status")

        if request.query_params.get("dre"):
            filtros["escola__diretoria_regional__uuid"] = request.query_params.get(
                "dre"
            )

        if filtros:
            qs_solicitacao_medicao = qs_solicitacao_medicao.filter(**filtros)

        return qs_solicitacao_medicao

    @action(detail=False, methods=["GET"], url_path="historico-ocorrencias-pdf")
    def historico_ocorrencias_pdf(self, request):
        user = request.user.get_username()
        uuid_sol_medicao = request.query_params["uuid"]
        solicitacao = get_object_or_404(
            self._solicitacoes_acessiveis(), uuid=uuid_sol_medicao
        )
        gera_pdf_historico_ocorrencias_medicao_inicial_async.delay(
            user=user,
            nome_arquivo=f"Relatório Historico Medição Inicial Com Ocorrencia - {solicitacao.escola.nome_historico(solicitacao.data_referencia)} - "
            f"{solicitacao.mes}/{solicitacao.ano}.pdf",
            uuid_sol_medicao=uuid_sol_medicao,
        )
        return Response(
            dict(detail=MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO),
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["GET"], url_path="relatorio-pdf")
    def relatorio_pdf(self, request):
        user = request.user.get_username()
        uuid_sol_medicao = request.query_params["uuid"]
        solicitacao = get_object_or_404(
            self._solicitacoes_acessiveis(), uuid=uuid_sol_medicao
        )
        sufixo_recreio = " Recreio nas Férias" if solicitacao.recreio_nas_ferias else ""
        sufixo_empresa = (
            f" ({solicitacao.rastro_terceirizada.razao_social})"
            if solicitacao.eh_medicao_dividida
            else ""
        )
        gera_pdf_relatorio_solicitacao_medicao_por_escola_async.delay(
            user=user,
            nome_arquivo=f"Relatório Medição Inicial{sufixo_recreio} - {solicitacao.escola.nome_historico(solicitacao.data_referencia)}{sufixo_empresa} - "
            f"{solicitacao.mes}/{solicitacao.ano}.pdf",
            uuid_sol_medicao=uuid_sol_medicao,
        )
        return Response(
            dict(detail=MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO),
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["GET"], url_path="relatorio-unificado")
    def relatorio_unificado(self, request):
        user = request.user.get_username()
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")
        if not mes and not ano:
            return Response(
                data="É necessário informar o mês/ano de referência",
                status=status.HTTP_400_BAD_REQUEST,
            )

        data_referencia = datetime.date(int(ano), int(mes), 1)
        uuid_grupo_escolar = request.query_params.get("grupo_escolar")
        status_solicitacao = request.query_params.get("status")
        uuid_dre = request.query_params.get("dre")
        uuid_recreio = request.query_params.get("recreio_uuid", False)
        contem_recreio = False

        diretoria_regional = DiretoriaRegional.objects.get(uuid=uuid_dre)
        grupo_unidade_escolar = GrupoUnidadeEscolar.objects.get(uuid=uuid_grupo_escolar)

        filtros = {
            "mes": mes,
            "ano": ano,
            "status": status_solicitacao,
            "escola__diretoria_regional__uuid": uuid_dre,
        }

        nome_arquivo = (
            f"Relatório Unificado das Medições Iniciais - "
            f"{diretoria_regional.nome} - {grupo_unidade_escolar.nome} - "
            f"{mes}/{ano}.pdf"
        )

        if uuid_recreio:
            recreio = RecreioNasFerias.objects.get(uuid=uuid_recreio)
            filtros["recreio_nas_ferias_id"] = recreio.id
            nome_arquivo = (
                f"Relatório Unificado das Medições Iniciais - "
                f"{diretoria_regional.nome} - {grupo_unidade_escolar.nome} - "
                f"Recreio nas Férias {mes}/{ano}.pdf"
            )
            contem_recreio = True
        else:
            filtros["recreio_nas_ferias__isnull"] = True

        query_set = self._filtrar_por_terceirizada_do_seletor(
            self._solicitacoes_acessiveis()
            .filter(**filtros)
            .exclude(
                medicoes__status=SolicitacaoMedicaoInicial.workflow_class.MEDICAO_SEM_LANCAMENTOS
            )
        )
        tipos_de_unidade_do_grupo = [
            tipo_unidade.iniciais
            for tipo_unidade in grupo_unidade_escolar.tipos_unidades.all()
        ]

        if query_set.exists():
            historico_valido = HistoricoEscola.objects.filter(
                escola=OuterRef("escola"),
                tipo_unidade__in=grupo_unidade_escolar.tipos_unidades.all(),
                data_final__gte=data_referencia,
            ).filter(
                Q(data_inicial__lte=data_referencia) | Q(data_inicial__isnull=True)
            )
            query_set_filtrado = query_set.annotate(
                tem_historico_valido=Exists(historico_valido)
            ).filter(
                Q(tem_historico_valido=True)
                | Q(
                    tem_historico_valido=False,
                    escola__tipo_unidade__in=grupo_unidade_escolar.tipos_unidades.all(),
                )
            )
            solicitacoes = list(query_set_filtrado.values_list("uuid", flat=True))
            if solicitacoes:
                gera_pdf_relatorio_unificado_async.delay(
                    user=user,
                    nome_arquivo=nome_arquivo,
                    ids_solicitacoes=solicitacoes,
                    tipos_de_unidade=tipos_de_unidade_do_grupo,
                    contem_recreio=contem_recreio,
                )
                return Response(
                    dict(detail=MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO),
                    status=status.HTTP_200_OK,
                )
        return Response(
            data={
                "erro": "Não foram encontradas Medições Iniciais para o grupo e mês de referência selecionados"
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    @action(
        detail=False,
        methods=["GET"],
        url_name="relatorio-consolidado_exportar-xlsx",
        url_path="relatorio-consolidado/exportar-xlsx",
        permission_classes=[
            UsuarioMedicao
            | UsuarioDiretoriaRegional
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioAdministradorEmpresaTerceirizada
            | UsuarioCODAENutriManifestacao
            | UsuarioDinutreDiretoria
            | UsuarioCODAEGabinete
        ],
    )
    def relatorio_consolidado_exportar_xlsx(self, request: Request):
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")

        if not mes and not ano:
            return Response(
                data="É necessário informar o mês/ano de referência",
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            return self._processa_relatorio_consolidado_exportar_xlsx(request, mes, ano)
        except ValidationError as error:
            return Response(
                data={"erro": error.message},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            return Response(
                data={"erro": MSG_ERROR_VERIFIQUE_PARAMETROS},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def _processa_relatorio_consolidado_exportar_xlsx(
        self, request: Request, mes: str, ano: str
    ) -> Response:
        data_referencia = datetime.date(int(ano), int(mes), 1)
        valida_periodo_relatorio_consolidado(
            mes,
            ano,
            request.query_params.get("data_inicial"),
            request.query_params.get("data_final"),
        )
        uuid_grupo_escolar = request.query_params.get("grupo_escolar")
        status_solicitacao = request.query_params.get("status")
        uuid_dre = request.query_params.get("dre")
        uuid_lotes = request.query_params.getlist(PayloadVariaveis.LOTES.value, None)
        uuid_recreio = request.query_params.get("recreio_uuid", False)
        contem_recreio = False

        query_params = request.query_params.dict()
        filtros = {"mes": mes, "ano": ano, "status": status_solicitacao}

        if uuid_lotes:
            lotes = Lote.objects.filter(uuid__in=uuid_lotes)
            filtros["escola__lote__in"] = lotes
            query_params["lotes"] = request.query_params.getlist(
                PayloadVariaveis.LOTES.value
            )

        diretoria_regional = DiretoriaRegional.objects.get(uuid=uuid_dre)
        filtros["escola__diretoria_regional"] = diretoria_regional

        grupo_unidade_escolar = GrupoUnidadeEscolar.objects.get(uuid=uuid_grupo_escolar)
        tipos_unidades = grupo_unidade_escolar.tipos_unidades.all()
        nome_arquivo = (
            f"Relatório Consolidado das Medições Iniciais - "
            f"{diretoria_regional.nome} - {grupo_unidade_escolar.nome} - "
            f"{mes}/{ano}.xlsx"
        )
        if uuid_recreio:
            recreio = RecreioNasFerias.objects.get(uuid=uuid_recreio)
            filtros["recreio_nas_ferias_id"] = recreio.id
            nome_arquivo = (
                f"Relatório Consolidado das Medições Iniciais - "
                f"{diretoria_regional.nome} - {grupo_unidade_escolar.nome} - "
                f"Recreio nas Férias {mes}/{ano}.xlsx"
            )
            contem_recreio = True
        else:
            filtros["recreio_nas_ferias_id__isnull"] = True

        historico_valido = HistoricoEscola.objects.filter(
            escola=OuterRef("escola"),
            tipo_unidade__in=tipos_unidades,
            data_final__gte=data_referencia,
        ).filter(Q(data_inicial__lte=data_referencia) | Q(data_inicial__isnull=True))

        solicitacoes_com_filtro = (
            self._filtrar_por_terceirizada_do_seletor(
                self._solicitacoes_acessiveis().filter(**filtros)
            )
            .annotate(tem_historico_valido=Exists(historico_valido))
            .filter(
                Q(tem_historico_valido=True)
                | Q(
                    tem_historico_valido=False,
                    escola__tipo_unidade__in=tipos_unidades,
                )
            )
            .values_list("uuid", flat=True)
        )

        if not solicitacoes_com_filtro.exists():
            return Response(
                data={
                    "erro": "Não foram encontradas Medições Iniciais. Verifique os parâmetros e tente novamente"
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        exporta_relatorio_consolidado_xlsx.delay(
            user=request.user.get_username(),
            nome_arquivo=nome_arquivo,
            solicitacoes=list(solicitacoes_com_filtro),
            tipos_de_unidade=list(tipos_unidades.values_list("iniciais", flat=True)),
            query_params=query_params,
            contem_recreio=contem_recreio,
        )

        return Response(
            data={"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO},
            status=status.HTTP_200_OK,
        )

    def get_ordem_periodos(self, solicitacao):
        if solicitacao.recreio_nas_ferias:
            return constants.ORDEM_PERIODOS_GRUPOS_RECREIO_NAS_FERIAS
        if solicitacao.escola.eh_cei_data(solicitacao.data_referencia):
            return constants.ORDEM_PERIODOS_GRUPOS_CEI
        if solicitacao.escola.eh_cemei_data(solicitacao.data_referencia):
            return constants.ORDEM_PERIODOS_GRUPOS_CEMEI

        return constants.ORDEM_PERIODOS_GRUPOS

    @action(
        detail=False,
        methods=["GET"],
        url_path="periodos-grupos-medicao",
        permission_classes=[
            UsuarioDiretoriaRegional
            | UsuarioEscolaTercTotal
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioCODAENutriManifestacao
            | UsuarioCODAEGabinete
            | UsuarioDinutreDiretoria
            | UsuarioEmpresaTerceirizada
            | UsuarioSupervisaoNutricao
        ],
    )
    def periodos_grupos_medicao(self, request):
        uuid = request.query_params.get("uuid_solicitacao")
        solicitacao = get_object_or_404(self._solicitacoes_acessiveis(), uuid=uuid)
        retorno = []
        for medicao in solicitacao.medicoes.all():
            nome = medicao.nome_periodo_grupo
            retorno.append(
                {
                    "uuid_medicao_periodo_grupo": medicao.uuid,
                    "nome_periodo_grupo": nome,
                    "periodo_escolar": (
                        medicao.periodo_escolar.nome
                        if medicao.periodo_escolar
                        else None
                    ),
                    "grupo": medicao.grupo.nome if medicao.grupo else None,
                    "status": medicao.status.name,
                    "logs": LogSolicitacoesUsuarioSerializer(
                        medicao.logs.all(), many=True
                    ).data,
                }
            )
        ordem = self.get_ordem_periodos(solicitacao)

        return Response(
            {
                "results": sorted(
                    retorno,
                    key=lambda k: ordem.get(k["nome_periodo_grupo"], len(ordem) + 1),
                )
            },
            status=status.HTTP_200_OK,
        )

    def get_justificativa(self, medicao: Medicao) -> str:
        if medicao.status == medicao.workflow_class.MEDICAO_CORRIGIDA_PELA_UE:
            return (
                medicao.logs.filter(
                    status_evento=LogSolicitacoesUsuario.MEDICAO_CORRECAO_SOLICITADA
                )
                .last()
                .justificativa
            )
        elif medicao.status == medicao.workflow_class.MEDICAO_CORRIGIDA_PARA_CODAE:
            return (
                medicao.logs.filter(
                    status_evento=LogSolicitacoesUsuario.MEDICAO_CORRECAO_SOLICITADA_CODAE
                )
                .last()
                .justificativa
            )
        return medicao.logs.last().justificativa if medicao.logs.last() else None

    @action(
        detail=False,
        methods=["GET"],
        url_path="quantidades-alimentacoes-lancadas-periodo-grupo",
        permission_classes=[UsuarioEscolaTercTotal],
    )
    def quantidades_alimentacoes_lancadas_periodo_grupo(self, request):
        usuario = self.request.user
        escola = usuario.vinculo_atual.instituicao
        uuid = request.query_params.get("uuid_solicitacao")
        solicitacao = SolicitacaoMedicaoInicial.objects.get(uuid=uuid)
        retorno = []
        for medicao in solicitacao.medicoes.all():
            campos_a_desconsiderar = get_campos_a_desconsiderar(escola, medicao)
            campos_permitidos = CAMPOS_POR_GRUPO_SOLICITACOES.get(
                medicao.nome_periodo_grupo
            )
            total_por_nome_campo = {}
            for valor_medicao in medicao.valores_medicao.exclude(
                categoria_medicao__nome__icontains="DIETA"
            ):
                if valor_medicao.nome_campo in campos_a_desconsiderar:
                    continue
                if (
                    campos_permitidos is not None
                    and valor_medicao.nome_campo not in campos_permitidos
                ):
                    continue
                total_por_nome_campo[valor_medicao.nome_campo] = (
                    total_por_nome_campo.get(valor_medicao.nome_campo, 0)
                    + int(valor_medicao.valor)
                )
            total_por_nome_campo = tratar_valores(
                solicitacao, escola, total_por_nome_campo
            )
            valor_total = get_valor_total(escola, total_por_nome_campo, medicao)
            valores = [
                {"nome_campo": nome_campo, "valor": valor}
                for nome_campo, valor in total_por_nome_campo.items()
            ]
            dict_retorno = {
                "nome_periodo_grupo": medicao.nome_periodo_grupo,
                "status": medicao.status.name,
                "justificativa": self.get_justificativa(medicao),
                "valores": valores,
                "valor_total": valor_total,
            }
            if escola.eh_cei_data(solicitacao.data_referencia) or (
                escola.eh_cemei_data(solicitacao.data_referencia)
                and ("Infantil" not in medicao.nome_periodo_grupo)
                and ("Solicitações" not in medicao.nome_periodo_grupo)
            ):
                dict_retorno["quantidade_alunos"] = sum(v["valor"] for v in valores)
            retorno.append(dict_retorno)
        return Response({"results": retorno}, status=status.HTTP_200_OK)

    @action(
        detail=False,
        methods=["GET"],
        url_path="periodos-escola-cemei-com-alunos-emei",
        permission_classes=[UsuarioEscolaTercTotal],
    )
    def periodos_escola_cemei_com_alunos_emei(self, request):
        usuario = self.request.user
        escola = usuario.vinculo_atual.instituicao
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")
        data_referencia = datetime.date(int(ano), int(mes), 1)
        retorno = []
        if escola.eh_cemei_data(data_referencia):
            logs = LogAlunosMatriculadosPeriodoEscola.objects.filter(
                escola=escola,
                criado_em__year=ano,
                criado_em__month=mes,
                tipo_turma=TipoTurma.REGULAR.name,
                quantidade_alunos__gt=0,
            )
            existe_emei = logs.filter(
                cei_ou_emei=constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value,
                periodo_escolar__nome="INTEGRAL",
            ).exists()
            lista_periodos = list(
                set(logs.values_list("periodo_escolar__nome", flat=True))
            )
            if not existe_emei and "INTEGRAL" in lista_periodos:
                lista_periodos.remove("INTEGRAL")
            lista_periodos = sorted(f"Infantil {periodo}" for periodo in lista_periodos)
            ordem_personalizada = ordem_periodos(escola, data_referencia).get(
                constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value, {}
            )
            retorno = sorted(
                lista_periodos,
                key=lambda p: ordem_personalizada.get(p.replace("Infantil ", ""), 99),
            )
        return Response({"results": retorno}, status=status.HTTP_200_OK)

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="dre-aprova-solicitacao-medicao",
        permission_classes=[UsuarioDiretoriaRegional],
    )
    def dre_aprova_solicitacao_medicao(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        try:
            medicoes = solicitacao_medicao_inicial.medicoes.all()
            if medicoes.exclude(
                status=OcorrenciaMedicaoInicial.workflow_class.MEDICAO_APROVADA_PELA_DRE
            ).exists() or (
                solicitacao_medicao_inicial.tem_ocorrencia
                and solicitacao_medicao_inicial.ocorrencia.status
                not in [
                    OcorrenciaMedicaoInicial.workflow_class.MEDICAO_APROVADA_PELA_DRE,
                    OcorrenciaMedicaoInicial.workflow_class.OCORRENCIA_EXCLUIDA_PELA_ESCOLA,
                ]
            ):
                mensagem = "Erro: existe(m) pendência(s) de análise"
                return Response(
                    dict(detail=mensagem), status=status.HTTP_400_BAD_REQUEST
                )
            solicitacao_medicao_inicial.dre_aprova(user=request.user)
            acao = solicitacao_medicao_inicial.workflow_class.MEDICAO_APROVADA_PELA_DRE
            log = criar_log_aprovar_periodos_corrigidos(
                request.user, solicitacao_medicao_inicial, acao
            )
            if log:
                if not solicitacao_medicao_inicial.historico:
                    historico = [log]
                else:
                    historico = json.loads(solicitacao_medicao_inicial.historico)
                    historico.append(log)
                solicitacao_medicao_inicial.historico = json.dumps(historico)
                solicitacao_medicao_inicial.save(update_fields=["historico"])
            serializer = self.get_serializer(solicitacao_medicao_inicial)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="dre-solicita-correcao-medicao",
        permission_classes=[UsuarioDiretoriaRegional],
    )
    def dre_solicita_correcao_medicao(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        try:
            solicitacao_medicao_inicial.dre_pede_correcao(user=request.user)
            acao = (
                solicitacao_medicao_inicial.workflow_class.MEDICAO_CORRECAO_SOLICITADA
            )
            log = criar_log_solicitar_correcao_periodos(
                request.user, solicitacao_medicao_inicial, acao
            )
            if log:
                if not solicitacao_medicao_inicial.historico:
                    historico = [log]
                else:
                    historico = json.loads(solicitacao_medicao_inicial.historico)
                    historico.append(log)
                solicitacao_medicao_inicial.historico = json.dumps(historico)
                solicitacao_medicao_inicial.save(update_fields=["historico"])
            serializer = self.get_serializer(solicitacao_medicao_inicial)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="codae-aprova-solicitacao-medicao",
        permission_classes=[UsuarioCODAEGestaoAlimentacao],
    )
    def codae_aprova_solicitacao_medicao(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        try:
            medicoes = solicitacao_medicao_inicial.medicoes.all()
            if medicoes.exclude(
                status=OcorrenciaMedicaoInicial.workflow_class.MEDICAO_APROVADA_PELA_CODAE
            ).exists() or (
                solicitacao_medicao_inicial.tem_ocorrencia
                and solicitacao_medicao_inicial.ocorrencia.status
                not in [
                    OcorrenciaMedicaoInicial.workflow_class.MEDICAO_APROVADA_PELA_CODAE,
                    OcorrenciaMedicaoInicial.workflow_class.OCORRENCIA_EXCLUIDA_PELA_ESCOLA,
                ]
            ):
                mensagem = "Erro: existe(m) pendência(s) de análise"
                return Response(
                    dict(detail=mensagem), status=status.HTTP_400_BAD_REQUEST
                )
            solicitacao_medicao_inicial.codae_aprova_medicao(user=request.user)
            acao = (
                solicitacao_medicao_inicial.workflow_class.MEDICAO_APROVADA_PELA_CODAE
            )
            log = criar_log_aprovar_periodos_corrigidos(
                request.user, solicitacao_medicao_inicial, acao
            )
            if log:
                if not solicitacao_medicao_inicial.historico:
                    historico = [log]
                else:
                    historico = json.loads(solicitacao_medicao_inicial.historico)
                    historico.append(log)
                solicitacao_medicao_inicial.historico = json.dumps(historico)
                solicitacao_medicao_inicial.save(update_fields=["historico"])
            serializer = self.get_serializer(solicitacao_medicao_inicial)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="codae-solicita-correcao-medicao",
        permission_classes=[UsuarioCODAEGestaoAlimentacao],
    )
    def codae_solicita_correcao_medicao(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        try:
            solicitacao_medicao_inicial.codae_pede_correcao_medicao(user=request.user)
            acao = (
                solicitacao_medicao_inicial.workflow_class.MEDICAO_CORRECAO_SOLICITADA_CODAE
            )
            log = criar_log_solicitar_correcao_periodos(
                request.user, solicitacao_medicao_inicial, acao
            )
            if log:
                if not solicitacao_medicao_inicial.historico:
                    historico = [log]
                else:
                    historico = json.loads(solicitacao_medicao_inicial.historico)
                    historico.append(log)
                solicitacao_medicao_inicial.historico = json.dumps(historico)
                solicitacao_medicao_inicial.save(update_fields=["historico"])
            serializer = self.get_serializer(solicitacao_medicao_inicial)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def get_medicao_lanche_emergencial_extraordinario(self, solicitacao):
        medicao = solicitacao.get_or_create_medicao_por_periodo_e_ou_grupo(
            GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
        )
        if (
            medicao.status
            == SolicitacaoMedicaoInicial.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
        ):
            medicao.status = (
                SolicitacaoMedicaoInicial.workflow_class.MEDICAO_APROVADA_PELA_DRE
            )
            medicao.save()
        return medicao

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="codae-solicita-correcao-lanche-emergencial-extraordinario",
        permission_classes=[UsuarioCODAEGestaoAlimentacao],
    )
    def codae_solicita_correcao_lanche_emergencial_extraordinario(
        self, request, uuid=None
    ):
        solicitacao_medicao_inicial = self.get_object()
        if not solicitacao_medicao_inicial.lanche_emergencial_extraordinario:
            return Response(
                dict(
                    detail="Solicitação não possui lanche emergencial extraordinário."
                ),
                status=status.HTTP_400_BAD_REQUEST,
            )
        justificativa = request.data.get("justificativa", "")
        dias_para_corrigir = request.data.get("dias_para_corrigir", [])
        try:
            medicao = self.get_medicao_lanche_emergencial_extraordinario(
                solicitacao_medicao_inicial
            )
            DiaParaCorrigir.cria_dias_para_corrigir(
                medicao, request.user, dias_para_corrigir
            )
            medicao.codae_pede_correcao_periodo(
                user=request.user, justificativa=justificativa
            )
            return Response(MedicaoSerializer(medicao).data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="escola-corrige-medicao-para-dre",
        permission_classes=[
            UsuarioDiretorEscolaTercTotal
            | UsuarioEscolaTercTotalSemAlunosRegulares
            | UsuarioEscolaTercTotalPFOM
        ],
    )
    def escola_corrige_medicao_para_dre(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        try:
            if (
                solicitacao_medicao_inicial.status
                == SolicitacaoMedicaoInicial.workflow_class.MEDICAO_CORRIGIDA_PELA_UE
            ):
                raise InvalidTransitionError(
                    "solicitação já está no status Corrigido para DRE"
                )
            solicitacao_medicao_inicial.ue_corrige(user=request.user)
            ValorMedicao.objects.filter(
                medicao__solicitacao_medicao_inicial=solicitacao_medicao_inicial
            ).update(habilitado_correcao=False)
            DiaParaCorrigir.objects.filter(
                medicao__solicitacao_medicao_inicial=solicitacao_medicao_inicial
            ).update(habilitado_correcao=False)
            serializer = self.get_serializer(solicitacao_medicao_inicial)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="escola-corrige-medicao-para-codae",
        permission_classes=[
            UsuarioDiretorEscolaTercTotal
            | UsuarioEscolaTercTotalSemAlunosRegulares
            | UsuarioEscolaTercTotalPFOM
        ],
    )
    def escola_corrige_medicao_para_codae(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        try:
            status_medicao_corrigida_codae = (
                SolicitacaoMedicaoInicial.workflow_class.MEDICAO_CORRIGIDA_PARA_CODAE
            )
            if solicitacao_medicao_inicial.status == status_medicao_corrigida_codae:
                raise InvalidTransitionError(
                    "solicitação já está no status Corrigido para CODAE"
                )
            solicitacao_medicao_inicial.ue_corrige_medicao_para_codae(user=request.user)
            ValorMedicao.objects.filter(
                medicao__solicitacao_medicao_inicial=solicitacao_medicao_inicial
            ).update(habilitado_correcao=False)
            DiaParaCorrigir.objects.filter(
                medicao__solicitacao_medicao_inicial=solicitacao_medicao_inicial
            ).update(habilitado_correcao=False)
            serializer = self.get_serializer(solicitacao_medicao_inicial)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="ue-atualiza-ocorrencia",
        permission_classes=[
            UsuarioDiretorEscolaTercTotal
            | UsuarioEscolaTercTotalSemAlunosRegulares
            | UsuarioEscolaTercTotalPFOM
        ],
    )
    def ue_atualiza_ocorrencia(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        status_ocorrencia = solicitacao_medicao_inicial.status
        status_correcao_solicitada_codae = (
            SolicitacaoMedicaoInicial.workflow_class.MEDICAO_CORRECAO_SOLICITADA_CODAE
        )
        try:
            com_ocorrencias = request.data.get("com_ocorrencias")
            justificativa = request.data.get("justificativa", "")

            possui_ocorrencias = com_ocorrencias in (True, "true")

            if possui_ocorrencias and escola_possui_imr(
                solicitacao_medicao_inicial.escola
            ):
                validar_anexos_ocorrencia(request.data.get("anexos"))

            anexos_processados = process_anexos_from_request(request)
            if possui_ocorrencias and anexos_processados:
                solicitacao_medicao_inicial.com_ocorrencias = True
                atualizar_anexos_ocorrencia(
                    anexos_processados, solicitacao_medicao_inicial
                )
                if status_ocorrencia == status_correcao_solicitada_codae:
                    solicitacao_medicao_inicial.ocorrencia.ue_corrige_ocorrencia_para_codae(
                        user=request.user,
                        anexos=anexos_processados,
                        justificativa=justificativa,
                    )
                else:
                    solicitacao_medicao_inicial.ocorrencia.ue_corrige(
                        user=request.user,
                        anexos=anexos_processados,
                        justificativa=justificativa,
                    )
            else:
                solicitacao_medicao_inicial.com_ocorrencias = False
                solicitacao_medicao_inicial.ocorrencia.escola_exclui_ocorrencia(
                    user=request.user, justificativa=justificativa
                )
            solicitacao_medicao_inicial.save(update_fields=["com_ocorrencias"])
            serializer = self.get_serializer(solicitacao_medicao_inicial)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["DELETE"],
        url_path="excluir-ocorrencias",
        permission_classes=[
            UsuarioDiretorEscolaTercTotal
            | UsuarioEscolaTercTotalSemAlunosRegulares
            | UsuarioEscolaTercTotalPFOM
        ],
    )
    def excluir_ocorrencias(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        excluir_ocorrencias_diretor_da_solicitacao(solicitacao_medicao_inicial)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=False,
        methods=["GET"],
        url_path="solicitacoes-lancadas",
        permission_classes=[UsuarioEscolaTercTotal],
    )
    def solicitacoes_lancadas(self, request):
        queryset = self.filter_queryset(self.get_queryset())

        escola_uuid = request.query_params.get("escola")
        data_ano_anterior = datetime.date.today() - relativedelta(years=1)
        medicao_em_preenchimento = (
            SolicitacaoMedicaoInicial.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
        )

        queryset = (
            queryset.filter(escola__uuid=escola_uuid)
            .annotate(
                mes_int=Cast("mes", output_field=IntegerField()),
                ano_int=Cast("ano", output_field=IntegerField()),
            )
            .filter(
                Q(ano=datetime.date.today().year)
                | Q(
                    ano_int=data_ano_anterior.year, mes_int__gte=data_ano_anterior.month
                )
            )
        )

        em_preenchimento = Q(status=medicao_em_preenchimento)
        if request.query_params.get("incluir_divididas") == "true":
            em_preenchimento &= Q(data_inicial__isnull=True, data_final__isnull=True)
        queryset = queryset.exclude(em_preenchimento)

        serializer = SolicitacaoMedicaoInicialLancadaSerializer(queryset, many=True)
        return Response(serializer.data)

    @action(
        detail=True,
        methods=["GET"],
        url_path="ceu-gestao-frequencias-dietas",
        permission_classes=[UsuarioEscolaTercTotal],
    )
    def ceu_gestao_frequencias_dietas(self, request, uuid=None):
        solicitacao_medicao = self.get_object()
        valores_medicao = ValorMedicao.objects.filter(
            medicao__solicitacao_medicao_inicial=solicitacao_medicao,
            categoria_medicao__nome__icontains=CategoriaMedicao.CATEGORIA_CONTEM_DIETA_ESPECIAL,
            nome_campo="frequencia",
        )
        return Response(
            ValorMedicaoSerializer(valores_medicao, many=True).data,
            status=status.HTTP_200_OK,
        )

    def _valida_sem_lancamentos(self, solicitacao):
        """
        Se a Solicitação de Medição Inicial não é sem lançamentos, não pode seguir este fluxo.
        """
        if not solicitacao.sem_lancamentos:
            raise ValidationError(
                "Solicitação Medição Inicial não pode voltar para ser preenchida novamente, pois possui lançamentos."
            )

    def _solicita_correcao_em_solicitacao(self, solicitacao, user, justificativa):
        """
        Altera o status da Solicitação de Medição Inicial sem lançamentos para ser preenchida novamente.
        """
        solicitacao.codae_pede_correcao_sem_lancamentos(
            user=user, justificativa=justificativa
        )

    def _solicita_correcao_em_medicoes(self, solicitacao, user, justificativa):
        """
        Altera os status das medições da Solicitação de Medição Inicial sem lançamentos para serem preenchidas novamente.
        """
        for medicao in solicitacao.medicoes.all():
            medicao.codae_pede_correcao_sem_lancamentos(
                user=user, justificativa=justificativa
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="codae-solicita-correcao-sem-lancamentos",
        permission_classes=[UsuarioMedicao],
    )
    def codae_solicita_correcao_sem_lancamentos(self, request, uuid=None):
        """
        CODAE (Medição) solicita correção de uma Solicitação de Medição Inicial sem lançamentos.
        A Solicitação será preenchida novamente.
        """
        try:
            solicitacao_medicao_inicial = self.get_object()
            self._valida_sem_lancamentos(solicitacao_medicao_inicial)
            justificativa = request.data.get("justificativa", "")
            self._solicita_correcao_em_solicitacao(
                solicitacao_medicao_inicial, request.user, justificativa
            )
            self._solicita_correcao_em_medicoes(
                solicitacao_medicao_inicial, request.user, justificativa
            )
            serializer = self.get_serializer(solicitacao_medicao_inicial)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except SolicitacaoMedicaoInicial.DoesNotExist:
            return Response(
                {
                    "detail": "Solicitação Medição Inicial com o UUID informado não foi encontrado."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except (ValidationError, InvalidTransitionError) as e:
            return Response(
                dict(detail=str(e)),
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="informacoes-basicas",
        permission_classes=[UsuarioEscolaTercTotal],
    )
    def atualiza_informacoes_basicas(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        try:
            serializer = InformacoesBasicasMedicaoInicialUpdateSerializer(
                solicitacao_medicao_inicial,
                data=request.data,
                context={"request": request},
                partial=True,
            )

            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data, status=status.HTTP_200_OK)
            else:
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except (ValidationError, InvalidTransitionError) as e:
            return Response(
                dict(detail=str(e)),
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=False, methods=["GET"], url_path="totais-atendimento-consumo")
    def totais_atendimento_consumo(self, request):
        try:
            mes = request.query_params.get("mes")
            ano = request.query_params.get("ano")
            uuid_grupo_escolar = request.query_params.get("grupo_unidade_escolar")
            uuid_lote = request.query_params.get("lote")
            tipo_calculo = request.query_params.get("tipo_calculo", None)

            if not all([mes, ano, uuid_grupo_escolar, uuid_lote]):
                return Response(
                    {
                        "detail": "Parâmetros obrigatórios: mes, ano, lote e grupo_unidade_escolar"
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            lote = Lote.objects.get(uuid=uuid_lote)
            grupo_unidade_escolar = GrupoUnidadeEscolar.objects.get(
                uuid=uuid_grupo_escolar
            )

            data = calcula_totais_consumo_por_grupo(
                lote=lote,
                grupo_unidade_escolar=grupo_unidade_escolar,
                mes=mes,
                ano=ano,
                tipo_calculo=tipo_calculo,
            )

            return Response(data, status=status.HTTP_200_OK)

        except (ValidationError, InvalidTransitionError) as e:
            return Response(
                dict(detail=str(e)),
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=False, methods=["GET"], url_path="dias-frequencia-zerada")
    def dias_frequencia_zerados(self, request):
        uuid = request.query_params.get("uuid_solicitacao")
        if not uuid:
            return Response(
                {"detail": "Parâmetro 'uuid_solicitacao' é obrigatório."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        solicitacao = self._solicitacoes_acessiveis().filter(uuid=uuid).first()
        if not solicitacao:
            return Response(
                {"detail": "A solicitação não foi encontrada."},
                status=status.HTTP_404_NOT_FOUND,
            )

        resultado = busca_dias_zerados(solicitacao)
        return Response(resultado, status=status.HTTP_200_OK)

    @action(detail=True, methods=["GET"], url_path="relatorio-historio-correcoes")
    def relatorio_historico_correcoes(self, request, uuid=None):
        solicitacao_medicao_inicial = self.get_object()
        if not solicitacao_medicao_inicial:
            return Response(
                {"detail": "A solicitação não foi encontrada."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if solicitacao_medicao_inicial.historico is None:
            return Response(
                {"detail": "A medição não possui histórico a ser gerado."},
                status=status.HTTP_404_NOT_FOUND,
            )

        exporta_relatorio_historico_correcoes_pdf.delay(
            user=request.user.get_username(),
            nome_arquivo=f"Relatório Histório de Correções - {solicitacao_medicao_inicial.escola.nome} - {solicitacao_medicao_inicial.mes}/{solicitacao_medicao_inicial.ano}.pdf",
            solicitacao_uuid=solicitacao_medicao_inicial.uuid,
        )

        return Response(
            data={"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO},
            status=status.HTTP_200_OK,
        )


class TipoContagemAlimentacaoViewSet(mixins.ListModelMixin, GenericViewSet):
    queryset = TipoContagemAlimentacao.objects.filter(ativo=True)
    serializer_class = TipoContagemAlimentacaoSerializer
    pagination_class = None


class TipoSobremesaDoceViewSet(mixins.ListModelMixin, GenericViewSet):
    queryset = TipoSobremesaDoce.objects.filter(ativo=True)
    serializer_class = TipoSobremesaDoceSerializer
    pagination_class = None


class CategoriaMedicaoViewSet(mixins.ListModelMixin, GenericViewSet):
    queryset = CategoriaMedicao.objects.filter(ativo=True)
    serializer_class = CategoriaMedicaoSerializer
    pagination_class = None


class DataFinalizaMedicaoDezembroViewSet(GenericViewSet):
    serializer_class = DataFinalizaMedicaoDezembroSerializer
    permission_classes = [UsuarioEscola]

    def list(self, request):
        registro = DataFinalizaMedicaoDezembro.objects.get()
        serializer = self.get_serializer(registro)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ValorMedicaoViewSet(
    RestringeMedicoesDaTerceirizadaMixin,
    mixins.ListModelMixin,
    mixins.DestroyModelMixin,
    GenericViewSet,
):
    lookup_field = "uuid"
    campo_solicitacao = "medicao__solicitacao_medicao_inicial"
    queryset = ValorMedicao.objects.all()
    serializer_class = ValorMedicaoSerializer
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = ValorMedicaoFilter
    pagination_class = None

    def destroy(self, request, *args, **kwargs):
        instance = get_object_or_404(self.get_queryset(), uuid=kwargs.get("uuid"))
        medicao = instance.medicao
        self.perform_destroy(instance)
        if not medicao.valores_medicao.all().exists():
            medicao.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MedicaoViewSet(
    RestringeMedicoesDaTerceirizadaMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    GenericViewSet,
):
    lookup_field = "uuid"
    queryset = Medicao.objects.all()

    def get_serializer_class(self):
        if self.action == "dre_aprova_medicao":
            return MedicaoSerializer
        return MedicaoCreateUpdateSerializer

    def perform_create(self, serializer):
        solicitacao = serializer.validated_data["solicitacao_medicao_inicial"]
        get_object_or_404(self._solicitacoes_acessiveis(), pk=solicitacao.pk)
        serializer.save()

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="dre-aprova-medicao",
        permission_classes=[UsuarioDiretoriaRegional],
    )
    def dre_aprova_medicao(self, request, uuid=None):
        medicao = self.get_object()
        try:
            medicao.dre_aprova(user=request.user)
            serializer = self.get_serializer(medicao)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="dre-pede-correcao-medicao",
        permission_classes=[UsuarioDiretoriaRegional],
    )
    def dre_pede_correcao_medicao(self, request, uuid=None):
        medicao = self.get_object()
        justificativa = request.data.get("justificativa", "")
        uuids_valores_medicao_para_correcao = request.data.get(
            "uuids_valores_medicao_para_correcao", []
        )
        dias_para_corrigir = request.data.get("dias_para_corrigir", [])
        try:
            medicao.valores_medicao.filter(
                uuid__in=uuids_valores_medicao_para_correcao
            ).update(habilitado_correcao=True)
            medicao.valores_medicao.exclude(
                uuid__in=uuids_valores_medicao_para_correcao
            ).update(habilitado_correcao=False)
            DiaParaCorrigir.cria_dias_para_corrigir(
                medicao, self.request.user, dias_para_corrigir
            )
            medicao.dre_pede_correcao(user=request.user, justificativa=justificativa)
            serializer = self.get_serializer(medicao)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="codae-aprova-periodo",
        permission_classes=[UsuarioCODAEGestaoAlimentacao],
    )
    def codae_aprova_periodo(self, request, uuid=None):
        medicao = self.get_object()
        try:
            medicao.codae_aprova_periodo(user=request.user)
            serializer = self.get_serializer(medicao)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="codae-pede-correcao-periodo",
        permission_classes=[UsuarioCODAEGestaoAlimentacao],
    )
    def codae_pede_correcao_periodo(self, request, uuid=None):
        medicao = self.get_object()
        justificativa = request.data.get("justificativa", "")
        uuids_valores_medicao_para_correcao = request.data.get(
            "uuids_valores_medicao_para_correcao", None
        )
        dias_para_corrigir = request.data.get("dias_para_corrigir", [])
        try:
            ValorMedicao.objects.filter(
                uuid__in=uuids_valores_medicao_para_correcao
            ).update(habilitado_correcao=True)
            DiaParaCorrigir.cria_dias_para_corrigir(
                medicao, self.request.user, dias_para_corrigir
            )
            medicao.codae_pede_correcao_periodo(
                user=request.user, justificativa=justificativa
            )
            serializer = self.get_serializer(medicao)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def get_tipo_alimentacao(self, valor_medicao):
        tipo_alimentacao = None
        tipo_alimentacao_uuid = valor_medicao.get("tipo_alimentacao", None)
        if tipo_alimentacao_uuid:
            tipo_alimentacao = TipoAlimentacao.objects.get(uuid=tipo_alimentacao_uuid)
        return tipo_alimentacao

    def get_faixa_etaria(self, valor_medicao):
        faixa_etaria = None
        faixa_etaria_uuid = valor_medicao.get("faixa_etaria", None)
        if faixa_etaria_uuid:
            faixa_etaria = FaixaEtaria.objects.get(uuid=faixa_etaria_uuid)
        return faixa_etaria

    def get_nome_acao(self, medicao, status_codae):
        if medicao.status in status_codae:
            return (
                medicao.solicitacao_medicao_inicial.workflow_class.MEDICAO_CORRIGIDA_PARA_CODAE
            )
        else:
            return (
                medicao.solicitacao_medicao_inicial.workflow_class.MEDICAO_CORRIGIDA_PELA_UE
            )

    def get_lookup_valor_medicao(self, medicao, valor_medicao):
        dia = valor_medicao.get("dia", "")
        mes = int(medicao.solicitacao_medicao_inicial.mes)
        ano = int(medicao.solicitacao_medicao_inicial.ano)
        return {
            "medicao": medicao,
            "dia": dia,
            "semana": ValorMedicao.get_week_of_month(ano, mes, int(dia)),
            "nome_campo": valor_medicao.get("nome_campo", ""),
            "categoria_medicao": CategoriaMedicao.objects.filter(
                id=valor_medicao.get("categoria_medicao", None)
            ).first(),
            "tipo_alimentacao": self.get_tipo_alimentacao(valor_medicao),
            "faixa_etaria": self.get_faixa_etaria(valor_medicao),
            "infantil_ou_fundamental": valor_medicao.get(
                "infantil_ou_fundamental", "N/A"
            ),
        }

    def prepara_valores_medicao_para_log(self, medicao, data):
        """Garante o valor anterior (vazio) para que a correção inicial seja logada."""
        for valor_medicao in data:
            if not valor_medicao:
                continue
            ValorMedicao.objects.get_or_create(
                **self.get_lookup_valor_medicao(medicao, valor_medicao),
                defaults={"valor": "", "habilitado_correcao": True},
            )

    def filtra_campos_correcao_por_grupo(self, medicao, data):
        """Mantém apenas os campos pertinentes ao grupo da medição."""
        campos_permitidos = CAMPOS_POR_GRUPO_SOLICITACOES.get(
            medicao.nome_periodo_grupo
        )
        if campos_permitidos is None:
            return data
        return [
            valor_medicao
            for valor_medicao in data
            if not valor_medicao or valor_medicao.get("nome_campo") in campos_permitidos
        ]

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="escola-corrige-medicao",
        permission_classes=[
            UsuarioDiretorEscolaTercTotal
            | UsuarioEscolaTercTotalSemAlunosRegulares
            | UsuarioEscolaTercTotalPFOM
        ],
    )
    def escola_corrige_medicao(self, request, uuid=None):
        medicao = self.get_object()
        status_correcao_solicitada_codae = (
            SolicitacaoMedicaoInicial.workflow_class.MEDICAO_CORRECAO_SOLICITADA_CODAE
        )
        status_medicao_corrigida_para_codae = (
            SolicitacaoMedicaoInicial.workflow_class.MEDICAO_CORRIGIDA_PARA_CODAE
        )
        status_codae = [
            status_correcao_solicitada_codae,
            status_medicao_corrigida_para_codae,
        ]
        try:
            acao = self.get_nome_acao(medicao, status_codae)
            data = self.filtra_campos_correcao_por_grupo(medicao, request.data)
            data = filtrar_valores_medicao_no_periodo(
                medicao.solicitacao_medicao_inicial, data
            )
            self.prepara_valores_medicao_para_log(medicao, data)
            log_alteracoes_escola_corrige_periodo(request.user, medicao, acao, data)
            for valor_medicao in data:
                if not valor_medicao:
                    continue
                dia = int(valor_medicao.get("dia", ""))
                mes = int(medicao.solicitacao_medicao_inicial.mes)
                ano = int(medicao.solicitacao_medicao_inicial.ano)
                semana = ValorMedicao.get_week_of_month(ano, mes, dia)
                categoria_medicao_qs = CategoriaMedicao.objects.filter(
                    id=valor_medicao.get("categoria_medicao", None)
                )
                tipo_alimentacao = self.get_tipo_alimentacao(valor_medicao)
                faixa_etaria = self.get_faixa_etaria(valor_medicao)
                infantil_ou_fundamental = valor_medicao.get(
                    "infantil_ou_fundamental", "N/A"
                )
                ValorMedicao.objects.update_or_create(
                    medicao=medicao,
                    dia=valor_medicao.get("dia", ""),
                    semana=semana,
                    nome_campo=valor_medicao.get("nome_campo", ""),
                    categoria_medicao=categoria_medicao_qs.first(),
                    tipo_alimentacao=tipo_alimentacao,
                    faixa_etaria=faixa_etaria,
                    infantil_ou_fundamental=infantil_ou_fundamental,
                    defaults={
                        "medicao": medicao,
                        "dia": valor_medicao.get("dia", ""),
                        "semana": semana,
                        "valor": valor_medicao.get("valor", ""),
                        "nome_campo": valor_medicao.get("nome_campo", ""),
                        "categoria_medicao": categoria_medicao_qs.first(),
                        "tipo_alimentacao": tipo_alimentacao,
                        "faixa_etaria": faixa_etaria,
                        "habilitado_correcao": True,
                        "infantil_ou_fundamental": infantil_ou_fundamental,
                    },
                )
            medicao.valores_medicao.filter(valor=-1).delete()
            if medicao.status in status_codae:
                medicao.ue_corrige_periodo_grupo_para_codae(user=request.user)
            else:
                medicao.ue_corrige(user=request.user)
            serializer = self.get_serializer(medicao)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def get_day_from_date(self, data):
        return datetime.date.strftime(data, "%d")

    @action(
        detail=False,
        methods=["GET"],
        url_path="feriados-no-mes",
        permission_classes=[
            UsuarioEscolaTercTotal
            | UsuarioDiretoriaRegional
            | UsuarioCODAEGestaoAlimentacao
        ],
    )
    def feriados_no_mes(self, request, uuid=None):
        mes = request.query_params.get("mes", "")
        ano = request.query_params.get("ano", "")

        retorno = [
            self.get_day_from_date(h[0])
            for h in calendario.holidays(int(ano))
            if h[0].month == int(mes) and h[0].year == int(ano)
        ]
        return Response({"results": retorno}, status=status.HTTP_200_OK)

    @action(
        detail=False,
        methods=["GET"],
        url_path="feriados-no-mes-com-nome",
        permission_classes=[
            UsuarioEscolaTercTotal
            | UsuarioDiretoriaRegional
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioCODAENutriManifestacao
            | UsuarioCODAEGabinete
            | UsuarioDinutreDiretoria
            | UsuarioEmpresaTerceirizada
            | UsuarioSupervisaoNutricao
        ],
    )
    def feriados_no_mes_com_nome(self, request, uuid=None):
        mes = request.query_params.get("mes", "")
        ano = request.query_params.get("ano", "")

        lista_feriados = []
        for h in calendario.holidays(int(ano)):
            if h[0].month == int(mes) and h[0].year == int(ano):
                try:
                    lista_feriados.append(
                        {
                            "dia": self.get_day_from_date(h[0]),
                            "feriado": TRADUCOES_FERIADOS[h[1]],
                        }
                    )
                except KeyError:
                    lista_feriados.append(
                        {"dia": self.get_day_from_date(h[0]), "feriado": h[1]}
                    )

        return Response({"results": lista_feriados}, status=status.HTTP_200_OK)


class OcorrenciaViewSet(
    RestringeMedicoesDaTerceirizadaMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    GenericViewSet,
):
    lookup_field = "uuid"
    queryset = OcorrenciaMedicaoInicial.objects.all()

    def get_serializer_class(self):
        return OcorrenciaMedicaoInicialSerializer

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="dre-pede-correcao-ocorrencia",
        permission_classes=(UsuarioDiretoriaRegional,),
    )
    def dre_pede_correcao_ocorrencia(self, request, uuid=None):
        objeto = self.get_object()
        ocorrencia = objeto.solicitacao_medicao_inicial.ocorrencia
        justificativa = request.data.get("justificativa", "")
        try:
            ocorrencia.dre_pede_correcao(user=request.user, justificativa=justificativa)
            serializer = self.get_serializer(
                ocorrencia.solicitacao_medicao_inicial.ocorrencia
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="codae-pede-correcao-ocorrencia",
        permission_classes=(UsuarioCODAENutriManifestacao,),
    )
    def codae_pede_correcao_ocorrencia(self, request, uuid=None):
        objeto = self.get_object()
        ocorrencia = objeto.solicitacao_medicao_inicial.ocorrencia
        justificativa = request.data.get("justificativa", "")
        try:
            ocorrencia.codae_pede_correcao_ocorrencia(
                user=request.user, justificativa=justificativa
            )
            serializer = self.get_serializer(
                ocorrencia.solicitacao_medicao_inicial.ocorrencia
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="dre-aprova-ocorrencia",
        permission_classes=(UsuarioDiretoriaRegional,),
    )
    def dre_aprova_ocorrencia(self, request, uuid=None):
        objeto = self.get_object()
        ocorrencia = objeto.solicitacao_medicao_inicial.ocorrencia
        try:
            ocorrencia.dre_aprova(user=request.user)
            serializer = self.get_serializer(
                ocorrencia.solicitacao_medicao_inicial.ocorrencia
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["PATCH"],
        url_path="codae-aprova-ocorrencia",
        permission_classes=(UsuarioCODAENutriManifestacao,),
    )
    def codae_aprova_ocorrencia(self, request, uuid=None):
        objeto = self.get_object()
        ocorrencia = objeto.solicitacao_medicao_inicial.ocorrencia
        try:
            ocorrencia.codae_aprova_ocorrencia(user=request.user)
            serializer = self.get_serializer(
                ocorrencia.solicitacao_medicao_inicial.ocorrencia
            )
            return Response(serializer.data, status=status.HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=False,
        methods=["POST"],
        url_path="gera-ocorrencia-para-correcao",
        permission_classes=[UsuarioDiretoriaRegional | UsuarioCODAENutriManifestacao],
    )
    @transaction.atomic
    def gera_ocorrencia_para_correcao(self, request):
        solicitacao_uuid = request.data.get("solicitacao_medicao_uuid")

        try:
            solicitacao_medicao_inicial = SolicitacaoMedicaoInicial.objects.get(
                uuid=solicitacao_uuid
            )

            ocorrencia = getattr(solicitacao_medicao_inicial, "ocorrencia", None)
            if ocorrencia:
                return Response(
                    {"medicao": "Já possui ocorrência associada"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            ocorrencia = OcorrenciaMedicaoInicial.objects.create(
                solicitacao_medicao_inicial=solicitacao_medicao_inicial
            )

            usuario = request.user
            justificativa = request.data.get("justificativa", "")

            if usuario.tipo_usuario == "diretoriaregional":
                ocorrencia.dre_pede_correcao(user=usuario, justificativa=justificativa)
            else:
                ocorrencia.codae_pede_correcao_ocorrencia(
                    user=usuario, justificativa=justificativa
                )

        except SolicitacaoMedicaoInicial.DoesNotExist:
            return Response(
                {"solicitacao_medicao_uuid": "Medição não encontrada"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except InvalidTransitionError as e:
            return Response(
                {"detail": f"Erro de transição de estado: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = self.get_serializer(ocorrencia)
        return Response(serializer.data, status=status.HTTP_200_OK)


class AlimentacaoLancamentoEspecialViewSet(mixins.ListModelMixin, GenericViewSet):
    queryset = AlimentacaoLancamentoEspecial.objects.filter(ativo=True)
    serializer_class = AlimentacaoLancamentoEspecialSerializer
    pagination_class = None


class LancheEmergencialDiarioViewSet(mixins.ListModelMixin, GenericViewSet):
    permission_classes = [
        UsuarioEscolaTercTotal
        | UsuarioDiretoriaRegional
        | UsuarioCODAENutriManifestacao
        | UsuarioCODAEGestaoAlimentacao
        | UsuarioCODAEGabinete
        | UsuarioDinutreDiretoria
        | UsuarioEmpresaTerceirizada
        | UsuarioSupervisaoNutricao
    ]
    queryset = LancheEmergencialDiario.objects.select_related("escola")
    serializer_class = LancheEmergencialDiarioSerializer
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = LancheEmergencialDiarioFilter
    pagination_class = None


class PermissaoLancamentoEspecialViewSet(ModelViewSet):
    lookup_field = "uuid"
    permission_classes = [UsuarioCODAEGestaoAlimentacao]
    queryset = PermissaoLancamentoEspecial.objects.all()
    serializer_class = PermissaoLancamentoEspecialSerializer
    pagination_class = CustomPagination
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_fields = ["escola__uuid"]

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return PermissaoLancamentoEspecialCreateUpdateSerializer
        return PermissaoLancamentoEspecialSerializer

    @action(
        detail=False,
        methods=["GET"],
        url_path="escolas-permissoes-lancamentos-especiais",
    )
    def escolas_permissoes_lancamentos_especiais(self, request):
        try:
            escolas = []
            for permissao in PermissaoLancamentoEspecial.objects.order_by().distinct(
                "escola"
            ):
                escolas.append(
                    {"nome": permissao.escola.nome, "uuid": permissao.escola.uuid}
                )

            return Response(
                {"results": sorted(escolas, key=lambda e: e["nome"])},
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                dict(detail=f"Erro: {e}"), status=status.HTTP_400_BAD_REQUEST
            )

    @action(
        detail=False,
        methods=["GET"],
        url_path="permissoes-lancamentos-especiais-mes-ano-por-periodo",
        permission_classes=[
            UsuarioEscolaTercTotal
            | UsuarioDiretoriaRegional
            | UsuarioCODAENutriManifestacao
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioCODAEGabinete
            | UsuarioDinutreDiretoria
            | UsuarioEmpresaTerceirizada
            | UsuarioSupervisaoNutricao
        ],
    )
    def permissoes_lancamentos_especiais_mes_ano_por_periodo(self, request):
        escola_uuid = request.query_params.get("escola_uuid")
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")
        nome_periodo_escolar = request.query_params.get("nome_periodo_escolar")
        primeiro_dia_mes = datetime.date(int(ano), int(mes), 1)
        ultimo_dia_mes = get_ultimo_dia_mes(primeiro_dia_mes)

        query_set = PermissaoLancamentoEspecial.objects.filter(
            escola__uuid=escola_uuid,
            periodo_escolar__nome=nome_periodo_escolar,
            data_inicial__lte=ultimo_dia_mes,
        ).filter(Q(data_final__gte=primeiro_dia_mes) | Q(data_final=None))

        permissoes_por_dia = []
        alimentacoes_lancamentos_especiais_names = []
        for permissao in query_set:
            dia_inicial = 1
            dia_final = calendar.monthrange(int(ano), int(mes))[1]
            if permissao.data_inicial.month == int(mes):
                dia_inicial = permissao.data_inicial.day
            if permissao.data_final and permissao.data_final.month == int(mes):
                dia_final = permissao.data_final.day
            nome_periodo_escolar = permissao.periodo_escolar.nome
            permissao_id_externo = permissao.id_externo
            alimentacoes = [
                alimentacao.name
                for alimentacao in permissao.alimentacoes_lancamento_especial.all()
            ]
            alimentacoes_lancamentos_especiais_names += alimentacoes
            for dia in range(dia_inicial, dia_final + 1):
                permissoes_por_dia.append(
                    {
                        "dia": f"{dia:02d}",
                        "periodo": nome_periodo_escolar,
                        "alimentacoes": alimentacoes,
                        "permissao_id_externo": permissao_id_externo,
                    }
                )
        alimentacoes_lancamentos_especiais = (
            get_dict_alimentacoes_lancamentos_especiais(
                alimentacoes_lancamentos_especiais_names
            )
        )
        data = {
            "results": {
                "alimentacoes_lancamentos_especiais": sorted(
                    alimentacoes_lancamentos_especiais,
                    key=lambda k: ORDEM_NAME_LANCAMENTOS_ESPECIAIS[k["name"]],
                ),
                "permissoes_por_dia": permissoes_por_dia,
                "data_inicio_permissoes": (
                    f'{min([permissao["dia"] for permissao in permissoes_por_dia])}/{mes}/{ano}'
                    if permissoes_por_dia
                    else None
                ),
            }
        }

        return Response(data)

    @action(
        detail=False,
        methods=["GET"],
        url_path="periodos-permissoes-lancamentos-especiais-mes-ano",
        permission_classes=[UsuarioEscolaTercTotal],
    )
    def periodos_permissoes_lancamentos_especiais_mes_ano(self, request):
        escola_uuid = request.query_params.get("escola_uuid")
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")

        query_set = PermissaoLancamentoEspecial.objects.filter(
            escola__uuid=escola_uuid,
            data_inicial__month__lte=mes,
            data_inicial__year=ano,
        )
        periodos = list(set(query_set.values_list("periodo_escolar__nome", flat=True)))
        alimentacoes_por_periodo = []
        for periodo in periodos:
            permissoes = query_set.filter(periodo_escolar__nome=periodo)
            listas_alimentacoes = [
                list(
                    set(
                        permissao.alimentacoes_lancamento_especial.values_list(
                            "nome", flat=True
                        )
                    )
                )
                for permissao in permissoes
            ]
            alimentacoes = list(
                set(
                    [
                        alimentacao
                        for lista in listas_alimentacoes
                        for alimentacao in lista
                    ]
                )
            )
            alimentacoes_por_periodo.append(
                {
                    "periodo": periodo,
                    "alimentacoes": alimentacoes,
                }
            )
        data = {"results": alimentacoes_por_periodo}

        return Response(data)


class DiasParaCorrigirViewSet(
    RestringeMedicoesDaTerceirizadaMixin, mixins.ListModelMixin, GenericViewSet
):
    campo_solicitacao = "medicao__solicitacao_medicao_inicial"
    permission_classes = (IsAuthenticated,)
    queryset = DiaParaCorrigir.objects.filter(habilitado_correcao=True)
    serializer_class = DiaParaCorrigirSerializer
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = DiaParaCorrecaoFilter
    pagination_class = None


class RelatoriosViewSet(ViewSet):
    permission_classes = [
        UsuarioEscolaTercTotal
        | UsuarioDiretoriaRegional
        | UsuarioCODAEGestaoAlimentacao
        | UsuarioCODAENutriManifestacao
        | UsuarioCODAEGabinete
        | UsuarioDinutreDiretoria
        | UsuarioEmpresaTerceirizada
        | UsuarioSupervisaoNutricao
    ]

    @action(
        detail=False,
        methods=["post"],
        url_name="relatorio-adesao",
        url_path="relatorio-adesao",
    )
    def relatorio_adesao(self, request: Request):
        try:
            query_params = (
                request.data
                if isinstance(request.data, QueryDict)
                else convert_dict_to_querydict(request.data)
            )
            valida_parametros_periodo_lancamento(query_params)
            return self._resolver_relatorio_adesao(request, query_params)
        except ValidationError as e:
            return Response(
                dict(detail=e.messages[0]), status=status.HTTP_400_BAD_REQUEST
            )
        except Exception:
            return Response(
                data={"detail": MSG_ERROR_VERIFIQUE_PARAMETROS},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def _resolver_relatorio_adesao(self, request: Request, query_params) -> Response:
        if query_params.get("resultado_individual_por_data"):
            valida_parametros_resultado_individual_por_data(query_params)
            return self._relatorio_adesao_por_data(request, query_params)
        if query_params.getlist(PayloadVariaveis.ESCOLA_UUID.value):
            return self._relatorio_adesao_por_escola(request, query_params)
        return Response(
            data={
                "resultados": obtem_resultados(query_params),
                "possui_resultados": existe_resultado_disponivel(query_params),
            },
            status=status.HTTP_200_OK,
        )

    def _relatorio_adesao_por_escola(self, request: Request, query_params) -> Response:
        escolas_uuid = query_params.getlist(PayloadVariaveis.ESCOLA_UUID.value)
        escolas = obtem_escolas_ordenadas(escolas_uuid)
        return self._pagina_resultados(
            request,
            query_params,
            escolas,
            obtem_resultados_para_escola,
            existe_resultado_disponivel(query_params),
        )

    def _relatorio_adesao_por_data(self, request: Request, query_params) -> Response:
        dias = obtem_dias_com_dados(query_params)
        return self._pagina_resultados(
            request,
            query_params,
            dias,
            obtem_resultados_para_dia,
            len(dias) > 0,
        )

    def _pagina_resultados(
        self,
        request: Request,
        query_params,
        itens: list,
        obter_resultado,
        existe_resultado_disponivel: bool,
    ) -> Response:
        paginator = Paginator(itens, 1)
        page_number = query_params.get("page") or request.query_params.get("page", 1)
        try:
            page_number = int(page_number)
        except (TypeError, ValueError):
            raise ValidationError("O parâmetro 'page' deve ser um número inteiro")
        try:
            page = paginator.page(page_number)
        except EmptyPage:
            raise ValidationError("Página inválida")

        resultados = [obter_resultado(item, query_params) for item in page]

        url = request.build_absolute_uri()
        next_page = (
            replace_query_param(url, "page", page.next_page_number())
            if page.has_next()
            else None
        )
        previous_page = (
            replace_query_param(url, "page", page.previous_page_number())
            if page.has_previous()
            else None
        )

        return Response(
            {
                "next": next_page,
                "previous": previous_page,
                "count": paginator.count,
                "page_size": 1,
                "possui_resultados": existe_resultado_disponivel,
                "results": resultados,
            }
        )

    def _obtem_resultados_exportacao_xlsx(self, query_params):
        if query_params.get("resultado_individual_por_data"):
            valida_parametros_resultado_individual_por_data(query_params)
            return obtem_resultados_por_data_e_tipo_unidade(query_params)
        if query_params.getlist(PayloadVariaveis.ESCOLA_UUID.value):
            return obtem_resultados_por_escola(query_params)
        return obtem_resultados(query_params)

    def _query_params_dict_exportacao(self, query_params) -> dict:
        query_params_dict = query_params.dict()
        if query_params.get(PayloadVariaveis.LOTES.value):
            query_params_dict["lotes"] = query_params.getlist(
                PayloadVariaveis.LOTES.value
            )
        if query_params.get(PayloadVariaveis.TIPOS_UNIDADES.value):
            query_params_dict["tipos_unidades"] = query_params.getlist(
                PayloadVariaveis.TIPOS_UNIDADES.value
            )
        return query_params_dict

    def _obtem_resultados_exportacao_pdf(self, query_params):
        if query_params.get("resultado_individual_por_data"):
            valida_parametros_resultado_individual_por_data(query_params)
            return obtem_resultados_por_data(query_params)
        if query_params.getlist(PayloadVariaveis.ESCOLA_UUID.value):
            return obtem_resultados_por_escola(query_params)
        return obtem_resultados(query_params)

    @action(
        detail=False,
        url_name="relatorio-adesao_exportar-xlsx",
        url_path="relatorio-adesao/exportar-xlsx",
    )
    def relatorio_adesao_exportar_xlsx(self, request: Request):
        query_params = request.query_params
        try:
            valida_parametros_periodo_lancamento(query_params)
            resultados = self._obtem_resultados_exportacao_xlsx(query_params)
            query_params_dict = self._query_params_dict_exportacao(query_params)

            exporta_relatorio_adesao_para_xlsx.delay(
                user=request.user.get_username(),
                nome_arquivo=obtem_nome_arquivo_relatorio_adesao(query_params, ".xlsx"),
                resultados=resultados,
                query_params=query_params_dict,
            )

            return Response(
                data={"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO},
                status=status.HTTP_200_OK,
            )
        except ValidationError as e:
            return Response(
                dict(detail=e.messages[0]), status=status.HTTP_400_BAD_REQUEST
            )
        except Exception:
            return Response(
                data={"detail": MSG_ERROR_VERIFIQUE_PARAMETROS},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=False,
        url_name="relatorio-adesao_exportar-pdf",
        url_path="relatorio-adesao/exportar-pdf",
    )
    def relatorio_adesao_exportar_pdf(self, request: Request):
        query_params = request.query_params
        try:
            valida_parametros_periodo_lancamento(query_params)
            resultados = self._obtem_resultados_exportacao_pdf(query_params)
            query_params_dict = self._query_params_dict_exportacao(query_params)

            exporta_relatorio_adesao_para_pdf.delay(
                user=request.user.get_username(),
                nome_arquivo=obtem_nome_arquivo_relatorio_adesao(query_params, ".pdf"),
                resultados=resultados,
                query_params=query_params_dict,
            )

            return Response(
                data={"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO},
                status=status.HTTP_200_OK,
            )
        except ValidationError as e:
            return Response(
                dict(detail=e.messages[0]), status=status.HTTP_400_BAD_REQUEST
            )
        except Exception:
            return Response(
                data={"detail": MSG_ERROR_VERIFIQUE_PARAMETROS},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=False,
        url_name="relatorio-alimentacoes-servidas_exportar-xlsx",
        url_path="relatorio-alimentacoes-servidas/exportar-xlsx",
        permission_classes=[
            UsuarioDiretoriaRegional
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioMedicao
            | UsuarioCODAENutriManifestacao
            | UsuarioCODAEGabinete
            | UsuarioCODAERelatorios
            | UsuarioDinutreDiretoria
            | UsuarioEmpresaTerceirizada
            | UsuarioSupervisaoNutricao
        ],
    )
    def relatorio_alimentacoes_servidas_exportar_xlsx(self, request: Request):
        """
        Solicita o Excel do Relatório de Alimentações Servidas.

        Parâmetros: ``dres[]`` obrigatório e, ao menos um entre ``meses[]``
        (MM_AAAA, só meses regulares) e ``recreios_nas_ferias[]`` (UUIDs).
        Opcionais: ``lotes[]``, ``subprefeituras[]``, ``tipos_unidades[]``
        (podem ser de grupos diferentes), ``unidades_educacionais[]``,
        ``tipos_alimentacao[]``, ``periodo_lancamento_de`` e
        ``periodo_lancamento_ate`` (DD/MM/AAAA). Parâmetro ausente não
        restringe a consulta.

        Responde 200 assim que a solicitação é registrada; o arquivo é gerado
        de forma assíncrona e entregue na Central de Downloads. Erros de
        validação voltam com 400 no formato ``{"campo": ["mensagem"]}``.
        """
        filtros = filtros_exportacao_relatorio_alimentacoes_servidas(
            request.query_params, request.user
        )
        exporta_relatorio_alimentacoes_servidas_para_xlsx.delay(
            user=request.user.get_username(),
            nome_arquivo=obtem_nome_arquivo_relatorio_alimentacoes_servidas(
                filtros["meses"], recreios_dos_filtros(filtros, request.user)
            ),
            filtros=filtros,
        )
        return Response(
            data={"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO},
            status=status.HTTP_200_OK,
        )


class ClausulaDeDescontoViewSet(ModelViewSet):
    lookup_field = "uuid"
    permission_classes = [UsuarioCODAEGestaoAlimentacao]
    queryset = ClausulaDeDesconto.objects.all()
    serializer_class = ClausulaDeDescontoSerializer
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = ClausulaDeDescontoFilter
    pagination_class = CustomPagination

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return ClausulaDeDescontoCreateUpdateSerializer
        return ClausulaDeDescontoSerializer


class ParametrizacaoFinanceiraViewSet(ModelViewSet):
    lookup_field = "uuid"
    permission_classes = [UsuarioMedicao]
    queryset = ParametrizacaoFinanceira.objects.all()
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = ParametrizacaoFinanceiraFilter
    pagination_class = CustomPagination

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return ParametrizacaoFinanceiraWriteModelSerializer
        return ParametrizacaoFinanceiraSerializer

    @action(
        detail=False,
        methods=["GET"],
        url_path="dados-parametrizacao-financeira/(?P<uuid_parametrizacao_financeira>[^/.]+)",
        permission_classes=[UsuarioMedicao],
    )
    def dados_parametrizacao(self, request, uuid_parametrizacao_financeira):
        parametrizacao = get_object_or_404(
            ParametrizacaoFinanceira, uuid=uuid_parametrizacao_financeira
        )
        serializer = DadosParametrizacaoFinanceiraSerializer(parametrizacao)
        return Response(serializer.data)

    @action(
        detail=False,
        methods=["POST"],
        url_path="clonar-encerrar/(?P<uuid_parametrizacao_financeira>[^/.]+)",
        permission_classes=[UsuarioMedicao],
    )
    def clonar_encerrar_parametrizacao_financeira(
        self, request, uuid_parametrizacao_financeira
    ):
        parametrizacao_origem = get_object_or_404(
            ParametrizacaoFinanceira,
            uuid=uuid_parametrizacao_financeira,
        )

        with transaction.atomic():
            parametrizacao_origem.data_final = (
                datetime.date.today() - datetime.timedelta(days=1)
            )
            parametrizacao_origem.save()

            nova_parametrizacao = ParametrizacaoFinanceira.objects.create(
                edital=parametrizacao_origem.edital,
                lote=parametrizacao_origem.lote,
                grupo_unidade_escolar=parametrizacao_origem.grupo_unidade_escolar,
                data_inicial=datetime.date.today(),
                data_final=None,
                legenda=parametrizacao_origem.legenda,
            )

            for tabela in parametrizacao_origem.tabelas.all():
                nova_tabela = ParametrizacaoFinanceiraTabela.objects.create(
                    nome=tabela.nome,
                    periodo_escolar=tabela.periodo_escolar,
                    parametrizacao_financeira=nova_parametrizacao,
                )

                valores = [
                    ParametrizacaoFinanceiraTabelaValor(
                        tabela=nova_tabela,
                        nome_campo=valor.nome_campo,
                        faixa_etaria=valor.faixa_etaria,
                        tipo_alimentacao=valor.tipo_alimentacao,
                        tipo_valor=valor.tipo_valor,
                        valor=valor.valor,
                    )
                    for valor in tabela.valores.all()
                ]

                ParametrizacaoFinanceiraTabelaValor.objects.bulk_create(valores)

        serializer = DadosParametrizacaoFinanceiraSerializer(nova_parametrizacao)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class RelatorioFinanceiroViewSet(ModelViewSet):
    lookup_field = "uuid"
    permission_classes = [
        UsuarioMedicao
        | UsuarioCODAEGestaoAlimentacao
        | UsuarioCODAEGabinete
        | UsuarioCODAENutriManifestacao
        | UsuarioDinutreDiretoria
    ]
    queryset = RelatorioFinanceiro.objects.select_related("medicao_final")
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = RelatorioFinanceiroFilter
    pagination_class = CustomPagination
    serializer_class = RelatorioFinanceiroSerializer

    @action(
        detail=False,
        methods=["GET"],
        url_path="relatorio-consolidado/(?P<uuid_relatorio_financeiro>[^/.]+)",
        permission_classes=[
            UsuarioMedicao
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioCODAEGabinete
            | UsuarioCODAENutriManifestacao
            | UsuarioDinutreDiretoria
        ],
    )
    def relatorio_consolidado(self, request, uuid_relatorio_financeiro):
        """Retorna os dados consolidados do relatório financeiro.

        Busca o relatório financeiro pelo UUID e identifica a
        parametrização financeira vigente para o lote, grupo de unidade
        escolar e período de referência do relatório.

        A parametrização é considerada válida quando sua data inicial é
        anterior ou igual ao último dia do mês de referência e sua data
        final é posterior ou igual ao primeiro dia do mês, ou quando não
        possui data final.

        Args:
            request: Requisição HTTP. Com ``incluir_calculos=true``,
                a resposta inclui a chave ``calculos``.
            uuid_relatorio_financeiro: UUID do relatório financeiro que
                será consultado.

        Returns:
            Response: Resposta HTTP contendo os dados da parametrização
                financeira, o UUID do lote, o mês/ano de referência e
                ``possui_reajuste``.

        Raises:
            Exception: Retorna HTTP 400 caso ocorra um erro durante o
                processamento da requisição.

        """
        try:
            relatorio_financeiro = RelatorioFinanceiro.objects.get(
                uuid=uuid_relatorio_financeiro
            )

            parametrizacao = obter_parametrizacao_vigente(relatorio_financeiro)

            if not parametrizacao:
                return Response(
                    {
                        "Erro": "Não foi encontrada parametrização financeira para o tipo de unidade e lote do relatório financeiro."
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

            response = {
                **DadosParametrizacaoFinanceiraSerializer(parametrizacao).data,
                "lote": parametrizacao.lote.uuid,
                "mes_ano": f"{relatorio_financeiro.mes}_{relatorio_financeiro.ano}",
                "possui_reajuste": parametrizacao_possui_reajuste(parametrizacao),
            }

            if request.query_params.get("incluir_calculos", "").lower() == "true":
                response["calculos"] = montar_relatorio_calculado(
                    relatorio_financeiro, parametrizacao
                )

            return Response(
                data=response,
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({"Erro": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(
        detail=False,
        methods=["POST"],
        url_path="exportar-pdf/(?P<uuid_relatorio_financeiro>[^/.]+)",
        permission_classes=[
            UsuarioMedicao
            | UsuarioCODAEGestaoAlimentacao
            | UsuarioCODAEGabinete
            | UsuarioCODAENutriManifestacao
            | UsuarioDinutreDiretoria
        ],
    )
    def relatorio_pdf(self, request, uuid_relatorio_financeiro):
        """Solicita a geração assíncrona do relatório financeiro em PDF.

        Localiza o relatório financeiro pelo UUID e envia uma tarefa para
        o Celery responsável pela geração do arquivo PDF. A geração é
        executada de forma assíncrona, permitindo que a requisição HTTP
        seja concluída sem aguardar o processamento do arquivo.

        O documento é a Folha de Medição Final quando o relatório possui
        Medição Final e o Ateste Financeiro nos demais casos.

        O nome do arquivo gerado é composto pela diretoria regional,
        grupo de unidade escolar e período de referência do relatório.

        Args:
            request: Requisição HTTP contendo o usuário responsável pela
                solicitação.
            uuid_relatorio_financeiro: UUID do relatório financeiro que
                será exportado.

        Returns:
            Response: Retorna HTTP 200 quando a solicitação de geração
                do arquivo é enviada com sucesso.

                Retorna HTTP 404 caso o relatório financeiro não seja
                encontrado.

        """
        user = request.user.get_username()

        relatorio_financeiro = RelatorioFinanceiro.objects.filter(
            uuid=uuid_relatorio_financeiro
        ).first()
        if not relatorio_financeiro:
            return Response(
                {"Erro": "Relatório financeiro não encontrado."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if hasattr(relatorio_financeiro, "medicao_final"):
            nome_arquivo = nome_arquivo_folha_medicao_final(relatorio_financeiro)
        else:
            nome_arquivo = (
                f"Ateste Financeiro - Medição Inicial {relatorio_financeiro.lote.diretoria_regional.nome} - {relatorio_financeiro.grupo_unidade_escolar.nome} - "
                f"{relatorio_financeiro.mes}/{relatorio_financeiro.ano}.pdf"
            )

        gera_pdf_relatorio_financeiro_async.delay(
            user=user,
            nome_arquivo=nome_arquivo,
            uuid_relatorio_financeiro=uuid_relatorio_financeiro,
        )

        return Response(
            dict(detail=MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO),
            status=status.HTTP_200_OK,
        )

    @action(
        detail=False,
        methods=["PUT"],
        url_path="reabrir-lancamentos/(?P<uuid_relatorio_financeiro>[^/.]+)",
        permission_classes=[UsuarioMedicao],
    )
    def reabrir_lancamentos(self, request, uuid_relatorio_financeiro):
        """Reabre os lançamentos de um relatório financeiro.

        Localiza o relatório financeiro pelo UUID e identifica as
        solicitações de medição aprovadas pela CODAE no mês e ano de
        referência do relatório, restritas ao lote desse relatório.

        As solicitações são posteriormente filtradas pelas unidades
        educacionais informadas na requisição, quando houver. O
        processamento das solicitações é realizado por
        ``processa_reabrir_lancamentos``, que atualiza o status das
        solicitações e de suas medições e registra os respectivos logs
        de transição.

        Args:
            request: Requisição HTTP contendo o usuário responsável pela
                reabertura e, opcionalmente, a lista de unidades
                educacionais que devem ser reabertas. A lista deve ser
                enviada no campo ``unidades_educacionais`` do corpo da
                requisição.
            uuid_relatorio_financeiro: UUID do relatório financeiro cujos
                lançamentos serão reabertos.

        Returns:
            Response: Retorna HTTP 200 após a reabertura dos lançamentos.

                Retorna HTTP 404 caso o relatório financeiro não seja
                encontrado.

                Retorna HTTP 400 caso ocorra algum erro durante o
                processamento.

        Raises:
            Exception: Captura exceções ocorridas durante o processamento
                e retorna uma resposta HTTP 400 contendo a mensagem do
                erro.

        """
        try:
            usuario = request.user

            relatorio_financeiro = RelatorioFinanceiro.objects.filter(
                uuid=uuid_relatorio_financeiro
            ).first()

            if not relatorio_financeiro:
                return Response(
                    {"Erro": "Relatório financeiro não encontrado."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            unidades_educacionais = request.data.get("unidades_educacionais", [])

            filtros_relatorio = {
                "mes": relatorio_financeiro.mes,
                "ano": relatorio_financeiro.ano,
                "escola__lote": relatorio_financeiro.lote,
                "status": SolicitacaoMedicaoInicial.workflow_class.MEDICAO_APROVADA_PELA_CODAE,
            }

            solicitacoes_periodo = list(
                SolicitacaoMedicaoInicial.objects.filter(**filtros_relatorio)
            )

            processa_reabrir_lancamentos(
                relatorio_financeiro,
                unidades_educacionais,
                solicitacoes_periodo,
                usuario,
            )

            return Response(
                {
                    "detail": (
                        "As solicitações das unidades selecionadas "
                        "foram reabertas para lançamento."
                    )
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response(
                {"Erro": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=["GET"], url_path="dados-medicao-final")
    def dados_medicao_final(self, request, uuid=None):
        """Dados somente leitura exibidos no modal "Gerar Medição Final"."""
        return Response(obter_dados_contratuais(self.get_object()))

    @action(
        detail=True,
        methods=["POST"],
        url_path="gerar-medicao-final",
        permission_classes=[UsuarioMedicao],
    )
    def gerar_medicao_final(self, request, uuid=None):
        """Registra a Medição Final e muda o status para "Gerada Medição Final"."""
        relatorio_financeiro = get_object_or_404(
            self.get_queryset().select_for_update(of=("self",)), uuid=uuid
        )
        serializer = GerarMedicaoFinalSerializer(
            data=request.data,
            context={"request": request, "relatorio_financeiro": relatorio_financeiro},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(self.get_serializer(relatorio_financeiro).data)


class DescontoFinanceiroViewSet(ModelViewSet):
    """
    ViewSet responsável pelo gerenciamento de DescontoFinanceiro.

    Endpoints padrão:
        - GET /dados-desconto-financeiro/
        - POST /dados-desconto-financeiro/
        - PUT /dados-desconto-financeiro/{id}/
        - PATCH /dados-desconto-financeiro/{id}/
        - DELETE /dados-desconto-financeiro/{id}/

    Funcionalidades adicionais:
        - Filtro por relatório financeiro via query param
        - Registro em lote de dados de desconto financeiro

    Query Params:
        relatorio_financeiro (UUID, optional):
            Filtra os registros pelo UUID do relatório financeiro.

    Serializers:
        - DescontoFinanceiroSerializer: Usado para leitura
        - DescontoFinanceiroUpdateSerializer: Usado para escrita
    """

    queryset = DescontoFinanceiro.objects.all()

    def get_permissions(self):
        """
        Define permissões baseadas no método HTTP.

        Returns:
            list: Lista de instâncias de permissões aplicáveis.
        """

        if self.request.method in SAFE_METHODS:
            permission_classes = [
                UsuarioMedicao
                | UsuarioCODAEGestaoAlimentacao
                | UsuarioCODAEGabinete
                | UsuarioCODAENutriManifestacao
                | UsuarioDinutreDiretoria
            ]
        else:
            permission_classes = [UsuarioMedicao]

        return [permission() for permission in permission_classes]

    def get_serializer_class(self):
        """
        Retorna o serializer adequado com base na ação.

        Returns:
            Serializer: Classe de serializer apropriada.
        """

        if self.action in ["create", "update", "partial_update"]:
            return DescontoFinanceiroUpdateSerializer

        return DescontoFinanceiroSerializer

    def get_queryset(self):
        """
        Filtra o queryset pelo relatório financeiro.

        Returns:
            QuerySet: Lista filtrada de DescontoFinanceiro.
        """

        queryset = super().get_queryset()
        relatorio_uuid = self.request.query_params.get("relatorio_financeiro")

        if relatorio_uuid:
            queryset = queryset.filter(relatorio_financeiro__uuid=relatorio_uuid)

        return queryset

    @action(
        detail=False,
        methods=["put"],
        url_path=r"aplicar-descontos/(?P<uuid_relatorio_financeiro>[^/.]+)",
        permission_classes=[UsuarioMedicao],
    )
    @transaction.atomic
    def registrar_descontos(self, request, uuid_relatorio_financeiro=None):
        """
        Registra ou atualiza múltiplos dados de desconto financeiro em lote.

        Esse endpoint realiza:
            - Criação de novos registros
            - Atualização de registros existentes
            - Remoção de registros não enviados na requisição

        Args:
            request (Request): Lista de dados de desconto financeiro.
            uuid_relatorio_financeiro (UUID): UUID do relatório financeiro.

        Request Body:
            list[dict]: Lista contendo:
                - uuid (optional)
                - tipo_lancamento (str)
                - faixa_etaria_id (UUID, optional)
                - periodo_escolar_id (UUID, optional)
                - clausula_desconto_id (UUID)
                - quantidade (int)
                - unidades_educacionais (list[UUID])

        Returns:
            Response: Lista de registros processados.

        Raises:
            ValidationError: Caso o payload não seja uma lista ou seja inválido.

        Notes:
            - Operação é atômica (rollback total em caso de erro).
            - Registros não enviados serão removidos.
            - Identificação pode ocorrer por UUID ou chave composta.

        Status Codes:
            200 OK: Sucesso.
            400 Bad Request: Erro de validação.
        """

        if not isinstance(request.data, list):
            raise ValidationError("Envie uma lista de dados.")

        queryset = DescontoFinanceiro.objects.filter(
            relatorio_financeiro__uuid=uuid_relatorio_financeiro
        )

        existentes_por_uuid, existentes_por_chave = mapear_dados_existentes(
            queryset,
            chave_composta=[
                "tipo_lancamento",
                "clausula_desconto_id",
                "faixa_etaria_id",
                "periodo_escolar_id",
            ],
        )

        resultado = []
        ids_processados = set()

        for item_data in request.data:
            if item_data.get("tipo_alimentacao") == "kit_lanche":
                item_data["tipo_alimentacao"] = None

            instancia = obter_instancia_dados(
                item_data,
                existentes_por_uuid,
                existentes_por_chave,
                [
                    "tipo_lancamento",
                    "clausula_desconto_id",
                    "faixa_etaria_id",
                    "periodo_escolar_id",
                ],
            )

            serializer = DescontoFinanceiroUpdateSerializer(
                instance=instancia,
                data={
                    **item_data,
                    "relatorio_financeiro_id": uuid_relatorio_financeiro,
                },
            )

            serializer.is_valid(raise_exception=True)
            obj = serializer.save()

            ids_processados.add(obj.id)
            resultado.append(obj)

        queryset.exclude(id__in=ids_processados).delete()

        return Response(
            DescontoFinanceiroSerializer(resultado, many=True).data,
            status=status.HTTP_200_OK,
        )
