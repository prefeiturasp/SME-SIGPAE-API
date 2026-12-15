import datetime

import pytest

from src.core.fixtures.factories.escola_factory import (
    EscolaFactory,
    LoteFactory,
    TipoGestaoFactory,
)
from src.dados_comuns.fixtures.factories.dados_comuns_factories import (
    LogSolicitacoesUsuarioFactory,
)
from src.dados_comuns.fluxo_status import DietaEspecialWorkflow
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.dieta_especial.fixtures.factories.dieta_especial_base_factory import (
    SolicitacaoDietaEspecialFactory,
)
from src.dieta_especial.solicitacao_dieta_especial.models import (
    SolicitacaoDietaEspecial,
)
from src.paineis_consolidados.models import SolicitacoesTerceirizada

pytestmark = pytest.mark.django_db

# A view calcula a vigência com o NOW() do banco, que não é afetado pelo freezegun.
PERIODO_VIGENTE = (datetime.date(2000, 1, 1), datetime.date(2999, 12, 31))
PERIODO_FUTURO = (datetime.date(2999, 1, 1), datetime.date(2999, 12, 31))
PERIODO_ENCERRADO = (datetime.date(2000, 1, 1), datetime.date(2000, 1, 31))

AUTORIZADO = (
    DietaEspecialWorkflow.CODAE_AUTORIZADO,
    LogSolicitacoesUsuario.CODAE_AUTORIZOU_ALTERACAO_UE_DIETA_ESPECIAL,
)
TERMINADO = (
    DietaEspecialWorkflow.TERMINADA_AUTOMATICAMENTE_SISTEMA,
    LogSolicitacoesUsuario.TERMINADA_AUTOMATICAMENTE_SISTEMA,
)

CARD_AGUARDANDO_VIGENCIA = pytest.param(
    "get_aguardando_vigencia_dieta_especial",
    PERIODO_FUTURO,
    AUTORIZADO,
    False,
    id="aguardando-vigencia",
)
CARDS_EMPRESA_DE_ORIGEM = [
    pytest.param(
        "get_autorizadas_temporariamente_dieta_especial",
        PERIODO_VIGENTE,
        AUTORIZADO,
        True,
        id="autorizadas-temporariamente",
    ),
    pytest.param(
        "get_autorizados_dieta_especial",
        PERIODO_VIGENTE,
        AUTORIZADO,
        True,
        id="autorizadas",
    ),
    pytest.param(
        "get_cancelados_dieta_especial",
        PERIODO_ENCERRADO,
        TERMINADO,
        False,
        id="canceladas",
    ),
]


@pytest.fixture
def escola_origem():
    return EscolaFactory.create()


@pytest.fixture
def escola_destino():
    return EscolaFactory.create()


def cria_dieta(escola_origem, escola_destino, periodo, situacao, ativo, **kwargs):
    status, status_evento = situacao
    data_inicio, data_termino = periodo
    dieta = SolicitacaoDietaEspecialFactory.create(
        rastro_escola=escola_origem,
        rastro_lote=escola_origem.lote,
        rastro_terceirizada=escola_origem.lote.terceirizada,
        escola_destino=escola_destino,
        data_inicio=data_inicio,
        data_termino=data_termino,
        status=status,
        ativo=ativo,
        **kwargs,
    )
    LogSolicitacoesUsuarioFactory.create(
        uuid_original=dieta.uuid, status_evento=status_evento
    )
    return dieta


def cria_dieta_original(escola, ativo):
    return cria_dieta(
        escola,
        escola,
        (datetime.date(2000, 1, 1), None),
        (
            DietaEspecialWorkflow.CODAE_AUTORIZADO,
            LogSolicitacoesUsuario.CODAE_AUTORIZOU,
        ),
        ativo=ativo,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
    )


def uuids_no_card(card, escola):
    consulta = getattr(SolicitacoesTerceirizada, card)
    dietas = consulta(terceirizada_uuid=escola.lote.terceirizada.uuid)
    return set(dietas.values_list("uuid", flat=True))


@pytest.mark.parametrize("card, periodo, situacao, ativo", [CARD_AGUARDANDO_VIGENCIA])
def test_alteracao_ue_aparece_apenas_para_empresa_da_escola_de_destino(
    escola_origem, escola_destino, card, periodo, situacao, ativo
):
    alteracao = cria_dieta(
        escola_origem,
        escola_destino,
        periodo,
        situacao,
        ativo,
        tipo_solicitacao=SolicitacaoDietaEspecial.ALTERACAO_UE,
        dieta_alterada=cria_dieta_original(escola_origem, ativo=False),
    )

    assert uuids_no_card(card, escola_destino) == {alteracao.uuid}
    assert alteracao.uuid not in uuids_no_card(card, escola_origem)


@pytest.mark.parametrize("card, periodo, situacao, ativo", CARDS_EMPRESA_DE_ORIGEM)
def test_alteracao_ue_nos_demais_cards_segue_a_empresa_de_origem(
    escola_origem, escola_destino, card, periodo, situacao, ativo
):
    alteracao = cria_dieta(
        escola_origem,
        escola_destino,
        periodo,
        situacao,
        ativo,
        tipo_solicitacao=SolicitacaoDietaEspecial.ALTERACAO_UE,
        dieta_alterada=cria_dieta_original(escola_origem, ativo=False),
    )

    assert uuids_no_card(card, escola_origem) == {alteracao.uuid}
    assert uuids_no_card(card, escola_destino) == set()


@pytest.mark.parametrize(
    "card, periodo, situacao, ativo",
    [CARD_AGUARDANDO_VIGENCIA, *CARDS_EMPRESA_DE_ORIGEM],
)
def test_alteracao_ue_aparece_uma_vez_quando_empresa_atende_origem_e_destino(
    escola_origem, card, periodo, situacao, ativo
):
    lote_destino = LoteFactory.create(terceirizada=escola_origem.lote.terceirizada)
    alteracao = cria_dieta(
        escola_origem,
        EscolaFactory.create(lote=lote_destino),
        periodo,
        situacao,
        ativo,
        tipo_solicitacao=SolicitacaoDietaEspecial.ALTERACAO_UE,
        dieta_alterada=cria_dieta_original(escola_origem, ativo=False),
    )

    consulta = getattr(SolicitacoesTerceirizada, card)
    dietas = consulta(terceirizada_uuid=escola_origem.lote.terceirizada.uuid)

    assert dietas.filter(uuid=alteracao.uuid).count() == 1


def test_alteracao_ue_para_escola_parceira_nao_aparece_para_nenhuma_empresa(
    escola_origem,
):
    parceira = EscolaFactory.create(
        tipo_gestao=TipoGestaoFactory.create(nome="PARCEIRA")
    )
    cria_dieta(
        escola_origem,
        parceira,
        PERIODO_FUTURO,
        AUTORIZADO,
        ativo=False,
        tipo_solicitacao=SolicitacaoDietaEspecial.ALTERACAO_UE,
        dieta_alterada=cria_dieta_original(escola_origem, ativo=False),
    )

    card = "get_aguardando_vigencia_dieta_especial"
    assert uuids_no_card(card, parceira) == set()
    assert uuids_no_card(card, escola_origem) == set()


def test_dieta_original_continua_visivel_para_empresa_de_origem(
    escola_origem, escola_destino
):
    original = cria_dieta_original(escola_origem, ativo=False)
    cria_dieta(
        escola_origem,
        escola_destino,
        PERIODO_VIGENTE,
        AUTORIZADO,
        ativo=True,
        tipo_solicitacao=SolicitacaoDietaEspecial.ALTERACAO_UE,
        dieta_alterada=original,
    )

    card = "get_inativas_temporariamente_dieta_especial"
    assert uuids_no_card(card, escola_origem) == {original.uuid}
    assert uuids_no_card(card, escola_destino) == set()


def test_dieta_comum_segue_a_empresa_do_rastro(escola_origem, escola_destino):
    dieta = cria_dieta_original(escola_origem, ativo=True)

    card = "get_autorizados_dieta_especial"
    assert uuids_no_card(card, escola_origem) == {dieta.uuid}
    assert uuids_no_card(card, escola_destino) == set()
