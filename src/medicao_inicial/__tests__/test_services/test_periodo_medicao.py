import datetime

import pytest
from model_bakery import baker
from rest_framework import serializers

from src.medicao_inicial.models import SolicitacaoMedicaoInicial
from src.medicao_inicial.validators import get_lista_dias_letivos
from src.medicao_inicial.services.periodo_medicao import (
    data_no_periodo,
    filtrar_dias_no_periodo,
    filtrar_valores_medicao_no_periodo,
    filtro_data_no_periodo,
    valida_envio_medicao_dividida,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def empresa_x():
    return baker.make("Terceirizada", nome_fantasia="EMPRESA X")


@pytest.fixture
def empresa_y():
    return baker.make("Terceirizada", nome_fantasia="EMPRESA Y")


@pytest.fixture
def medicao_normal(escola):
    return baker.make(SolicitacaoMedicaoInicial, escola=escola, mes="06", ano="2026")


@pytest.fixture
def medicao_empresa_x(escola, empresa_x):
    return baker.make(
        SolicitacaoMedicaoInicial,
        escola=escola,
        mes="06",
        ano="2026",
        rastro_terceirizada=empresa_x,
        data_final=datetime.date(2026, 6, 17),
    )


@pytest.fixture
def medicao_empresa_y(escola, empresa_y):
    return baker.make(
        SolicitacaoMedicaoInicial,
        escola=escola,
        mes="06",
        ano="2026",
        rastro_terceirizada=empresa_y,
        data_inicial=datetime.date(2026, 6, 18),
    )


class TestAcessoresDoPeriodo:
    def test_medicao_normal_usa_o_mes_inteiro(self, medicao_normal):
        assert medicao_normal.eh_medicao_dividida is False
        assert medicao_normal.data_inicio_apontamento == datetime.date(2026, 6, 1)
        assert medicao_normal.data_fim_apontamento == datetime.date(2026, 6, 30)

    def test_medicao_da_empresa_anterior(self, medicao_empresa_x):
        assert medicao_empresa_x.eh_medicao_dividida is True
        assert medicao_empresa_x.data_inicio_apontamento == datetime.date(2026, 6, 1)
        assert medicao_empresa_x.data_fim_apontamento == datetime.date(2026, 6, 17)

    def test_medicao_da_empresa_nova(self, medicao_empresa_y):
        assert medicao_empresa_y.eh_medicao_dividida is True
        assert medicao_empresa_y.data_inicio_apontamento == datetime.date(2026, 6, 18)
        assert medicao_empresa_y.data_fim_apontamento == datetime.date(2026, 6, 30)

    @pytest.mark.parametrize(
        "dia, esperado",
        [(1, True), ("17", True), (18, False), ("30", False)],
    )
    def test_dia_dentro_do_periodo_aceita_int_e_str(
        self, medicao_empresa_x, dia, esperado
    ):
        assert medicao_empresa_x.dia_dentro_do_periodo(dia) is esperado

    def test_terceirizada_responsavel_usa_rastro(self, medicao_empresa_y, empresa_y):
        assert medicao_empresa_y.terceirizada_responsavel == empresa_y

    def test_terceirizada_responsavel_sem_rastro_usa_lote(self, medicao_normal, escola):
        assert medicao_normal.rastro_terceirizada is None
        assert medicao_normal.terceirizada_responsavel == escola.lote.terceirizada


class TestFiltrarPorTerceirizadaResponsavel:
    def test_filtra_pelo_rastro_ou_pelo_lote_quando_sem_rastro(
        self, escola, medicao_normal, medicao_empresa_x, medicao_empresa_y, empresa_y
    ):
        empresa_do_lote = escola.lote.terceirizada

        assert set(
            SolicitacaoMedicaoInicial.objects.filtrar_por_terceirizada_responsavel(
                empresa_y
            )
        ) == {medicao_empresa_y}
        assert set(
            SolicitacaoMedicaoInicial.objects.filtrar_por_terceirizada_responsavel(
                empresa_do_lote
            )
        ) == {medicao_normal}


class TestFiltrosDePeriodo:
    def test_filtrar_dias_medicao_normal_nao_filtra(self, medicao_normal):
        assert filtrar_dias_no_periodo(medicao_normal, ["01", "18", "30"]) == [
            "01",
            "18",
            "30",
        ]

    def test_filtrar_dias_medicao_dividida(self, medicao_empresa_x, medicao_empresa_y):
        dias = ["01", "17", "18", "30"]
        assert filtrar_dias_no_periodo(medicao_empresa_x, dias) == ["01", "17"]
        assert filtrar_dias_no_periodo(medicao_empresa_y, dias) == ["18", "30"]

    def test_filtro_data_no_periodo(self, medicao_empresa_y):
        assert filtro_data_no_periodo(medicao_empresa_y, "data_evento") == {
            "data_evento__gte": datetime.date(2026, 6, 18),
            "data_evento__lte": datetime.date(2026, 6, 30),
        }

    def test_data_no_periodo(self, medicao_empresa_x):
        assert data_no_periodo(medicao_empresa_x, datetime.date(2026, 6, 17))
        assert not data_no_periodo(medicao_empresa_x, datetime.date(2026, 6, 18))


class TestFiltrarValoresMedicaoNoPeriodo:
    def test_medicao_normal_nao_altera_valores(self, medicao_normal):
        valores = [{"dia": "25", "valor": "10"}]
        assert filtrar_valores_medicao_no_periodo(medicao_normal, valores) is valores

    def test_mantem_valores_dentro_do_periodo(self, medicao_empresa_y):
        valores = [{"dia": "18", "valor": "10"}, {"dia": "30", "valor": "5"}]
        assert filtrar_valores_medicao_no_periodo(medicao_empresa_y, valores) == valores

    def test_descarta_valores_vazios_fora_do_periodo(self, medicao_empresa_y):
        valores = [
            {"dia": "05", "valor": ""},
            {"dia": "06", "valor": None},
            {"dia": "18", "valor": "10"},
        ]
        assert filtrar_valores_medicao_no_periodo(medicao_empresa_y, valores) == [
            {"dia": "18", "valor": "10"}
        ]

    def test_valor_preenchido_fora_do_periodo_gera_erro(self, medicao_empresa_y):
        valores = [{"dia": "05", "valor": "10"}]
        with pytest.raises(serializers.ValidationError) as erro:
            filtrar_valores_medicao_no_periodo(medicao_empresa_y, valores)
        assert erro.value.detail["valores_medicao"] == (
            "Não é permitido lançar no dia 05/06/2026: "
            "fora do período de atendimento da empresa EMPRESA Y."
        )

    def test_mantem_valores_sem_dia(self, medicao_empresa_y):
        valores = [{"nome_campo": "observacoes", "valor": "obs"}]
        assert filtrar_valores_medicao_no_periodo(medicao_empresa_y, valores) == valores


class TestValidaEnvioMedicaoDividida:
    def test_medicao_normal_nao_e_bloqueada(self, medicao_normal):
        valida_envio_medicao_dividida(medicao_normal, datetime.date(2026, 6, 10))

    @pytest.mark.parametrize(
        "hoje", [datetime.date(2026, 6, 10), datetime.date(2026, 6, 17)]
    )
    def test_empresa_anterior_bloqueada_ate_o_fim_do_periodo(
        self, medicao_empresa_x, hoje
    ):
        with pytest.raises(serializers.ValidationError) as erro:
            valida_envio_medicao_dividida(medicao_empresa_x, hoje)
        assert erro.value.detail[0]["erro"] == (
            "A medição só pode ser enviada a partir de 18/06/2026."
        )

    def test_empresa_anterior_liberada_no_dia_seguinte_ao_fim(self, medicao_empresa_x):
        valida_envio_medicao_dividida(medicao_empresa_x, datetime.date(2026, 6, 18))

    def test_empresa_nova_liberada_apos_o_fim_do_mes(self, medicao_empresa_y):
        with pytest.raises(serializers.ValidationError):
            valida_envio_medicao_dividida(medicao_empresa_y, datetime.date(2026, 6, 30))
        valida_envio_medicao_dividida(medicao_empresa_y, datetime.date(2026, 7, 1))


class TestGetListaDiasLetivosNoPeriodo:
    """Regressão: a finalização só exige os dias letivos do período da medição."""

    # segunda a sexta, sem feriados (15 a 19/06/2026)
    DIAS_LETIVOS = [15, 16, 17, 18, 19]

    @pytest.fixture
    def periodo_manha(self):
        return baker.make("PeriodoEscolar", nome="MANHA")

    @pytest.fixture
    def calendario_com_alunos(self, escola, periodo_manha):
        for dia in self.DIAS_LETIVOS:
            baker.make(
                "DiaCalendario",
                escola=escola,
                data=datetime.date(2026, 6, dia),
                dia_letivo=True,
                periodo_escolar=None,
            )
            log = baker.make(
                "escola.LogAlunosMatriculadosPeriodoEscola",
                escola=escola,
                periodo_escolar=periodo_manha,
                quantidade_alunos=10,
                tipo_turma="REGULAR",
            )
            log.criado_em = datetime.datetime(2026, 6, dia, 12, 0)
            log.save()

    @pytest.mark.parametrize(
        "medicao, esperado",
        [
            ("medicao_normal", ["15", "16", "17", "18", "19"]),
            ("medicao_empresa_x", ["15", "16", "17"]),
            ("medicao_empresa_y", ["18", "19"]),
        ],
    )
    def test_dias_letivos_respeitam_o_periodo(
        self, request, escola, periodo_manha, calendario_com_alunos, medicao, esperado
    ):
        solicitacao = request.getfixturevalue(medicao)

        dias = get_lista_dias_letivos(solicitacao, escola, periodo_manha)

        assert sorted(dias) == esperado
