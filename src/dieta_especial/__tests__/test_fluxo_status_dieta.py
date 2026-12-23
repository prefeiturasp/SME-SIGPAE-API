from unittest.mock import patch

import pytest
from model_bakery import baker

from src.core.fixtures.factories.escola_factory import (
    EscolaFactory,
    PeriodoEscolarFactory,
    TipoGestaoFactory,
)
from src.dados_comuns.__tests__.conftest import user_diretor_escola
from src.dados_comuns.fixtures.factories.dados_comuns_factories import ContatoFactory
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.dieta_especial.fixtures.factories.dieta_especial_base_factory import (
    SolicitacaoDietaEspecialFactory,
)
from src.dieta_especial.solicitacao_dieta_especial.models import (
    SolicitacaoDietaEspecial,
)

pytestmark = pytest.mark.django_db


def test_salvar_rastro_solicitacao_atualiza_periodo_escolar_da_dieta(
    solicitacao_dieta_especial_a_autorizar,
):
    solicitacao = solicitacao_dieta_especial_a_autorizar
    novo_periodo = PeriodoEscolarFactory.create(nome="NOITE")
    solicitacao.aluno.periodo_escolar = novo_periodo
    solicitacao.aluno.save(update_fields=["periodo_escolar"])
    SolicitacaoDietaEspecial.objects.filter(pk=solicitacao.pk).update(
        rastro_periodo_escolar=None
    )
    solicitacao.refresh_from_db()
    assert solicitacao.rastro_periodo_escolar is None

    solicitacao._salva_rastro_solicitacao()

    solicitacao.refresh_from_db()
    assert solicitacao.rastro_periodo_escolar_id == novo_periodo.id


def test_inicio_fluxo_alteracao_ue_usa_status_correto(
    solicitacao_dieta_especial_aprovada_alteracao_ue,
    usuario_admin,
):
    """Testa se a transição inicia_fluxo usa o status INICIO_FLUXO_ALTERACAO_UE_DIETA_ESPECIAL para alteração UE."""
    usuario = usuario_admin

    solicitacao = solicitacao_dieta_especial_aprovada_alteracao_ue
    solicitacao._inicia_fluxo_hook(user=usuario)

    log = LogSolicitacoesUsuario.objects.get(uuid_original=solicitacao.uuid)
    assert (
        log.status_evento
        == LogSolicitacoesUsuario.INICIO_FLUXO_ALTERACAO_UE_DIETA_ESPECIAL
    )


def test_codae_autorizou_alteracao_ue_usa_status_normal(
    solicitacao_dieta_especial_aprovada_alteracao_ue,
    usuario_admin,
):
    """Testa se a transição codae_autorizou usa INICIO_FLUXO para alteração UE."""

    usuario = usuario_admin

    solicitacao = solicitacao_dieta_especial_aprovada_alteracao_ue
    solicitacao._codae_autoriza_hook(user=usuario)

    log = LogSolicitacoesUsuario.objects.get(uuid_original=solicitacao.uuid)
    assert (
        log.status_evento
        == LogSolicitacoesUsuario.CODAE_AUTORIZOU_ALTERACAO_UE_DIETA_ESPECIAL
    )


def test_inicio_fluxo_comum_usa_status_normal(
    solicitacao_dieta_especial_a_autorizar,
):
    """Testa se a transição inicia_fluxo usa INICIO_FLUXO para solicitação comum."""
    solicitacao = solicitacao_dieta_especial_a_autorizar

    log = LogSolicitacoesUsuario.objects.get(uuid_original=solicitacao.uuid)
    assert log.status_evento == LogSolicitacoesUsuario.INICIO_FLUXO

    solicitacao._codae_autoriza_hook(user=solicitacao.criado_por)

    logs = LogSolicitacoesUsuario.objects.filter(uuid_original=solicitacao.uuid)
    print(logs)
    assert logs[0].status_evento == LogSolicitacoesUsuario.CODAE_AUTORIZOU


def test_inicia_fluxo_hook_nao_duplica_log(
    solicitacao_medicao_inicial,
    usuario_admin,
):
    usuario = usuario_admin

    solicitacao_medicao_inicial._inicia_fluxo_hook(user=usuario)
    solicitacao_medicao_inicial._inicia_fluxo_hook(user=usuario)

    logs = LogSolicitacoesUsuario.objects.filter(
        uuid_original=solicitacao_medicao_inicial.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
    )

    assert logs.count() == 1


EMAIL_EMPRESA_ORIGEM = "empresa.origem@teste.com"
EMAIL_EMPRESA_DESTINO = "empresa.destino@teste.com"
EMAIL_ESCOLA_ORIGEM = "escola.origem@teste.com"
EMAIL_ESCOLA_DESTINO = "escola.destino@teste.com"


def _cria_escola_com_emails(email_escola, email_empresa, modulo, **kwargs):
    escola = EscolaFactory.create(
        contato=ContatoFactory.create(email=email_escola), **kwargs
    )
    baker.make(
        "EmailTerceirizadaPorModulo",
        email=email_empresa,
        terceirizada=escola.lote.terceirizada,
        modulo=modulo,
    )
    return escola


@pytest.fixture
def modulo_dieta_especial():
    return baker.make("terceirizada.Modulo", nome="Dieta Especial")


@pytest.fixture
def alteracao_ue_entre_empresas(modulo_dieta_especial):
    origem = _cria_escola_com_emails(
        EMAIL_ESCOLA_ORIGEM, EMAIL_EMPRESA_ORIGEM, modulo_dieta_especial
    )
    destino = _cria_escola_com_emails(
        EMAIL_ESCOLA_DESTINO, EMAIL_EMPRESA_DESTINO, modulo_dieta_especial
    )
    return SolicitacaoDietaEspecialFactory.create(
        tipo_solicitacao="ALTERACAO_UE",
        rastro_escola=origem,
        rastro_terceirizada=origem.lote.terceirizada,
        escola_destino=destino,
    )


@pytest.mark.parametrize(
    "partes_interessadas, email_escola",
    [
        ("_partes_interessadas_codae_autoriza", EMAIL_ESCOLA_DESTINO),
        ("_partes_interessadas_codae_cancela", EMAIL_ESCOLA_DESTINO),
        ("_partes_interessadas_termino", EMAIL_ESCOLA_ORIGEM),
    ],
)
def test_emails_alteracao_ue_usam_empresa_da_escola_de_destino(
    alteracao_ue_entre_empresas, partes_interessadas, email_escola
):
    emails = getattr(alteracao_ue_entre_empresas, partes_interessadas)

    assert sorted(emails) == sorted([email_escola, EMAIL_EMPRESA_DESTINO])


@pytest.mark.parametrize(
    "partes_interessadas, email_escola",
    [
        ("_partes_interessadas_codae_autoriza", EMAIL_ESCOLA_DESTINO),
        ("_partes_interessadas_codae_cancela", EMAIL_ESCOLA_DESTINO),
        ("_partes_interessadas_termino", EMAIL_ESCOLA_ORIGEM),
    ],
)
@pytest.mark.parametrize("sem_empresa", ["parceira", "sem_lote"])
def test_emails_alteracao_ue_destino_sem_empresa_avisam_somente_a_escola(
    alteracao_ue_entre_empresas, sem_empresa, partes_interessadas, email_escola
):
    destino = alteracao_ue_entre_empresas.escola_destino
    if sem_empresa == "parceira":
        destino.tipo_gestao = TipoGestaoFactory.create(nome="PARCEIRA")
    else:
        destino.lote = None

    assert alteracao_ue_entre_empresas.terceirizada_atendimento is None
    assert getattr(alteracao_ue_entre_empresas, partes_interessadas) == [email_escola]


def test_emails_dieta_comum_usam_empresa_do_rastro(alteracao_ue_entre_empresas):
    dieta = alteracao_ue_entre_empresas
    dieta.tipo_solicitacao = "COMUM"

    assert dieta.terceirizada_atendimento == dieta.rastro_terceirizada
    assert EMAIL_EMPRESA_ORIGEM in dieta._partes_interessadas_codae_cancela
    assert EMAIL_EMPRESA_ORIGEM in dieta._partes_interessadas_termino


@patch(
    "src.dados_comuns.fluxo_status.FluxoDietaEspecialPartindoDaEscola._envia_email_autorizar"
)
def test_autorizar_alteracao_ue_envia_alerta_para_empresa_de_destino(
    mock_envia_email, alteracao_ue_entre_empresas, usuario_admin
):
    alteracao_ue_entre_empresas._codae_autoriza_hook(user=usuario_admin)

    mock_envia_email.assert_called_once()
    destinatarios = mock_envia_email.call_args.args[3]
    assert EMAIL_EMPRESA_DESTINO in destinatarios
    assert EMAIL_EMPRESA_ORIGEM not in destinatarios
