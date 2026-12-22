import uuid

import pytest
from model_bakery import baker
from rest_framework import status

from src.medicao_inicial.fixtures.factories.solicitacao_medicao_inicial_base_factory import (
    MedicaoFactory,
    SolicitacaoMedicaoInicialFactory,
    ValorMedicaoFactory,
)
from src.medicao_inicial.models import CategoriaMedicao

pytestmark = pytest.mark.django_db

URL = "/imr/formulario-supervisao/maior-frequencia/"


@pytest.fixture
def escola_busca_frequencia(escola_factory):
    escola = escola_factory.create(
        tipo_unidade__iniciais="EMEF",
    )
    baker.make(
        "AlunosMatriculadosPeriodoEscola",
        escola=escola,
        tipo_turma="REGULAR",
        quantidade_alunos=100,
    )
    return escola


def test_maior_frequencia_retorna_dados_da_medicao(
    client_autenticado_administrador_supervisao_nutricao, escola_busca_frequencia
):
    client, _ = client_autenticado_administrador_supervisao_nutricao
    solicitacao = SolicitacaoMedicaoInicialFactory.create(
        escola=escola_busca_frequencia,
        ano="2026",
        mes="09",
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao = MedicaoFactory.create(solicitacao_medicao_inicial=solicitacao, grupo=None)
    categoria, _ = CategoriaMedicao.objects.get_or_create(
        nome=CategoriaMedicao.ALIMENTACAO
    )
    for dia, valor in [(1, "80"), (2, "95")]:
        ValorMedicaoFactory.create(
            medicao=medicao,
            categoria_medicao=categoria,
            nome_campo="frequencia",
            dia=dia,
            valor=valor,
        )

    resposta = client.get(URL, {"escola_uuid": str(escola_busca_frequencia.uuid)})

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.json() == {
        "maior_frequencia_no_periodo": 95,
        "medicao_uuid": str(solicitacao.uuid),
        "mes": "09",
        "ano": "2026",
        "mensagem": "",
    }


def test_maior_frequencia_sem_medicao_aprovada(
    client_autenticado_administrador_supervisao_nutricao, escola_busca_frequencia
):
    client, _ = client_autenticado_administrador_supervisao_nutricao

    resposta = client.get(URL, {"escola_uuid": str(escola_busca_frequencia.uuid)})

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.json() == {
        "maior_frequencia_no_periodo": None,
        "mensagem": (
            "Não foi localizada Medição Inicial aprovada pela CODAE "
            "para esta Unidade Educacional."
        ),
    }


def test_maior_frequencia_sem_apontamentos(
    client_autenticado_administrador_supervisao_nutricao, escola_busca_frequencia
):
    client, _ = client_autenticado_administrador_supervisao_nutricao
    solicitacao = SolicitacaoMedicaoInicialFactory.create(
        escola=escola_busca_frequencia,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )

    resposta = client.get(URL, {"escola_uuid": str(escola_busca_frequencia.uuid)})

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.json()["maior_frequencia_no_periodo"] is None
    assert resposta.json()["medicao_uuid"] == str(solicitacao.uuid)
    assert resposta.json()["mensagem"] == (
        "Não foram encontrados apontamentos de frequência "
        "na Medição Inicial aprovada pela CODAE."
    )


def test_maior_frequencia_escola_sem_alunos_regulares(
    client_autenticado_administrador_supervisao_nutricao, escola_factory
):
    client, _ = client_autenticado_administrador_supervisao_nutricao
    escola = escola_factory.create()

    resposta = client.get(URL, {"escola_uuid": str(escola.uuid)})

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert resposta.json()["detail"] == (
        "A frequência desta Unidade Educacional deve ser preenchida manualmente."
    )


@pytest.mark.parametrize("tipo", ["CEMEI", "CEU CEMEI", "EMEBS"])
def test_maior_frequencia_bloqueia_escola_com_preenchimento_manual(
    client_autenticado_administrador_supervisao_nutricao, escola_factory, tipo
):
    client, _ = client_autenticado_administrador_supervisao_nutricao
    escola = escola_factory.create(tipo_unidade__iniciais=tipo)
    baker.make(
        "AlunosMatriculadosPeriodoEscola",
        escola=escola,
        tipo_turma="REGULAR",
        quantidade_alunos=100,
    )

    resposta = client.get(URL, {"escola_uuid": str(escola.uuid)})

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert resposta.json()["detail"] == (
        "A frequência desta Unidade Educacional deve ser preenchida manualmente."
    )


@pytest.mark.parametrize("escola_uuid", [None, "uuid-invalido"])
def test_maior_frequencia_uuid_invalido(
    client_autenticado_administrador_supervisao_nutricao, escola_uuid
):
    client, _ = client_autenticado_administrador_supervisao_nutricao
    parametros = {"escola_uuid": escola_uuid} if escola_uuid else {}

    resposta = client.get(URL, parametros)

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert "escola_uuid" in resposta.json()


def test_maior_frequencia_escola_inexistente(
    client_autenticado_administrador_supervisao_nutricao,
):
    client, _ = client_autenticado_administrador_supervisao_nutricao

    resposta = client.get(URL, {"escola_uuid": str(uuid.uuid4())})

    assert resposta.status_code == status.HTTP_404_NOT_FOUND


def test_maior_frequencia_bloqueia_perfil_sem_permissao(
    client_autenticado_vinculo_nutrimanifestacao, escola_factory
):
    client, _ = client_autenticado_vinculo_nutrimanifestacao
    escola = escola_factory.create()

    resposta = client.get(URL, {"escola_uuid": str(escola.uuid)})

    assert resposta.status_code == status.HTTP_403_FORBIDDEN
