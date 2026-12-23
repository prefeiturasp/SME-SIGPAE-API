from datetime import timedelta
from types import SimpleNamespace

import pytest

from src.medicao_inicial.fixtures.factories.solicitacao_medicao_inicial_base_factory import (
    MedicaoFactory,
    SolicitacaoMedicaoInicialFactory,
    ValorMedicaoFactory,
)
from src.medicao_inicial.models import CategoriaMedicao
from src.medicao_inicial.services.maior_frequencia import (
    buscar_maior_frequencia,
    buscar_ultima_medicao_aprovada,
    escola_permite_busca_frequencia,
)


@pytest.fixture
def categoria_alimentacao(db):
    categoria, _ = CategoriaMedicao.objects.get_or_create(
        nome=CategoriaMedicao.ALIMENTACAO
    )
    return categoria


@pytest.mark.parametrize(
    "cemei, emebs, alunos_regulares, permitido",
    [
        (False, False, True, True),
        (True, False, True, False),
        (False, True, True, False),
        (False, False, False, False),
    ],
)
def test_escola_permite_busca_frequencia(cemei, emebs, alunos_regulares, permitido):
    escola = SimpleNamespace(
        eh_cemei=cemei,
        eh_emebs=emebs,
        possui_alunos_regulares=alunos_regulares,
    )

    assert escola_permite_busca_frequencia(escola) is permitido


@pytest.mark.django_db
def test_buscar_ultima_medicao_aprovada_considera_status_e_periodo(escola):
    fluxo = SolicitacaoMedicaoInicialFactory._meta.model.workflow_class
    SolicitacaoMedicaoInicialFactory.create(
        escola=escola, ano="2025", mes="12", status=fluxo.MEDICAO_APROVADA_PELA_CODAE
    )
    ultima = SolicitacaoMedicaoInicialFactory.create(
        escola=escola, ano="2026", mes="02", status=fluxo.MEDICAO_APROVADA_PELA_CODAE
    )
    SolicitacaoMedicaoInicialFactory.create(
        escola=escola,
        ano="2026",
        mes="10",
        status=fluxo.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE,
    )
    SolicitacaoMedicaoInicialFactory.create(
        ano="2027", mes="01", status=fluxo.MEDICAO_APROVADA_PELA_CODAE
    )

    assert buscar_ultima_medicao_aprovada(escola) == ultima


@pytest.mark.django_db
def test_buscar_ultima_medicao_aprovada_desempata_pela_criacao(escola):
    fluxo = SolicitacaoMedicaoInicialFactory._meta.model.workflow_class
    primeira = SolicitacaoMedicaoInicialFactory.create(
        escola=escola, ano="2026", mes="09", status=fluxo.MEDICAO_APROVADA_PELA_CODAE
    )
    empresa = escola.lote.terceirizada
    ultima = SolicitacaoMedicaoInicialFactory.create(
        escola=escola,
        ano="2026",
        mes="09",
        rastro_terceirizada=empresa,
        status=fluxo.MEDICAO_APROVADA_PELA_CODAE,
    )
    ultima.criado_em = primeira.criado_em + timedelta(seconds=1)
    ultima.save(update_fields=["criado_em"])

    assert buscar_ultima_medicao_aprovada(escola) == ultima


@pytest.mark.django_db
def test_buscar_ultima_medicao_aprovada_sem_resultado(escola):
    assert buscar_ultima_medicao_aprovada(escola) is None


@pytest.mark.django_db
def test_buscar_maior_frequencia_considera_maior_valor_individual(
    categoria_alimentacao,
):
    solicitacao = SolicitacaoMedicaoInicialFactory.create()
    medicao_manha = MedicaoFactory.create(
        solicitacao_medicao_inicial=solicitacao, grupo=None
    )
    medicao_tarde = MedicaoFactory.create(
        solicitacao_medicao_inicial=solicitacao, grupo=None
    )
    for medicao, dia, valor in [
        (medicao_manha, 1, "90"),
        (medicao_manha, 2, "100"),
        (medicao_tarde, 1, "85"),
        (medicao_tarde, 2, "120"),
    ]:
        ValorMedicaoFactory.create(
            medicao=medicao,
            dia=dia,
            valor=valor,
            nome_campo="frequencia",
            categoria_medicao=categoria_alimentacao,
        )

    assert buscar_maior_frequencia(solicitacao) == 120


@pytest.mark.django_db
def test_buscar_maior_frequencia_cei_considera_faixas_etarias(categoria_alimentacao):
    solicitacao = SolicitacaoMedicaoInicialFactory.create()
    medicao = MedicaoFactory.create(solicitacao_medicao_inicial=solicitacao, grupo=None)
    for valor in ("35", "42", "9"):
        ValorMedicaoFactory.create(
            medicao=medicao,
            nome_campo="frequencia",
            valor=valor,
            categoria_medicao=categoria_alimentacao,
        )

    assert buscar_maior_frequencia(solicitacao) == 42


@pytest.mark.django_db
def test_buscar_maior_frequencia_ignora_outros_blocos_e_valores_invalidos(
    categoria_alimentacao,
):
    solicitacao = SolicitacaoMedicaoInicialFactory.create()
    medicao = MedicaoFactory.create(solicitacao_medicao_inicial=solicitacao, grupo=None)
    for nome_campo, categoria, valor in [
        ("frequencia", CategoriaMedicao.ALIMENTACAO, "75"),
        ("frequencia", CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO, "999"),
        ("matriculados", CategoriaMedicao.ALIMENTACAO, "999"),
        ("frequencia", CategoriaMedicao.ALIMENTACAO, "inválido"),
    ]:
        categoria_medicao, _ = CategoriaMedicao.objects.get_or_create(nome=categoria)
        ValorMedicaoFactory.create(
            medicao=medicao,
            nome_campo=nome_campo,
            valor=valor,
            categoria_medicao=categoria_medicao,
        )
    medicao_grupo = MedicaoFactory.create(
        solicitacao_medicao_inicial=solicitacao, periodo_escolar=None
    )
    ValorMedicaoFactory.create(
        medicao=medicao_grupo,
        nome_campo="frequencia",
        valor="999",
        categoria_medicao=categoria_alimentacao,
    )

    assert buscar_maior_frequencia(solicitacao) == 75


@pytest.mark.django_db
@pytest.mark.parametrize(
    "valores, esperado", [([], None), (["0"], 0), (["", "abc"], None)]
)
def test_buscar_maior_frequencia_sem_valores_validos_ou_zero(
    valores, esperado, categoria_alimentacao
):
    solicitacao = SolicitacaoMedicaoInicialFactory.create()
    medicao = MedicaoFactory.create(solicitacao_medicao_inicial=solicitacao, grupo=None)
    for valor in valores:
        ValorMedicaoFactory.create(
            medicao=medicao,
            nome_campo="frequencia",
            valor=valor,
            categoria_medicao=categoria_alimentacao,
        )

    assert buscar_maior_frequencia(solicitacao) == esperado
