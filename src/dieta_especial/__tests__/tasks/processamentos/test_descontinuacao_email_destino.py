from types import SimpleNamespace

import pytest
from django.template import TemplateDoesNotExist
from django.template.loader import get_template

from src.dieta_especial.tasks.utils.processamentos import (
    _enviar_email_para_adm_terceirizada_e_escola,
)


def test_template_email_parcela_destino_descontinuado():
    with pytest.raises(TemplateDoesNotExist):
        get_template("email/email_dieta_cancelada_automaticamente_escola_destino.html")


def test_email_cancelamento_continua_apenas_para_origem_e_terceirizada(monkeypatch):
    emails_enviados = []

    monkeypatch.setattr(
        "src.dieta_especial.tasks.utils.processamentos.render_to_string",
        lambda *args, **kwargs: "<html></html>",
    )
    monkeypatch.setattr(
        "src.dieta_especial.tasks.utils.processamentos.envia_email_unico",
        lambda **kwargs: emails_enviados.append(kwargs["email"]),
    )

    solicitacao = SimpleNamespace(
        id_externo="ABC12",
        rastro_terceirizada=SimpleNamespace(
            emails_por_modulo=lambda modulo: ["adm@terceirizada.com"]
        ),
    )
    aluno = SimpleNamespace(nome="Aluno Teste", codigo_eol="1234567")
    escola_origem = SimpleNamespace(
        nome="Escola Origem",
        contato=SimpleNamespace(email="origem@escola.com"),
    )

    _enviar_email_para_adm_terceirizada_e_escola(solicitacao, aluno, escola_origem)

    assert emails_enviados == [
        "adm@terceirizada.com",
        "origem@escola.com",
    ]


def test_email_cancelamento_funciona_sem_rastro_terceirizada(monkeypatch):
    emails_enviados = []

    monkeypatch.setattr(
        "src.dieta_especial.tasks.utils.processamentos.render_to_string",
        lambda *args, **kwargs: "<html></html>",
    )
    monkeypatch.setattr(
        "src.dieta_especial.tasks.utils.processamentos.envia_email_unico",
        lambda **kwargs: emails_enviados.append(kwargs["email"]),
    )

    solicitacao = SimpleNamespace(
        id_externo="ABC12",
        rastro_terceirizada=None,
    )
    aluno = SimpleNamespace(nome="Aluno Teste", codigo_eol="1234567")
    escola_origem = SimpleNamespace(
        nome="Escola Origem",
        contato=SimpleNamespace(email="origem@escola.com"),
    )

    _enviar_email_para_adm_terceirizada_e_escola(solicitacao, aluno, escola_origem)

    assert emails_enviados == ["origem@escola.com"]
