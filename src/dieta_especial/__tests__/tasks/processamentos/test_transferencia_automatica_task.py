import datetime

import pytest
from django.utils import timezone

from src.core.fixtures.factories.escola_factory import (
    AlunoFactory,
    DiretoriaRegionalFactory,
    EscolaFactory,
    LoteFactory,
    TipoUnidadeEscolarFactory,
)
from src.dados_comuns.constants import TIPOS_GESTAO, TIPOS_UNIDADE_ESCOLAR
from src.dados_comuns.fluxo_status import DietaEspecialWorkflow
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.dieta_especial.fixtures.factories.dieta_especial_base_factory import (
    SolicitacaoDietaEspecialFactory,
)
from src.dieta_especial.solicitacao_dieta_especial.models import (
    SolicitacaoDietaEspecial,
)
from src.dieta_especial.tasks.utils.processamentos import (
    cancela_dietas_ativas_automaticamente,
    inicia_dietas_temporarias,
    termina_dietas_especiais,
)
from src.perfil.fixtures.factories.perfil_base_factories import UsuarioFactory
from src.terceirizada.fixtures.factories.terceirizada_factory import EmpresaFactory

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def mock_envio_email(monkeypatch):
    monkeypatch.setattr(
        "src.dieta_especial.tasks.utils.processamentos."
        "_enviar_email_para_adm_terceirizada_e_escola",
        lambda *args, **kwargs: None,
    )


def cria_escola(nome, tipo_unidade):
    dre = DiretoriaRegionalFactory.create(nome=f"DRE {nome}")
    terceirizada = EmpresaFactory.create(nome_fantasia=f"Empresa {nome}")
    lote = LoteFactory.create(
        nome=f"Lote {nome}",
        diretoria_regional=dre,
        terceirizada=terceirizada,
    )
    return EscolaFactory.create(
        nome=nome,
        tipo_unidade=TipoUnidadeEscolarFactory.create(iniciais=tipo_unidade),
        tipo_gestao__nome=TIPOS_GESTAO.TERC_TOTAL.value,
        lote=lote,
        diretoria_regional=dre,
    )


def cria_dieta_autorizada(aluno, escola_origem, usuario):
    dieta = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        rastro_dre=escola_origem.diretoria_regional,
        rastro_lote=escola_origem.lote,
        rastro_terceirizada=escola_origem.lote.terceirizada,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
    )
    log = LogSolicitacoesUsuario.objects.create(
        descricao=str(dieta),
        status_evento=LogSolicitacoesUsuario.CODAE_AUTORIZOU,
        solicitacao_tipo=LogSolicitacoesUsuario.DIETA_ESPECIAL,
        usuario=usuario,
        uuid_original=dieta.uuid,
        justificativa="",
    )
    LogSolicitacoesUsuario.objects.filter(pk=log.pk).update(
        criado_em=timezone.now() - datetime.timedelta(days=1)
    )
    return dieta


def test_task_duplica_dieta_antes_de_cancelar_quando_transferencia_permitida():
    UsuarioFactory.create(id=1, nome="System Admin")
    usuario = UsuarioFactory.create(id=9001)
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEBS DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value)
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta = cria_dieta_autorizada(aluno, escola_origem, usuario)

    cancela_dietas_ativas_automaticamente()

    dieta.refresh_from_db()
    assert dieta.status == DietaEspecialWorkflow.CANCELADO_ALUNO_MUDOU_ESCOLA
    assert dieta.ativo is True

    copia = SolicitacaoDietaEspecial.objects.get(dieta_origem=dieta)
    assert copia.id != dieta.id
    assert copia.aluno_id == aluno.id
    assert copia.status == DietaEspecialWorkflow.CODAE_AUTORIZADO
    assert copia.tipo_solicitacao == SolicitacaoDietaEspecial.COMUM
    assert copia.ativo is True
    assert copia.rastro_escola_id == escola_destino.id
    assert copia.escola_destino_id == escola_destino.id
    assert copia.rastro_dre_id == escola_destino.diretoria_regional_id
    assert copia.rastro_lote_id == escola_destino.lote_id
    assert copia.rastro_terceirizada_id == escola_destino.lote.terceirizada_id

    logs_copia = list(
        LogSolicitacoesUsuario.objects.filter(uuid_original=copia.uuid).order_by(
            "criado_em", "id"
        )
    )
    assert logs_copia[-1].status_evento == (
        LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE
    )
    assert logs_copia[-1].usuario_id == 1
    assert not LogSolicitacoesUsuario.objects.filter(
        uuid_original=copia.uuid,
        status_evento=LogSolicitacoesUsuario.CANCELADO_ALUNO_MUDOU_ESCOLA,
    ).exists()


def test_task_nao_duplica_quando_transferencia_nao_permitida():
    UsuarioFactory.create(id=1, nome="System Admin")
    usuario = UsuarioFactory.create(id=9001)
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEI DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEI.value)
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta = cria_dieta_autorizada(aluno, escola_origem, usuario)

    cancela_dietas_ativas_automaticamente()

    dieta.refresh_from_db()
    assert dieta.status == DietaEspecialWorkflow.CANCELADO_ALUNO_MUDOU_ESCOLA
    assert SolicitacaoDietaEspecial.objects.count() == 1
    assert not LogSolicitacoesUsuario.objects.filter(
        status_evento=LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE
    ).exists()


def test_task_nao_duplica_quando_direcao_inversa_nao_permitida():
    UsuarioFactory.create(id=1, nome="System Admin")
    usuario = UsuarioFactory.create(id=9001)
    escola_origem = cria_escola("EMEI ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEI.value)
    escola_destino = cria_escola("CEMEI DESTINO", TIPOS_UNIDADE_ESCOLAR.CEMEI.value)
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta = cria_dieta_autorizada(aluno, escola_origem, usuario)

    cancela_dietas_ativas_automaticamente()

    dieta.refresh_from_db()
    assert dieta.status == DietaEspecialWorkflow.CANCELADO_ALUNO_MUDOU_ESCOLA
    assert SolicitacaoDietaEspecial.objects.count() == 1


def test_task_processa_nova_transferencia_continuamente():
    UsuarioFactory.create(id=1, nome="System Admin")
    usuario = UsuarioFactory.create(id=9001)
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_intermediaria = cria_escola(
        "EMEBS INTERMEDIARIA", TIPOS_UNIDADE_ESCOLAR.EMEBS.value
    )
    escola_final = cria_escola("EMEF FINAL", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    aluno = AlunoFactory.create(escola=escola_intermediaria)
    dieta_origem = cria_dieta_autorizada(aluno, escola_origem, usuario)

    cancela_dietas_ativas_automaticamente()

    dieta_origem.refresh_from_db()
    assert dieta_origem.status == DietaEspecialWorkflow.CANCELADO_ALUNO_MUDOU_ESCOLA
    primeira_copia = SolicitacaoDietaEspecial.objects.get(dieta_origem=dieta_origem)
    assert primeira_copia.rastro_escola_id == escola_intermediaria.id

    aluno.escola = escola_final
    aluno.save()
    cancela_dietas_ativas_automaticamente()

    primeira_copia.refresh_from_db()
    assert primeira_copia.status == (DietaEspecialWorkflow.CANCELADO_ALUNO_MUDOU_ESCOLA)
    assert primeira_copia.dieta_origem_id == dieta_origem.id
    segunda_copia = SolicitacaoDietaEspecial.objects.get(
        dieta_origem=dieta_origem,
        rastro_escola=escola_final,
    )
    assert segunda_copia.aluno_id == aluno.id
    assert segunda_copia.rastro_escola_id == escola_final.id
    assert segunda_copia.escola_destino_id == escola_final.id
    assert segunda_copia.status == DietaEspecialWorkflow.CODAE_AUTORIZADO
    assert segunda_copia.dieta_origem_id == dieta_origem.id
    logs_segunda_copia = list(
        LogSolicitacoesUsuario.objects.filter(
            uuid_original=segunda_copia.uuid
        ).order_by("criado_em", "id")
    )
    logs_transferencia = [
        log
        for log in logs_segunda_copia
        if log.status_evento == LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE
    ]
    assert len(logs_transferencia) == 2
    assert logs_transferencia[0].criado_em < logs_transferencia[1].criado_em
    assert logs_transferencia[1].usuario_id == 1
    assert SolicitacaoDietaEspecial.objects.count() == 3


def test_task_transfere_alteracao_ue_para_copia_e_fluxo_temporario(monkeypatch):
    usuario_sistema = UsuarioFactory.create(id=1, nome="System Admin")
    usuario = UsuarioFactory.create(id=9001)
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEBS DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value)
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta_original = cria_dieta_autorizada(aluno, escola_origem, usuario)
    dieta_alteracao = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        rastro_dre=escola_origem.diretoria_regional,
        rastro_lote=escola_origem.lote,
        rastro_terceirizada=escola_origem.lote.terceirizada,
        escola_destino=escola_origem,
        tipo_solicitacao=SolicitacaoDietaEspecial.ALTERACAO_UE,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        ativo=False,
        dieta_alterada=dieta_original,
        data_inicio=datetime.date.today(),
        data_termino=datetime.date.today() + datetime.timedelta(days=5),
    )

    cancela_dietas_ativas_automaticamente()

    dieta_original.refresh_from_db()
    dieta_alteracao.refresh_from_db()
    copia = SolicitacaoDietaEspecial.objects.get(dieta_origem=dieta_original)
    assert dieta_original.status == DietaEspecialWorkflow.CANCELADO_ALUNO_MUDOU_ESCOLA
    assert copia.status == DietaEspecialWorkflow.CODAE_AUTORIZADO
    assert copia.ativo is True
    assert dieta_alteracao.dieta_alterada_id == copia.id

    inicia_dietas_temporarias()
    copia.refresh_from_db()
    dieta_alteracao.refresh_from_db()
    assert copia.ativo is False
    assert dieta_alteracao.ativo is True

    dieta_alteracao.data_termino = datetime.date.today() - datetime.timedelta(days=1)
    dieta_alteracao.save()
    monkeypatch.setattr(
        SolicitacaoDietaEspecial, "_envia_email_termino", lambda self: None
    )
    termina_dietas_especiais(usuario_sistema)

    copia.refresh_from_db()
    dieta_alteracao.refresh_from_db()
    assert copia.ativo is True
    assert copia.status == DietaEspecialWorkflow.CODAE_AUTORIZADO
    assert dieta_alteracao.status == (
        DietaEspecialWorkflow.TERMINADA_AUTOMATICAMENTE_SISTEMA
    )
