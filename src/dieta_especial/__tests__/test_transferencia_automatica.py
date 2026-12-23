import datetime
from unittest.mock import PropertyMock, patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from src.core.fixtures.factories.escola_factory import (
    AlunoFactory,
    DiretoriaRegionalFactory,
    EscolaFactory,
    LoteFactory,
    PeriodoEscolarFactory,
    TipoUnidadeEscolarFactory,
)
from src.core.models import Aluno
from src.dados_comuns.constants import TIPOS_GESTAO, TIPOS_UNIDADE_ESCOLAR
from src.dados_comuns.fluxo_status import DietaEspecialWorkflow
from src.dados_comuns.models import (
    AnexoLogSolicitacoesUsuario,
    LogSolicitacoesUsuario,
)
from src.dieta_especial.fixtures.factories.dieta_especial_base_factory import (
    AlergiaIntoleranciaFactory,
    AlimentoFactory,
    ClassificacaoDietaFactory,
    SolicitacaoDietaEspecialFactory,
    SubstituicaoAlimentoFactory,
)
from src.dieta_especial.protocolo_padrao.models import SubstituicaoAlimento
from src.dieta_especial.solicitacao_dieta_especial.api.serializers import (
    SolicitacaoDietaEspecialSerializer,
)
from src.dieta_especial.solicitacao_dieta_especial.models import (
    Anexo,
    SolicitacaoDietaEspecial,
)
from src.dieta_especial.tasks.utils.transferencia_automatica import (
    deve_duplicar_dieta_especial,
    duplicar_dieta_especial,
    transferencia_permitida,
)
from src.perfil.fixtures.factories.perfil_base_factories import UsuarioFactory
from src.produto.fixtures.factories.produto_factory import ProdutoFactory
from src.relatorios.relatorios import (
    relatorio_dieta_especial_conteudo,
    relatorio_dieta_especial_protocolo,
)
from src.terceirizada.fixtures.factories.terceirizada_factory import EmpresaFactory

pytestmark = pytest.mark.django_db


def cria_escola(nome, tipo_unidade, tipo_gestao=TIPOS_GESTAO.TERC_TOTAL.value):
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
        tipo_gestao__nome=tipo_gestao,
        lote=lote,
        diretoria_regional=dre,
    )


def cria_log(dieta, usuario, status_evento, criado_em=None, justificativa=""):
    log = LogSolicitacoesUsuario.objects.create(
        descricao=str(dieta),
        status_evento=status_evento,
        solicitacao_tipo=LogSolicitacoesUsuario.DIETA_ESPECIAL,
        usuario=usuario,
        uuid_original=dieta.uuid,
        justificativa=justificativa,
    )
    if criado_em:
        LogSolicitacoesUsuario.objects.filter(pk=log.pk).update(criado_em=criado_em)
        log.refresh_from_db()
    return log


@pytest.mark.parametrize(
    "origem,destino,esperado",
    [
        ("CEI DIRET", "CEI DIRET", True),
        ("CEI DIRET", "CEU CEI", True),
        ("CEI DIRET", "CCI/CIPS", True),
        ("CEU CEI", "CEI DIRET", True),
        ("CCI/CIPS", "CEU CEI", True),
        ("CEI DIRET", "EMEI", False),
        ("EMEI", "EMEI", True),
        ("EMEI", "CEU EMEI", True),
        ("EMEI", "EMEI P FOM", True),
        ("EMEI", "EMEI PFOM", True),
        ("EMEI", "EMEF", True),
        ("EMEI", "CEU EMEF", True),
        ("EMEI", "EMEFM", True),
        ("EMEI", "EMEBS", True),
        ("EMEI", "EMEF P FOM", True),
        ("EMEI", "EMEF PFOM", True),
        ("CEU EMEI", "CEU EMEF", True),
        ("EMEI P FOM", "EMEF", True),
        ("EMEF", "EMEF", True),
        ("EMEF", "CEU EMEF", True),
        ("EMEF", "EMEFM", True),
        ("EMEF", "EMEBS", True),
        ("EMEF", "EMEF P FOM", True),
        ("EMEF", "EMEF PFOM", True),
        ("EMEF", "EMEI", False),
        ("EMEF", "CEU EMEI", False),
        ("CEU EMEF", "CEU EMEI", False),
        ("EMEF PFOM", "EMEBS", True),
        ("EMEI", "CEMEI", False),
        ("CEMEI", "EMEI", False),
        ("CEU CEMEI", "EMEF", False),
        ("CEI DIRET", "CEMEI", False),
        ("CIEJA", "EMEF", False),
    ],
)
def test_transferencia_permitida(origem, destino, esperado):
    assert transferencia_permitida(origem, destino) is esperado


def test_transferencia_permitida_tipos_ausentes():
    assert transferencia_permitida(None, "EMEF") is False
    assert transferencia_permitida("EMEF", None) is False


def test_evento_log_transferida_automaticamente():
    assert hasattr(LogSolicitacoesUsuario, "TRANSFERIDA_AUTOMATICAMENTE")
    assert (
        dict(LogSolicitacoesUsuario.STATUS_POSSIVEIS)[
            LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE
        ]
        == "Transferida automaticamente"
    )


def test_deve_duplicar_dieta_especial_quando_transferencia_compativel():
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEBS DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value)
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
    )

    assert deve_duplicar_dieta_especial(dieta, aluno) is True


@pytest.mark.parametrize(
    "status,tipo,escola_aluno",
    [
        (
            DietaEspecialWorkflow.CODAE_A_AUTORIZAR,
            SolicitacaoDietaEspecial.COMUM,
            "destino",
        ),
        (
            DietaEspecialWorkflow.CODAE_AUTORIZADO,
            SolicitacaoDietaEspecial.ALTERACAO_UE,
            "destino",
        ),
        (DietaEspecialWorkflow.CODAE_AUTORIZADO, SolicitacaoDietaEspecial.COMUM, None),
        (
            DietaEspecialWorkflow.CODAE_AUTORIZADO,
            SolicitacaoDietaEspecial.COMUM,
            "origem",
        ),
    ],
)
def test_deve_duplicar_dieta_especial_criterios_invalidos(status, tipo, escola_aluno):
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEBS DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value)
    aluno = AlunoFactory.create(
        escola={
            "origem": escola_origem,
            "destino": escola_destino,
            None: None,
        }[escola_aluno]
    )
    dieta = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=status,
        tipo_solicitacao=tipo,
        ativo=True,
    )

    assert deve_duplicar_dieta_especial(dieta, aluno) is False


def test_deve_duplicar_dieta_especial_direcao_nao_permitida():
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEI DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEI.value)
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
    )

    assert deve_duplicar_dieta_especial(dieta, aluno) is False


def test_deve_duplicar_dieta_especial_quando_ja_existe_copia():
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEBS DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value)
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
    )
    SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_destino,
        escola_destino=escola_destino,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
    )

    assert deve_duplicar_dieta_especial(dieta, aluno) is False


def test_duplicar_dieta_especial_copia_tudo_e_registra_transferencia():
    usuario_sistema = UsuarioFactory.create(id=1, nome="System Admin")
    usuario_escola = UsuarioFactory.create(id=9001, nome="Usuario Escola")
    usuario_nutricionista = UsuarioFactory.create(id=9002, nome="Nutricionista CODAE")

    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEBS DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value)
    aluno = AlunoFactory.create(escola=escola_destino)

    dieta_original = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        rastro_dre=escola_origem.diretoria_regional,
        rastro_lote=escola_origem.lote,
        rastro_terceirizada=escola_origem.lote.terceirizada,
        escola_destino=escola_origem,
        classificacao=ClassificacaoDietaFactory.create(nome="Tipo A"),
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
        nome_protocolo="PROTOCOLO TESTE",
        observacoes="Observacoes teste",
        informacoes_adicionais="Informacoes teste",
        orientacoes_gerais="Orientacoes teste",
        caracteristicas_do_alimento="Caracteristicas teste",
        registro_funcional_nutricionista="123456",
        data_inicio=datetime.date(2026, 1, 1),
        data_termino=datetime.date(2026, 12, 31),
    )

    diagnostico_1 = AlergiaIntoleranciaFactory.create()
    diagnostico_2 = AlergiaIntoleranciaFactory.create()
    dieta_original.alergias_intolerancias.add(diagnostico_1, diagnostico_2)

    alimento_1 = AlimentoFactory.create(nome="PEIXE TESTE")
    alimento_2 = AlimentoFactory.create(nome="CARNE TESTE")
    produto_1 = ProdutoFactory.create(nome="PRODUTO TESTE")

    substituicao_alimentos = SubstituicaoAlimentoFactory.create(
        solicitacao_dieta_especial=dieta_original,
        alimento=alimento_1,
        tipo="S",
    )
    substituicao_alimentos.alimentos_substitutos.add(alimento_2)

    substituicao_produto = SubstituicaoAlimentoFactory.create(
        solicitacao_dieta_especial=dieta_original,
        alimento=alimento_1,
        tipo="I",
    )
    substituicao_produto.substitutos.add(produto_1)

    Anexo.objects.create(
        solicitacao_dieta_especial=dieta_original,
        nome="laudo.pdf",
        arquivo=SimpleUploadedFile("laudo.pdf", b"conteudo"),
    )

    data_inicio_log = timezone.now() - datetime.timedelta(days=2)
    data_aprovacao_log = timezone.now() - datetime.timedelta(days=1)
    log_inicio = cria_log(
        dieta_original,
        usuario_escola,
        LogSolicitacoesUsuario.INICIO_FLUXO,
        criado_em=data_inicio_log,
    )
    AnexoLogSolicitacoesUsuario.objects.create(
        log=log_inicio,
        nome="anexo-log.pdf",
        arquivo=SimpleUploadedFile("anexo-log.pdf", b"conteudo log"),
    )
    log_aprovacao = cria_log(
        dieta_original,
        usuario_nutricionista,
        LogSolicitacoesUsuario.CODAE_AUTORIZOU,
        criado_em=data_aprovacao_log,
    )
    log_outro_evento = cria_log(
        dieta_original,
        usuario_nutricionista,
        LogSolicitacoesUsuario.CODAE_ATUALIZOU_PROTOCOLO,
        criado_em=timezone.now() - datetime.timedelta(hours=1),
    )

    nova_dieta = duplicar_dieta_especial(dieta_original, escola_destino)

    assert nova_dieta.id != dieta_original.id
    assert nova_dieta.uuid != dieta_original.uuid
    assert nova_dieta.aluno_id == dieta_original.aluno_id
    assert nova_dieta.status == DietaEspecialWorkflow.CODAE_AUTORIZADO
    assert nova_dieta.tipo_solicitacao == SolicitacaoDietaEspecial.COMUM
    assert nova_dieta.ativo is True
    assert nova_dieta.nome_protocolo == dieta_original.nome_protocolo
    assert nova_dieta.observacoes == dieta_original.observacoes
    assert nova_dieta.informacoes_adicionais == dieta_original.informacoes_adicionais
    assert nova_dieta.orientacoes_gerais == dieta_original.orientacoes_gerais
    assert (
        nova_dieta.caracteristicas_do_alimento
        == dieta_original.caracteristicas_do_alimento
    )
    assert nova_dieta.classificacao_id == dieta_original.classificacao_id
    assert nova_dieta.data_inicio == dieta_original.data_inicio
    assert nova_dieta.data_termino == dieta_original.data_termino
    assert nova_dieta.dieta_origem_id == dieta_original.id
    assert nova_dieta.rastro_escola_id == escola_destino.id
    assert nova_dieta.escola_destino_id == escola_destino.id
    assert nova_dieta.rastro_dre_id == escola_destino.diretoria_regional_id
    assert nova_dieta.rastro_lote_id == escola_destino.lote_id
    assert nova_dieta.rastro_terceirizada_id == escola_destino.lote.terceirizada_id

    assert set(nova_dieta.alergias_intolerancias.values_list("id", flat=True)) == {
        diagnostico_1.id,
        diagnostico_2.id,
    }

    assert Anexo.objects.filter(solicitacao_dieta_especial=nova_dieta).count() == 1
    assert Anexo.objects.get(solicitacao_dieta_especial=nova_dieta).nome == "laudo.pdf"

    substituicoes_nova = list(
        SubstituicaoAlimento.objects.filter(
            solicitacao_dieta_especial=nova_dieta
        ).order_by("id")
    )
    assert len(substituicoes_nova) == 2
    assert substituicoes_nova[0].alimento_id == alimento_1.id
    assert substituicoes_nova[0].tipo == "S"
    assert list(
        substituicoes_nova[0].alimentos_substitutos.values_list("id", flat=True)
    ) == [alimento_2.id]
    assert substituicoes_nova[1].alimento_id == alimento_1.id
    assert substituicoes_nova[1].tipo == "I"
    through_substitutos = SubstituicaoAlimento._meta.get_field(
        "substitutos"
    ).remote_field.through
    assert list(
        through_substitutos.objects.filter(
            substituicaoalimento=substituicoes_nova[1]
        ).values_list("produto_id", flat=True)
    ) == [produto_1.id]

    logs_nova = list(
        LogSolicitacoesUsuario.objects.filter(uuid_original=nova_dieta.uuid).order_by(
            "criado_em", "id"
        )
    )
    assert len(logs_nova) == 3
    assert logs_nova[0].status_evento == LogSolicitacoesUsuario.INICIO_FLUXO
    assert logs_nova[0].usuario_id == usuario_escola.id
    assert logs_nova[0].criado_em == log_inicio.criado_em
    assert AnexoLogSolicitacoesUsuario.objects.filter(log=logs_nova[0]).count() == 1
    assert logs_nova[1].status_evento == LogSolicitacoesUsuario.CODAE_AUTORIZOU
    assert logs_nova[1].usuario_id == usuario_nutricionista.id
    assert logs_nova[1].criado_em == log_aprovacao.criado_em
    assert (
        logs_nova[2].status_evento == LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE
    )
    assert logs_nova[2].usuario_id == usuario_sistema.id
    assert logs_nova[2].get_status_evento_display() == "Transferida automaticamente"
    assert not LogSolicitacoesUsuario.objects.filter(
        uuid_original=nova_dieta.uuid,
        status_evento=log_outro_evento.status_evento,
    ).exists()

    dieta_original.refresh_from_db()
    assert dieta_original.rastro_escola_id == escola_origem.id
    assert dieta_original.escola_destino_id == escola_origem.id
    assert dieta_original.dieta_origem_id is None
    assert dieta_original.status == DietaEspecialWorkflow.CODAE_AUTORIZADO


def test_duplicar_dieta_especial_em_retransferencia_mantem_origem_e_logs():
    UsuarioFactory.create(id=1, nome="System Admin")
    usuario_escola = UsuarioFactory.create(id=9001, nome="Usuario Escola")
    usuario_nutricionista = UsuarioFactory.create(id=9002, nome="Nutricionista CODAE")
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_intermediaria = cria_escola(
        "EMEBS INTERMEDIARIA", TIPOS_UNIDADE_ESCOLAR.EMEBS.value
    )
    escola_final = cria_escola("EMEF FINAL", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    aluno = AlunoFactory.create(escola=escola_intermediaria)
    dieta_origem = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
    )
    cria_log(
        dieta_origem,
        usuario_escola,
        LogSolicitacoesUsuario.INICIO_FLUXO,
        criado_em=timezone.now() - datetime.timedelta(days=3),
    )
    cria_log(
        dieta_origem,
        usuario_nutricionista,
        LogSolicitacoesUsuario.CODAE_AUTORIZOU,
        criado_em=timezone.now() - datetime.timedelta(days=2),
    )

    primeira_copia = duplicar_dieta_especial(dieta_origem, escola_intermediaria)
    assert primeira_copia.dieta_origem_id == dieta_origem.id
    log_transferencia_primeira = LogSolicitacoesUsuario.objects.get(
        uuid_original=primeira_copia.uuid,
        status_evento=LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE,
    )

    segunda_copia = duplicar_dieta_especial(primeira_copia, escola_final)

    assert segunda_copia.dieta_origem_id == dieta_origem.id
    logs_segunda = list(
        LogSolicitacoesUsuario.objects.filter(
            uuid_original=segunda_copia.uuid
        ).order_by("criado_em", "id")
    )
    assert [log.status_evento for log in logs_segunda] == [
        LogSolicitacoesUsuario.INICIO_FLUXO,
        LogSolicitacoesUsuario.CODAE_AUTORIZOU,
        LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE,
        LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE,
    ]
    assert logs_segunda[2].criado_em == log_transferencia_primeira.criado_em
    assert logs_segunda[2].usuario_id == log_transferencia_primeira.usuario_id
    assert logs_segunda[3].usuario_id == 1


def test_duplicar_dieta_especial_transfere_vinculo_alteracao_ue_para_copia():
    UsuarioFactory.create(id=1, nome="System Admin")
    escola_origem = cria_escola(
        "EMEF ORIGEM ALTERACAO", TIPOS_UNIDADE_ESCOLAR.EMEF.value
    )
    escola_destino = cria_escola(
        "EMEBS DESTINO ALTERACAO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value
    )
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta_origem = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
    )
    alteracao_futura = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.ALTERACAO_UE,
        ativo=False,
        dieta_alterada=dieta_origem,
    )
    alteracao_finalizada = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.TERMINADA_AUTOMATICAMENTE_SISTEMA,
        tipo_solicitacao=SolicitacaoDietaEspecial.ALTERACAO_UE,
        ativo=False,
        dieta_alterada=dieta_origem,
    )

    nova_dieta = duplicar_dieta_especial(dieta_origem, escola_destino)

    alteracao_futura.refresh_from_db()
    alteracao_finalizada.refresh_from_db()
    assert alteracao_futura.dieta_alterada_id == nova_dieta.id
    assert alteracao_finalizada.dieta_alterada_id == dieta_origem.id


def test_duplicar_dieta_especial_atualiza_rastro_periodo_escolar():
    UsuarioFactory.create(id=1, nome="System Admin")
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEBS DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value)
    periodo_antigo = PeriodoEscolarFactory.create(nome="MANHA")
    periodo_atual = PeriodoEscolarFactory.create(nome="TARDE")
    aluno = AlunoFactory.create(
        escola=escola_destino,
        periodo_escolar=periodo_atual,
    )
    dieta = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        rastro_periodo_escolar=periodo_antigo,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
    )

    nova_dieta = duplicar_dieta_especial(dieta, escola_destino)

    assert nova_dieta.rastro_periodo_escolar_id == periodo_atual.id
    dieta.refresh_from_db()
    assert dieta.rastro_periodo_escolar_id == periodo_antigo.id


def test_duplicar_dieta_especial_para_escola_parceira_limpa_lote_e_terceirizada():
    UsuarioFactory.create(id=1, nome="System Admin")
    escola_origem = cria_escola("EMEF ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola(
        "EMEBS PARCEIRA",
        TIPOS_UNIDADE_ESCOLAR.EMEBS.value,
        tipo_gestao=TIPOS_GESTAO.PARCEIRA.value,
    )
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
    )

    nova_dieta = duplicar_dieta_especial(dieta, escola_destino)

    assert nova_dieta.rastro_escola_id == escola_destino.id
    assert nova_dieta.escola_destino_id == escola_destino.id
    assert nova_dieta.rastro_dre_id == escola_destino.diretoria_regional_id
    assert nova_dieta.rastro_lote_id is None
    assert nova_dieta.rastro_terceirizada_id is None


def test_modelo_e_serializer_expoem_dados_da_dieta_de_origem():
    escola_origem = cria_escola("EMEF PERICLES", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    escola_destino = cria_escola("EMEBS DESTINO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value)
    aluno = AlunoFactory.create(escola=escola_destino)
    dieta_origem = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
    )
    dieta_nova = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_destino,
        escola_destino=escola_destino,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        dieta_origem=dieta_origem,
    )

    assert dieta_nova.numero_solicitacao_dieta_origem == dieta_origem.id_externo
    serializer = SolicitacaoDietaEspecialSerializer()
    assert serializer.get_nome_escola_dieta_origem(dieta_nova) == "EMEF PERICLES"
    assert "dieta_origem" in SolicitacaoDietaEspecialSerializer.Meta.fields
    assert (
        "numero_solicitacao_dieta_origem"
        in SolicitacaoDietaEspecialSerializer.Meta.fields
    )
    assert "nome_escola_dieta_origem" in SolicitacaoDietaEspecialSerializer.Meta.fields


def test_numero_solicitacao_dieta_origem_retorna_none_sem_origem():
    dieta = SolicitacaoDietaEspecialFactory.create()
    assert dieta.numero_solicitacao_dieta_origem is None
    assert (
        SolicitacaoDietaEspecialSerializer().get_nome_escola_dieta_origem(dieta) is None
    )


def test_pdf_protocolo_dieta_transferida_automaticamente():
    UsuarioFactory.create(id=1, nome="System Admin")
    usuario_aprovador = UsuarioFactory.create(id=9001)
    escola_origem = cria_escola(
        "EMEF PERICLES ORIGEM", TIPOS_UNIDADE_ESCOLAR.EMEF.value
    )
    escola_destino = cria_escola(
        "EMEBS DESTINO PROTOCOLO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value
    )
    aluno = AlunoFactory.create(
        escola=escola_destino,
        periodo_escolar=PeriodoEscolarFactory.create(nome="TARDE"),
    )
    dieta_origem = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
        classificacao=ClassificacaoDietaFactory.create(
            nome="Tipo B - PROTOCOLO TRANSFERIDO"
        ),
        nome_protocolo="PROTOCOLO TESTE PDF",
        orientacoes_gerais="Orientacao original do protocolo",
        data_inicio=datetime.date(2026, 1, 1),
        data_termino=datetime.date(2026, 12, 31),
    )
    cria_log(
        dieta_origem,
        usuario_aprovador,
        LogSolicitacoesUsuario.CODAE_AUTORIZOU,
        criado_em=timezone.make_aware(datetime.datetime(2026, 1, 1, 12, 0)),
    )

    nova_dieta = duplicar_dieta_especial(dieta_origem, escola_destino)
    log_transferencia = LogSolicitacoesUsuario.objects.get(
        uuid_original=nova_dieta.uuid,
        status_evento=LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE,
    )
    LogSolicitacoesUsuario.objects.filter(pk=log_transferencia.pk).update(
        criado_em=timezone.make_aware(datetime.datetime(2026, 3, 15, 12, 0))
    )

    html = relatorio_dieta_especial_protocolo(None, nova_dieta, sem_foto=True)

    assert escola_destino.nome in html
    assert escola_destino.diretoria_regional.nome in html
    assert (
        "Dieta Especial transferida automaticamente da Unidade Educacional "
        f"{escola_origem.nome}"
    ) in html
    assert "15/03/2026" in html
    assert "01/01/2026" not in html
    assert "31/12/2026" in html
    assert "Tarde" in html
    assert "Tipo B - PROTOCOLO TRANSFERIDO" in html
    assert "PROTOCOLO TESTE PDF" in html
    assert "Orientacao original do protocolo" in html
    assert html.index("info-transferencia-automatica") < html.index(
        "Orientações Gerais"
    )


def test_relatorio_sigpae_dieta_transferida_exibe_ajustes_da_timeline():
    UsuarioFactory.create(id=1, nome="System Admin")
    usuario_aprovador = UsuarioFactory.create(id=9002, nome="Nutricionista CODAE")
    escola_origem = cria_escola(
        "EMEF ORIGEM RELATORIO", TIPOS_UNIDADE_ESCOLAR.EMEF.value
    )
    escola_destino = cria_escola(
        "EMEBS DESTINO RELATORIO", TIPOS_UNIDADE_ESCOLAR.EMEBS.value
    )
    aluno = AlunoFactory.create(
        escola=escola_destino,
        periodo_escolar=PeriodoEscolarFactory.create(nome="TARDE"),
    )
    dieta_origem = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola_origem,
        escola_destino=escola_origem,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
        data_inicio=datetime.date(2026, 1, 1),
        data_termino=datetime.date(2026, 12, 31),
    )
    cria_log(
        dieta_origem,
        usuario_aprovador,
        LogSolicitacoesUsuario.INICIO_FLUXO,
        criado_em=timezone.now() - datetime.timedelta(days=2),
    )
    cria_log(
        dieta_origem,
        usuario_aprovador,
        LogSolicitacoesUsuario.CODAE_AUTORIZOU,
        criado_em=timezone.now() - datetime.timedelta(days=1),
    )
    nova_dieta = duplicar_dieta_especial(dieta_origem, escola_destino)

    with patch.object(
        Aluno,
        "foto_aluno_base64",
        new_callable=PropertyMock,
        return_value=None,
    ):
        html = relatorio_dieta_especial_conteudo(nova_dieta)

    assert "Unidade Educacional de Atendimento:" in html
    assert escola_destino.nome in html
    assert escola_origem.nome in html
    assert "Solicitação Realizada" in html
    assert "Transferida automaticamente" in html
    assert "System Admin" in html
    assert "Período" in html
    assert "Tarde" in html


def test_relatorios_dieta_especial_usam_rastro_periodo_escolar_da_dieta():
    UsuarioFactory.create(id=1, nome="System Admin")
    escola = cria_escola("EMEF RELATORIO PERIODO", TIPOS_UNIDADE_ESCOLAR.EMEF.value)
    periodo_registrado = PeriodoEscolarFactory.create(nome="TARDE")
    periodo_atual = PeriodoEscolarFactory.create(nome="MANHA")
    aluno = AlunoFactory.create(
        escola=escola,
        periodo_escolar=periodo_registrado,
    )
    dieta = SolicitacaoDietaEspecialFactory.create(
        aluno=aluno,
        rastro_escola=escola,
        escola_destino=escola,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
        ativo=True,
        data_inicio=datetime.date(2026, 1, 1),
        data_termino=datetime.date(2026, 12, 31),
    )
    aluno.periodo_escolar = periodo_atual
    aluno.save(update_fields=["periodo_escolar"])

    with patch.object(
        Aluno,
        "foto_aluno_base64",
        new_callable=PropertyMock,
        return_value=None,
    ):
        html_conteudo = relatorio_dieta_especial_conteudo(dieta)
    html_protocolo = relatorio_dieta_especial_protocolo(None, dieta, sem_foto=True)

    assert "Tarde" in html_conteudo
    assert "Manha" not in html_conteudo
    assert "Tarde" in html_protocolo
    assert "Manha" not in html_protocolo
