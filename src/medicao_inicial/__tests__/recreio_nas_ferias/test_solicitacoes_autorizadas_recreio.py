import datetime

import pytest

from src.core.fixtures.factories.escola_factory import PeriodoEscolarFactory
from src.inclusao_alimentacao.fixtures.factories.base_factory import (
    GrupoInclusaoAlimentacaoNormalFactory,
    InclusaoAlimentacaoContinuaFactory,
    InclusaoAlimentacaoNormalFactory,
    MotivoInclusaoContinuaFactory,
    MotivoInclusaoNormalFactory,
    QuantidadePorPeriodoFactory,
)
from src.kit_lanche.fixtures.factories.base_factory import (
    SolicitacaoKitLancheAvulsaFactory,
)
from src.medicao_inicial.models import GrupoMedicao

pytestmark = pytest.mark.django_db

RECREIO_MAIO = [
    (datetime.date(2025, 5, 10), datetime.date(2025, 5, 20)),
]


def _cria_kit_lanche(escola, data):
    return SolicitacaoKitLancheAvulsaFactory.create(
        solicitacao_kit_lanche__data=data,
        escola=escola,
        rastro_escola=escola,
        rastro_lote=escola.lote,
        rastro_dre=escola.lote.diretoria_regional,
        rastro_terceirizada=escola.lote.terceirizada,
        quantidade_alunos=100,
        status="CODAE_AUTORIZADO",
    )


def _cria_inclusao_normal(escola, data, nome_periodo="MANHA"):
    periodo = PeriodoEscolarFactory.create(nome=nome_periodo)
    grupo = GrupoInclusaoAlimentacaoNormalFactory.create(
        escola=escola,
        rastro_escola=escola,
        rastro_lote=escola.lote,
        rastro_dre=escola.lote.diretoria_regional,
        rastro_terceirizada=escola.lote.terceirizada,
        status="CODAE_AUTORIZADO",
    )
    QuantidadePorPeriodoFactory.create(
        grupo_inclusao_normal=grupo,
        inclusao_alimentacao_continua=None,
        periodo_escolar=periodo,
        cancelado=False,
    )
    InclusaoAlimentacaoNormalFactory.create(
        grupo_inclusao=grupo,
        motivo=MotivoInclusaoNormalFactory.create(),
        data=data,
        cancelado=False,
    )
    return periodo.nome


def _cria_inclusao_continua(escola, data_inicial, data_final, motivo="Outro"):
    return InclusaoAlimentacaoContinuaFactory.create(
        escola=escola,
        rastro_escola=escola,
        rastro_lote=escola.lote,
        rastro_dre=escola.lote.diretoria_regional,
        rastro_terceirizada=escola.lote.terceirizada,
        data_inicial=data_inicial,
        data_final=data_final,
        status="CODAE_AUTORIZADO",
        motivo=MotivoInclusaoContinuaFactory.create(nome=motivo),
    )


def test_ignora_kit_lanche_dentro_do_periodo_de_recreio(escola):
    _cria_kit_lanche(escola, datetime.date(2025, 5, 15))

    medicoes = escola.get_lista_medicoes_solicitacoes_autorizadas_no_mes(
        5, 2025, periodos_recreio=RECREIO_MAIO
    )

    assert medicoes == []


def test_mantem_kit_lanche_fora_do_periodo_de_recreio(escola):
    _cria_kit_lanche(escola, datetime.date(2025, 5, 25))

    medicoes = escola.get_lista_medicoes_solicitacoes_autorizadas_no_mes(
        5, 2025, periodos_recreio=RECREIO_MAIO
    )

    assert medicoes == [GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO]


def test_ignora_inclusao_normal_dentro_do_periodo_de_recreio(escola):
    _cria_inclusao_normal(escola, datetime.date(2025, 5, 15))

    medicoes = escola.get_lista_medicoes_solicitacoes_autorizadas_no_mes(
        5, 2025, periodos_recreio=RECREIO_MAIO
    )

    assert medicoes == []


def test_mantem_inclusao_normal_fora_do_periodo_de_recreio(escola):
    nome_periodo = _cria_inclusao_normal(escola, datetime.date(2025, 5, 25))

    medicoes = escola.get_lista_medicoes_solicitacoes_autorizadas_no_mes(
        5, 2025, periodos_recreio=RECREIO_MAIO
    )

    assert medicoes == [nome_periodo]


def test_ignora_inclusao_continua_totalmente_dentro_do_recreio(escola):
    _cria_inclusao_continua(
        escola,
        datetime.date(2025, 5, 12),
        datetime.date(2025, 5, 18),
    )

    medicoes = escola.get_lista_medicoes_solicitacoes_autorizadas_no_mes(
        5, 2025, periodos_recreio=RECREIO_MAIO
    )

    assert medicoes == []


def test_mantem_inclusao_continua_que_se_estende_fora_do_recreio(escola):
    _cria_inclusao_continua(
        escola,
        datetime.date(2025, 5, 1),
        datetime.date(2025, 5, 31),
    )

    medicoes = escola.get_lista_medicoes_solicitacoes_autorizadas_no_mes(
        5, 2025, periodos_recreio=RECREIO_MAIO
    )

    assert medicoes == [GrupoMedicao.PROGRAMAS_E_PROJETOS]


def test_ignora_inclusao_continua_quando_recreio_cobre_todo_o_mes(escola):
    _cria_inclusao_continua(
        escola,
        datetime.date(2025, 5, 1),
        datetime.date(2025, 5, 31),
    )
    periodos_recreio = [
        (datetime.date(2025, 5, 1), datetime.date(2025, 5, 31)),
    ]

    medicoes = escola.get_lista_medicoes_solicitacoes_autorizadas_no_mes(
        5, 2025, periodos_recreio=periodos_recreio
    )

    assert medicoes == []
