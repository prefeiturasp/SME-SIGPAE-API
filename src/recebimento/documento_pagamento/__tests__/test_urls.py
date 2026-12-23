import copy
import json

import pytest
from rest_framework import status
from rest_framework.test import APIRequestFactory

from src.recebimento.documento_pagamento.api.viewsets import (
    DocumentoDePagamentoModelViewSet,
)
from src.recebimento.documento_pagamento.models import DocumentoDePagamento

pytestmark = pytest.mark.django_db

URL_BASE = "/documentos-de-pagamento/"
URL_CRONOGRAMAS = "/documentos-de-pagamento/cronogramas/"
URL_OPCOES = "/documentos-de-pagamento/opcoes-cronograma/"


class TestDocumentoDePagamentoUrls:
    def test_lista_cronogramas_apenas_da_empresa_do_admin_fornecedor(
        self,
        client_admin_fornecedor,
        cronograma_armazenavel,
        cronograma_ponto_a_ponto,
        cronograma_outra_empresa,
    ):
        client, _ = client_admin_fornecedor
        response = client.get(URL_CRONOGRAMAS)

        assert response.status_code == status.HTTP_200_OK
        numeros = [item["numero"] for item in response.data["results"]]
        assert cronograma_armazenavel.numero in numeros
        assert cronograma_ponto_a_ponto.numero in numeros
        assert cronograma_outra_empresa.numero not in numeros

    def test_lista_cronogramas_permitido_para_usuario_empresa_fornecedor(
        self,
        client_usuario_fornecedor,
        cronograma_armazenavel,
    ):
        client, _ = client_usuario_fornecedor
        response = client.get(URL_CRONOGRAMAS)

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data["results"]) == 1
        assert response.data["results"][0]["nome_produto"] == "LEITE CONDENSADO"

    def test_opcoes_cronograma_a_retorna_etapas_formatadas(
        self,
        client_admin_fornecedor,
        cronograma_armazenavel,
        etapa_com_parte,
        etapa_sem_parte,
    ):
        client, _ = client_admin_fornecedor
        response = client.get(
            f"{URL_OPCOES}?cronograma_uuid={cronograma_armazenavel.uuid}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["tipo"] == "A"
        assert response.data["nome_produto"] == "LEITE CONDENSADO"
        assert response.data["cronogramas_semanais"] == []
        nomes_etapas = [e["nome"] for e in response.data["etapas"]]
        assert nomes_etapas == ["Etapa 1 - Parte 1", "Etapa 2"]

    def test_opcoes_cronograma_p_retorna_semanais_sem_rascunho(
        self,
        client_usuario_fornecedor,
        cronograma_ponto_a_ponto,
        cronograma_semanal_enviado,
        cronograma_semanal_rascunho,
    ):
        client, _ = client_usuario_fornecedor
        response = client.get(
            f"{URL_OPCOES}?cronograma_uuid={cronograma_ponto_a_ponto.uuid}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["tipo"] == "P"
        assert response.data["nome_produto"] == "BANANA NANICA"
        assert response.data["etapas"] == []
        numeros = [c["numero"] for c in response.data["cronogramas_semanais"]]
        assert numeros == [cronograma_semanal_enviado.numero]
        assert cronograma_semanal_rascunho.numero not in numeros

    def test_opcoes_cronograma_bloqueia_cronograma_de_outra_empresa(
        self,
        client_admin_fornecedor,
        cronograma_outra_empresa,
    ):
        client, _ = client_admin_fornecedor
        response = client.get(
            f"{URL_OPCOES}?cronograma_uuid={cronograma_outra_empresa.uuid}"
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_opcoes_cronograma_rejeita_uuid_invalido(self, client_admin_fornecedor):
        client, _ = client_admin_fornecedor
        response = client.get(f"{URL_OPCOES}?cronograma_uuid=invalido")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

        response_ausente = client.get(URL_OPCOES)
        assert response_ausente.status_code == status.HTTP_400_BAD_REQUEST

    def test_get_queryset_filtra_por_empresa_do_usuario(
        self,
        client_admin_fornecedor,
        cronograma_armazenavel,
        etapa_com_parte,
        cronograma_outra_empresa,
    ):
        _, usuario = client_admin_fornecedor
        doc_empresa = DocumentoDePagamento.objects.create(
            cronograma=cronograma_armazenavel,
            etapa_cronograma=etapa_com_parte,
        )
        doc_outra = DocumentoDePagamento.objects.create(
            cronograma=cronograma_outra_empresa,
        )

        request = APIRequestFactory().get(URL_BASE)
        request.user = usuario
        viewset = DocumentoDePagamentoModelViewSet()
        viewset.request = request

        uuids = list(viewset.get_queryset().values_list("uuid", flat=True))
        assert doc_empresa.uuid in uuids
        assert doc_outra.uuid not in uuids

    def test_post_cadastra_documento_pagamento_cronograma_a(
        self,
        client_admin_fornecedor,
        payload_documento_pagamento_a,
    ):
        client, _ = client_admin_fornecedor
        response = client.post(
            URL_BASE,
            data=json.dumps(payload_documento_pagamento_a, default=str),
            content_type="application/json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["numero_cronograma"] == "196/2026A"
        assert len(response.data["notas_fiscais"]) == 1
        assert len(response.data["tipos_de_documentos"]) == 1

        doc_salvo = DocumentoDePagamento.objects.filter(
            uuid=response.data["uuid"]
        ).latest("id")
        assert doc_salvo.notas_fiscais.first().numero == "NF-12345"

    def test_post_cadastra_documento_pagamento_cronograma_p_usuario_empresa(
        self,
        client_usuario_fornecedor,
        payload_documento_pagamento_p,
    ):
        client, _ = client_usuario_fornecedor
        response = client.post(
            URL_BASE,
            data=json.dumps(payload_documento_pagamento_p, default=str),
            content_type="application/json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["numero_cronograma"] == "196/2026P"
        assert response.data["cronograma_semanal"]["numero"] == "001/2026"

    def test_post_permite_multiplos_cadastros_mesma_combinacao(
        self,
        client_admin_fornecedor,
        payload_documento_pagamento_a,
    ):
        client, _ = client_admin_fornecedor
        r1 = client.post(
            URL_BASE,
            data=json.dumps(payload_documento_pagamento_a, default=str),
            content_type="application/json",
        )
        r2 = client.post(
            URL_BASE,
            data=json.dumps(payload_documento_pagamento_a, default=str),
            content_type="application/json",
        )

        assert r1.status_code == status.HTTP_201_CREATED
        assert r2.status_code == status.HTTP_201_CREATED
        assert r1.data["uuid"] != r2.data["uuid"]

    def test_post_bloqueia_cronograma_de_outra_empresa(
        self,
        client_admin_fornecedor,
        cronograma_outra_empresa,
        payload_documento_pagamento_a,
    ):
        client, _ = client_admin_fornecedor
        payload = copy.deepcopy(payload_documento_pagamento_a)
        payload["cronograma"] = str(cronograma_outra_empresa.uuid)

        response = client.post(
            URL_BASE,
            data=json.dumps(payload, default=str),
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_acesso_negado_para_dilog_qualidade(
        self, client_dilog_qualidade, payload_documento_pagamento_a
    ):
        client, _ = client_dilog_qualidade
        assert client.get(URL_CRONOGRAMAS).status_code == status.HTTP_403_FORBIDDEN
        assert (
            client.post(
                URL_BASE,
                data=json.dumps(payload_documento_pagamento_a, default=str),
                content_type="application/json",
            ).status_code
            == status.HTTP_403_FORBIDDEN
        )

    def test_acesso_negado_para_terceirizada_nao_fornecedora(
        self, client_terceirizada_comum, payload_documento_pagamento_a
    ):
        client, _ = client_terceirizada_comum
        assert client.get(URL_CRONOGRAMAS).status_code == status.HTTP_403_FORBIDDEN
        assert (
            client.post(
                URL_BASE,
                data=json.dumps(payload_documento_pagamento_a, default=str),
                content_type="application/json",
            ).status_code
            == status.HTTP_403_FORBIDDEN
        )
