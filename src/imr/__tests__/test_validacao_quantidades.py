from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest

from src.imr.services.validacao_quantidades import (
    identificar_campos_quantidades,
    validar_soma_quantidades,
)

UUID_SERVIVEL = UUID("11111111-1111-4111-8111-111111111111")
UUID_REPOSICAO = UUID("22222222-2222-4222-8222-222222222222")
UUID_OUTRO = UUID("33333333-3333-4333-8333-333333333333")
MENSAGEM_ERRO = (
    "A soma da quantidade servível e da quantidade para "
    "reposição/adequação não pode ultrapassar a maior "
    "frequência registrada no período."
)


def criar_tipo_ocorrencia(
    titulo="QUANTIDADE/QUALIDADE DE UTENSÍLIOS DE MESA",
    incluir_servivel=True,
    tipo_reposicao="Campo Numérico",
):
    campos = [
        SimpleNamespace(
            uuid=UUID_REPOSICAO,
            titulo="Quantidade para reposição/adequação",
            tipo_pergunta=SimpleNamespace(nome=tipo_reposicao),
        ),
    ]
    if incluir_servivel:
        campos.append(
            SimpleNamespace(
                uuid=UUID_SERVIVEL,
                titulo="Quantidade estimada servível do item",
                tipo_pergunta=SimpleNamespace(nome="Campo Numérico"),
            )
        )
    return SimpleNamespace(
        titulo=titulo,
        parametrizacoes=Mock(select_related=Mock(return_value=campos)),
    )


def criar_respostas(servivel, reposicao, grupo=1):
    return [
        {"parametrizacao": str(UUID_SERVIVEL), "resposta": servivel, "grupo": grupo},
        {"parametrizacao": str(UUID_REPOSICAO), "resposta": reposicao, "grupo": grupo},
    ]


@pytest.mark.parametrize(
    "servivel, reposicao", [(500, 200), (500, 300), ("500", "300")]
)
def test_aceita_soma_menor_ou_igual_a_frequencia(servivel, reposicao):
    tipo = criar_tipo_ocorrencia()

    respostas = criar_respostas(servivel, reposicao)
    assert validar_soma_quantidades(tipo, respostas, 800) == []


def test_retorna_erro_quando_soma_ultrapassa_frequencia():
    tipo = criar_tipo_ocorrencia()

    assert validar_soma_quantidades(tipo, criar_respostas(500, 350), 800) == [
        {
            "parametrizacao": str(UUID_REPOSICAO),
            "grupo": 1,
            "erro": MENSAGEM_ERRO,
        }
    ]


def test_valida_grupos_individualmente_e_mantem_erros_dos_demais():
    tipo = criar_tipo_ocorrencia()
    respostas = (
        criar_respostas(500, 200, 1)
        + criar_respostas(600, 250, 2)
        + criar_respostas(700, 150, 3)
    )
    erros = validar_soma_quantidades(tipo, respostas, 800)
    assert [erro["grupo"] for erro in erros] == [2, 3]

    respostas_corrigidas = (
        criar_respostas(500, 200, 1)
        + criar_respostas(550, 250, 2)
        + criar_respostas(700, 150, 3)
    )
    erros = validar_soma_quantidades(tipo, respostas_corrigidas, 800)
    assert [erro["grupo"] for erro in erros] == [3]


def test_revalida_grupos_quando_frequencia_muda():
    tipo = criar_tipo_ocorrencia()
    respostas = criar_respostas(500, 300, 1) + criar_respostas(400, 250, 2)

    assert validar_soma_quantidades(tipo, respostas, 800) == []
    erros = validar_soma_quantidades(tipo, respostas, 600)
    assert [erro["grupo"] for erro in erros] == [1, 2]
    assert validar_soma_quantidades(tipo, respostas, 900) == []


@pytest.mark.parametrize(
    "opcoes",
    [
        {"incluir_servivel": False},
        {"tipo_reposicao": "Campo de Texto Simples"},
        {"titulo": "QUANTIDADE DE MOBILIÁRIOS"},
    ],
)
def test_ignora_perguntas_sem_parametrizacao_aplicavel(opcoes):
    tipo = criar_tipo_ocorrencia(**opcoes)

    assert identificar_campos_quantidades(tipo) is None
    assert validar_soma_quantidades(tipo, criar_respostas(500, 350), 800) == []


def test_ignora_respostas_de_outros_campos():
    tipo = criar_tipo_ocorrencia()
    respostas = criar_respostas(500, 300) + [
        {"parametrizacao": str(UUID_OUTRO), "resposta": 999, "grupo": 1}
    ]

    assert validar_soma_quantidades(tipo, respostas, 800) == []


@pytest.mark.parametrize("frequencia", [None, 800])
def test_ignora_soma_sem_frequencia_ou_resposta(frequencia):
    tipo = criar_tipo_ocorrencia()
    respostas = criar_respostas(None, 350)

    assert validar_soma_quantidades(tipo, respostas, frequencia) == []
