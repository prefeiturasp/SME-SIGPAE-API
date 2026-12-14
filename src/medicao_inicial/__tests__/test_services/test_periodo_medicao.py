import datetime
from unittest import mock

import pytest
from model_bakery import baker
from rest_framework import serializers

from src.medicao_inicial.api.serializers import PeriodoAtendimentoTerceirizadaMixin
from src.medicao_inicial.models import DiaParaCorrigir, SolicitacaoMedicaoInicial
from src.medicao_inicial.services.periodo_medicao import (
    data_no_periodo,
    filtrar_dias_no_periodo,
    filtrar_valores_medicao_no_periodo,
    filtro_data_no_periodo,
    numero_contrato_no_periodo,
    valida_dias_para_corrigir_no_periodo,
    valida_envio_medicao_dividida,
)
from src.medicao_inicial.validators import get_lista_dias_letivos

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


def _contrato(numero, terceirizada, inicio, fim, lotes=()):
    contrato = baker.make("Contrato", numero=numero, terceirizada=terceirizada)
    contrato.lotes.set(lotes)
    baker.make(
        "VigenciaContrato", contrato=contrato, data_inicial=inicio, data_final=fim
    )
    return contrato


class TestNumeroContratoNoPeriodo:
    def test_retorna_o_contrato_do_lote_vigente_no_periodo(
        self, escola, empresa_y, medicao_empresa_y
    ):
        _contrato(
            "OUTRO-LOTE/2026",
            empresa_y,
            datetime.date(2026, 1, 1),
            datetime.date(2026, 12, 31),
        )
        _contrato(
            "VENCIDO/2025",
            empresa_y,
            datetime.date(2025, 1, 1),
            datetime.date(2025, 12, 31),
            lotes=[escola.lote],
        )
        _contrato(
            "ABCD1234/2026",
            empresa_y,
            datetime.date(2026, 6, 18),
            datetime.date(2027, 6, 17),
            lotes=[escola.lote],
        )

        assert numero_contrato_no_periodo(medicao_empresa_y) == "ABCD1234/2026"

    def test_usa_o_unico_contrato_vigente_quando_nenhum_e_do_lote(
        self, empresa_x, medicao_empresa_x
    ):
        _contrato(
            "XYZ/2025",
            empresa_x,
            datetime.date(2025, 6, 1),
            datetime.date(2026, 6, 17),
        )

        assert numero_contrato_no_periodo(medicao_empresa_x) == "XYZ/2025"

    def test_retorna_none_quando_ha_mais_de_um_contrato_fora_do_lote(
        self, empresa_x, medicao_empresa_x
    ):
        for numero in ("A/2026", "B/2026"):
            _contrato(
                numero,
                empresa_x,
                datetime.date(2026, 1, 1),
                datetime.date(2026, 12, 31),
            )

        assert numero_contrato_no_periodo(medicao_empresa_x) is None

    def test_retorna_none_sem_contrato_vigente(self, medicao_empresa_x):
        assert numero_contrato_no_periodo(medicao_empresa_x) is None


class TestTerceirizadaResponsavelSerializada:
    def test_medicao_dividida_inclui_numero_contrato(
        self, escola, empresa_y, medicao_empresa_y
    ):
        _contrato(
            "ABCD1234/2026",
            empresa_y,
            datetime.date(2026, 1, 1),
            datetime.date(2026, 12, 31),
            lotes=[escola.lote],
        )

        dados = PeriodoAtendimentoTerceirizadaMixin().get_terceirizada_responsavel(
            medicao_empresa_y
        )

        assert dados == {
            "uuid": str(empresa_y.uuid),
            "nome_fantasia": "EMPRESA Y",
            "numero_contrato": "ABCD1234/2026",
            "edital_uuid": None,
            "eh_imr": False,
        }

    def test_medicao_normal_mantem_o_formato_anterior(self, medicao_normal):
        dados = PeriodoAtendimentoTerceirizadaMixin().get_terceirizada_responsavel(
            medicao_normal
        )

        assert set(dados) == {"uuid", "nome_fantasia"}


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
        assert filtrar_valores_medicao_no_periodo(medicao_normal, valores) == valores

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


class TestValidaDiasParaCorrigirNoPeriodo:
    def test_medicao_normal_aceita_qualquer_dia(self, medicao_normal):
        valida_dias_para_corrigir_no_periodo(
            medicao_normal, [{"dia": "01"}, {"dia": "30"}]
        )

    def test_aceita_dias_dentro_do_periodo(self, medicao_empresa_x, medicao_empresa_y):
        valida_dias_para_corrigir_no_periodo(medicao_empresa_x, [{"dia": "17"}])
        valida_dias_para_corrigir_no_periodo(medicao_empresa_y, [{"dia": "18"}])

    def test_empresa_nova_nao_aceita_dia_antes_de_assumir(self, medicao_empresa_y):
        with pytest.raises(serializers.ValidationError) as erro:
            valida_dias_para_corrigir_no_periodo(
                medicao_empresa_y, [{"dia": "17"}, {"dia": "18"}, {"dia": "05"}]
            )
        assert erro.value.detail["dias_para_corrigir"] == (
            "Não é possível solicitar correção para 05/06/2026, 17/06/2026: "
            "fora do período de atendimento da empresa EMPRESA Y."
        )

    def test_empresa_anterior_nao_aceita_dia_depois_de_encerrar(
        self, medicao_empresa_x
    ):
        with pytest.raises(serializers.ValidationError) as erro:
            valida_dias_para_corrigir_no_periodo(medicao_empresa_x, [{"dia": "18"}])
        assert "18/06/2026" in erro.value.detail["dias_para_corrigir"]

    def test_cria_dias_para_corrigir_nao_altera_os_dias_existentes(
        self, medicao_empresa_y
    ):
        medicao = baker.make("Medicao", solicitacao_medicao_inicial=medicao_empresa_y)
        categoria = baker.make("CategoriaMedicao")
        dia_existente = baker.make(
            "DiaParaCorrigir", medicao=medicao, dia="20", categoria_medicao=categoria
        )

        with pytest.raises(serializers.ValidationError):
            DiaParaCorrigir.cria_dias_para_corrigir(
                medicao,
                None,
                [{"dia": "17", "categoria_medicao_uuid": str(categoria.uuid)}],
            )

        assert list(medicao.dias_para_corrigir.all()) == [dia_existente]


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


class TestSolicitadoNoPeriodoDaMedicao:
    """Kit lanche e lanche emergencial (coluna "solicitado" do PDF) só
    entram nos dias do período de atendimento da empresa da medição."""

    @pytest.mark.parametrize(
        "funcao", ["get_kit_lanche", "get_alteracoes_lanche_emergencial"]
    )
    @pytest.mark.parametrize(
        "medicao, inicio, fim",
        [
            ("medicao_normal", datetime.date(2026, 6, 1), datetime.date(2026, 6, 30)),
            (
                "medicao_empresa_x",
                datetime.date(2026, 6, 1),
                datetime.date(2026, 6, 17),
            ),
            (
                "medicao_empresa_y",
                datetime.date(2026, 6, 18),
                datetime.date(2026, 6, 30),
            ),
        ],
    )
    def test_filtra_pelo_periodo_da_medicao(
        self, request, funcao, medicao, inicio, fim
    ):
        from src.medicao_inicial import utils

        solicitacao = request.getfixturevalue(medicao)
        query_set = mock.MagicMock()
        query_set.filter.return_value = query_set
        query_set.__iter__.return_value = iter([])

        with mock.patch.object(
            utils.SolicitacoesEscola, "get_autorizados", return_value=query_set
        ):
            assert getattr(utils, funcao)(solicitacao) == []

        query_set.filter.assert_any_call(data_evento__gte=inicio, data_evento__lte=fim)
