import datetime
import uuid

import pytest
import xworkflows
from model_bakery import baker

from src.core.fixtures.factories.escola_factory import (
    AlunoFactory,
    PeriodoEscolarFactory,
)
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.dieta_especial.fixtures.factories.dieta_especial_base_factory import (
    SolicitacaoDietaEspecialFactory,
)
from src.dieta_especial.protocolo_padrao.models import (
    ProtocoloPadraoDietaEspecial,
)

pytestmark = pytest.mark.django_db


def test_solicitacao_dieta_especial_preenche_rastro_periodo_escolar_ao_criar():
    periodo = PeriodoEscolarFactory.create(nome="TARDE")
    aluno = AlunoFactory.create(periodo_escolar=periodo)

    solicitacao = SolicitacaoDietaEspecialFactory.create(aluno=aluno)

    assert solicitacao.rastro_periodo_escolar_id == periodo.id


def test_solicitacao_dieta_especial_nao_preenche_rastro_periodo_sem_periodo_do_aluno():
    aluno = AlunoFactory.create(periodo_escolar=None)

    solicitacao = SolicitacaoDietaEspecialFactory.create(aluno=aluno)

    assert solicitacao.rastro_periodo_escolar is None


def test_solicitacao_dieta_especial_preserva_rastro_periodo_escolar_informado():
    periodo_aluno = PeriodoEscolarFactory.create(nome="MANHA")
    periodo_dieta = PeriodoEscolarFactory.create(nome="TARDE")
    aluno = AlunoFactory.create(periodo_escolar=periodo_aluno)

    solicitacao = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_periodo_escolar=periodo_dieta,
    )

    assert solicitacao.rastro_periodo_escolar_id == periodo_dieta.id


def _criar_log_atualizacao_protocolo(solicitacao, usuario, data):
    log = baker.make(
        LogSolicitacoesUsuario,
        status_evento=LogSolicitacoesUsuario.CODAE_ATUALIZOU_PROTOCOLO,
        uuid_original=solicitacao.uuid,
        usuario=usuario,
    )
    log.criado_em = data
    log.save()
    return log


def test_solicitacao_dieta_especial_obj(solicitacao_dieta_especial):
    assert solicitacao_dieta_especial.__str__() == "123456: Roberto Alves da Silva"
    assert solicitacao_dieta_especial.escola == solicitacao_dieta_especial.rastro_escola


def test_data_ultima_atualizacao_protocolo_sem_atualizacao(
    solicitacao_dieta_especial_autorizada,
):
    assert (
        solicitacao_dieta_especial_autorizada.data_ultima_atualizacao_protocolo is None
    )


def test_data_ultima_atualizacao_protocolo(
    solicitacao_dieta_especial_autorizada, usuario_admin
):
    _criar_log_atualizacao_protocolo(
        solicitacao_dieta_especial_autorizada,
        usuario_admin,
        datetime.date(2026, 5, 15),
    )

    assert (
        solicitacao_dieta_especial_autorizada.data_ultima_atualizacao_protocolo
        == "15/05/2026"
    )


def test_data_ultima_atualizacao_protocolo_retorna_a_mais_recente(
    solicitacao_dieta_especial_autorizada, usuario_admin
):
    _criar_log_atualizacao_protocolo(
        solicitacao_dieta_especial_autorizada,
        usuario_admin,
        datetime.date(2026, 5, 15),
    )
    _criar_log_atualizacao_protocolo(
        solicitacao_dieta_especial_autorizada,
        usuario_admin,
        datetime.date(2026, 11, 20),
    )

    assert (
        solicitacao_dieta_especial_autorizada.data_ultima_atualizacao_protocolo
        == "20/11/2026"
    )


def test_data_ultima_atualizacao_protocolo_ignora_logs_de_outras_solicitacoes(
    solicitacao_dieta_especial_autorizada, usuario_admin
):
    log = baker.make(
        LogSolicitacoesUsuario,
        status_evento=LogSolicitacoesUsuario.CODAE_ATUALIZOU_PROTOCOLO,
        uuid_original=uuid.uuid4(),
        usuario=usuario_admin,
    )
    log.criado_em = datetime.date(2026, 11, 20)
    log.save()

    assert (
        solicitacao_dieta_especial_autorizada.data_ultima_atualizacao_protocolo is None
    )


def test_termina_dieta_especial_erro_status_invalido(
    solicitacoes_dieta_especial_nao_autorizadas_e_nao_ativas, usuario_admin
):
    for solicitacao in solicitacoes_dieta_especial_nao_autorizadas_e_nao_ativas:
        try:
            solicitacao.termina(usuario_admin)
        except xworkflows.InvalidTransitionError as e:
            assert str(e) == "Só é permitido terminar dietas autorizadas e ativas"


def test_termina_dieta_especial_erro_ativas_sem_dt_termino(
    solicitacao_dieta_especial_autorizada_ativa, usuario_admin
):
    try:
        solicitacao_dieta_especial_autorizada_ativa.termina(usuario_admin)
    except xworkflows.InvalidTransitionError as e:
        assert str(e) == "Não pode terminar uma dieta sem data de término"


def test_termina_dieta_especial_erro_dt_termino_posterior_hoje(
    solicitacoes_dieta_especial_dt_termino_hoje_ou_posterior, usuario_admin
):
    for solicitacao in solicitacoes_dieta_especial_dt_termino_hoje_ou_posterior:
        try:
            solicitacao.termina(usuario_admin)
        except xworkflows.InvalidTransitionError as e:
            assert str(e) == "Não pode terminar uma dieta antes da data"


def test_termina_dieta_especial_erro_dieta_inativa(
    solicitacoes_dieta_especial_dt_termino_ontem_inativas, usuario_admin
):
    for solicitacao in solicitacoes_dieta_especial_dt_termino_ontem_inativas:
        try:
            solicitacao.termina(usuario_admin)
        except xworkflows.InvalidTransitionError as e:
            assert str(e) == "Só é permitido terminar dietas autorizadas e ativas"


def test_termina_dieta_especial(
    solicitacoes_dieta_especial_dt_termino_ontem_ativas, usuario_admin
):
    for solicitacao in solicitacoes_dieta_especial_dt_termino_ontem_ativas:
        solicitacao.termina(usuario_admin)
        ultimo_log = solicitacao.logs.last()
        assert ultimo_log.usuario_id == usuario_admin.id
        assert (
            ultimo_log.justificativa
            == "Atingiu data limite e foi terminada automaticamente"
        )


def test_solicitacao_dieta_especial_transicao_cancelar_automaticamente(
    solicitacao_dieta_especial_autorizada, usuario_admin
):
    solicitacao_dieta_especial_autorizada.cancelar_aluno_mudou_escola(
        user=usuario_admin
    )
    ultimo_log = solicitacao_dieta_especial_autorizada.logs.last()
    assert ultimo_log.usuario_id == usuario_admin.id
    assert (
        ultimo_log.status_evento == LogSolicitacoesUsuario.CANCELADO_ALUNO_MUDOU_ESCOLA
    )


def test_solicitacao_dieta_especial_transicao_cancelar_fora_da_rede(
    solicitacao_dieta_especial_autorizada, usuario_admin
):
    solicitacao_dieta_especial_autorizada.cancelar_aluno_nao_pertence_rede(
        user=usuario_admin
    )
    ultimo_log = solicitacao_dieta_especial_autorizada.logs.last()
    assert ultimo_log.usuario_id == usuario_admin.id
    assert (
        ultimo_log.status_evento
        == LogSolicitacoesUsuario.CANCELADO_ALUNO_NAO_PERTENCE_REDE
    )


def test_instance_model_protocolo_padrao(protocolo_padrao_dieta_especial):
    assert isinstance(protocolo_padrao_dieta_especial, ProtocoloPadraoDietaEspecial)
    assert protocolo_padrao_dieta_especial.nome_protocolo
    assert protocolo_padrao_dieta_especial.status


def test_srt_model(protocolo_padrao_dieta_especial):
    assert protocolo_padrao_dieta_especial.__str__() == "ALERGIA A AVEIA"


def test_meta_modelo(protocolo_padrao_dieta_especial):
    assert (
        protocolo_padrao_dieta_especial._meta.verbose_name
        == "Protocolo padrão de dieta especial"
    )
    assert (
        protocolo_padrao_dieta_especial._meta.verbose_name_plural
        == "Protocolos padrões de dieta especial"
    )
