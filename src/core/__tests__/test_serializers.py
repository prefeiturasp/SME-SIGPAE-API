from types import SimpleNamespace

import pytest
from model_bakery import baker

from src.core.api.serializers import VinculoInstituicaoSerializer

pytestmark = pytest.mark.django_db


def test_vinculo_instituto_serializer(vinculo_instituto_serializer):
    assert vinculo_instituto_serializer.data is not None


def test_vinculo_instituto_serializer_get_codigo_eol():
    serializer = VinculoInstituicaoSerializer()
    escola = baker.make("Escola", codigo_eol="123456")
    dre = baker.make("DiretoriaRegional", codigo_eol="654321")
    terceirizada = baker.make("Terceirizada")

    assert serializer.get_codigo_eol(SimpleNamespace(instituicao=escola)) == "123456"
    assert serializer.get_codigo_eol(SimpleNamespace(instituicao=dre)) == "654321"
    assert serializer.get_codigo_eol(SimpleNamespace(instituicao=terceirizada)) is None
