import datetime
import json

import pytest
from model_bakery import baker
from rest_framework import status

from src.dados_comuns import constants
from src.pos_recebimento.models import (
    AnexoOcorrenciaMemorando,
    LoteOcorrenciaMemorando,
    MemorandoOcorrencia,
    OcorrenciaMemorando,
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


def _cria_usuario_escola(
    django_user_model, nome_perfil, email, registro_funcional="1234567"
):
    """Cria usuário com vínculo ativo em uma Escola e perfil informado."""
    usuario = django_user_model.objects.create_user(
        username=email,
        password=constants.DJANGO_ADMIN_PASSWORD,
        email=email,
        registro_funcional=registro_funcional,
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


def _payload_ocorrencia(unidade_medida):
    return {
        "categoria": OcorrenciaMemorando.CATEGORIA_NAO_PERECIVEIS,
        "produto": "Arroz Tipo 1",
        "tipo_ocorrencia": OcorrenciaMemorando.TIPO_RECLAMACAO_QUALIDADE,
        "motivo": OcorrenciaMemorando.MOTIVO_ALTERACAO_TEXTURA,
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


def _payload_memorando(unidade_medida, ocorrencias=None):
    return {
        "ocorrencias": (
            ocorrencias
            if ocorrencias is not None
            else [_payload_ocorrencia(unidade_medida)]
        )
    }


def _payload_ocorrencia_flv(unidade_medida):
    return {
        "categoria": OcorrenciaMemorando.CATEGORIA_FLV,
        "produto": "BANANA NANICA",
        "tipo_ocorrencia": OcorrenciaMemorando.TIPO_RECLAMACAO_QUALIDADE,
        "motivo": OcorrenciaMemorando.MOTIVO_CARACTERISTICAS_ALTERADAS,
        "descricao_detalhada": "Frutas muito maduras e amassadas.",
        "unidade_medida": str(unidade_medida.uuid),
        "lotes": [{"quantidade_problema_devolucao": "15.50"}],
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
    assert memorando.ocorrencias.count() == 1

    ocorrencia = memorando.ocorrencias.first()
    assert ocorrencia.ordem == 1
    assert ocorrencia.produto == "Arroz Tipo 1"
    assert ocorrencia.motivo == OcorrenciaMemorando.MOTIVO_ALTERACAO_TEXTURA
    assert ocorrencia.lotes.count() == 2
    assert ocorrencia.anexos.count() == 1
    assert AnexoOcorrenciaMemorando.objects.count() == 1

    body = response.json()
    assert len(body["ocorrencias"]) == 1
    oc_body = body["ocorrencias"][0]
    assert oc_body["ordem"] == 1
    assert oc_body["lotes"][0]["lote"] == "LOTE-001"
    assert oc_body["lotes"][1]["lote"] == "LOTE-002"
    assert oc_body["motivo"] == OcorrenciaMemorando.MOTIVO_ALTERACAO_TEXTURA
    assert oc_body["motivo_display"]
    assert oc_body["quantidade_total_problema_devolucao"] == "13.00"
    assert len(oc_body["anexos"]) == 1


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


@pytest.mark.parametrize("payload", [{}, {"ocorrencias": []}])
def test_registrar_memorando_ocorrencias_vazia_ou_ausente(client_diretor_ue, payload):
    client, _ = client_diretor_ue

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        payload,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "ocorrencias" in response.json()


def test_registrar_memorando_ocorrencia_campos_obrigatorios(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia.pop("produto")
    ocorrencia.pop("lotes")

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    erros = response.json()["ocorrencias"][0]
    assert "produto" in erros
    assert "lotes" in erros


def test_registrar_memorando_ocorrencia_quantidade_negativa(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["lotes"][0]["quantidade_problema_devolucao"] = "-1.00"

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "lotes" in response.json()["ocorrencias"][0]


def test_registrar_memorando_ocorrencia_categoria_flv_sem_motivo_valido(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["categoria"] = OcorrenciaMemorando.CATEGORIA_FLV

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "motivo" in response.json()["ocorrencias"][0]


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
    lote = LoteOcorrenciaMemorando.objects.get(lote="LOTE-001")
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
    ocorrencia = memorando.ocorrencias.first()
    assert list(ocorrencia.lotes.values_list("ordem", flat=True)) == [1, 2]


def test_registrar_memorando_ocorrencia_persiste_unidade_medida(
    client_diretor_ue, unidade_medida
):
    """A unidade informada é salva na ocorrência e devolvida na resposta."""
    client, _ = client_diretor_ue

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida),
    )

    assert response.status_code == status.HTTP_201_CREATED
    memorando = MemorandoOcorrencia.objects.get(uuid=response.json()["uuid"])
    ocorrencia = memorando.ocorrencias.first()
    assert ocorrencia.unidade_medida == unidade_medida
    assert response.json()["ocorrencias"][0]["unidade_medida"] == {
        "uuid": str(unidade_medida.uuid),
        "nome": unidade_medida.nome,
        "abreviacao": unidade_medida.abreviacao,
    }


def test_registrar_memorando_ocorrencia_unidade_medida_inexistente(
    client_diretor_ue, unidade_medida
):
    """UUID de unidade que não existe -> 400."""
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["unidade_medida"] = "00000000-0000-0000-0000-000000000000"

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "unidade_medida" in response.json()["ocorrencias"][0]


def test_registrar_memorando_ocorrencia_lotes_duplicados(
    client_diretor_ue, unidade_medida
):
    """Dois lotes com mesma combinação lote/marca/fabricação/validade na mesma ocorrência -> 400."""
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["lotes"][1] = {
        **ocorrencia["lotes"][0],
        "quantidade_problema_devolucao": "5.00",
    }

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    erros = response.json()["ocorrencias"][0]
    assert "lotes" in erros
    assert "duplicados" in erros["lotes"][0].lower()
    assert MemorandoOcorrencia.objects.count() == 0
    assert OcorrenciaMemorando.objects.count() == 0


def test_motivo_outros_exige_descricao(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["motivo"] = OcorrenciaMemorando.MOTIVO_OUTROS
    ocorrencia["descricao_detalhada"] = ""

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "descricao_detalhada" in response.json()["ocorrencias"][0]


def test_motivo_outros_com_descricao_ok(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["motivo"] = OcorrenciaMemorando.MOTIVO_OUTROS
    ocorrencia["descricao_detalhada"] = "Detalhamento do motivo."

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_201_CREATED


def test_tipo_invalido_para_categoria(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["categoria"] = (
        OcorrenciaMemorando.CATEGORIA_PERECIVEIS_RESFRIADOS_CONGELADOS
    )
    ocorrencia["tipo_ocorrencia"] = OcorrenciaMemorando.TIPO_DEVOLUCAO_ALIMENTO_PROPRIO
    ocorrencia["motivo"] = OcorrenciaMemorando.MOTIVO_CARACTERISTICAS_ALTERADAS

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "tipo_ocorrencia" in response.json()["ocorrencias"][0]


def test_motivo_invalido_para_combinacao(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["tipo_ocorrencia"] = OcorrenciaMemorando.TIPO_DEVOLUCAO_ALIMENTO_PROPRIO
    ocorrencia["motivo"] = OcorrenciaMemorando.MOTIVO_ALTERACAO_TEXTURA

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "motivo" in response.json()["ocorrencias"][0]


def test_anexo_extensao_invalida(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["anexos"] = [{"nome": "doc.txt", "arquivo": ANEXO_BASE64_PNG}]

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "anexos" in response.json()["ocorrencias"][0]


def test_anexos_lista_vazia(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["anexos"] = []

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "anexos" in response.json()["ocorrencias"][0]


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
        OcorrenciaMemorando.MOTIVO_ALTERACAO_TEXTURA
        in data["motivos_por_categoria_e_tipo"]["NAO_PERECIVEIS"][
            "RECLAMACAO_QUALIDADE"
        ]
    )
    assert data["tipos_que_exigem_quantidade_minima"] == [
        OcorrenciaMemorando.TIPO_RETIRADA_ALIMENTO_IMPROPRIO
    ]
    assert data["quantidade_minima_retirada_kg"] == 10
    assert data["tipos_por_categoria"]["FLV"] == [
        OcorrenciaMemorando.TIPO_RECLAMACAO_QUALIDADE
    ]
    assert data["motivos_por_categoria_e_tipo"]["FLV"][
        OcorrenciaMemorando.TIPO_RECLAMACAO_QUALIDADE
    ] == [OcorrenciaMemorando.MOTIVO_CARACTERISTICAS_ALTERADAS]
    assert data["categorias_sem_lote"] == [OcorrenciaMemorando.CATEGORIA_FLV]


def _payload_ocorrencia_retirada_kg(unidade_medida, quantidade_total):
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["tipo_ocorrencia"] = OcorrenciaMemorando.TIPO_RETIRADA_ALIMENTO_IMPROPRIO
    ocorrencia["lotes"] = [
        {
            "lote": "LOTE-001",
            "marca": "Marca A",
            "data_fabricacao": "01/01/2026",
            "data_validade": "01/01/2027",
            "quantidade_problema_devolucao": str(quantidade_total),
        }
    ]
    return ocorrencia


def test_quantidade_devolucao_abaixo_do_minimo(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia_retirada_kg(unidade_medida, "9.99")

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "quantidade_problema_devolucao" in response.json()["ocorrencias"][0]


def test_quantidade_devolucao_no_minimo_ok(client_diretor_ue, unidade_medida):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia_retirada_kg(unidade_medida, "10.00")

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_201_CREATED


def test_quantidade_devolucao_em_outra_unidade_nao_valida_minimo(client_diretor_ue):
    client, _ = client_diretor_ue
    unidade = baker.make(
        "pre_recebimento.UnidadeMedida",
        nome="LITRO",
        abreviacao="L",
    )
    ocorrencia = _payload_ocorrencia_retirada_kg(unidade, "1.00")

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_201_CREATED


def test_registrar_memorando_ocorrencia_flv_201(client_diretor_ue, unidade_medida):
    client, (usuario, escola) = client_diretor_ue

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [_payload_ocorrencia_flv(unidade_medida)]),
    )

    assert response.status_code == status.HTTP_201_CREATED
    body = response.json()
    memorando = MemorandoOcorrencia.objects.get(uuid=body["uuid"])
    assert memorando.escola == escola
    assert memorando.criado_por == usuario

    ocorrencia = memorando.ocorrencias.first()
    assert ocorrencia.categoria == OcorrenciaMemorando.CATEGORIA_FLV
    assert ocorrencia.lotes.count() == 1
    item = ocorrencia.lotes.first()
    assert item.lote == ""
    assert item.marca == ""
    assert item.data_fabricacao is None
    assert item.data_validade is None
    assert str(item.quantidade_problema_devolucao) == "15.50"
    assert str(item) == f"Item da Ocorrência {ocorrencia.uuid}"
    assert body["ocorrencias"][0]["quantidade_total_problema_devolucao"] == "15.50"


@pytest.mark.parametrize(
    "tipo_ocorrencia",
    [
        OcorrenciaMemorando.TIPO_RETIRADA_ALIMENTO_IMPROPRIO,
        OcorrenciaMemorando.TIPO_DEVOLUCAO_ALIMENTO_PROPRIO,
    ],
)
def test_registrar_memorando_ocorrencia_flv_rejeita_outros_tipos(
    client_diretor_ue, unidade_medida, tipo_ocorrencia
):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia_flv(unidade_medida)
    ocorrencia["tipo_ocorrencia"] = tipo_ocorrencia

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "tipo_ocorrencia" in response.json()["ocorrencias"][0]


def test_registrar_memorando_ocorrencia_flv_exige_descricao_detalhada(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia_flv(unidade_medida)
    ocorrencia["descricao_detalhada"] = "   "

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "descricao_detalhada" in response.json()["ocorrencias"][0]


def test_registrar_memorando_ocorrencia_flv_rejeita_multiplos_lotes(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia_flv(unidade_medida)
    ocorrencia["lotes"].append({"quantidade_problema_devolucao": "5.00"})

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "lotes" in response.json()["ocorrencias"][0]


def test_registrar_memorando_ocorrencia_flv_descarta_residuos_lote(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue
    ocorrencia = _payload_ocorrencia_flv(unidade_medida)
    ocorrencia["lotes"] = [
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
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_201_CREATED
    memorando = MemorandoOcorrencia.objects.get(uuid=response.json()["uuid"])
    item = memorando.ocorrencias.first().lotes.first()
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
    ocorrencia = _payload_ocorrencia(unidade_medida)
    ocorrencia["lotes"][0].pop(campo_faltante)

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [ocorrencia]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "lotes" in response.json()["ocorrencias"][0]


def test_registrar_memorando_multiplas_ocorrencias_categorias_diferentes(
    client_diretor_ue, unidade_medida
):
    """História 161117: um único memorando com ocorrências de categorias diferentes."""
    client, (usuario, escola) = client_diretor_ue
    unidade_litro = baker.make(
        "pre_recebimento.UnidadeMedida",
        nome="LITRO",
        abreviacao="L",
    )
    ocorrencia_nao_perecivel = _payload_ocorrencia(unidade_medida)
    ocorrencia_flv = _payload_ocorrencia_flv(unidade_medida)
    ocorrencia_leve_leite = {
        "categoria": OcorrenciaMemorando.CATEGORIA_LEVE_LEITE,
        "produto": "LEITE EM PO",
        "tipo_ocorrencia": OcorrenciaMemorando.TIPO_DEVOLUCAO_ALIMENTO_PROPRIO,
        "motivo": OcorrenciaMemorando.MOTIVO_NAO_CONSEGUIRA_UTILIZAR,
        "descricao_detalhada": "",
        "unidade_medida": str(unidade_litro.uuid),
        "lotes": [
            {
                "lote": "LOTE-LL-1",
                "marca": "MARCA LL",
                "data_fabricacao": "05/03/2026",
                "data_validade": "05/09/2026",
                "quantidade_problema_devolucao": "4.00",
            }
        ],
        "anexos": [
            {"nome": "foto_ll_1.png", "arquivo": ANEXO_BASE64_PNG},
            {"nome": "foto_ll_2.png", "arquivo": ANEXO_BASE64_PNG},
        ],
    }

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(
            unidade_medida,
            [ocorrencia_nao_perecivel, ocorrencia_flv, ocorrencia_leve_leite],
        ),
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert MemorandoOcorrencia.objects.count() == 1
    assert OcorrenciaMemorando.objects.count() == 3

    memorando = MemorandoOcorrencia.objects.get(uuid=response.json()["uuid"])
    assert memorando.escola == escola
    assert memorando.criado_por == usuario

    ocorrencias = list(memorando.ocorrencias.all())
    assert [oc.ordem for oc in ocorrencias] == [1, 2, 3]
    assert [oc.categoria for oc in ocorrencias] == [
        OcorrenciaMemorando.CATEGORIA_NAO_PERECIVEIS,
        OcorrenciaMemorando.CATEGORIA_FLV,
        OcorrenciaMemorando.CATEGORIA_LEVE_LEITE,
    ]
    assert ocorrencias[0].lotes.count() == 2
    assert ocorrencias[0].anexos.count() == 1
    assert ocorrencias[1].lotes.count() == 1
    assert ocorrencias[1].anexos.count() == 1
    assert ocorrencias[2].lotes.count() == 1
    assert ocorrencias[2].anexos.count() == 2

    body = response.json()
    assert len(body["ocorrencias"]) == 3
    assert body["ocorrencias"][0]["quantidade_total_problema_devolucao"] == "13.00"
    assert body["ocorrencias"][1]["quantidade_total_problema_devolucao"] == "15.50"
    assert body["ocorrencias"][2]["quantidade_total_problema_devolucao"] == "4.00"


def test_lotes_identicos_em_ocorrencias_diferentes_permitido(
    client_diretor_ue, unidade_medida
):
    """Lotes idênticos em ocorrências distintas do mesmo memorando são permitidos."""
    client, _ = client_diretor_ue
    oc1 = _payload_ocorrencia(unidade_medida)
    oc1["lotes"] = [oc1["lotes"][0]]
    oc2 = _payload_ocorrencia(unidade_medida)
    oc2["produto"] = "FEIJAO CARIOCA"
    oc2["lotes"] = [oc2["lotes"][0]]

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [oc1, oc2]),
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert MemorandoOcorrencia.objects.count() == 1
    assert OcorrenciaMemorando.objects.count() == 2


def test_quantidade_minima_validada_individualmente_por_ocorrencia(
    client_diretor_ue, unidade_medida
):
    """Duas ocorrências de retirada em kg com 6 kg cada (< 10 kg) não somam entre si."""
    client, _ = client_diretor_ue
    oc1 = _payload_ocorrencia_retirada_kg(unidade_medida, "6.00")
    oc2 = _payload_ocorrencia_retirada_kg(unidade_medida, "6.00")
    oc2["produto"] = "FEIJAO PRETO"

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [oc1, oc2]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "quantidade_problema_devolucao" in response.json()["ocorrencias"][0]
    assert "quantidade_problema_devolucao" in response.json()["ocorrencias"][1]
    assert MemorandoOcorrencia.objects.count() == 0
    assert OcorrenciaMemorando.objects.count() == 0


def test_erro_segunda_ocorrencia_desfaz_toda_transacao(
    client_diretor_ue, unidade_medida
):
    """Se a 2ª ocorrência falhar na validação, nenhum registro é persistido."""
    client, _ = client_diretor_ue
    oc1 = _payload_ocorrencia(unidade_medida)
    oc2 = _payload_ocorrencia_flv(unidade_medida)
    oc2["descricao_detalhada"] = ""

    response = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida, [oc1, oc2]),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "descricao_detalhada" in response.json()["ocorrencias"][1]
    assert MemorandoOcorrencia.objects.count() == 0
    assert OcorrenciaMemorando.objects.count() == 0
    assert LoteOcorrenciaMemorando.objects.count() == 0
    assert AnexoOcorrenciaMemorando.objects.count() == 0


def _cria_memorando_com_ocorrencias(
    escola,
    usuario,
    unidade_medida,
    ocorrencias_dados,
    status_memorando=MemorandoOcorrencia.AGUARDANDO_ANALISE,
    criado_em=None,
):
    """Cria MemorandoOcorrencia com uma ou mais ocorrências para testes de listagem."""
    memorando = MemorandoOcorrencia.objects.create(
        escola=escola,
        criado_por=usuario,
    )
    if status_memorando != MemorandoOcorrencia.AGUARDANDO_ANALISE:
        MemorandoOcorrencia.objects.filter(pk=memorando.pk).update(
            status=status_memorando
        )
        memorando.refresh_from_db()
    if criado_em is not None:
        MemorandoOcorrencia.objects.filter(pk=memorando.pk).update(criado_em=criado_em)
        memorando.refresh_from_db()

    for ordem, dados in enumerate(ocorrencias_dados, start=1):
        OcorrenciaMemorando.objects.create(
            memorando=memorando,
            ordem=ordem,
            categoria=dados.get(
                "categoria", OcorrenciaMemorando.CATEGORIA_NAO_PERECIVEIS
            ),
            produto=dados.get("produto", "ARROZ TIPO 1"),
            tipo_ocorrencia=dados.get(
                "tipo_ocorrencia", OcorrenciaMemorando.TIPO_RECLAMACAO_QUALIDADE
            ),
            motivo=dados.get("motivo", OcorrenciaMemorando.MOTIVO_ALTERACAO_TEXTURA),
            descricao_detalhada=dados.get("descricao_detalhada", ""),
            unidade_medida=unidade_medida,
        )
    return memorando


def test_numero_sequencial_e_status_inicial_memorando(
    client_diretor_ue, unidade_medida
):
    client, _ = client_diretor_ue

    r1 = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida),
    )
    r2 = _post_json(
        client,
        "/pos-recebimento/memorandos-ocorrencia/",
        _payload_memorando(unidade_medida),
    )

    assert r1.status_code == status.HTTP_201_CREATED
    assert r2.status_code == status.HTTP_201_CREATED
    m1 = MemorandoOcorrencia.objects.get(uuid=r1.json()["uuid"])
    m2 = MemorandoOcorrencia.objects.get(uuid=r2.json()["uuid"])

    assert m1.numero == f"MEM/{m1.pk:04d}"
    assert m2.numero == f"MEM/{m2.pk:04d}"
    assert m1.numero != m2.numero
    assert str(m1.status) == MemorandoOcorrencia.AGUARDANDO_ANALISE
    assert r1.json()["numero"] == m1.numero
    assert r1.json()["status"] == MemorandoOcorrencia.AGUARDANDO_ANALISE
    assert r1.json()["status_display"] == "Aguardando Análise"


def test_opcoes_retorna_todos_os_cinco_status(client_diretor_ue):
    client, _ = client_diretor_ue

    response = client.get("/pos-recebimento/memorandos-ocorrencia/opcoes/")

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == [
        {"valor": "AGUARDANDO_ANALISE", "label": "Aguardando Análise"},
        {"valor": "APROVADO", "label": "Aprovado"},
        {"valor": "PENDENTE_CORRECAO", "label": "Pendente de Correção"},
        {"valor": "REPROVADO", "label": "Reprovado"},
        {"valor": "APROVADO_PARCIALMENTE", "label": "Aprovado Parcialmente"},
    ]


URL_LISTAGEM = "/pos-recebimento/memorandos-ocorrencia/listagem/"


def _cria_usuario_analise(django_user_model, nome_perfil, email, registro_funcional):
    """Cria usuário com vínculo ativo na CODAE e perfil de Análise."""
    usuario = django_user_model.objects.create_user(
        username=email,
        password=constants.DJANGO_ADMIN_PASSWORD,
        email=email,
        registro_funcional=registro_funcional,
        nome="Usuário CODAE",
    )
    perfil = baker.make("Perfil", nome=nome_perfil, ativo=True)
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=baker.make("Codae"),
        perfil=perfil,
        data_inicial=datetime.date.today(),
        ativo=True,
    )
    return usuario


def test_listar_memorandos_isola_escola_e_concatena_multiplas_ocorrencias(
    client_diretor_ue, django_user_model, unidade_medida
):
    client, (usuario, escola) = client_diretor_ue
    outro_usuario, outra_escola = _cria_usuario_escola(
        django_user_model,
        constants.DIRETOR_UE,
        "outro.diretor@test.com",
        registro_funcional="7654322",
    )

    memorando_escola = _cria_memorando_com_ocorrencias(
        escola,
        usuario,
        unidade_medida,
        [
            {
                "categoria": OcorrenciaMemorando.CATEGORIA_NAO_PERECIVEIS,
                "produto": "ARROZ BRANCO TIPO 1",
                "tipo_ocorrencia": OcorrenciaMemorando.TIPO_RETIRADA_ALIMENTO_IMPROPRIO,
            },
            {
                "categoria": (
                    OcorrenciaMemorando.CATEGORIA_PERECIVEIS_RESFRIADOS_CONGELADOS
                ),
                "produto": "FILE DE TILAPIA",
                "tipo_ocorrencia": OcorrenciaMemorando.TIPO_RECLAMACAO_QUALIDADE,
            },
            {
                "categoria": OcorrenciaMemorando.CATEGORIA_NAO_PERECIVEIS,
                "produto": "ARROZ BRANCO TIPO 1",
                "tipo_ocorrencia": OcorrenciaMemorando.TIPO_RETIRADA_ALIMENTO_IMPROPRIO,
            },
        ],
    )
    _cria_memorando_com_ocorrencias(
        outra_escola,
        outro_usuario,
        unidade_medida,
        [{"produto": "PRODUTO DE OUTRA ESCOLA"}],
    )

    response = _post_json(client, URL_LISTAGEM, {})

    assert response.status_code == status.HTTP_200_OK
    body = response.json()
    assert body["count"] == 1
    assert len(body["results"]) == 1
    item = body["results"][0]
    assert item["uuid"] == str(memorando_escola.uuid)
    assert item["numero"] == memorando_escola.numero
    assert item["categorias"] == [
        "Não Perecíveis",
        "Perecíveis - Resfriados e Congelados",
    ]
    assert item["produtos"] == ["ARROZ BRANCO TIPO 1", "FILE DE TILAPIA"]
    assert item["tipos_ocorrencia"] == [
        "Retirada de Alimento Impróprio para o Consumo",
        "Reclamação de Qualidade",
    ]
    assert item["data_registro"] == memorando_escola.criado_em.strftime("%d/%m/%Y")
    assert item["status"] == MemorandoOcorrencia.AGUARDANDO_ANALISE
    assert item["status_display"] == "Aguardando Análise"
    assert "dre" not in item
    assert "ue" not in item


def test_listar_memorandos_escola_ignora_dre_e_ues_do_body(
    client_diretor_ue, django_user_model, unidade_medida
):
    """Perfis Escola ignoram dre/unidades_educacionais e só veem a própria escola."""
    client, (usuario, escola) = client_diretor_ue
    outro_usuario, outra_escola = _cria_usuario_escola(
        django_user_model,
        constants.DIRETOR_UE,
        "diretor.outra@test.com",
        registro_funcional="7654323",
    )
    meu = _cria_memorando_com_ocorrencias(
        escola, usuario, unidade_medida, [{"produto": "ARROZ"}]
    )
    _cria_memorando_com_ocorrencias(
        outra_escola, outro_usuario, unidade_medida, [{"produto": "FEIJAO"}]
    )

    body = {
        "dre": str(outra_escola.diretoria_regional.uuid),
        "unidades_educacionais": [str(outra_escola.uuid)],
    }
    response = _post_json(client, URL_LISTAGEM, body)

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["count"] == 1
    assert response.json()["results"][0]["uuid"] == str(meu.uuid)


def test_listar_memorandos_administrador_ue_permitido(
    client, django_user_model, unidade_medida
):
    usuario, escola = _cria_usuario_escola(
        django_user_model,
        constants.ADMINISTRADOR_UE,
        "admin.listagem@test.com",
    )
    _cria_memorando_com_ocorrencias(
        escola, usuario, unidade_medida, [{"produto": "FEIJAO PRETO"}]
    )
    client.login(
        username=usuario.username,
        password=constants.DJANGO_ADMIN_PASSWORD,
    )

    response = _post_json(client, URL_LISTAGEM, {})

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["count"] == 1


def test_listar_memorandos_sem_permissao_e_anonimo(client, django_user_model):
    response_anon = _post_json(client, URL_LISTAGEM, {})
    assert response_anon.status_code in (
        status.HTTP_401_UNAUTHORIZED,
        status.HTTP_403_FORBIDDEN,
    )

    usuario = _cria_usuario_analise(
        django_user_model,
        constants.DILOG_CRONOGRAMA,
        "codae.cronograma@test.com",
        registro_funcional="9988776",
    )
    client.login(
        username=usuario.username,
        password=constants.DJANGO_ADMIN_PASSWORD,
    )

    response = _post_json(client, URL_LISTAGEM, {})
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert (
        response.json()["detail"]
        == "O seu perfil não tem permissão para consultar ocorrências."
    )


@pytest.mark.parametrize(
    "perfil",
    [constants.DILOG_QUALIDADE, constants.COORDENADOR_CODAE_DILOG_LOGISTICA],
)
def test_listar_memorandos_analise_retorna_dre_e_ue(
    client, django_user_model, unidade_medida, perfil
):
    """DILOG_QUALIDADE e COORDENADOR_CODAE_DILOG_LOGISTICA filtram por DRE+UEs."""
    diretor, escola = _cria_usuario_escola(
        django_user_model,
        constants.DIRETOR_UE,
        f"diretor.{perfil}@test.com",
        registro_funcional="1111222",
    )
    memorando = _cria_memorando_com_ocorrencias(
        escola, diretor, unidade_medida, [{"produto": "ARROZ"}]
    )

    usuario_analise = _cria_usuario_analise(
        django_user_model, perfil, f"analise.{perfil}@test.com", "3344556"
    )
    client.login(
        username=usuario_analise.username,
        password=constants.DJANGO_ADMIN_PASSWORD,
    )

    body = {
        "dre": str(escola.diretoria_regional.uuid),
        "unidades_educacionais": [str(escola.uuid)],
    }
    response = _post_json(client, URL_LISTAGEM, body)

    assert response.status_code == status.HTTP_200_OK
    results = response.json()["results"]
    assert len(results) == 1
    item = results[0]
    assert item["uuid"] == str(memorando.uuid)
    assert item["dre"] == escola.diretoria_regional.nome
    assert item["ue"] == escola.nome


def test_listar_memorandos_analise_sem_dre_retorna_400(client, django_user_model):
    usuario = _cria_usuario_analise(
        django_user_model,
        constants.DILOG_QUALIDADE,
        "analise.sem.dre@test.com",
        "4455667",
    )
    client.login(
        username=usuario.username,
        password=constants.DJANGO_ADMIN_PASSWORD,
    )

    response = _post_json(
        client,
        URL_LISTAGEM,
        {"unidades_educacionais": ["00000000-0000-0000-0000-000000000000"]},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "dre" in response.json()


@pytest.mark.parametrize("valor_ues", [None, [], "nao-lista"])
def test_listar_memorandos_analise_sem_unidades_retorna_400(
    client, django_user_model, valor_ues
):
    usuario = _cria_usuario_analise(
        django_user_model,
        constants.COORDENADOR_CODAE_DILOG_LOGISTICA,
        "analise.sem.ue@test.com",
        "5566778",
    )
    client.login(
        username=usuario.username,
        password=constants.DJANGO_ADMIN_PASSWORD,
    )

    body = {"dre": "00000000-0000-0000-0000-000000000000"}
    if valor_ues is not None:
        body["unidades_educacionais"] = valor_ues

    response = _post_json(client, URL_LISTAGEM, body)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "unidades_educacionais" in response.json()


def test_listar_memorandos_analise_filtra_por_dre_e_unidades(
    client, django_user_model, unidade_medida
):
    """Análise só vê memorandos da DRE informada e nas UEs selecionadas."""
    diretor_a, escola_a = _cria_usuario_escola(
        django_user_model, constants.DIRETOR_UE, "diretor.a@test.com", "1000001"
    )
    diretor_b, escola_b = _cria_usuario_escola(
        django_user_model, constants.DIRETOR_UE, "diretor.b@test.com", "1000002"
    )
    diretor_c, escola_c = _cria_usuario_escola(
        django_user_model, constants.DIRETOR_UE, "diretor.c@test.com", "1000003"
    )

    # Mesma DRE para A e B, DRE distinta para C
    escola_b.diretoria_regional = escola_a.diretoria_regional
    escola_b.save()

    mem_a = _cria_memorando_com_ocorrencias(
        escola_a, diretor_a, unidade_medida, [{"produto": "A"}]
    )
    _cria_memorando_com_ocorrencias(
        escola_b, diretor_b, unidade_medida, [{"produto": "B"}]
    )
    _cria_memorando_com_ocorrencias(
        escola_c, diretor_c, unidade_medida, [{"produto": "C"}]
    )

    usuario_analise = _cria_usuario_analise(
        django_user_model,
        constants.DILOG_QUALIDADE,
        "analise.filtro@test.com",
        "6677889",
    )
    client.login(
        username=usuario_analise.username,
        password=constants.DJANGO_ADMIN_PASSWORD,
    )

    body = {
        "dre": str(escola_a.diretoria_regional.uuid),
        "unidades_educacionais": [str(escola_a.uuid)],
    }
    response = _post_json(client, URL_LISTAGEM, body)

    assert response.status_code == status.HTTP_200_OK
    uuids = {item["uuid"] for item in response.json()["results"]}
    assert uuids == {str(mem_a.uuid)}


def test_filtrar_memorandos_por_categoria_produto_tipo_status_e_periodo(
    client_diretor_ue, unidade_medida
):
    client, (usuario, escola) = client_diretor_ue

    m1 = _cria_memorando_com_ocorrencias(
        escola,
        usuario,
        unidade_medida,
        [
            {
                "categoria": OcorrenciaMemorando.CATEGORIA_NAO_PERECIVEIS,
                "produto": "FEIJAO CARIOCA",
                "tipo_ocorrencia": OcorrenciaMemorando.TIPO_RETIRADA_ALIMENTO_IMPROPRIO,
            },
            {
                "categoria": OcorrenciaMemorando.CATEGORIA_NAO_PERECIVEIS,
                "produto": "FEIJAO PRETO",
                "tipo_ocorrencia": OcorrenciaMemorando.TIPO_RETIRADA_ALIMENTO_IMPROPRIO,
            },
        ],
        status_memorando=MemorandoOcorrencia.AGUARDANDO_ANALISE,
        criado_em=datetime.datetime(2026, 10, 1, 10, 0),
    )
    m2 = _cria_memorando_com_ocorrencias(
        escola,
        usuario,
        unidade_medida,
        [
            {
                "categoria": OcorrenciaMemorando.CATEGORIA_FLV,
                "produto": "BANANA PRATA",
                "tipo_ocorrencia": OcorrenciaMemorando.TIPO_RECLAMACAO_QUALIDADE,
            }
        ],
        status_memorando=MemorandoOcorrencia.APROVADO,
        criado_em=datetime.datetime(2026, 10, 15, 14, 0),
    )
    m3 = _cria_memorando_com_ocorrencias(
        escola,
        usuario,
        unidade_medida,
        [
            {
                "categoria": OcorrenciaMemorando.CATEGORIA_LEVE_LEITE,
                "produto": "LEITE EM PO INTEGRAL",
                "tipo_ocorrencia": OcorrenciaMemorando.TIPO_DEVOLUCAO_ALIMENTO_PROPRIO,
            }
        ],
        status_memorando=MemorandoOcorrencia.APROVADO_PARCIALMENTE,
        criado_em=datetime.datetime(2026, 10, 30, 9, 0),
    )

    # Filtro por categoria múltipla sem duplicidade
    resp_cat = _post_json(
        client,
        URL_LISTAGEM,
        {
            "categoria": [
                OcorrenciaMemorando.CATEGORIA_NAO_PERECIVEIS,
                OcorrenciaMemorando.CATEGORIA_FLV,
            ]
        },
    )
    assert resp_cat.status_code == status.HTTP_200_OK
    assert resp_cat.json()["count"] == 2
    assert {item["uuid"] for item in resp_cat.json()["results"]} == {
        str(m1.uuid),
        str(m2.uuid),
    }

    # Filtro por produto com acento (busca "feijão" encontra "FEIJAO") sem duplicar m1
    resp_prod = _post_json(client, URL_LISTAGEM, {"produto": "feijão"})
    assert resp_prod.status_code == status.HTTP_200_OK
    assert resp_prod.json()["count"] == 1
    assert resp_prod.json()["results"][0]["uuid"] == str(m1.uuid)

    # Filtro por tipo de ocorrência múltiplo
    resp_tipo = _post_json(
        client,
        URL_LISTAGEM,
        {
            "tipo_ocorrencia": [
                OcorrenciaMemorando.TIPO_DEVOLUCAO_ALIMENTO_PROPRIO,
                OcorrenciaMemorando.TIPO_RECLAMACAO_QUALIDADE,
            ]
        },
    )
    assert {item["uuid"] for item in resp_tipo.json()["results"]} == {
        str(m2.uuid),
        str(m3.uuid),
    }

    # Filtro por status múltiplo
    resp_status = _post_json(
        client,
        URL_LISTAGEM,
        {
            "status": [
                MemorandoOcorrencia.APROVADO,
                MemorandoOcorrencia.APROVADO_PARCIALMENTE,
            ]
        },
    )
    assert {item["uuid"] for item in resp_status.json()["results"]} == {
        str(m2.uuid),
        str(m3.uuid),
    }

    # Período apenas com De (inclusivo, sem limitar data final)
    resp_de = _post_json(client, URL_LISTAGEM, {"data_inicial": "15/10/2026"})
    assert {item["uuid"] for item in resp_de.json()["results"]} == {
        str(m2.uuid),
        str(m3.uuid),
    }

    # Período com De e Até (inclusivo nas duas pontas)
    resp_periodo = _post_json(
        client,
        URL_LISTAGEM,
        {"data_inicial": "01/10/2026", "data_final": "15/10/2026"},
    )
    assert {item["uuid"] for item in resp_periodo.json()["results"]} == {
        str(m1.uuid),
        str(m2.uuid),
    }

    # Combinação de múltiplos filtros sem correspondência
    resp_vazio = _post_json(
        client,
        URL_LISTAGEM,
        {
            "categoria": [OcorrenciaMemorando.CATEGORIA_FLV],
            "produto": "LEITE",
        },
    )
    assert resp_vazio.status_code == status.HTTP_200_OK
    assert resp_vazio.json()["count"] == 0
    assert resp_vazio.json()["results"] == []
