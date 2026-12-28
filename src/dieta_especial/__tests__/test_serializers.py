import pytest
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from src.core.fixtures.factories.escola_factory import PeriodoEscolarFactory
from src.dieta_especial.logs_models.api.serializers import (
    LogQuantidadeDietasAutorizadasRecreioNasFeriasSerializer,
)
from src.dieta_especial.logs_models.models import (
    LogQuantidadeDietasAutorizadasRecreioNasFerias,
)
from src.dieta_especial.solicitacao_dieta_especial.api.serializers import (
    SolicitacaoDietaEspecialRecreioNasFeriasSerializer,
    SolicitacaoDietaEspecialSerializer,
    SolicitacaoDietaEspecialSimplesSerializer,
)

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "serializer_class",
    [
        SolicitacaoDietaEspecialSerializer,
        SolicitacaoDietaEspecialSimplesSerializer,
    ],
)
def test_serializers_dieta_especial_expoem_rastro_periodo_escolar(
    serializer_class,
    solicitacao_dieta_especial,
    client_autenticado_vinculo_escola_dieta,
):
    _, usuario = client_autenticado_vinculo_escola_dieta
    periodo_aluno = PeriodoEscolarFactory.create(nome="MANHA")
    periodo = PeriodoEscolarFactory.create(nome="TARDE")
    solicitacao_dieta_especial.aluno.periodo_escolar = periodo_aluno
    solicitacao_dieta_especial.aluno.save(update_fields=["periodo_escolar"])
    solicitacao_dieta_especial.rastro_periodo_escolar = periodo
    solicitacao_dieta_especial.save()
    request = Request(APIRequestFactory().get("/"))
    request.user = usuario

    serializer = serializer_class(
        solicitacao_dieta_especial,
        context={"request": request},
    )

    data = serializer.data
    assert data["rastro_periodo_escolar"]["uuid"] == str(periodo.uuid)
    assert data["rastro_periodo_escolar"]["nome"] == "TARDE"
    assert data["aluno"]["periodo"] == "TARDE"


def test_unidade_educacional_serializer(unidade_educacional):
    assert unidade_educacional.data is not None
    assert "lote" in unidade_educacional.data
    assert "unidade_educacional" in unidade_educacional.data
    assert "tipo_unidade" in unidade_educacional.data
    assert "classificacao" in unidade_educacional.data
    assert "total" in unidade_educacional.data
    assert "data" in unidade_educacional.data
    assert "periodos" in unidade_educacional.data


def test_solicitacao_recrei_nas_ferias_serializer(
    solicitacao_dieta_especial_aprovada_alteracao_ue,
):
    solicitacao = SolicitacaoDietaEspecialRecreioNasFeriasSerializer(
        solicitacao_dieta_especial_aprovada_alteracao_ue
    )
    data = solicitacao.data
    assert data is not None
    assert "id" in data
    assert "uuid" in data
    assert "status_solicitacao" in data
    assert "data_inicio" in data
    assert "data_termino" in data
    assert "tipo_solicitacao" in data
    assert "aluno" in data
    assert "escola" in data
    assert "escola_destino" in data
    assert "alergias_intolerancias" in data
    assert "classificacao" in data
    assert "dieta_alterada" in data


def test_serializer_solicitacao_dieta_especial_relatorio_terceirizada_fallback(
    solicitacao_dieta_especial,
    protocolo_padrao_dieta_especial,
):
    from src.dieta_especial.solicitacao_dieta_especial.api.serializers import (
        SolicitacaoDietaEspecialRelatorioTercSerializer,
    )

    # Caso 1: Ambos presentes -> Prioridade para o nome na dieta
    solicitacao_dieta_especial.protocolo_padrao = protocolo_padrao_dieta_especial
    solicitacao_dieta_especial.escola_destino = solicitacao_dieta_especial.rastro_escola
    solicitacao_dieta_especial.nome_protocolo = "Nome Especifico na Dieta"
    serializer = SolicitacaoDietaEspecialRelatorioTercSerializer(
        solicitacao_dieta_especial
    )
    assert serializer.data["nome_protocolo"] == "Nome Especifico na Dieta"

    # Caso 2: Somente nome_protocolo na dieta
    solicitacao_dieta_especial.protocolo_padrao = None
    serializer = SolicitacaoDietaEspecialRelatorioTercSerializer(
        solicitacao_dieta_especial
    )
    assert serializer.data["nome_protocolo"] == "Nome Especifico na Dieta"

    # Caso 3: Somente nome no objeto protocolo_padrao (Fallbcak)
    solicitacao_dieta_especial.nome_protocolo = ""
    solicitacao_dieta_especial.protocolo_padrao = protocolo_padrao_dieta_especial
    serializer = SolicitacaoDietaEspecialRelatorioTercSerializer(
        solicitacao_dieta_especial
    )
    assert (
        serializer.data["nome_protocolo"]
        == protocolo_padrao_dieta_especial.nome_protocolo
    )
