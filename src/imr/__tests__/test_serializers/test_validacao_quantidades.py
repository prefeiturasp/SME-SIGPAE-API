import pytest

from src.imr.api.serializers.serializers_create import (
    FormularioSupervisaoCreateSerializer,
    FormularioSupervisaoRascunhoCreateSerializer,
)
from src.imr.fixtures.factories.imr_base_factory import (
    ParametrizacaoOcorrenciaFactory,
    PeriodoVisitaFactory,
    TipoOcorrenciaFactory,
    TipoPerguntaParametrizacaoOcorrenciaFactory,
)
from src.imr.models import TipoPerguntaParametrizacaoOcorrencia

pytestmark = pytest.mark.django_db

MENSAGEM_ERRO = (
    "A soma da quantidade servível e da quantidade para "
    "reposição/adequação não pode ultrapassar a maior "
    "frequência registrada no período."
)


@pytest.fixture
def campos_quantidades():
    tipo = TipoOcorrenciaFactory(
        titulo="QUANTIDADE/QUALIDADE DE UTENSÍLIOS DE MESA"
    )
    pergunta = TipoPerguntaParametrizacaoOcorrencia.objects.filter(
        nome="Campo Numérico"
    ).first()
    if pergunta is None:
        pergunta = TipoPerguntaParametrizacaoOcorrenciaFactory(nome="Campo Numérico")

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
    return servivel, reposicao


@pytest.fixture
def dados_formulario(escola, campos_quantidades):
    servivel, reposicao = campos_quantidades
    periodo = PeriodoVisitaFactory()
    return {
        "data": "2026-12-15",
        "escola": str(escola.uuid),
        "periodo_visita": str(periodo.uuid),
        "acompanhou_visita": False,
        "maior_frequencia_no_periodo": 800,
        "ocorrencias": [
            {"parametrizacao": str(servivel.uuid), "grupo": 1, "resposta": 500},
            {"parametrizacao": str(reposicao.uuid), "grupo": 1, "resposta": 300},
        ],
    }


@pytest.mark.parametrize(
    "classe_serializer",
    [
        FormularioSupervisaoRascunhoCreateSerializer,
        FormularioSupervisaoCreateSerializer,
    ],
)
def test_aceita_quantidades_validas(
    classe_serializer, dados_formulario, monkeypatch
):
    monkeypatch.setenv("DJANGO_ENV", "development")
    serializer = classe_serializer(data=dados_formulario)

    assert serializer.is_valid(), serializer.errors


@pytest.mark.parametrize(
    "classe_serializer",
    [
        FormularioSupervisaoRascunhoCreateSerializer,
        FormularioSupervisaoCreateSerializer,
    ],
)
def test_rejeita_quantidades_invalidas_por_grupo(
    classe_serializer, dados_formulario, campos_quantidades, monkeypatch
):
    monkeypatch.setenv("DJANGO_ENV", "development")
    servivel, reposicao = campos_quantidades
    dados_formulario["ocorrencias"].extend(
        [
            {"parametrizacao": str(servivel.uuid), "grupo": 2, "resposta": 600},
            {"parametrizacao": str(reposicao.uuid), "grupo": 2, "resposta": 250},
        ]
    )
    serializer = classe_serializer(data=dados_formulario)

    assert not serializer.is_valid()
    assert serializer.errors["quantidades"] == [
        {
            "parametrizacao": str(reposicao.uuid),
            "grupo": "2",
            "erro": MENSAGEM_ERRO,
        }
    ]


@pytest.mark.parametrize(
    "classe_serializer",
    [
        FormularioSupervisaoRascunhoCreateSerializer,
        FormularioSupervisaoCreateSerializer,
    ],
)
def test_mantem_comportamento_em_producao(
    classe_serializer, dados_formulario, monkeypatch
):
    monkeypatch.setenv("DJANGO_ENV", "production")
    dados_formulario["ocorrencias"][1]["resposta"] = 350
    serializer = classe_serializer(data=dados_formulario)

    assert serializer.is_valid(), serializer.errors
