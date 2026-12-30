import datetime

import pytest

from src.perfil.admin import VinculoAdminForm
from src.perfil.models import Vinculo

pytestmark = pytest.mark.django_db


def _form_data(vinculo, ativo, data_inicial, data_final):
    return {
        "ativo": ativo,
        "data_inicial": data_inicial,
        "data_final": data_final,
        "perfil": vinculo.perfil_id,
        "usuario": vinculo.usuario_id,
        "content_type": vinculo.content_type_id,
        "object_id": vinculo.object_id,
    }


def _valida_vinculo(vinculo, ativo, data_inicial, data_final):
    form = VinculoAdminForm(
        data=_form_data(vinculo, ativo, data_inicial, data_final),
        instance=vinculo,
    )
    form.is_valid()
    return form


@pytest.mark.parametrize(
    "ativo,data_inicial,data_final",
    [
        (True, datetime.date(2020, 1, 1), None),
        (False, datetime.date(2020, 1, 1), datetime.date(2020, 2, 1)),
        (False, None, None),
    ],
)
def test_vinculo_admin_form_estados_validos(vinculo, ativo, data_inicial, data_final):
    form = _valida_vinculo(vinculo, ativo, data_inicial, data_final)
    assert form.is_valid()


@pytest.mark.parametrize(
    "ativo,data_inicial,data_final,campos_com_erro",
    [
        (True, datetime.date(2020, 1, 1), datetime.date(2020, 2, 1), {"data_final"}),
        (True, None, None, {"data_inicial"}),
        (False, None, datetime.date(2020, 2, 1), {"data_inicial"}),
        (False, datetime.date(2020, 1, 1), None, {"data_final"}),
    ],
)
def test_vinculo_admin_form_estados_invalidos(
    vinculo, ativo, data_inicial, data_final, campos_com_erro
):
    form = _valida_vinculo(vinculo, ativo, data_inicial, data_final)
    assert not form.is_valid()
    assert campos_com_erro.issubset(form.errors.keys())


def test_vinculo_admin_form_instancia_com_estado_invalido(vinculo):
    vinculo.data_final = datetime.date.today()
    form = _valida_vinculo(
        vinculo,
        True,
        datetime.date(2020, 1, 1),
        datetime.date(2020, 2, 1),
    )
    assert not form.is_valid()
    assert "data_final" in form.errors
    assert isinstance(vinculo, Vinculo)
