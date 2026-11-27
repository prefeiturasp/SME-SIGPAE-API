import datetime

import pytest

from src.cardapio.base.api.serializers_create import (
    HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolarSerializerCreate,
)
from src.cardapio.base.api.serializers_horarios import (
    SalvarHorarioAlimentacaoSerializer,
)

pytestmark = pytest.mark.django_db


def test_horario_do_combo_tipo_alimentacao_serializer_validators(
    horarios_combos_tipo_alimentacao_validos, escola
):
    hora_inicial, hora_final, _ = horarios_combos_tipo_alimentacao_validos
    serializer_obj = (
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolarSerializerCreate()
    )
    attrs = {"hora_inicial": hora_inicial, "hora_final": hora_final, "escola": escola}

    response_geral = serializer_obj.validate(attrs=attrs)
    assert response_geral == attrs


@pytest.mark.parametrize("situacao", ["ambas", "nenhuma"])
def test_salvar_horario_exige_uma_alimentacao(
    situacao, escola, dados_horario_alimentacao, alimentacao_especial_horario
):
    dados = dados_horario_alimentacao.copy()
    if situacao == "ambas":
        dados["alimentacao_lancamento_especial"] = str(
            alimentacao_especial_horario.uuid
        )
    else:
        dados["tipo_alimentacao"] = None

    serializer = SalvarHorarioAlimentacaoSerializer(
        data=dados, context={"escola": escola}
    )

    assert not serializer.is_valid()
    assert str(serializer.errors["non_field_errors"][0]) == (
        "Informe uma alimentação comum ou especial, exclusivamente."
    )


@pytest.mark.parametrize("situacao", ["sem_permissao", "permissao_expirada"])
def test_salvar_horario_especial_exige_permissao_vigente(
    situacao,
    escola,
    dados_horario_especial,
    permissao_alimentacao_especial_horario,
):
    permissao = permissao_alimentacao_especial_horario
    if situacao == "sem_permissao":
        permissao.delete()
    else:
        permissao.data_final = datetime.date.today() - datetime.timedelta(days=1)
        permissao.save(update_fields=["data_final"])

    serializer = SalvarHorarioAlimentacaoSerializer(
        data=dados_horario_especial, context={"escola": escola}
    )

    assert not serializer.is_valid()
    assert str(serializer.errors["non_field_errors"][0]) == (
        "A escola não possui permissão vigente para esta alimentação no período."
    )
