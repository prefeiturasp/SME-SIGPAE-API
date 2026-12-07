import datetime
import json

import pytest
from model_bakery import baker
from rest_framework import status

from src.dados_comuns import constants
from src.pos_recebimento.models import (
    AnexoMemorandoOcorrencia,
    LoteMemorandoOcorrencia,
    MemorandoOcorrencia,
)

pytestmark = pytest.mark.django_db

ANEXO_BASE64_PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ"
    "AAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def _post_json(client, url, payload):
    return client.post(
        url,
        content_type="application/json",
        data=json.dumps(payload),
    )


def _cria_usuario_escola(django_user_model, nome_perfil, email):
    """Cria usuário com vínculo ativo em uma Escola e perfil informado."""
    usuario = django_user_model.objects.create_user(
        username=email,
        password=constants.DJANGO_ADMIN_PASSWORD,
        email=email,
        registro_funcional="1234567",
        nome="Usuário da Unidade Educacional",
    )
    escola = baker.make("Escola")
    perfil = baker.make("Perfil", nome=nome_perfil, ativo=True)
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=escola,
        perfil=perfil,
        data_inicial=datetime.date.today(),
        ativo=True,
    )
    return usuario, escola


def _payload_memorando(unidade_medida):
    return {
        "categoria": MemorandoOcorrencia.CATEGORIA_NAO_PERECIVEIS,
        "produto": "Arroz Tipo 1",
        "tipo_ocorrencia": MemorandoOcorrencia.TIPO_RECLAMACAO_QUALIDADE,
        "motivo": MemorandoOcorrencia.MOTIVO_ALTERACAO_TEXTURA,
        "descricao_detalhada": "",
        "unidade_medida": str(unidade_medida.uuid),
        "lotes": [
            {
                "lote": "LOTE-001",
                "marca": "Marca A",
                "data_fabricacao": "01/01/2026",
                "data_validade": "01/01/2027",
                "quantidade_problema_devolucao": "10.50",
            },
            {
                "lote": "LOTE-002",
                "marca": "Marca B",
                "data_fabricacao": "02/02/2026",
                "data_validade": "02/02/2027",
                "quantidade_problema_devolucao": "2.50",
            },
        ],
        "anexos": [{"nome": "foto.png", "arquivo": ANEXO_BASE64_PNG}],
    }


@pytest.fixture
def unidade_medida():
    return baker.make(
        "pre_recebimento.UnidadeMedida",
        nome="QUILOGRAMA",
        abreviacao="kg",
    )


@pytest.fixture
def usuario_diretor_ue(django_user_model):
    usuario, escola = _cria_usuario_escola(
        django_user_model,
        constants.DIRETOR_UE,
        "diretor.ue@test.com",
    )
    return usuario, escola


@pytest.fixture
def client_diretor_ue(client, usuario_diretor_ue):
    client.login(
        username=usuario_diretor_ue[0].username,
        password=constants.DJANGO_ADMIN_PASSWORD,
    )
    return client, usuario_diretor_ue


def test_registrar_memorando_ocorrencia_201(client_diretor_ue, unidade_medida):
    client, (usuario, escola) = client_diretor_ue

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida),
    )

    assert response.status_code == status.HTTP_201_CREATED
    memorando = MemorandoOcorrencia.objects.get(uuid=response.json()["uuid"])
    assert memorando.escola == escola
    assert memorando.criado_por == usuario
    assert memorando.produto == "Arroz Tipo 1"
    assert memorando.motivo == MemorandoOcorrencia.MOTIVO_ALTERACAO_TEXTURA
    assert memorando.lotes.count() == 2
    assert memorando.anexos.count() == 1
    assert AnexoMemorandoOcorrencia.objects.count() == 1
    body = response.json()
    assert body["lotes"][0]["lote"] == "LOTE-001"
    assert body["lotes"][1]["lote"] == "LOTE-002"
    assert body["motivo"] == MemorandoOcorrencia.MOTIVO_ALTERACAO_TEXTURA
    assert body["motivo_display"]
    assert body["quantidade_total_problema_devolucao"] == "13.00"
    assert len(body["anexos"]) == 1


def test_registrar_memorando_ocorrencia_administrador_ue(
    client,
    django_user_model,
    unidade_medida,
):
    usuario, escola = _cria_usuario_escola(
        django_user_model,
        constants.ADMINISTRADOR_UE,
        "administrador.ue@test.com",
    )
    client.login(
        username=usuario.username,
        password=constants.DJANGO_ADMIN_PASSWORD,
    )

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida),
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert (
        MemorandoOcorrencia.objects.get(uuid=response.json()["uuid"]).escola == escola
    )


def test_registrar_memorando_ocorrencia_sem_permissao(
    client, django_user_model, unidade_medida
):
    usuario = django_user_model.objects.create_user(
        username="codae@test.com",
        password=constants.DJANGO_ADMIN_PASSWORD,
        email="codae@test.com",
        registro_funcional="7654321",
        nome="Usuário CODAE",
    )
    perfil = baker.make("Perfil", nome=constants.DILOG_QUALIDADE, ativo=True)
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=baker.make("Codae"),
        perfil=perfil,
        data_inicial=datetime.date.today(),
        ativo=True,
    )
    client.login(
        username=usuario.username,
        password=constants.DJANGO_ADMIN_PASSWORD,
    )

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida),
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_registrar_memorando_ocorrencia_campos_obrigatorios(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload.pop("produto")
    payload.pop("lotes")

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "produto" in response.json()
    assert "lotes" in response.json()


def test_registrar_memorando_ocorrencia_quantidade_negativa(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["lotes"][0]["quantidade_problema_devolucao"] = "-1.00"

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "lotes" in response.json()


def test_registrar_memorando_ocorrencia_categoria_flv_sem_motivo_valido(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["categoria"] = MemorandoOcorrencia.CATEGORIA_FLV

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "motivo" in response.json()


def test_registrar_memorando_ocorrencia_datas_formato_brasileiro(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida),
    )

    assert response.status_code == status.HTTP_201_CREATED
    lote = LoteMemorandoOcorrencia.objects.get(lote="LOTE-001")
    assert lote.data_fabricacao == datetime.date(2026, 1, 1)
    assert lote.data_validade == datetime.date(2027, 1, 1)
    assert str(lote.quantidade_problema_devolucao) == "10.50"


def test_lotes_persistidos_na_ordem_informada(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida),
    )

    assert response.status_code == status.HTTP_201_CREATED
    memorando = MemorandoOcorrencia.objects.get(uuid=response.json()["uuid"])
    assert list(memorando.lotes.values_list("ordem", flat=True)) == [1, 2]


def test_registrar_memorando_ocorrencia_persiste_unidade_medida(
    client_diretor_ue, unidade_medida
):
    """A unidade informada é salva no memorando e devolvida na resposta."""
    client, _ = client_diretor_ue

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida),
    )

    assert response.status_code == status.HTTP_201_CREATED
    memorando = MemorandoOcorrencia.objects.get(uuid=response.json()["uuid"])
    assert memorando.unidade_medida == unidade_medida
    assert response.json()["unidade_medida"] == {
        "uuid": str(unidade_medida.uuid),
        "nome": unidade_medida.nome,
        "abreviacao": unidade_medida.abreviacao,
    }


def test_registrar_memorando_ocorrencia_unidade_medida_inexistente(
    client_diretor_ue, unidade_medida
):
    """UUID de unidade que não existe → 400."""
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["unidade_medida"] = "00000000-0000-0000-0000-000000000000"

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "unidade_medida" in response.json()


def test_registrar_memorando_ocorrencia_lotes_duplicados(
    client_diretor_ue, unidade_medida
):
    """Dois lotes com mesma combinação lote/marca/fabricação/validade → 400."""
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["lotes"][1] = {
        **payload["lotes"][0],
        "quantidade_problema_devolucao": "5.00",
    }

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "lotes" in response.json()
    assert "duplicados" in response.json()["lotes"][0].lower()
    assert MemorandoOcorrencia.objects.count() == 0


def test_motivo_outros_exige_descricao(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["motivo"] = MemorandoOcorrencia.MOTIVO_OUTROS
    payload["descricao_detalhada"] = ""

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "descricao_detalhada" in response.json()


def test_motivo_outros_com_descricao_ok(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["motivo"] = MemorandoOcorrencia.MOTIVO_OUTROS
    payload["descricao_detalhada"] = "Detalhamento do motivo."

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_201_CREATED


def test_tipo_invalido_para_categoria(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["categoria"] = (
        MemorandoOcorrencia.CATEGORIA_PERECIVEIS_RESFRIADOS_CONGELADOS
    )
    payload["tipo_ocorrencia"] = MemorandoOcorrencia.TIPO_DEVOLUCAO_ALIMENTO_PROPRIO
    payload["motivo"] = MemorandoOcorrencia.MOTIVO_CARACTERISTICAS_ALTERADAS

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "tipo_ocorrencia" in response.json()


def test_motivo_invalido_para_combinacao(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["tipo_ocorrencia"] = MemorandoOcorrencia.TIPO_DEVOLUCAO_ALIMENTO_PROPRIO
    payload["motivo"] = MemorandoOcorrencia.MOTIVO_ALTERACAO_TEXTURA

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "motivo" in response.json()


def test_anexo_extensao_invalida(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["anexos"] = [{"nome": "doc.txt", "arquivo": ANEXO_BASE64_PNG}]

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "anexos" in response.json()


def test_anexos_lista_vazia(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["anexos"] = []

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "anexos" in response.json()


def test_opcoes_retorna_estrutura(client_diretor_ue):
    client, _ = client_diretor_ue

    response = client.get("/pos-recebimento/memorandos-ocorrencia/opcoes/")

    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert {
        "categorias",
        "tipos_ocorrencia",
        "motivos",
        "tipos_por_categoria",
        "motivos_por_categoria_e_tipo",
        "motivos_que_exigem_descricao",
    } <= set(data.keys())
    assert "OUTROS" in data["motivos_que_exigem_descricao"]
    assert "CARACTERISTICAS_ALTERADAS" in data["motivos_que_exigem_descricao"]
    assert (
        MemorandoOcorrencia.MOTIVO_ALTERACAO_TEXTURA
        in data["motivos_por_categoria_e_tipo"]["NAO_PERECIVEIS"][
            "RECLAMACAO_QUALIDADE"
        ]
    )
    assert data["tipos_que_exigem_quantidade_minima"] == [
        MemorandoOcorrencia.TIPO_RETIRADA_ALIMENTO_IMPROPRIO
    ]
    assert data["quantidade_minima_retirada_kg"] == 10
    assert data["tipos_por_categoria"]["FLV"] == [
        MemorandoOcorrencia.TIPO_RECLAMACAO_QUALIDADE
    ]
    assert data["motivos_por_categoria_e_tipo"]["FLV"][
        MemorandoOcorrencia.TIPO_RECLAMACAO_QUALIDADE
    ] == [MemorandoOcorrencia.MOTIVO_CARACTERISTICAS_ALTERADAS]
    assert data["categorias_sem_lote"] == [MemorandoOcorrencia.CATEGORIA_FLV]


def _payload_quantidade_devolucao_kg(unidade_medida, quantidade_total):
    payload = _payload_memorando(unidade_medida)
    payload["tipo_ocorrencia"] = MemorandoOcorrencia.TIPO_RETIRADA_ALIMENTO_IMPROPRIO
    payload["lotes"] = [
        {
            "lote": "LOTE-001",
            "marca": "Marca A",
            "data_fabricacao": "01/01/2026",
            "data_validade": "01/01/2027",
            "quantidade_problema_devolucao": str(quantidade_total),
        }
    ]
    return payload


def test_quantidade_devolucao_abaixo_do_minimo(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    payload = _payload_quantidade_devolucao_kg(unidade_medida, "9.99")

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "quantidade_problema_devolucao" in response.json()


def test_quantidade_devolucao_no_minimo_ok(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    payload = _payload_quantidade_devolucao_kg(unidade_medida, "10.00")

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_201_CREATED


def test_quantidade_devolucao_em_outra_unidade_nao_valida_minimo(client_diretor_ue):
    client, _ = client_diretor_ue
    unidade = baker.make(
        "pre_recebimento.UnidadeMedida",
        nome="LITRO",
        abreviacao="L",
    )
    payload = _payload_quantidade_devolucao_kg(unidade, "1.00")

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_201_CREATED


def _payload_memorando_flv(unidade_medida):
    return {
        "categoria": MemorandoOcorrencia.CATEGORIA_FLV,
        "produto": "BANANA NANICA",
        "tipo_ocorrencia": MemorandoOcorrencia.TIPO_RECLAMACAO_QUALIDADE,
        "motivo": MemorandoOcorrencia.MOTIVO_CARACTERISTICAS_ALTERADAS,
        "descricao_detalhada": "Frutas muito maduras e amassadas.",
        "unidade_medida": str(unidade_medida.uuid),
        "lotes": [{"quantidade_problema_devolucao": "15.50"}],
        "anexos": [{"nome": "foto.png", "arquivo": ANEXO_BASE64_PNG}],
    }


def test_registrar_memorando_ocorrencia_flv_201(client_diretor_ue, unidade_medida):
    client, (usuario, escola) = client_diretor_ue

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando_flv(unidade_medida),
    )

    assert response.status_code == status.HTTP_201_CREATED
    body = response.json()
    memorando = MemorandoOcorrencia.objects.get(uuid=body["uuid"])
    assert memorando.escola == escola
    assert memorando.criado_por == usuario
    assert memorando.categoria == MemorandoOcorrencia.CATEGORIA_FLV
    assert memorando.lotes.count() == 1
    item = memorando.lotes.first()
    assert item.lote == ""
    assert item.marca == ""
    assert item.data_fabricacao is None
    assert item.data_validade is None
    assert str(item.quantidade_problema_devolucao) == "15.50"
    assert str(item) == f"Item do Memorando {memorando.uuid}"
    assert body["quantidade_total_problema_devolucao"] == "15.50"


@pytest.mark.parametrize(
    "tipo_ocorrencia",
    [
        MemorandoOcorrencia.TIPO_RETIRADA_ALIMENTO_IMPROPRIO,
        MemorandoOcorrencia.TIPO_DEVOLUCAO_ALIMENTO_PROPRIO,
    ],
)
def test_registrar_memorando_ocorrencia_flv_rejeita_outros_tipos(
    client_diretor_ue, unidade_medida, tipo_ocorrencia
):
    client, _ = client_diretor_ue
    payload = _payload_memorando_flv(unidade_medida)
    payload["tipo_ocorrencia"] = tipo_ocorrencia

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "tipo_ocorrencia" in response.json()


def test_registrar_memorando_ocorrencia_flv_exige_descricao_detalhada(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    payload = _payload_memorando_flv(unidade_medida)
    payload["descricao_detalhada"] = "   "

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "descricao_detalhada" in response.json()


def test_registrar_memorando_ocorrencia_flv_rejeita_multiplos_lotes(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    payload = _payload_memorando_flv(unidade_medida)
    payload["lotes"].append({"quantidade_problema_devolucao": "5.00"})

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "lotes" in response.json()


def test_registrar_memorando_ocorrencia_flv_descarta_residuos_lote(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    payload = _payload_memorando_flv(unidade_medida)
    payload["lotes"] = [
        {
            "lote": "LOTE-RESIDUO",
            "marca": "MARCA RESIDUO",
            "data_fabricacao": "01/01/2026",
            "data_validade": "01/01/2027",
            "quantidade_problema_devolucao": "8.00",
        }
    ]

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_201_CREATED
    memorando = MemorandoOcorrencia.objects.get(uuid=response.json()["uuid"])
    item = memorando.lotes.first()
    assert item.lote == ""
    assert item.marca == ""
    assert item.data_fabricacao is None
    assert item.data_validade is None
    assert str(item.quantidade_problema_devolucao) == "8.00"


@pytest.mark.parametrize(
    "campo_faltante",
    ["lote", "marca", "data_fabricacao", "data_validade"],
)
def test_registrar_memorando_ocorrencia_nao_flv_exige_dados_lote(
    client_diretor_ue, unidade_medida, campo_faltante
):
    client, _ = client_diretor_ue
    payload = _payload_memorando(unidade_medida)
    payload["lotes"][0].pop(campo_faltante)

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "lotes" in response.json()
