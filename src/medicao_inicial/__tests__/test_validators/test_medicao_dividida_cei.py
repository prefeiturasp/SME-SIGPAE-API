import datetime
from unittest import mock

import pytest
from model_bakery import baker

from src.medicao_inicial.__tests__.test_validators.test_kit_lanche_passeio_cei import (
    _criar_inclusao_cei,
)
from src.medicao_inicial.validators import (
    validate_lancamento_dietas_cei,
    validate_lancamento_inclusoes_cei,
    validate_lancamento_inclusoes_dietas_cei,
)

pytestmark = pytest.mark.django_db

MES, ANO = 5, 2025
# virada em 10/05/2025: empresa anterior até 09/05, empresa nova a partir de 10/05
PERIODOS = {
    "nao_dividida": {},
    "empresa_anterior": {"data_final": datetime.date(ANO, MES, 9)},
    "empresa_nova": {"data_inicial": datetime.date(ANO, MES, 10)},
}


def _criar_solicitacao(escola, periodo):
    rastro = {"rastro_terceirizada": escola.lote.terceirizada} if periodo else {}
    return baker.make(
        "medicao_inicial.SolicitacaoMedicaoInicial",
        escola=escola,
        mes=f"{MES:02d}",
        ano=str(ANO),
        **rastro,
        **periodo,
    )


def _criar_dias_calendario(escola, dias, dia_letivo):
    for dia in dias:
        baker.make(
            "DiaCalendario",
            escola=escola,
            data=datetime.date(ANO, MES, dia),
            dia_letivo=dia_letivo,
            periodo_escolar=None,
        )


class TestInclusoesCeiNoPeriodo:
    DIAS_NAO_LETIVOS = {
        "nao_dividida": [3, 10],
        "empresa_anterior": [3],
        "empresa_nova": [10],
    }

    @pytest.mark.parametrize("periodo", list(PERIODOS))
    def test_inclusoes_cei_validam_so_dias_nao_letivos_do_periodo(
        self, escola_cei, periodo
    ):
        solicitacao = _criar_solicitacao(escola_cei, PERIODOS[periodo])
        _criar_dias_calendario(escola_cei, [3, 10], dia_letivo=False)
        _criar_inclusao_cei(escola_cei)
        baker.make("CategoriaMedicao", nome="ALIMENTAÇÃO")

        with mock.patch(
            "src.medicao_inicial.validators.get_lista_erros_inclusoes_cei",
            side_effect=lambda *args: args[2],
        ) as get_lista_erros:
            validate_lancamento_inclusoes_cei(solicitacao, [])

        dias_nao_letivos = get_lista_erros.call_args.args[0]
        assert sorted(dias_nao_letivos) == self.DIAS_NAO_LETIVOS[periodo]

    @pytest.mark.parametrize("periodo", list(PERIODOS))
    def test_inclusoes_dietas_cei_validam_so_dias_nao_letivos_do_periodo(
        self, escola_cei, periodo
    ):
        solicitacao = _criar_solicitacao(escola_cei, PERIODOS[periodo])
        _criar_dias_calendario(escola_cei, [3, 10], dia_letivo=False)
        _criar_inclusao_cei(escola_cei)
        baker.make("CategoriaMedicao", nome="DIETA ESPECIAL - TIPO A")

        with mock.patch(
            "src.medicao_inicial.validators.get_lista_erros_inclusoes_dietas_cei",
            side_effect=lambda *args: args[2],
        ) as get_lista_erros:
            validate_lancamento_inclusoes_dietas_cei(solicitacao, [])

        dias_nao_letivos = get_lista_erros.call_args.args[0]
        assert sorted(dias_nao_letivos) == self.DIAS_NAO_LETIVOS[periodo]


class TestDietasCeiNoPeriodo:
    DIAS_LETIVOS = {
        "nao_dividida": {8, 12},
        "empresa_anterior": {8},
        "empresa_nova": {12},
    }

    @pytest.mark.parametrize("periodo", list(PERIODOS))
    def test_dietas_cei_validam_so_dias_letivos_do_periodo(
        self, escola_cei, periodo_escolar_integral, periodo
    ):
        solicitacao = _criar_solicitacao(escola_cei, PERIODOS[periodo])
        baker.make(
            "medicao_inicial.Medicao",
            solicitacao_medicao_inicial=solicitacao,
            periodo_escolar=periodo_escolar_integral,
        )
        _criar_dias_calendario(escola_cei, [8, 12], dia_letivo=True)
        baker.make("CategoriaMedicao", nome="DIETA ESPECIAL - TIPO A")

        with mock.patch(
            "src.medicao_inicial.validators."
            "validate_lancamento_alimentacoes_medicao_cei_dietas_faixas_etarias",
            return_value=False,
        ) as valida_dia:
            validate_lancamento_dietas_cei(solicitacao, [])

        dias_validados = {call.args[6] for call in valida_dia.call_args_list}
        assert dias_validados == self.DIAS_LETIVOS[periodo]
