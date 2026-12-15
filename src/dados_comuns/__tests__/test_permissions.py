from unittest.mock import MagicMock
import datetime
from django.contrib.auth.models import AnonymousUser
from model_bakery import baker
import pytest
from src.dados_comuns.permissions import (
    PermissaoHistoricoDietasEspeciais,
    PermissaoParaAnalisarDilogAbastecimentoSolicitacaoAlteracaoCronograma,
    PermissaoParaCriarUsuarioComCoresso,
    PermissaoParaDashboardCronograma,
    PermissaoParaListarDashboardSolicitacaoAlteracaoCronograma,
    PermissaoParaRecuperarDietaEspecial,
    PermissaoParaVisualizarCalendarioCronograma,
    PermissaoParaVisualizarCronograma,
    PermissaoParaVisualizarRelatorioCronograma,
    PermissaoParaVisualizarSolicitacoesAlteracaoCronograma,
    PermissaoRelatorioRecreioNasFerias,
    UsuarioAdministradorContratos,
    UsuarioDilogAbastecimento,
    UsuarioEmpresaGenerico,
    PermissaoParaGerenciarCategoriasPerguntaFrequente,
    PermissaoParaGerenciarPerguntasFrequentes,
)
from src.core.fixtures.factories.escola_factory import EscolaFactory
from src.dieta_especial.fixtures.factories.dieta_especial_base_factory import (
    SolicitacaoDietaEspecialFactory,
)
from src.terceirizada.fixtures.factories.terceirizada_factory import EmpresaFactory

pytestmark = pytest.mark.django_db


def test_usuario_contratos_criar_usuario(user_admin_contratos):
    request = MagicMock()
    request.user = user_admin_contratos
    permissao = PermissaoParaCriarUsuarioComCoresso()
    assert permissao.has_permission(request, None)


def test_usuario_com_permissao_administrador_contrato(user_admin_contratos):
    request = MagicMock()
    request.user = user_admin_contratos
    permissao = UsuarioAdministradorContratos()
    assert permissao.has_permission(request, None)


def test_usuario_sem_permissao_administrador_contrato(
    usuario_teste_notificacao_autenticado,
):
    usuario, _ = usuario_teste_notificacao_autenticado
    request = MagicMock()
    request.user = usuario
    permissao = UsuarioAdministradorContratos()
    assert not permissao.has_permission(request, None)


def test_usuario_dilog_abastecimento(user_dilog_abastecimento):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = UsuarioDilogAbastecimento()
    assert permissao.has_permission(request, None)


def test_usuario_dilog_abastecimento_permissao_para_visualizar_cronograma(
    user_dilog_abastecimento,
):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = PermissaoParaVisualizarCronograma()
    assert permissao.has_permission(request, None)


def test_usuario_dilog_abastecimento_permissao_para_visualizar_relatorio_cronograma(
    user_dilog_abastecimento,
):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = PermissaoParaVisualizarRelatorioCronograma()
    assert permissao.has_permission(request, None)


def test_usuario_dilog_abastecimento_permissao_para_dashboard_cronograma(
    user_dilog_abastecimento,
):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = PermissaoParaDashboardCronograma()
    assert permissao.has_permission(request, None)


def test_usuario_dilog_abastecimento_permissao_para_visualizar_calendario_cronograma(
    user_dilog_abastecimento,
):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = PermissaoParaVisualizarCalendarioCronograma()
    assert permissao.has_permission(request, None)


def test_usuario_dilog_abastecimento_permissao_para_visualizar_solicitacoes_alteracao_cronograma(
    user_dilog_abastecimento,
):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = PermissaoParaVisualizarSolicitacoesAlteracaoCronograma()
    assert permissao.has_permission(request, None)


def test_usuario_dilog_abastecimento_permissao_para_listar_dashboard_solicitacao_alteracao_cronograma(
    user_dilog_abastecimento,
):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = PermissaoParaListarDashboardSolicitacaoAlteracaoCronograma()
    assert permissao.has_permission(request, None)


def test_usuario_dilog_abastecimento_permissao_para_analisar_solicitacao_alteracao_cronograma(
    user_dilog_abastecimento,
):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = PermissaoParaAnalisarDilogAbastecimentoSolicitacaoAlteracaoCronograma()
    assert permissao.has_permission(request, None)


def test_usuario_permissao_historico_dietas_especiais(usuario_da_dre):
    usuario, _ = usuario_da_dre
    request = MagicMock()
    request.user = usuario
    permissao = PermissaoHistoricoDietasEspeciais()
    assert permissao.has_permission(request, None)


def test_usuario_permissao_historico_dietas_especiais_sem_permissao(
    user_dilog_abastecimento, user_admin_contratos
):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = PermissaoHistoricoDietasEspeciais()
    assert not permissao.has_permission(request, None)

    request.user = user_admin_contratos
    permissao = PermissaoHistoricoDietasEspeciais()
    assert not permissao.has_permission(request, None)


def test_usuario_permissao_relatorio_recreio_nas_ferias(usuario_da_dre):
    usuario, _ = usuario_da_dre
    request = MagicMock()
    request.user = usuario
    permissao = PermissaoRelatorioRecreioNasFerias()
    assert permissao.has_permission(request, None)


def test_usuario_permissao_historico_dietas_especiais_sem_permissao(
    user_dilog_abastecimento, user_admin_contratos
):
    request = MagicMock()
    request.user = user_dilog_abastecimento
    permissao = PermissaoRelatorioRecreioNasFerias()
    assert not permissao.has_permission(request, None)

    request.user = user_admin_contratos
    permissao = PermissaoRelatorioRecreioNasFerias()
    assert not permissao.has_permission(request, None)


def test_usuario_com_perfil_autorizado_pode_gerenciar_categorias(
    usuario_com_perfil_autorizado_a_cadastrar_novas_categorias_na_pagina_de_ajuda,
):
    request = MagicMock()
    request.user = usuario_com_perfil_autorizado_a_cadastrar_novas_categorias_na_pagina_de_ajuda
    permissao = PermissaoParaGerenciarCategoriasPerguntaFrequente()

    assert permissao.has_permission(request, None)


def test_usuario_codae_com_perfil_nao_autorizado_nao_pode_gerenciar_categorias(
    usuario_teste_notificacao_autenticado,
):
    usuario, _ = usuario_teste_notificacao_autenticado
    request = MagicMock()
    request.user = usuario
    permissao = PermissaoParaGerenciarCategoriasPerguntaFrequente()

    assert not permissao.has_permission(request, None)

def test_usuario_nao_autenticado_nao_pode_gerenciar_categorias():
    request = MagicMock()
    request.user = AnonymousUser()
    permissao = PermissaoParaGerenciarCategoriasPerguntaFrequente()

    assert not permissao.has_permission(request, None)

def test_usuario_com_perfil_autorizado_pode_gerenciar_duvidas_frequentes(
    usuario_com_perfil_autorizado_a_cadastrar_novas_categorias_na_pagina_de_ajuda,
):
    request = MagicMock()
    request.user = (
        usuario_com_perfil_autorizado_a_cadastrar_novas_categorias_na_pagina_de_ajuda
    )
    permissao = PermissaoParaGerenciarPerguntasFrequentes()

    assert permissao.has_permission(request, None)

def test_usuario_com_perfil_nao_autorizado_nao_pode_gerenciar_duvidas_frequentes(
    usuario_teste_notificacao_autenticado,
):
    usuario, _ = usuario_teste_notificacao_autenticado
    request = MagicMock()
    request.user = usuario
    permissao = PermissaoParaGerenciarPerguntasFrequentes()

    assert not permissao.has_permission(request, None)


def _request_da_instituicao(instituicao):
    request = MagicMock()
    request.user.vinculo_atual.instituicao = instituicao
    return request


@pytest.mark.parametrize(
    "classe_permissao", [PermissaoParaRecuperarDietaEspecial, UsuarioEmpresaGenerico]
)
@pytest.mark.parametrize("origem_sem_lote", [False, True])
def test_empresa_de_destino_acessa_alteracao_ue(classe_permissao, origem_sem_lote):
    origem = EscolaFactory.create()
    empresa_origem = origem.lote.terceirizada
    if origem_sem_lote:
        origem.lote = None
    alteracao = SolicitacaoDietaEspecialFactory.create(
        tipo_solicitacao="ALTERACAO_UE",
        rastro_escola=origem,
        rastro_terceirizada=empresa_origem,
    )
    empresa_destino = alteracao.escola_destino.lote.terceirizada
    permissao = classe_permissao()

    for empresa, esperado in (
        (empresa_destino, True),
        (empresa_origem, True),
        (EmpresaFactory.create(), False),
    ):
        request = _request_da_instituicao(empresa)
        assert permissao.has_object_permission(request, None, alteracao) is esperado


@pytest.mark.parametrize(
    "classe_permissao", [PermissaoParaRecuperarDietaEspecial, UsuarioEmpresaGenerico]
)
def test_empresa_da_escola_de_destino_nao_acessa_dieta_comum(classe_permissao):
    origem = EscolaFactory.create()
    dieta = SolicitacaoDietaEspecialFactory.create(
        tipo_solicitacao="COMUM",
        rastro_escola=origem,
        rastro_terceirizada=origem.lote.terceirizada,
    )
    request = _request_da_instituicao(dieta.escola_destino.lote.terceirizada)

    assert not classe_permissao().has_object_permission(request, None, dieta)
