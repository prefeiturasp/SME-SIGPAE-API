import pytest
from model_bakery import baker
from rest_framework import status

from src.terceirizada.models import Contrato, Modalidade

pytestmark = pytest.mark.django_db

URL_RELATORIO = "/cronogramas/listagem-relatorio/"


@pytest.fixture
def cronogramas_para_filtros(cronograma_factory):
    chamada_publica = baker.make(Modalidade, nome="Chamada Pública")
    pregao_eletronico = baker.make(Modalidade, nome="Pregão Eletrônico")
    modalidade_vazia = baker.make(Modalidade, nome="")
    emergencial = baker.make(Modalidade, nome="Emergencial")

    configuracoes = [
        ("escolar", Contrato.ALIMENTACAO_ESCOLAR, chamada_publica),
        ("leve_leite", Contrato.LEVE_LEITE, pregao_eletronico),
        ("sem_modalidade", Contrato.ALIMENTACAO_ESCOLAR, None),
        ("modalidade_vazia", Contrato.ALIMENTACAO_ESCOLAR, modalidade_vazia),
        ("emergencial", Contrato.ALIMENTACAO_ESCOLAR, emergencial),
    ]
    cronogramas = {}
    for indice, (nome, programa, modalidade) in enumerate(configuracoes, start=1):
        contrato = baker.make(
            Contrato,
            numero=f"{indice:03d}/2026",
            programa=programa,
            modalidade=modalidade,
        )
        cronogramas[nome] = cronograma_factory.create(
            numero=f"{indice:03d}/2026A",
            contrato=contrato,
            ficha_tecnica__programa=Contrato.LEVE_LEITE,
        )

    cronogramas["sem_contrato"] = cronograma_factory.create(
        numero="006/2026A", contrato=None
    )
    return cronogramas


def test_relatorio_filtra_programa_do_contrato(
    client_autenticado_codae_dilog, cronogramas_para_filtros
):
    resposta = client_autenticado_codae_dilog.get(
        URL_RELATORIO, {"tipo_programa": [Contrato.ALIMENTACAO_ESCOLAR]}
    )

    assert resposta.status_code == status.HTTP_200_OK
    dados = resposta.json()
    esperados = ["escolar", "sem_modalidade", "modalidade_vazia", "emergencial"]
    assert dados["count"] == len(esperados)
    assert {registro["uuid"] for registro in dados["results"]} == {
        str(cronogramas_para_filtros[nome].uuid) for nome in esperados
    }


def test_relatorio_filtra_multiplas_modalidades(
    client_autenticado_codae_dilog, cronogramas_para_filtros
):
    resposta = client_autenticado_codae_dilog.get(
        URL_RELATORIO,
        {"modalidade": ["CHAMADA_PUBLICA", "PREGAO_ELETRONICO"]},
    )

    assert resposta.status_code == status.HTTP_200_OK
    dados = resposta.json()
    assert dados["count"] == 2
    assert {registro["uuid"] for registro in dados["results"]} == {
        str(cronogramas_para_filtros["escolar"].uuid),
        str(cronogramas_para_filtros["leve_leite"].uuid),
    }


def test_relatorio_filtra_modalidade_nao_informada(
    client_autenticado_codae_dilog, cronogramas_para_filtros
):
    resposta = client_autenticado_codae_dilog.get(
        URL_RELATORIO, {"modalidade": ["NAO_INFORMADO"]}
    )

    assert resposta.status_code == status.HTTP_200_OK
    dados = resposta.json()
    esperados = ["sem_modalidade", "modalidade_vazia", "sem_contrato"]
    assert dados["count"] == len(esperados)
    assert {registro["uuid"] for registro in dados["results"]} == {
        str(cronogramas_para_filtros[nome].uuid) for nome in esperados
    }


@pytest.mark.parametrize(
    "parametros",
    [
        {},
        {
            "tipo_programa": [Contrato.ALIMENTACAO_ESCOLAR, Contrato.LEVE_LEITE],
            "modalidade": [
                "CHAMADA_PUBLICA",
                "CONTRATACAO_DIRETA",
                "NAO_INFORMADO",
                "PREGAO_ELETRONICO",
            ],
        },
    ],
    ids=["sem_filtros", "todas_as_opcoes"],
)
def test_relatorio_nao_restringe_sem_filtros_ou_com_todas_as_opcoes(
    client_autenticado_codae_dilog, cronogramas_para_filtros, parametros
):
    resposta = client_autenticado_codae_dilog.get(URL_RELATORIO, parametros)

    assert resposta.status_code == status.HTTP_200_OK
    dados = resposta.json()
    assert dados["count"] == len(cronogramas_para_filtros)
    assert {registro["uuid"] for registro in dados["results"]} == {
        str(cronograma.uuid) for cronograma in cronogramas_para_filtros.values()
    }
