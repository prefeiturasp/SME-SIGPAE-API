import datetime
import unicodedata
from calendar import monthrange

from dateutil.relativedelta import relativedelta
from django.db.models import Case, IntegerField, Max, Min, Q, Value, When
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from workalendar.america import BrazilSaoPauloCity

from src.cardapio.base.api.serializers import (
    VinculoTipoAlimentoPeriodoSerializer,
)
from src.cardapio.base.models import (
    VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar,
)
from src.cardapio.utils import ordem_periodos
from src.core.models import DiaSuspensaoAtividades, Escola, PeriodoEscolar
from src.dados_comuns.constants import PayloadVariaveis
from src.dados_comuns.permissions import PermissaoParaRecuperarDietaEspecial
from src.dados_comuns.utils import get_ultimo_dia_mes
from src.inclusao_alimentacao.models import (
    GrupoInclusaoAlimentacaoNormal,
    InclusaoDeAlimentacaoCEMEI,
    MotivoInclusaoNormal,
)
from src.kit_lanche.models import (
    SolicitacaoKitLancheCEMEI,
    SolicitacaoKitLancheUnificada,
)
from src.medicao_inicial.models import SolicitacaoMedicaoInicial
from src.medicao_inicial.recreio_nas_ferias.models import (
    RecreioNasFerias,
    RecreioNasFeriasUnidadeParticipante,
)
from src.paineis_consolidados.api.constants import (
    AGUARDANDO_INICIO_VIGENCIA_DIETA_ESPECIAL,
    ALTERACOES_ALIMENTACAO_AUTORIZADAS,
    AUTORIZADAS_TEMPORARIAMENTE_DIETA_ESPECIAL,
    AUTORIZADOS,
    AUTORIZADOS_DIETA_ESPECIAL,
    CANCELADOS,
    CANCELADOS_DIETA_ESPECIAL,
    CEU_GESTAO_PERIODOS_COM_SOLICITACOES_AUTORIZADAS,
    FILTRO_ESCOLA_UUID,
    INATIVAS_DIETA_ESPECIAL,
    INATIVAS_TEMPORARIAMENTE_DIETA_ESPECIAL,
    INCLUSOES_AUTORIZADAS,
    INCLUSOES_ETEC_AUTORIZADAS,
    KIT_LANCHES_AUTORIZADAS,
    NEGADOS,
    NEGADOS_DIETA_ESPECIAL,
    PENDENTES_AUTORIZACAO,
    PENDENTES_AUTORIZACAO_DIETA_ESPECIAL,
    SUSPENSOES_AUTORIZADAS,
)
from src.paineis_consolidados.api.serializers import SolicitacoesSerializer
from src.paineis_consolidados.api.viewsets import SolicitacoesViewSet
from src.paineis_consolidados.models import SolicitacoesEscola
from src.paineis_consolidados.utils.utils import (
    formata_resultado_inclusoes_etec_autorizadas,
    get_numero_alunos_alteracao_alimentacao,
    tratar_append_return_dict,
    tratar_data_evento_final_no_mes,
    tratar_dias_duplicados,
    tratar_inclusao_continua,
    tratar_periodo_parcial,
    tratar_periodo_parcial_cemei,
)

calendario = BrazilSaoPauloCity()


class EscolaSolicitacoesViewSet(SolicitacoesViewSet):
    lookup_field = "uuid"
    queryset = SolicitacoesEscola.objects.all()
    permission_classes = (
        IsAuthenticated,
        PermissaoParaRecuperarDietaEspecial,
    )
    serializer_class = SolicitacoesSerializer

    @action(detail=False, methods=["GET"], url_path=f"{PENDENTES_AUTORIZACAO}")
    def pendentes_autorizacao(self, request):
        escola_uuid = request.user.vinculo_atual.instituicao.uuid
        query_set = SolicitacoesEscola.get_pendentes_autorizacao(
            escola_uuid=escola_uuid
        )
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        return self._retorno_base(query_set)

    @action(detail=False, methods=["GET"], url_path=f"{AUTORIZADOS}")
    def autorizados(self, request):
        escola_uuid = request.user.vinculo_atual.instituicao.uuid
        query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola_uuid)
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        return self._retorno_base(query_set)

    @action(detail=False, methods=["GET"], url_path=f"{NEGADOS}")
    def negados(self, request):
        escola_uuid = request.user.vinculo_atual.instituicao.uuid
        query_set = SolicitacoesEscola.get_negados(escola_uuid=escola_uuid)
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        return self._retorno_base(query_set)

    @action(detail=False, methods=["GET"], url_path=f"{CANCELADOS}")
    def cancelados(self, request):
        escola_uuid = request.user.vinculo_atual.instituicao.uuid
        query_set = SolicitacoesEscola.get_cancelados(escola_uuid=escola_uuid)
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        return self._retorno_base(query_set)

    @action(
        detail=False,
        methods=["GET"],
        url_path=f"{PENDENTES_AUTORIZACAO_DIETA_ESPECIAL}/{FILTRO_ESCOLA_UUID}",
    )
    def pendentes_autorizacao_dieta_especial(self, request, escola_uuid=None):
        tem_parametro_sem_paginacao = request.GET.get("sem_paginacao", False)
        query_set = SolicitacoesEscola.get_pendentes_dieta_especial(
            escola_uuid=escola_uuid
        )
        query_set = SolicitacoesEscola.busca_filtro_dietas_especiais(
            query_set, request.query_params
        )
        if tem_parametro_sem_paginacao:
            return self._retorno_base(query_set, True)
        return self._retorno_base(query_set)

    @action(
        detail=False,
        methods=["GET"],
        url_path=f"{AUTORIZADOS_DIETA_ESPECIAL}/{FILTRO_ESCOLA_UUID}",
    )
    def autorizados_dieta_especial(self, request, escola_uuid=None):
        tem_parametro_sem_paginacao = request.GET.get("sem_paginacao", False)
        query_set = SolicitacoesEscola.get_autorizados_dieta_especial(
            escola_uuid=escola_uuid
        )
        query_set = SolicitacoesEscola.busca_filtro_dietas_especiais(
            query_set, request.query_params
        )
        if tem_parametro_sem_paginacao:
            return self._retorno_base(query_set, True)
        return self._retorno_base(query_set)

    @action(
        detail=False,
        methods=["GET"],
        url_path=f"{AUTORIZADAS_TEMPORARIAMENTE_DIETA_ESPECIAL}/{FILTRO_ESCOLA_UUID}",
    )
    def autorizadas_temporariamente_dieta_especial(self, request, escola_uuid=None):
        tem_parametro_sem_paginacao = request.GET.get("sem_paginacao", False)
        query_set = SolicitacoesEscola.get_autorizadas_temporariamente_dieta_especial(
            escola_uuid=escola_uuid
        )
        query_set = SolicitacoesEscola.busca_filtro_dietas_especiais(
            query_set, request.query_params
        )
        if tem_parametro_sem_paginacao:
            return self._retorno_base(query_set, True)
        return self._retorno_base(query_set)

    @action(
        detail=False,
        methods=["GET"],
        url_path=f"{AGUARDANDO_INICIO_VIGENCIA_DIETA_ESPECIAL}/{FILTRO_ESCOLA_UUID}",
    )
    def aguardando_inicio_vigencia_dieta_especial(self, request, escola_uuid=None):
        tem_parametro_sem_paginacao = request.GET.get("sem_paginacao", False)
        query_set = SolicitacoesEscola.get_aguardando_vigencia_dieta_especial(
            escola_uuid=escola_uuid
        )
        query_set = SolicitacoesEscola.busca_filtro_dietas_especiais(
            query_set, request.query_params
        )
        if tem_parametro_sem_paginacao:
            return self._retorno_base(query_set, True)
        return self._retorno_base(query_set)

    @action(
        detail=False,
        methods=["GET"],
        url_path=f"{INATIVAS_TEMPORARIAMENTE_DIETA_ESPECIAL}/{FILTRO_ESCOLA_UUID}",
    )
    def inativas_temporariamente_dieta_especial(self, request, escola_uuid=None):
        tem_parametro_sem_paginacao = request.GET.get("sem_paginacao", False)
        query_set = SolicitacoesEscola.get_inativas_temporariamente_dieta_especial(
            escola_uuid=escola_uuid
        )
        query_set = SolicitacoesEscola.busca_filtro_dietas_especiais(
            query_set, request.query_params
        )
        if tem_parametro_sem_paginacao:
            return self._retorno_base(query_set, True)
        return self._retorno_base(query_set)

    @action(
        detail=False,
        methods=["GET"],
        url_path=f"{INATIVAS_DIETA_ESPECIAL}/{FILTRO_ESCOLA_UUID}",
        permission_classes=(
            IsAuthenticated,
            PermissaoParaRecuperarDietaEspecial,
        ),
    )
    def inativas_dieta_especial(self, request, escola_uuid=None):
        tem_parametro_sem_paginacao = request.GET.get("sem_paginacao", False)
        query_set = SolicitacoesEscola.get_inativas_dieta_especial(
            escola_uuid=escola_uuid
        )
        query_set = SolicitacoesEscola.busca_filtro_dietas_especiais(
            query_set, request.query_params
        )
        if tem_parametro_sem_paginacao:
            return self._retorno_base(query_set, True)
        return self._retorno_base(query_set)

    @action(
        detail=False,
        methods=["GET"],
        url_path=f"{NEGADOS_DIETA_ESPECIAL}/{FILTRO_ESCOLA_UUID}",
    )
    def negados_dieta_especial(self, request, escola_uuid=None):
        tem_parametro_sem_paginacao = request.GET.get("sem_paginacao", False)
        query_set = SolicitacoesEscola.get_negados_dieta_especial(
            escola_uuid=escola_uuid
        )
        query_set = SolicitacoesEscola.busca_filtro_dietas_especiais(
            query_set, request.query_params
        )
        if tem_parametro_sem_paginacao:
            return self._retorno_base(query_set, True)
        return self._retorno_base(query_set)

    @action(
        detail=False,
        methods=["GET"],
        url_path=f"{CANCELADOS_DIETA_ESPECIAL}/{FILTRO_ESCOLA_UUID}",
    )
    def cancelados_dieta_especial(self, request, escola_uuid=None):
        tem_parametro_sem_paginacao = request.GET.get("sem_paginacao", False)
        query_set = SolicitacoesEscola.get_cancelados_dieta_especial(
            escola_uuid=escola_uuid
        )
        query_set = SolicitacoesEscola.busca_filtro_dietas_especiais(
            query_set, request.query_params
        )
        if tem_parametro_sem_paginacao:
            return self._retorno_base(query_set, True)
        return self._retorno_base(query_set)

    @action(
        detail=False,
        methods=("get",),
        url_path=f"{CEU_GESTAO_PERIODOS_COM_SOLICITACOES_AUTORIZADAS}",
    )
    def ceu_gestao_periodos_com_solicitacoes_autorizadas(self, request):
        escola_uuid = request.query_params.get("escola_uuid")
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")
        data_referencia = datetime.date(int(ano), int(mes), 1)

        uuids_inclusoes_normais = GrupoInclusaoAlimentacaoNormal.objects.filter(
            status="CODAE_AUTORIZADO",
            escola__uuid=escola_uuid,
            inclusoes_normais__cancelado=False,
            inclusoes_normais__data__month=mes,
            inclusoes_normais__data__year=ano,
            inclusoes_normais__data__lt=datetime.date.today(),
        ).values_list("uuid", flat=True)

        periodos_escolares_inclusoes = PeriodoEscolar.objects.filter(
            quantidadeporperiodo__grupo_inclusao_normal__uuid__in=uuids_inclusoes_normais
        ).distinct()
        escola = Escola.objects.get(uuid=escola_uuid)

        ordem_personalizada = ordem_periodos(escola, data_referencia)
        condicoes_ordenacao = [
            When(periodo_escolar__nome=nome, then=Value(prioridade))
            for nome, prioridade in ordem_personalizada.items()
        ]
        vinculos = (
            VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.filter(
                periodo_escolar__in=periodos_escolares_inclusoes,
                ativo=True,
                tipo_unidade_escolar=escola.tipo_unidade,
            )
            .annotate(
                ordem_personalizada=Case(
                    *condicoes_ordenacao,
                    default=Value(99),  # Valor alto para períodos não listados
                    output_field=IntegerField(),
                )
            )
            .order_by("ordem_personalizada")
        )

        return Response(
            VinculoTipoAlimentoPeriodoSerializer(vinculos, many=True).data,
            status=status.HTTP_200_OK,
        )

    def filtra_inclusoes(self, request):
        escola_uuid = request.query_params.get("escola_uuid")
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")
        primeiro_dia_mes = datetime.date(int(ano), int(mes), 1)
        hoje = datetime.date.today()

        query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola_uuid)
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        query_set = query_set.filter(
            Q(data_evento__month=mes, data_evento__year=ano)
            | Q(data_evento__lt=primeiro_dia_mes, data_evento_2__gte=primeiro_dia_mes)
        )
        query_set = query_set.filter(data_evento__lt=hoje)
        query_set = self.remove_duplicados_do_query_set(query_set)

        return query_set, mes, ano, escola_uuid

    def _get_filtro_quantidade_por_faixa_cei(self, periodos_escolares):
        mapeamento_periodos = {
            "PARCIAL": (["INTEGRAL"], ["MANHA", "TARDE"]),
            "INTEGRAL": (["INTEGRAL"], ["INTEGRAL"]),
            "MANHA": (["MANHA"], ["MANHA"]),
            "TARDE": (["TARDE"], ["TARDE"]),
        }

        periodos_internos = []
        periodos_externos = []
        periodo_filtro = None
        for periodo in periodos_escolares:
            if periodo in mapeamento_periodos:
                periodos_externos, periodos_internos = mapeamento_periodos[periodo]
                periodo_filtro = periodo
                break

        filtro_quantidade_por_faixa = Q(
            periodo__nome__in=periodos_internos,
            periodo_externo__nome__in=periodos_externos,
        )
        if periodo_filtro == "PARCIAL":
            filtro_quantidade_por_faixa |= Q(
                periodo__nome="INTEGRAL", periodo_externo__nome="INTEGRAL"
            )
        return filtro_quantidade_por_faixa

    def inclusoes_cei(self, query_set, mes, ano, periodos_escolares, return_dict):
        inclusoes_cei = [
            inclusao
            for inclusao in query_set
            if inclusao.tipo_doc == "INC_ALIMENTA_CEI"
        ]
        filtro_quantidade_por_faixa = self._get_filtro_quantidade_por_faixa_cei(
            periodos_escolares
        )
        for inclusao in inclusoes_cei:
            inc = inclusao.get_raw_model.objects.get(uuid=inclusao.uuid)

            dias_motivos = inc.dias_motivos_da_inclusao_cei.filter(
                data__month=mes, data__year=ano, cancelado=False
            )
            quantidade_por_faixa = inc.quantidade_alunos_da_inclusao.filter(
                filtro_quantidade_por_faixa
            )
            if quantidade_por_faixa:
                periodo_interno = ", ".join(
                    quantidade_por_faixa.values_list(
                        "periodo__nome", flat=True
                    ).distinct()
                )
                for dia_motivo in dias_motivos:
                    faixas_etarias_uuids = quantidade_por_faixa.values_list(
                        "faixa_etaria__uuid", flat=True
                    )
                    return_dict.append(
                        {
                            "dia": dia_motivo.data.day,
                            "periodo": periodo_interno,
                            "faixas_etarias": faixas_etarias_uuids.distinct(),
                        }
                    )
        return return_dict

    def get_qtd_alunos_cei_cemei_por_periodo(self, inc, periodo, sol_medicao_inicial):
        eh_parcial_integral = False
        if periodo == "PARCIAL":
            qtd_alunos_cei_cemei_por_periodo = (
                inc.quantidade_alunos_cei_da_inclusao_cemei.filter(
                    periodo_escolar__nome__in=["MANHA", "TARDE"]
                )
            )
            if not qtd_alunos_cei_cemei_por_periodo.exists():
                qtd_alunos_cei_cemei_por_periodo = (
                    inc.quantidade_alunos_cei_da_inclusao_cemei.filter(
                        periodo_escolar__nome="INTEGRAL"
                    )
                )
                eh_parcial_integral = True
        else:
            if (
                periodo == "INTEGRAL"
                and sol_medicao_inicial
                and not sol_medicao_inicial.ue_possui_alunos_periodo_parcial
            ):
                qtd_alunos_cei_cemei_por_periodo = (
                    inc.quantidade_alunos_cei_da_inclusao_cemei.filter(
                        periodo_escolar__nome__in=[
                            "INTEGRAL",
                            "MANHA",
                            "TARDE",
                        ]
                    )
                )
            else:
                qtd_alunos_cei_cemei_por_periodo = (
                    inc.quantidade_alunos_cei_da_inclusao_cemei.filter(
                        periodo_escolar__nome=periodo
                    )
                )
        return qtd_alunos_cei_cemei_por_periodo, eh_parcial_integral

    def atualizar_return_dict(
        self, return_dict, dias_motivos_cemei, faixas_etarias_uuids, eh_parcial_integral
    ):
        return_dict_map = {r["dia"]: r for r in return_dict}

        for dia_motivo_cemei in dias_motivos_cemei:
            dia = dia_motivo_cemei.data.day
            if dia in return_dict_map:
                if (
                    return_dict_map[dia]["eh_parcial_integral"]
                    and not eh_parcial_integral
                ):
                    return_dict_map[dia] = {
                        "dia": dia,
                        "faixas_etarias": faixas_etarias_uuids,
                        "eh_parcial_integral": eh_parcial_integral,
                    }
            else:
                return_dict_map[dia] = {
                    "dia": dia,
                    "faixas_etarias": faixas_etarias_uuids,
                    "eh_parcial_integral": eh_parcial_integral,
                }

        return list(return_dict_map.values())

    def inclusoes_cemei_nao_infantil(
        self, periodo, inc, sol_medicao_inicial, dias_motivos_cemei, return_dict
    ):
        if (
            "Infantil" in periodo
            or not inc.quantidade_alunos_cei_da_inclusao_cemei.exists()
        ):
            return return_dict

        (
            qtd_alunos_cei_cemei_por_periodo,
            eh_parcial_integral,
        ) = self.get_qtd_alunos_cei_cemei_por_periodo(inc, periodo, sol_medicao_inicial)
        if not qtd_alunos_cei_cemei_por_periodo.exists():
            return return_dict

        faixas_etarias_uuids = list(
            qtd_alunos_cei_cemei_por_periodo.values_list(
                "faixa_etaria__uuid", flat=True
            ).distinct()
        )

        return_dict = self.atualizar_return_dict(
            return_dict, dias_motivos_cemei, faixas_etarias_uuids, eh_parcial_integral
        )

        return return_dict

    def inclusoes_cemei_infantil(
        self, periodo, inc, dias_motivos_cemei, mes, ano, inclusao, return_dict
    ):
        if " " in periodo:
            periodo = periodo.split(" ")[1]
        if not inc.quantidade_alunos_emei_da_inclusao_cemei.filter(
            periodo_escolar__nome=periodo
        ).exists():
            return return_dict
        for dia_motivo_cemei in dias_motivos_cemei:
            tratar_append_return_dict(
                dia_motivo_cemei.data.day,
                mes,
                ano,
                inc.quantidade_alunos_emei_da_inclusao_cemei.get(
                    periodo_escolar__nome=periodo
                ),
                inclusao,
                return_dict,
                inc.escola,
            )
        return return_dict

    def inclusoes_cemei(
        self,
        query_set,
        mes,
        ano,
        periodos_escolares,
        escola_uuid,
        cemei_cei,
        cemei_emei,
        return_dict,
    ):
        sol_medicao_inicial = SolicitacaoMedicaoInicial.objects.filter(
            escola__uuid=escola_uuid, mes=mes, ano=ano
        ).first()
        inclusoes_cemei = [
            inclusao
            for inclusao in query_set
            if inclusao.tipo_doc == "INC_ALIMENTA_CEMEI"
        ]
        for inclusao in inclusoes_cemei:
            inc = inclusao.get_raw_model.objects.get(uuid=inclusao.uuid)
            if inc.eh_evento_especifico():
                continue
            dias_motivos_cemei = inc.dias_motivos_da_inclusao_cemei.filter(
                data__month=mes, data__year=ano
            )
            for periodo in periodos_escolares:
                if cemei_cei:
                    return_dict = self.inclusoes_cemei_nao_infantil(
                        periodo,
                        inc,
                        sol_medicao_inicial,
                        dias_motivos_cemei,
                        return_dict,
                    )
                if cemei_emei:
                    return_dict = self.inclusoes_cemei_infantil(
                        periodo,
                        inc,
                        dias_motivos_cemei,
                        mes,
                        ano,
                        inclusao,
                        return_dict,
                    )
        return return_dict

    def tratar_inclusoes_normais(self, inc, mes, ano, periodo, inclusao, return_dict):
        for inclusao_normal in inc.inclusoes_normais.filter(
            data__month=mes, data__year=ano, cancelado=False
        ):
            tratar_append_return_dict(
                inclusao_normal.data.day,
                mes,
                ano,
                periodo,
                inclusao,
                return_dict,
                inc.escola,
            )
        return return_dict

    def inclusoes_normal_continua(
        self, query_set, periodos_escolares, mes, ano, return_dict
    ):
        inclusoes_normal_continua = [
            inclusao
            for inclusao in query_set
            if inclusao.tipo_doc in ["INC_ALIMENTA", "INC_ALIMENTA_CONTINUA"]
        ]

        for inclusao in inclusoes_normal_continua:
            inc = inclusao.get_raw_model.objects.get(uuid=inclusao.uuid)

            for periodo in inc.quantidades_periodo.all():
                if (
                    periodo.periodo_escolar.nome not in periodos_escolares
                    or periodo.cancelado
                ):
                    continue

                if inclusao.tipo_doc == "INC_ALIMENTA_CONTINUA":
                    tratar_inclusao_continua(
                        inc.escola, mes, ano, periodo, inclusao, return_dict
                    )
                else:
                    return_dict = self.tratar_inclusoes_normais(
                        inc, mes, ano, periodo, inclusao, return_dict
                    )
        return return_dict

    def inclusoes_cemei_evento_especifico(
        self,
        mes,
        ano,
        escola_uuid,
        periodos_escolares,
        cemei_cei,
        cemei_emei,
        return_dict,
    ):
        primeiro_dia_mes = datetime.date(int(ano), int(mes), 1)
        ultimo_dia_mes = get_ultimo_dia_mes(primeiro_dia_mes)

        try:
            escola = Escola.objects.get(uuid=escola_uuid)
        except Escola.DoesNotExist:
            return return_dict

        cemei_qs = InclusaoDeAlimentacaoCEMEI.objects.filter(
            status="CODAE_AUTORIZADO",
            escola=escola,
            dias_motivos_da_inclusao_cemei__motivo__nome=MotivoInclusaoNormal.EVENTO_ESPECIFICO,
            dias_motivos_da_inclusao_cemei__data__gte=primeiro_dia_mes,
            dias_motivos_da_inclusao_cemei__data__lte=ultimo_dia_mes,
        ).distinct()

        if not cemei_qs.exists():
            return return_dict

        sol_medicao_inicial = SolicitacaoMedicaoInicial.objects.filter(
            escola__uuid=escola_uuid, mes=mes, ano=ano
        ).first()

        for inc in cemei_qs:
            return_dict = self._calcular_e_processar_cemei_evento(
                inc,
                primeiro_dia_mes,
                ultimo_dia_mes,
                mes,
                ano,
                periodos_escolares,
                cemei_cei,
                cemei_emei,
                sol_medicao_inicial,
                return_dict,
            )

        return return_dict

    def _calcular_e_processar_cemei_evento(
        self,
        inc,
        primeiro_dia_mes,
        ultimo_dia_mes,
        mes,
        ano,
        periodos_escolares,
        cemei_cei,
        cemei_emei,
        sol_medicao_inicial,
        return_dict,
    ):
        dias_motivos = inc.dias_motivos_da_inclusao_cemei.filter(
            motivo__nome=MotivoInclusaoNormal.EVENTO_ESPECIFICO
        )
        if not dias_motivos.exists():
            return return_dict

        datas = dias_motivos.aggregate(data_min=Min("data"), data_max=Max("data"))
        data_inicial = datas["data_min"]
        data_final = datas["data_max"]

        data_inicio_no_mes = max(data_inicial, primeiro_dia_mes)
        data_fim_no_mes = min(data_final, ultimo_dia_mes)

        if data_fim_no_mes < data_inicio_no_mes:
            return return_dict

        for periodo in periodos_escolares:
            if cemei_cei:
                return_dict = self._processa_cemei_cei_evento_especifico(
                    periodo,
                    inc,
                    sol_medicao_inicial,
                    data_inicio_no_mes,
                    data_fim_no_mes,
                    return_dict,
                )
            if cemei_emei:
                return_dict = self._processa_cemei_emei_evento_especifico(
                    periodo,
                    inc,
                    mes,
                    ano,
                    data_inicio_no_mes,
                    data_fim_no_mes,
                    return_dict,
                )

        return return_dict

    def _processa_cemei_cei_evento_especifico(
        self,
        periodo,
        inc,
        sol_medicao_inicial,
        data_inicio_no_mes,
        data_fim_no_mes,
        return_dict,
    ):
        if (
            "Infantil" in periodo
            or not inc.quantidade_alunos_cei_da_inclusao_cemei.exists()
        ):
            return return_dict

        (
            qtd_alunos_cei_cemei_por_periodo,
            eh_parcial_integral,
        ) = self.get_qtd_alunos_cei_cemei_por_periodo(inc, periodo, sol_medicao_inicial)
        if not qtd_alunos_cei_cemei_por_periodo.exists():
            return return_dict

        faixas_etarias_uuids = list(
            qtd_alunos_cei_cemei_por_periodo.values_list(
                "faixa_etaria__uuid", flat=True
            ).distinct()
        )

        return_dict_map = {r["dia"]: r for r in return_dict}

        current = data_inicio_no_mes
        while current <= data_fim_no_mes:
            dia = current.day
            if dia in return_dict_map:
                if (
                    return_dict_map[dia].get("eh_parcial_integral")
                    and not eh_parcial_integral
                ):
                    return_dict_map[dia] = {
                        "dia": dia,
                        "faixas_etarias": faixas_etarias_uuids,
                        "eh_parcial_integral": eh_parcial_integral,
                    }
            else:
                return_dict_map[dia] = {
                    "dia": dia,
                    "faixas_etarias": faixas_etarias_uuids,
                    "eh_parcial_integral": eh_parcial_integral,
                }
            current += datetime.timedelta(days=1)

        return list(return_dict_map.values())

    def _processa_cemei_emei_evento_especifico(
        self,
        periodo,
        inc,
        mes,
        ano,
        data_inicio_no_mes,
        data_fim_no_mes,
        return_dict,
    ):
        periodo_ajustado = periodo
        if " " in periodo_ajustado:
            periodo_ajustado = periodo_ajustado.split(" ")[1]

        quantidade_emei = inc.quantidade_alunos_emei_da_inclusao_cemei.filter(
            periodo_escolar__nome=periodo_ajustado
        ).first()
        if not quantidade_emei:
            return return_dict

        current = data_inicio_no_mes
        while current <= data_fim_no_mes:
            tratar_append_return_dict(
                current.day,
                mes,
                ano,
                quantidade_emei,
                inc,
                return_dict,
                inc.escola,
            )
            current += datetime.timedelta(days=1)

        return return_dict

    @action(detail=False, methods=["GET"], url_path=f"{INCLUSOES_AUTORIZADAS}")
    def inclusoes_autorizadas(self, request):
        query_set, mes, ano, escola_uuid = self.filtra_inclusoes(request)
        periodos_escolares = request.query_params.getlist(
            PayloadVariaveis.PERIODOS_ESCOLARES.value
        )
        cemei_cei = request.query_params.get("cemei_cei", False) == "true"
        cemei_emei = request.query_params.get("cemei_emei", False) == "true"

        return_dict = []
        return_dict = self.inclusoes_cei(
            query_set, mes, ano, periodos_escolares, return_dict
        )
        return_dict = self.inclusoes_cemei(
            query_set,
            mes,
            ano,
            periodos_escolares,
            escola_uuid,
            cemei_cei,
            cemei_emei,
            return_dict,
        )
        return_dict = self.inclusoes_normal_continua(
            query_set, periodos_escolares, mes, ano, return_dict
        )
        excluir_continuas = (
            request.query_params.get("excluir_inclusoes_continuas") == "true"
        )
        if (cemei_cei or cemei_emei) and not excluir_continuas:
            return_dict = self.inclusoes_cemei_evento_especifico(
                mes,
                ano,
                escola_uuid,
                periodos_escolares,
                cemei_cei,
                cemei_emei,
                return_dict,
            )

        data = {"results": return_dict}

        return Response(data)

    @action(detail=False, methods=["GET"], url_path=f"{SUSPENSOES_AUTORIZADAS}")
    def suspensoes_autorizadas(self, request):
        escola_uuid = request.query_params.get("escola_uuid")
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")
        nome_periodo_escolar = request.query_params.get("nome_periodo_escolar")

        query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola_uuid)
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        query_set = query_set.filter(data_evento__month=mes, data_evento__year=ano)
        query_set = query_set.filter(data_evento__lt=datetime.date.today())
        query_set = self.remove_duplicados_do_query_set(query_set)
        return_dict = []

        for suspensao in query_set:
            susp = suspensao.get_raw_model.objects.get(uuid=suspensao.uuid)
            if susp.DESCRICAO == "Suspensão de Alimentação de CEI":
                nome_periodo_escolar = tratar_periodo_parcial(nome_periodo_escolar)
                if nome_periodo_escolar in susp.periodos_escolares.all().values_list(
                    "nome", flat=True
                ):
                    return_dict.append(
                        {
                            "dia": f"{susp.data.day:02d}",
                            "periodo": nome_periodo_escolar,
                            "motivo": susp.motivo.nome,
                            "inclusao_id_externo": susp.id_externo,
                        }
                    )
            else:
                nome_periodo_escolar = tratar_periodo_parcial_cemei(
                    nome_periodo_escolar, susp
                )
                s_quant_por_periodo = susp.quantidades_por_periodo.filter(
                    periodo_escolar__nome=nome_periodo_escolar
                )
                for s_quant_periodo in s_quant_por_periodo:
                    suspensoes_alimentacao = self.filtar_suspensoes_alimentacao(
                        susp, ano, mes
                    )
                    for suspensao in suspensoes_alimentacao:
                        tipos_alimentacao = s_quant_periodo.tipos_alimentacao.all()
                        alimentacoes = [
                            unicodedata.normalize(
                                "NFD", alimentacao.nome.replace(" ", "_")
                            )
                            .encode("ascii", "ignore")
                            .decode("utf-8")
                            .lower()
                            for alimentacao in tipos_alimentacao
                        ]
                        return_dict.append(
                            {
                                "dia": f"{suspensao.data.day:02d}",
                                "periodo": nome_periodo_escolar,
                                "alimentacoes": alimentacoes,
                                "numero_alunos": s_quant_periodo.numero_alunos,
                                "inclusao_id_externo": susp.id_externo,
                            }
                        )

        data = {"results": return_dict}

        return Response(data)

    def filtar_suspensoes_alimentacao(self, grupo_suspensao, ano, mes):
        suspensoes_alimentacao = grupo_suspensao.suspensoes_alimentacao.filter(
            cancelado=False
        )
        if mes is not None:
            suspensoes_alimentacao = suspensoes_alimentacao.filter(data__month=mes)
        if ano is not None:
            suspensoes_alimentacao = suspensoes_alimentacao.filter(data__year=ano)

        return suspensoes_alimentacao

    def trata_lanche_emergencial_queryset(self, eh_lanche_emergencial, query_set):
        if eh_lanche_emergencial == "true":
            query_set = query_set.filter(motivo__icontains="Emergencial")
        else:
            query_set = query_set.exclude(motivo__icontains="Emergencial")
        return query_set

    def get_alteracao_obj(self, alteracao, nome_periodo_escolar):
        alt = None
        if alteracao.escola.eh_cemei:
            if "Infantil" not in nome_periodo_escolar:
                return alt
            nome_periodo_escolar = nome_periodo_escolar.split(" ")[1]
            if alteracao.substituicoes_cemei_emei_periodo_escolar.filter(
                periodo_escolar__nome=nome_periodo_escolar
            ).exists():
                alt = alteracao.substituicoes_cemei_emei_periodo_escolar.get(
                    periodo_escolar__nome=nome_periodo_escolar
                )
        elif alteracao.substituicoes_periodo_escolar.filter(
            periodo_escolar__nome=nome_periodo_escolar
        ).exists():
            alt = alteracao.substituicoes_periodo_escolar.get(
                periodo_escolar__nome=nome_periodo_escolar
            )
        return alt

    def normaliza_periodo_escolar(self, nome_periodo_escolar):
        """Normaliza o nome do periodo escolar recebido na query.

        Args:
            nome_periodo_escolar (str | None): Nome do periodo informado na
                requisicao. Pode vir no formato simples, como "MANHA", ou com
                prefixo, como "Infantil MANHA".

        Returns:
            str | None: O nome do periodo sem prefixos quando houver espaco no
            valor informado. Caso contrario, retorna o valor original.
        """
        if nome_periodo_escolar is None or " " not in nome_periodo_escolar:
            return nome_periodo_escolar
        return nome_periodo_escolar.split(" ")[1]

    def filtra_por_periodo_escolar(self, queryset, alteracao, nome_periodo_escolar):
        """Filtra um queryset de datas pela substituicao do periodo escolar.

        Args:
            queryset (QuerySet): Conjunto de datas de intervalo da alteracao.
            alteracao (Model): Instancia da alteracao de cardapio associada ao
                queryset.
            nome_periodo_escolar (str | None): Nome do periodo solicitado na
                requisicao.

        Returns:
            QuerySet: O queryset original quando nao ha periodo informado, ou o
            queryset filtrado pelo periodo escolar correspondente ao tipo da
            alteracao.
        """
        if not nome_periodo_escolar:
            return queryset

        periodo = self.normaliza_periodo_escolar(nome_periodo_escolar)

        if alteracao.escola.eh_cemei_data(alteracao.data):
            lookup = "alteracao_cardapio_cemei__substituicoes_cemei_emei_periodo_escolar__periodo_escolar__nome"
        else:
            lookup = "alteracao_cardapio__substituicoes_periodo_escolar__periodo_escolar__nome"

        return queryset.filter(**{lookup: periodo})

    def alteracoes_lanche_emergencial(
        self,
        eh_lanche_emergencial,
        alteracao,
        alteracao_alimentacao,
        nome_periodo_escolar,
        mes,
        ano,
        return_dict,
        recreio_data_inicio=None,
        recreio_data_fim=None,
        periodos_recreio_excluir=None,
    ):
        """Monta o retorno das alteracoes classificadas como lanche emergencial.

        Args:
            eh_lanche_emergencial (str): Flag textual da query string indicando
                se o endpoint deve retornar apenas lanches emergenciais.
            alteracao (Model): Instancia da alteracao de cardapio recuperada do
                modelo bruto.
            alteracao_alimentacao (SolicitacoesEscola): Registro consolidado da
                solicitacao usado para complementar o retorno.
            nome_periodo_escolar (str | None): Periodo escolar solicitado.
            mes (str): Mes usado para filtrar as datas da alteracao.
            ano (str): Ano usado para filtrar as datas da alteracao.
            return_dict (list[dict]): Lista acumuladora usada na resposta do
                endpoint.

        Returns:
            list[dict]: A lista recebida, eventualmente acrescida com os itens
            de lanche emergencial encontrados para o periodo informado.
        """
        if eh_lanche_emergencial != "true":
            return return_dict

        datas_intervalo = alteracao.datas_intervalo.filter(
            data__month=mes, data__year=ano, cancelado=False
        )
        datas_intervalo = self.filtra_por_periodo_escolar(
            datas_intervalo, alteracao, nome_periodo_escolar
        )
        if recreio_data_inicio and recreio_data_fim:
            datas_intervalo = datas_intervalo.filter(
                data__gte=recreio_data_inicio,
                data__lte=recreio_data_fim,
            )
        elif periodos_recreio_excluir:
            for data_inicio, data_fim in periodos_recreio_excluir:
                datas_intervalo = datas_intervalo.exclude(
                    data__gte=data_inicio,
                    data__lte=data_fim,
                )
        for data_evento in datas_intervalo:
            return_dict.append(
                {
                    "dia": f"{data_evento.data.day:02d}",
                    "numero_alunos": get_numero_alunos_alteracao_alimentacao(alteracao),
                    "inclusao_id_externo": alteracao.id_externo,
                    "motivo": alteracao_alimentacao.motivo,
                    "periodos_escolares": alteracao.periodos_escolares,
                    "tipos_alimentacao_de": alteracao.tipos_alimentacao_de(
                        self.normaliza_periodo_escolar(nome_periodo_escolar)
                    ),
                }
            )
        return return_dict

    def alteracoes_RPL_LPR(
        self,
        eh_lanche_emergencial,
        alteracao,
        alteracao_alimentacao,
        nome_periodo_escolar,
        mes,
        ano,
        return_dict,
    ):
        """Monta o retorno das alteracoes RPL/LPR para o periodo informado.

        Args:
            eh_lanche_emergencial (str): Flag textual da query string indicando
                se o endpoint esta filtrando lanches emergenciais.
            alteracao (Model): Instancia da alteracao de cardapio recuperada do
                modelo bruto.
            alteracao_alimentacao (SolicitacoesEscola): Registro consolidado da
                solicitacao usado para complementar o retorno.
            nome_periodo_escolar (str | None): Periodo escolar solicitado.
            mes (str): Mes usado para filtrar as datas da alteracao.
            ano (str): Ano usado para filtrar as datas da alteracao.
            return_dict (list[dict]): Lista acumuladora usada na resposta do
                endpoint.

        Returns:
            list[dict]: A lista recebida, eventualmente acrescida com os itens
            de alteracao RPL/LPR encontrados para o periodo informado.
        """
        if eh_lanche_emergencial == "true":
            return return_dict

        alt = self.get_alteracao_obj(alteracao, nome_periodo_escolar)
        if alt:
            for data_evento in alteracao.datas_intervalo.filter(
                data__month=mes, data__year=ano, cancelado=False
            ):
                return_dict.append(
                    {
                        "dia": f"{data_evento.data.day:02d}",
                        "periodo": nome_periodo_escolar,
                        "numero_alunos": alt.qtd_alunos,
                        "inclusao_id_externo": alteracao.id_externo,
                        "motivo": alteracao_alimentacao.motivo,
                    }
                )
        return return_dict

    @action(
        detail=False, methods=["GET"], url_path=f"{ALTERACOES_ALIMENTACAO_AUTORIZADAS}"
    )
    def alteracoes_alimentacoes_autorizadas(self, request):
        escola_uuid = request.query_params.get("escola_uuid")
        escola = Escola.objects.get(uuid=escola_uuid)

        if escola.eh_cei:
            return Response({"results": []}, status=status.HTTP_200_OK)

        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")
        nome_periodo_escolar = request.query_params.get("nome_periodo_escolar")
        eh_lanche_emergencial = request.query_params.get("eh_lanche_emergencial", "")
        recreio_nas_ferias = request.query_params.get("recreio_nas_ferias")
        recreio_data_inicio = None
        recreio_data_fim = None
        periodos_recreio_excluir = None

        if eh_lanche_emergencial == "true" and recreio_nas_ferias:
            unidade_recreio = self._get_recreio_nas_ferias_unidade(
                recreio_nas_ferias,
                escola_uuid,
            )

            if unidade_recreio is None:
                return Response({"results": []}, status=status.HTTP_200_OK)

            recreio_data_inicio = unidade_recreio.recreio_nas_ferias.data_inicio
            recreio_data_fim = unidade_recreio.recreio_nas_ferias.data_fim
        elif eh_lanche_emergencial == "true":
            periodos_recreio_excluir = list(
                self._get_periodos_recreio_nas_ferias_unidade(escola_uuid)
            )

        query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola_uuid)
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        query_set = query_set.filter(data_evento__month=mes, data_evento__year=ano)
        query_set = query_set.filter(data_evento__lt=datetime.date.today())
        query_set = self.trata_lanche_emergencial_queryset(
            eh_lanche_emergencial, query_set
        )
        query_set = self.remove_duplicados_do_query_set(query_set)
        return_dict = []

        for alteracao_alimentacao in query_set:
            alteracao = alteracao_alimentacao.get_raw_model.objects.get(
                uuid=alteracao_alimentacao.uuid
            )
            return_dict = self.alteracoes_lanche_emergencial(
                eh_lanche_emergencial,
                alteracao,
                alteracao_alimentacao,
                nome_periodo_escolar,
                mes,
                ano,
                return_dict,
                recreio_data_inicio,
                recreio_data_fim,
                periodos_recreio_excluir,
            )
            return_dict = self.alteracoes_RPL_LPR(
                eh_lanche_emergencial,
                alteracao,
                alteracao_alimentacao,
                nome_periodo_escolar,
                mes,
                ano,
                return_dict,
            )

        data = {"results": return_dict}

        return Response(data)

    def _get_recreio_nas_ferias_unidade(self, recreio_uuid, escola_uuid):
        """Retorna o RecreioNasFeriasUnidadeParticipante ativo para a escola, ou None.

        Retorna None se o objeto RecreioNasFerias não existir, se a escola não
        for participante ou se liberar_medicao for False.
        """
        try:
            recreio = RecreioNasFerias.objects.get(uuid=recreio_uuid)
        except RecreioNasFerias.DoesNotExist:
            return None

        unidade = recreio.unidades_participantes.filter(
            unidade_educacional__uuid=escola_uuid
        ).first()
        if unidade is None:
            return None

        if not unidade.liberar_medicao:
            return None

        return unidade

    def _get_periodos_recreio_nas_ferias_unidade(self, escola_uuid):
        return RecreioNasFeriasUnidadeParticipante.objects.filter(
            unidade_educacional__uuid=escola_uuid,
            liberar_medicao=True,
        ).values_list(
            "recreio_nas_ferias__data_inicio",
            "recreio_nas_ferias__data_fim",
        )

    @action(detail=False, methods=["GET"], url_path=f"{KIT_LANCHES_AUTORIZADAS}")
    def kit_lanches_autorizadas(self, request):
        """Retorna kits lanches autorizados para a escola no mes e ano informados.

        A consulta considera apenas solicitações autorizadas e eventos anteriores
        ao dia atual. Quando um UUID de recreio é informado, o retorno fica
        restrito ao intervalo daquele recreio (desde que a unidade participe e
        tenha medição liberada). Sem esse parâmetro, os eventos em períodos de
        recreio com medição liberada são removidos.

        Para unidades CEI (CEI DIRET, CEU CEI, CCI/CIPS e demais tipos de CEI),
        são retornados somente os dias sem atendimento regular: sábados,
        domingos, feriados ou dias com suspensão de atividades cadastrada para
        o tipo de unidade e edital da escola. Para CEMEI, o padrão continua
        sendo retornar somente os kits da EMEI; ao enviar ``eh_cei=true``, são
        retornados somente os kits da CEI da CEMEI nos dias sem atendimento
        regular.

        Args:
            request (Request): Requisição HTTP com os parâmetros de query:
                escola_uuid (str): UUID da escola.
                mes (str | int): Mês de referência.
                ano (str | int): Ano de referência.
                recreio_nas_ferias (str, optional): UUID do recreio para
                    filtrar um período específico.
                eh_cei (str, optional): Quando ``true``/``1``, retorna somente
                    os kits lanches da CEI da CEMEI.

        Returns:
            Response: Payload no formato
                {"results": [{"dia", "numero_alunos", "kit_lanche_id_externo"}]}
        """
        escola_uuid = request.query_params.get("escola_uuid")
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")
        recreio_uuid = request.query_params.get("recreio_nas_ferias")
        somente_kits_cei = request.query_params.get("eh_cei", "").lower() in (
            "true",
            "1",
        )
        escola = Escola.objects.filter(uuid=escola_uuid).first()

        query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola_uuid)
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        query_set = query_set.filter(data_evento__month=mes, data_evento__year=ano)
        query_set = query_set.filter(data_evento__lt=datetime.date.today())

        if recreio_uuid:
            query_set = self._filtra_por_recreio_especifico(
                query_set,
                recreio_uuid,
                escola_uuid,
            )

            if query_set is None:
                return Response({"results": []})
        else:
            query_set = self._remove_eventos_em_periodos_de_recreio(
                query_set,
                escola_uuid,
            )

        query_set = self.remove_duplicados_do_query_set(query_set)

        dias_sem_atendimento_regular = set()
        if escola and (escola.eh_cei or escola.eh_cemei):
            dias_sem_atendimento_regular = self._get_dias_sem_atendimento_regular(
                escola, mes, ano
            )

        if escola and (escola.eh_cei or (escola.eh_cemei and somente_kits_cei)):
            query_set = self._filtra_kit_lanches_em_dias_sem_atendimento_regular(
                query_set, dias_sem_atendimento_regular
            )

        results = self._build_results_kit_lanches(
            query_set,
            escola_uuid,
            dias_sem_atendimento_regular=dias_sem_atendimento_regular,
            somente_kits_cei=somente_kits_cei,
        )
        return Response({"results": results})

    def _get_dias_sem_atendimento_regular(self, escola, mes, ano):
        """Retorna os dias do mes sem atendimento regular para a escola.

        São considerados dias sem atendimento regular sábados, domingos,
        feriados e dias com ``DiaSuspensaoAtividades`` cadastrado para o tipo
        de unidade e editais da escola.

        Args:
            escola (Escola | None): Escola consultada.
            mes (str | int): Mês de referência.
            ano (str | int): Ano de referência.

        Returns:
            set[datetime.date]: Datas sem atendimento regular no mês.
        """
        if not escola or not mes or not ano:
            return set()

        mes = int(mes)
        ano = int(ano)
        dias_suspensao = set(
            DiaSuspensaoAtividades.objects.filter(
                data__month=mes,
                data__year=ano,
                tipo_unidade=escola.tipo_unidade,
                edital__uuid__in=escola.editais,
            ).values_list("data", flat=True)
        )
        ultimo_dia = monthrange(ano, mes)[1]

        return {
            data
            for data in (
                datetime.date(ano, mes, dia) for dia in range(1, ultimo_dia + 1)
            )
            if data.weekday() >= 5
            or data in dias_suspensao
            or calendario.is_holiday(data)
        }

    def _filtra_kit_lanches_em_dias_sem_atendimento_regular(
        self,
        query_set,
        dias_sem_atendimento_regular,
    ):
        """Mantem apenas kits lanches em dias sem atendimento regular.

        Args:
            query_set (QuerySet | list): Solicitações consolidadas candidatas.
            dias_sem_atendimento_regular (set[datetime.date]): Datas válidas.

        Returns:
            list: Solicitações cujo evento ocorre em um dos dias informados.
        """
        return [
            item
            for item in query_set
            if item.data_evento in dias_sem_atendimento_regular
        ]

    def _filtra_por_recreio_especifico(
        self,
        query_set,
        recreio_uuid,
        escola_uuid,
    ):
        """Filtra eventos para o intervalo de um recreio especifico.

        Args:
            query_set (QuerySet): Solicitações consolidadas candidatas.
            recreio_uuid (str): UUID do Recreio nas férias.
            escola_uuid (str): UUID da escola usada para validar participação.

        Returns:
            QuerySet | None: QuerySet filtrado por data quando a unidade e
            participante com medicao liberada. Retorna None quando o recreio
            não existe, a escola não participa ou a medicao não esta liberada.
        """
        unidade = self._get_recreio_nas_ferias_unidade(
            recreio_uuid,
            escola_uuid,
        )

        if unidade is None:
            return None

        recreio = unidade.recreio_nas_ferias

        return query_set.filter(
            data_evento__gte=recreio.data_inicio,
            data_evento__lte=recreio.data_fim,
        )

    def _remove_eventos_em_periodos_de_recreio(
        self,
        query_set,
        escola_uuid,
    ):
        """Remove eventos que acontecem durante periodos de recreio liberados.

        Args:
            query_set (QuerySet): Solicitações consolidadas candidatas.
            escola_uuid (str): UUID da escola para obter os períodos de recreio.

        Returns:
            QuerySet: QuerySet contendo apenas eventos fora de todos os
            intervalos de recreio com medição liberada para a unidade.
        """
        periodos_recreio = self._get_periodos_recreio_nas_ferias_unidade(escola_uuid)

        filtro_fora_de_todos_os_recreios = Q()
        tem_periodo_recreio = False

        for data_inicio, data_fim in periodos_recreio:
            tem_periodo_recreio = True
            filtro_fora_de_todos_os_recreios &= Q(data_evento__lt=data_inicio) | Q(
                data_evento__gt=data_fim
            )

        if tem_periodo_recreio:
            return query_set.filter(filtro_fora_de_todos_os_recreios)

        return query_set

    def _build_results_kit_lanches(
        self,
        query_set,
        escola_uuid,
        dias_sem_atendimento_regular=None,
        somente_kits_cei=False,
    ):
        """Monta a lista de itens de resposta para kits lanches autorizados.

        Para Kit Lanche CEMEI, usa `total_kits_medicao_inicial` (EMEI) por
        padrão. Quando `somente_kits_cei` é verdadeiro, usa apenas a
        quantidade autorizada para a CEI da CEMEI em dias sem atendimento
        regular. Para os demais casos, usa `total_kit_lanche_escola` em
        solicitações unificadas e `quantidade_alimentacoes` nos demais
        modelos.

        O campo ``numero_alunos`` mantém a quantidade de alimentações/kits já
        retornada hoje. Quando ``somente_kits_cei`` é verdadeiro, ele passa a
        retornar a quantidade de alunos. O campo ``quantidade_alunos`` informa
        a quantidade de alunos autorizada na solicitação.

        Args:
            query_set (QuerySet): Solicitações consolidadas já filtradas.
            escola_uuid (str): UUID da escola usado no cálculo de unificadas.
            dias_sem_atendimento_regular (set[datetime.date], optional):
                Dias em que a CEI da CEMEI pode ter kit lanche.
            somente_kits_cei (bool): Retorna somente os kits da CEI da CEMEI.

        Returns:
            list[dict]: Lista no formato
                [{"dia", "numero_alunos", "quantidade_alunos",
                "kit_lanche_id_externo"}].
        """
        results = []
        dias_sem_atendimento_regular = dias_sem_atendimento_regular or set()

        for item in query_set:
            kit = item.get_raw_model.objects.get(uuid=item.uuid)
            if not kit:
                continue

            if isinstance(kit, SolicitacaoKitLancheCEMEI):
                results.extend(
                    self._build_results_kit_lanche_cemei(
                        kit,
                        dias_sem_atendimento_regular,
                        somente_kits_cei,
                    )
                )
                continue

            results.append(
                self._build_result_kit_lanche(
                    kit,
                    escola_uuid,
                    somente_kits_cei,
                )
            )

        return results

    def _build_results_kit_lanche_cemei(
        self,
        kit,
        dias_sem_atendimento_regular,
        somente_kits_cei,
    ):
        """Monta os itens de resposta de um Kit Lanche CEMEI.

        Por padrão, inclui a quantidade da EMEI em todos os dias. Quando
        `somente_kits_cei` é verdadeiro, inclui apenas a quantidade da CEI,
        desde que o kit esteja autorizado para a CEI da CEMEI e o dia não
        tenha atendimento regular.

        Args:
            kit (SolicitacaoKitLancheCEMEI): Solicitação autorizada.
            dias_sem_atendimento_regular (set[datetime.date]): Dias válidos.
            somente_kits_cei (bool): Retorna somente os kits da CEI.

        Returns:
            list[dict]: Itens no formato de resposta do endpoint.
        """
        if not somente_kits_cei:
            if not kit.tem_solicitacao_emei:
                return []
            return [
                self._formata_resultado_kit_lanche(
                    kit,
                    kit.data.day,
                    kit.total_kits_medicao_inicial,
                    quantidade_alunos=kit.solicitacao_emei.quantidade_alunos,
                )
            ]

        if kit.data not in dias_sem_atendimento_regular:
            return []

        if not self._kit_lanche_cemei_autorizado_para_cei(kit):
            return []

        return [
            self._formata_resultado_kit_lanche(
                kit,
                kit.data.day,
                kit.solicitacao_cei.quantidade_alunos,
                quantidade_alunos=kit.solicitacao_cei.quantidade_alunos,
            )
        ]

    @staticmethod
    def _kit_lanche_cemei_autorizado_para_cei(kit):
        return kit.tem_solicitacao_cei and kit.alunos_cei_e_ou_emei in (
            kit.CEI,
            kit.TODOS,
        )

    def _build_result_kit_lanche(self, kit, escola_uuid, somente_kits_cei=False):
        if isinstance(kit, SolicitacaoKitLancheUnificada):
            numero_alunos = kit.total_kit_lanche_escola(escola_uuid)
            escola_quantidade = kit.escolas_quantidades.filter(
                escola__uuid=escola_uuid
            ).first()
            quantidade_alunos = (
                escola_quantidade.quantidade_alunos if escola_quantidade else None
            )
        else:
            numero_alunos = kit.quantidade_alimentacoes
            quantidade_alunos = kit.quantidade_alunos

        if somente_kits_cei and quantidade_alunos is not None:
            numero_alunos = quantidade_alunos

        return self._formata_resultado_kit_lanche(
            kit,
            kit.solicitacao_kit_lanche.data.day,
            numero_alunos,
            quantidade_alunos,
        )

    @staticmethod
    def _formata_resultado_kit_lanche(
        kit,
        dia,
        numero_alunos,
        quantidade_alunos=None,
    ):
        resultado = {
            "dia": f"{dia:02d}",
            "numero_alunos": numero_alunos,
            "kit_lanche_id_externo": kit.id_externo,
        }
        if quantidade_alunos is not None:
            resultado["quantidade_alunos"] = quantidade_alunos
        return resultado

    @action(detail=False, methods=["GET"], url_path=f"{INCLUSOES_ETEC_AUTORIZADAS}")
    def inclusoes_etec_autorizadas(self, request):
        escola_uuid = request.query_params.get("escola_uuid")
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")
        date = datetime.date(int(ano), int(mes), 1)

        query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola_uuid)
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        query_set = query_set.filter(
            Q(data_evento__month=mes, data_evento__year=ano)
            | Q(data_evento__lt=date, data_evento_2__gte=date)
        )
        query_set = query_set.filter(
            data_evento__lt=datetime.date.today(), motivo="ETEC"
        )
        query_set = self.remove_duplicados_do_query_set(query_set)

        return_dict = []

        def append(dia, inclusao):
            resultado = formata_resultado_inclusoes_etec_autorizadas(
                dia, mes, ano, inclusao
            )
            return_dict.append(resultado) if resultado else None

        for sol_escola in query_set:
            inclusao = sol_escola.get_raw_model.objects.get(uuid=sol_escola.uuid)
            dia = sol_escola.data_evento.day
            big_range = False
            data_evento_final_no_mes = None
            if sol_escola.data_evento.month != int(
                mes
            ) and sol_escola.data_evento_2.month != int(mes):
                big_range = True
                i = datetime.date(int(ano), int(mes), 1)
                data_evento_final_no_mes = (i + relativedelta(day=31)).day
                dia = datetime.date(int(ano), int(mes), 1).day
            elif sol_escola.data_evento.month != int(mes):
                big_range = True
                data_evento_final_no_mes = sol_escola.data_evento_2.day
                dia = datetime.date(int(ano), int(mes), 1).day
            else:
                data_evento_final_no_mes = sol_escola.data_evento_2.day
            data_evento_final_no_mes = tratar_data_evento_final_no_mes(
                data_evento_final_no_mes, sol_escola, big_range
            )
            while dia <= data_evento_final_no_mes:
                append(dia, inclusao)
                dia += 1
        data = {"results": tratar_dias_duplicados(return_dict)}

        return Response(data)

    @action(
        detail=False,
        methods=["GET"],
        url_path="ultimo-dia-com-solicitacao-autorizada-no-mes",
    )
    def ultimo_dia_com_solicitacao_autorizada_no_mes(self, request):
        """Retorna a última data com solicitação autorizada da escola naquele mês e ano"""
        escola_uuid = request.query_params.get("escola_uuid")
        mes = request.query_params.get("mes")
        ano = request.query_params.get("ano")

        primeiro_dia_mes = datetime.date(int(ano), int(mes), 1)
        ultimo_dia_mes = datetime.date(
            int(ano), int(mes), monthrange(int(ano), int(mes))[1]
        )

        query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola_uuid)
        query_set = SolicitacoesEscola.busca_filtro(query_set, request.query_params)
        query_set = query_set.exclude(
            tipo_doc__in=[
                SolicitacoesEscola.TP_SOL_SUSP_ALIMENTACAO,
                SolicitacoesEscola.TP_SOL_SUSP_ALIMENTACAO_CEI,
            ]
        )
        query_set = query_set.distinct()
        query_set = query_set.filter(
            Q(data_evento__month=mes, data_evento__year=ano)
            | Q(data_evento__lt=primeiro_dia_mes, data_evento_2__gte=primeiro_dia_mes)
        )

        ultima_data = None
        for solicitacao in query_set:
            data_final = solicitacao.data_evento_2 or solicitacao.data_evento
            candidato = min(max(solicitacao.data_evento, data_final), ultimo_dia_mes)
            if candidato >= primeiro_dia_mes and (
                ultima_data is None or candidato > ultima_data
            ):
                ultima_data = candidato

        return Response({"ultima_data": ultima_data}, status=status.HTTP_200_OK)
