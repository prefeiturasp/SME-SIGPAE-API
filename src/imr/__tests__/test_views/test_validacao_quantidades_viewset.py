import pytest
from rest_framework import status

from src.imr.fixtures.factories.imr_base_factory import (
    ParametrizacaoOcorrenciaFactory,
    PeriodoVisitaFactory,
    TipoOcorrenciaFactory,
    TipoPerguntaParametrizacaoOcorrenciaFactory,
)
from src.imr.models import (
    FormularioSupervisao,
    TipoPerguntaParametrizacaoOcorrencia,
    TipoRespostaModelo,
)

pytestmark = pytest.mark.django_db

MENSAGEM_ERRO = (
    "A soma da quantidade servível e da quantidade para "
    "reposição/adequação não pode ultrapassar a maior "
    "frequência registrada no período."
)


@pytest.fixture
def dados_quantidades(escola):
    tipo = TipoOcorrenciaFactory(
        titulo="QUANTIDADE/QUALIDADE DE UTENSÍLIOS DE MESA"
    )
    pergunta = TipoPerguntaParametrizacaoOcorrencia.objects.filter(
        nome="Campo Numérico"
    ).first()
    if pergunta is None:
        tipo_resposta, _ = TipoRespostaModelo.objects.get_or_create(
            nome="RespostaCampoNumerico"
        )
        pergunta = TipoPerguntaParametrizacaoOcorrenciaFactory(
            nome="Campo Numérico", tipo_resposta=tipo_resposta
        )

    servivel = ParametrizacaoOcorrenciaFactory(
        tipo_ocorrencia=tipo,
        tipo_pergunta=pergunta,
        titulo="Quantidade estimada servível do item",
    )
    reposicao = ParametrizacaoOcorrenciaFactory(
        tipo_ocorrencia=tipo,
        tipo_pergunta=pergunta,
        titulo="Quantidade para reposição/adequação",
    )
    return {
        "data": "2026-12-15",
        "escola": str(escola.uuid),
        "periodo_visita": str(PeriodoVisitaFactory().uuid),
        "acompanhou_visita": False,
        "maior_frequencia_no_periodo": 800,
        "ocorrencias": [
            {"parametrizacao": str(servivel.uuid), "grupo": 1, "resposta": 500},
            {"parametrizacao": str(reposicao.uuid), "grupo": 1, "resposta": 300},
        ],
    }


@pytest.mark.parametrize(
    "url",
    [
        "/imr/rascunho-formulario-supervisao/",
        "/imr/formulario-supervisao/",
    ],
)
def test_permite_salvar_quantidades_validas(
    url,
    dados_quantidades,
    client_autenticado_administrador_supervisao_nutricao,
    monkeypatch,
):
    monkeypatch.setenv("DJANGO_ENV", "development")
    client, _ = client_autenticado_administrador_supervisao_nutricao

    response = client.post(url, data=dados_quantidades, content_type="application/json")

    assert response.status_code == status.HTTP_201_CREATED, response.content
    formulario = FormularioSupervisao.objects.get(uuid=response.json()["uuid"])
    assert formulario.maior_frequencia_no_periodo == 800
    assert formulario.formulario_base.respostas_campo_numerico.count() == 2


@pytest.mark.parametrize(
    "url",
    [
        "/imr/rascunho-formulario-supervisao/",
        "/imr/formulario-supervisao/",
    ],
)
def test_bloqueia_salvamento_com_quantidades_invalidas(
    url,
    dados_quantidades,
    client_autenticado_administrador_supervisao_nutricao,
    monkeypatch,
):
    monkeypatch.setenv("DJANGO_ENV", "development")
    client, _ = client_autenticado_administrador_supervisao_nutricao
    dados_quantidades["ocorrencias"][1]["resposta"] = 350
    quantidade_antes = FormularioSupervisao.objects.count()

    response = client.post(url, data=dados_quantidades, content_type="application/json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["quantidades"] == [
        {
            "parametrizacao": dados_quantidades["ocorrencias"][1]["parametrizacao"],
            "grupo": "1",
            "erro": MENSAGEM_ERRO,
        }
    ]
    assert FormularioSupervisao.objects.count() == quantidade_antes
