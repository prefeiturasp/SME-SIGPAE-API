from io import BytesIO

import pytest
from django.test import Client
from model_bakery import baker
from pypdf import PdfReader
from rest_framework import status

from src.dados_comuns.constants import DJANGO_ADMIN_PASSWORD, ContentTypesParaRequests
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.pre_recebimento.base.models import UnidadeMedida
from src.pre_recebimento.cronograma_semanal.models import CronogramaSemanal

pytestmark = pytest.mark.django_db


class TestCronogramaSemanalViewSet:
    def test_lista_relatorio_retorna_linhas_com_dados_do_cronograma_mensal(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_para_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        mensal = cronograma_semanal_para_relatorio.cronograma_mensal

        response = client.get("/cronogramas-semanais/listagem-relatorio/")

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["count"] == 1
        linha = response.json()["results"][0]
        assert linha["numero"] == cronograma_semanal_para_relatorio.numero
        assert linha["empresa"] == mensal.empresa.nome_fantasia
        assert linha["produto"] == mensal.ficha_tecnica.produto.nome
        assert linha["qtd_total_empenho"] == mensal.qtd_total_empenho
        assert linha["custo_unitario_produto"] == mensal.custo_unitario_produto
        assert linha["status"] == cronograma_semanal_para_relatorio.get_status_display()

    def test_lista_relatorio_retorna_programacoes_da_linha(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_para_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get("/cronogramas-semanais/listagem-relatorio/")

        assert response.status_code == status.HTTP_200_OK
        programacoes = response.json()["results"][0]["programacoes"]
        assert [p["mes_programado"] for p in programacoes] == ["03/2026", "04/2026"]
        assert programacoes[0] == {
            "quantidade": 50.0,
            "data_inicio": "01/03/2026",
            "data_fim": "15/03/2026",
            "mes_programado": "03/2026",
        }

    def test_dilog_abastecimento_pode_consultar_relatorio_semanal(
        self,
        client_autenticado_dilog_abastecimento,
        cronograma_semanal_para_relatorio
    ):
        cliente = client_autenticado_dilog_abastecimento
        cronograma = cronograma_semanal_para_relatorio
        mensal = cronograma.cronograma_mensal
        mensal.unidade_medida = baker.make(UnidadeMedida, abreviacao="kg")
        mensal.save(update_fields=["unidade_medida"])

        resposta = cliente.get("/cronogramas-semanais/listagem-relatorio/")

        assert resposta.status_code == status.HTTP_200_OK
        dados = resposta.json()
        assert dados["count"] == 1
        assert dados["results"] == [
            {
                "uuid": str(cronograma.uuid),
                "numero": cronograma.numero,
                "empresa": mensal.empresa.nome_fantasia,
                "produto": mensal.ficha_tecnica.produto.nome,
                "qtd_total_empenho": mensal.qtd_total_empenho,
                "unidade_medida": "kg",
                "status": cronograma.get_status_display(),
                "custo_unitario_produto": mensal.custo_unitario_produto,
                "programacoes": [
                    {
                        "quantidade": 50.0,
                        "data_inicio": "01/03/2026",
                        "data_fim": "15/03/2026",
                        "mes_programado": "03/2026"
                    },
                    {
                        "quantidade": 30.0,
                        "data_inicio": "01/04/2026",
                        "data_fim": "15/04/2026",
                        "mes_programado": "04/2026"
                    }
                ]
            }
        ]

    def test_dilog_visualizacao_pode_consultar_relatorio_semanal(
        self,
        client_autenticado_dilog_visualizacao,
        cronograma_semanal_para_relatorio
    ):
        cliente = client_autenticado_dilog_visualizacao
        cronograma = cronograma_semanal_para_relatorio

        resposta = cliente.get("/cronogramas-semanais/listagem-relatorio/")

        assert resposta.status_code == status.HTTP_200_OK
        dados = resposta.json()
        assert dados["count"] == 1
        assert len(dados["results"]) == 1
        registro = dados["results"][0]
        assert registro["uuid"] == str(cronograma.uuid)
        assert registro["numero"] == cronograma.numero
        assert registro["status"] == cronograma.get_status_display()

    def test_dilog_visualizacao_pode_filtrar_relatorio_semanal(
        self,
        client_autenticado_dilog_visualizacao,
        cronogramas_semanais_relatorio
    ):
        cliente = client_autenticado_dilog_visualizacao
        primeiro, segundo = cronogramas_semanais_relatorio

        resposta = cliente.get(
            "/cronogramas-semanais/listagem-relatorio/",
            {"numero_cronograma_semanal": primeiro.numero}
        )

        assert resposta.status_code == status.HTTP_200_OK
        dados = resposta.json()
        assert dados["count"] == 1
        uuids_retornados = [registro["uuid"] for registro in dados["results"]]
        assert uuids_retornados == [str(primeiro.uuid)]
        assert str(segundo.uuid) not in uuids_retornados

    def test_post_rascunho_sucesso(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        payload_cronograma_semanal_rascunho,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.post(
            "/cronogramas-semanais/rascunho/",
            payload_cronograma_semanal_rascunho,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert "uuid" in response.json()

    def test_post_rascunho_sem_cronograma_mensal(
        self, client_autenticado_vinculo_dilog_cronograma
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.post(
            "/cronogramas-semanais/rascunho/",
            {"observacoes": "Teste"},
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "cronograma_mensal" in response.json()

    def test_post_rascunho_cronograma_nao_ponto_a_ponto(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_nao_ponto_a_ponto_assinado,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.post(
            "/cronogramas-semanais/rascunho/",
            {"cronograma_mensal": str(cronograma_nao_ponto_a_ponto_assinado.uuid)},
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "Ponto a Ponto" in str(response.json())

    def test_post_rascunho_cronograma_nao_assinado_codae(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_ponto_a_ponto_nao_assinado,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.post(
            "/cronogramas-semanais/rascunho/",
            {"cronograma_mensal": str(cronograma_ponto_a_ponto_nao_assinado.uuid)},
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "ASSINADO_CODAE" in str(response.json())

    def test_post_rascunho_com_programacoes(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        payload_cronograma_semanal_com_programacoes,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.post(
            "/cronogramas-semanais/rascunho/",
            payload_cronograma_semanal_com_programacoes,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert "programacoes" in data
        assert len(data["programacoes"]) == 2

    def test_patch_atualiza_rascunho(
        self, client_autenticado_vinculo_dilog_cronograma, cronograma_semanal_rascunho
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/",
            {"observacoes": "Observação atualizada"},
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_200_OK
        cronograma_semanal_rascunho.refresh_from_db()
        assert cronograma_semanal_rascunho.observacoes == "Observação atualizada"

    def test_patch_atualiza_observacoes(
        self, client_autenticado_vinculo_dilog_cronograma, cronograma_semanal_rascunho
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/",
            {"observacoes": "Nova observação"},
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_200_OK

    def test_patch_atualiza_programacoes(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_rascunho,
        cronograma_ponto_a_ponto_assinado,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/",
            {
                "cronograma_mensal": str(cronograma_ponto_a_ponto_assinado.uuid),
                "programacoes": [
                    {
                        "mes_programado": "05/2026",
                        "data_inicio": "2026-05-01",
                        "data_fim": "2026-05-15",
                        "quantidade": 75.0,
                    }
                ],
            },
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_200_OK
        cronograma_semanal_rascunho.refresh_from_db()
        assert cronograma_semanal_rascunho.programacoes.count() == 1

    def test_get_cronogramas_mensal_assinados_lista(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_ponto_a_ponto_assinado,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/cronogramas-mensal-assinados/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    def test_get_cronogramas_mensal_assinados_filtra_nao_ponto_a_ponto(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_ponto_a_ponto_assinado,
        cronograma_nao_ponto_a_ponto_assinado,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/cronogramas-mensal-assinados/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        uuids = [item["uuid"] for item in data]
        assert str(cronograma_nao_ponto_a_ponto_assinado.uuid) not in uuids

    def test_get_cronogramas_mensal_assinados_filtra_status(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_ponto_a_ponto_assinado,
        cronograma_ponto_a_ponto_nao_assinado,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/cronogramas-mensal-assinados/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        uuids = [item["uuid"] for item in data]
        assert str(cronograma_ponto_a_ponto_nao_assinado.uuid) not in uuids

    def test_permissao_dilog_cronograma_permitido(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        payload_cronograma_semanal_rascunho,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.post(
            "/cronogramas-semanais/rascunho/",
            payload_cronograma_semanal_rascunho,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_201_CREATED

    def test_permissao_coordenador_codae_dilog_permitido(
        self,
        client_autenticado_coordenador_codae_dilog,
        payload_cronograma_semanal_rascunho,
    ):
        client, _ = client_autenticado_coordenador_codae_dilog
        response = client.post(
            "/cronogramas-semanais/rascunho/",
            payload_cronograma_semanal_rascunho,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_201_CREATED

    def test_permissao_negada_outro_perfil(
        self,
        client_autenticado_dilog_abastecimento,
        payload_cronograma_semanal_rascunho,
    ):
        response = client_autenticado_dilog_abastecimento.post(
            "/cronogramas-semanais/rascunho/",
            payload_cronograma_semanal_rascunho,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_dilog_visualizacao_nao_pode_cadastrar_cronograma_semanal(
        self,
        client_autenticado_dilog_visualizacao,
        payload_cronograma_semanal_rascunho
    ):
        cliente = client_autenticado_dilog_visualizacao
        quantidade_anterior = CronogramaSemanal.objects.count()

        resposta = cliente.post(
            "/cronogramas-semanais/rascunho/",
            payload_cronograma_semanal_rascunho,
            content_type="application/json"
        )

        assert resposta.status_code == status.HTTP_403_FORBIDDEN
        assert CronogramaSemanal.objects.count() == quantidade_anterior

    def test_dilog_visualizacao_nao_pode_editar_cronograma_semanal(
        self,
        client_autenticado_dilog_visualizacao,
        cronograma_semanal_rascunho
    ):
        cliente = client_autenticado_dilog_visualizacao
        cronograma = cronograma_semanal_rascunho
        observacoes_anteriores = cronograma.observacoes

        resposta = cliente.patch(
            f"/cronogramas-semanais/{cronograma.uuid}/",
            {"observacoes": "Observação alterada sem permissão"},
            content_type="application/json"
        )

        assert resposta.status_code == status.HTTP_403_FORBIDDEN
        cronograma.refresh_from_db()
        assert cronograma.observacoes == observacoes_anteriores

    def test_permissao_negada_nao_autenticado(
        self, payload_cronograma_semanal_rascunho
    ):
        client = Client()
        response = client.post(
            "/cronogramas-semanais/rascunho/",
            payload_cronograma_semanal_rascunho,
            content_type="application/json",
        )
        assert response.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ]

    def test_get_cronogramas_mensal_assinados_campos_retornados(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_ponto_a_ponto_assinado,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/cronogramas-mensal-assinados/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        if len(data) > 0:
            item = data[0]
            assert "uuid" in item
            assert "numero" in item
            assert "produto_nome" in item
            assert "fornecedor_nome" in item
            assert "numero_contrato" in item

    def test_post_rascunho_uuid_invalido(
        self, client_autenticado_vinculo_dilog_cronograma
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.post(
            "/cronogramas-semanais/rascunho/",
            {"cronograma_mensal": "uuid-invalido"},
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_patch_uuid_inexistente(self, client_autenticado_vinculo_dilog_cronograma):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.patch(
            "/cronogramas-semanais/00000000-0000-0000-0000-000000000000/",
            {"observacoes": "Teste"},
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_patch_assinar_e_enviar_sucesso(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_rascunho,
        cronograma_ponto_a_ponto_assinado,
    ):
        from src.dados_comuns.fluxo_status import CronogramaSemanalWorkflow

        client, _ = client_autenticado_vinculo_dilog_cronograma
        payload = {
            "cronograma_mensal": str(cronograma_ponto_a_ponto_assinado.uuid),
            "programacoes": [
                {
                    "mes_programado": "03/2026",
                    "data_inicio": "2026-03-01",
                    "data_fim": "2026-03-15",
                    "quantidade": 50.0,
                }
            ],
            "password": DJANGO_ADMIN_PASSWORD,
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/assinar-e-enviar/",
            payload,
            content_type="application/json",
        )
        if response.status_code != status.HTTP_200_OK:
            print(
                f"test_patch_assinar_e_enviar_sucesso - Error response: {response.json()}"
            )
        assert response.status_code == status.HTTP_200_OK
        cronograma_semanal_rascunho.refresh_from_db()
        assert (
            cronograma_semanal_rascunho.status
            == CronogramaSemanalWorkflow.ENVIADO_AO_FORNECEDOR
        )

    def test_patch_assinar_e_enviar_senha_invalida(
        self, client_autenticado_vinculo_dilog_cronograma, cronograma_semanal_rascunho
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        payload = {
            "password": f"{DJANGO_ADMIN_PASSWORD}_invalido",
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/assinar-e-enviar/",
            payload,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "Assinatura do cronograma não foi validada" in str(response.json())

    def test_patch_assinar_e_enviar_sem_programacoes(
        self, client_autenticado_vinculo_dilog_cronograma, cronograma_semanal_rascunho
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        payload = {
            "password": DJANGO_ADMIN_PASSWORD,
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/assinar-e-enviar/",
            payload,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_patch_assinar_e_enviar_atualiza_rascunho_existente(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_rascunho,
        cronograma_ponto_a_ponto_assinado,
    ):
        from src.dados_comuns.fluxo_status import CronogramaSemanalWorkflow

        client, _ = client_autenticado_vinculo_dilog_cronograma
        original_uuid = cronograma_semanal_rascunho.uuid
        payload = {
            "observacoes": "Observação atualizada ao assinar",
            "cronograma_mensal": str(cronograma_ponto_a_ponto_assinado.uuid),
            "programacoes": [
                {
                    "mes_programado": "03/2026",
                    "data_inicio": "2026-03-01",
                    "data_fim": "2026-03-15",
                    "quantidade": 50.0,
                }
            ],
            "password": DJANGO_ADMIN_PASSWORD,
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/assinar-e-enviar/",
            payload,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_200_OK
        cronograma_semanal_rascunho.refresh_from_db()
        assert cronograma_semanal_rascunho.uuid == original_uuid
        assert (
            cronograma_semanal_rascunho.status
            == CronogramaSemanalWorkflow.ENVIADO_AO_FORNECEDOR
        )
        assert (
            cronograma_semanal_rascunho.observacoes
            == "Observação atualizada ao assinar"
        )

    def test_patch_assinar_e_enviar_status_nao_rascunho(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_ponto_a_ponto_assinado,
    ):
        from model_bakery import baker

        from src.dados_comuns.fluxo_status import CronogramaSemanalWorkflow

        client, _ = client_autenticado_vinculo_dilog_cronograma
        cronograma_semanal_enviado = baker.make(
            CronogramaSemanal,
            cronograma_mensal=cronograma_ponto_a_ponto_assinado,
            status=CronogramaSemanalWorkflow.ENVIADO_AO_FORNECEDOR,
        )
        payload = {
            "password": DJANGO_ADMIN_PASSWORD,
            "programacoes": [
                {
                    "mes_programado": "03/2026",
                    "data_inicio": "2026-03-01",
                    "data_fim": "2026-03-15",
                    "quantidade": 50.0,
                }
            ],
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_enviado.uuid}/assinar-e-enviar/",
            payload,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_get_listagem_cronogramas_semanais(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_rascunho,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get("/cronogramas-semanais/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert "results" in data
        assert "count" in data
        assert "next" in data
        assert "previous" in data
        assert isinstance(data["results"], list)
        assert data["count"] >= 1

        item = data["results"][0]
        assert "uuid" in item
        assert "numero" in item
        assert "produto" in item
        assert "quantidade_total" in item
        assert "empresa" in item
        assert "status" in item
        assert "alterado_em" in item

        numero = cronograma_semanal_rascunho.cronograma_mensal.numero
        response_filtro = client.get(
            f"/cronogramas-semanais/?numero={numero}&status=RASCUNHO"
        )
        assert response_filtro.status_code == status.HTTP_200_OK
        data_filtro = response_filtro.json()
        assert data_filtro["count"] >= 1

        response_retrieve = client.get(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/"
        )
        assert response_retrieve.status_code == status.HTTP_200_OK
        data_retrieve = response_retrieve.json()
        assert data_retrieve["uuid"] == str(cronograma_semanal_rascunho.uuid)

    def test_get_listagem_fornecedor_ve_apenas_propria_empresa(
        self,
        client_autenticado_vinculo_fornecedor,
        cronograma_semanal_rascunho,
        cronograma_semanal_enviado_ao_fornecedor,
        cronograma_semanal_outra_empresa,
    ):
        """Fornecedor deve ver apenas cronogramas semanais da sua própria empresa, excluindo rascunhos."""
        client, _ = client_autenticado_vinculo_fornecedor
        response = client.get("/cronogramas-semanais/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        uuids_retornados = [item["uuid"] for item in data["results"]]

        assert str(cronograma_semanal_rascunho.uuid) not in uuids_retornados
        assert str(cronograma_semanal_enviado_ao_fornecedor.uuid) in uuids_retornados
        assert str(cronograma_semanal_outra_empresa.uuid) not in uuids_retornados

    def test_get_retrieve_sucesso(
        self, client_autenticado_vinculo_dilog_cronograma, cronograma_semanal_rascunho
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/"
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "uuid" in data
        assert "numero" in data
        assert "status" in data
        assert "cronograma_mensal" in data
        assert "programacoes" in data
        assert "logs" in data

    def test_get_retrieve_campos_cronograma_mensal(
        self, client_autenticado_vinculo_dilog_cronograma, cronograma_semanal_rascunho
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/"
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["cronograma_mensal"]["uuid"] is not None
        assert data["cronograma_mensal"]["numero"] is not None
        assert data["cronograma_mensal"]["empresa"] is not None
        assert data["cronograma_mensal"]["contrato"] is not None

    def test_get_retrieve_programacoes(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_rascunho,
        programacao_entrega_semanal,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/"
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data["programacoes"], list)
        assert len(data["programacoes"]) >= 1
        prog = data["programacoes"][0]
        assert "mes_programado" in prog
        assert "data_inicio" in prog
        assert "data_fim" in prog
        assert "quantidade" in prog

    def test_get_retrieve_uuid_inexistente(
        self, client_autenticado_vinculo_dilog_cronograma
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get(
            "/cronogramas-semanais/00000000-0000-0000-0000-000000000000/"
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_get_retrieve_sem_autenticacao(self):
        from django.test import Client

        client = Client()
        response = client.get(
            "/cronogramas-semanais/00000000-0000-0000-0000-000000000000/"
        )
        assert response.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ]

    def test_get_rascunhos_lista_vazia(
        self, client_autenticado_vinculo_dilog_cronograma
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/rascunhos/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "results" in data
        assert isinstance(data["results"], list)

    def test_get_rascunhos_lista_com_rascunho(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_rascunho,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/rascunhos/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "results" in data
        assert len(data["results"]) >= 1
        item = data["results"][0]
        assert "uuid" in item
        assert "numero" in item
        assert "alterado_em" in item

    def test_get_rascunhos_nao_inclui_nao_rascunho(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_ponto_a_ponto_assinado,
    ):
        from src.dados_comuns.fluxo_status import CronogramaSemanalWorkflow

        client, _ = client_autenticado_vinculo_dilog_cronograma
        cronograma_semanal_enviado = baker.make(
            CronogramaSemanal,
            cronograma_mensal=cronograma_ponto_a_ponto_assinado,
            status=CronogramaSemanalWorkflow.ENVIADO_AO_FORNECEDOR,
        )
        response = client.get("/cronogramas-semanais/rascunhos/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        uuids = [item["uuid"] for item in data["results"]]
        assert str(cronograma_semanal_enviado.uuid) not in uuids

    def test_get_rascunhos_permissao_negada_nao_autenticado(self):
        from django.test import Client

        client = Client()
        response = client.get("/cronogramas-semanais/rascunhos/")
        assert response.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ]

    def test_patch_fornecedor_ciente_sucesso(
        self,
        client_autenticado_vinculo_fornecedor,
        cronograma_semanal_enviado_ao_fornecedor,
    ):
        from src.dados_comuns.fluxo_status import CronogramaSemanalWorkflow

        client, _ = client_autenticado_vinculo_fornecedor
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_enviado_ao_fornecedor.uuid}/fornecedor-ciente/",
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_200_OK
        cronograma_semanal_enviado_ao_fornecedor.refresh_from_db()
        assert (
            cronograma_semanal_enviado_ao_fornecedor.status
            == CronogramaSemanalWorkflow.FORNECEDOR_CIENTE
        )

    def test_patch_fornecedor_ciente_status_invalido(
        self,
        client_autenticado_vinculo_fornecedor,
        cronograma_semanal_rascunho,
    ):
        """Não deve ser possível dar ciência em cronograma que não está ENVIADO_AO_FORNECEDOR."""
        client, _ = client_autenticado_vinculo_fornecedor
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/fornecedor-ciente/",
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_patch_fornecedor_ciente_salva_log(
        self,
        client_autenticado_vinculo_fornecedor,
        cronograma_semanal_enviado_ao_fornecedor,
    ):
        client, _ = client_autenticado_vinculo_fornecedor
        client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_enviado_ao_fornecedor.uuid}/fornecedor-ciente/",
            content_type="application/json",
        )
        assert LogSolicitacoesUsuario.objects.filter(
            uuid_original=cronograma_semanal_enviado_ao_fornecedor.uuid,
            status_evento=LogSolicitacoesUsuario.CRONOGRAMA_SEMANAL_FORNECEDOR_CIENTE,
        ).exists()

    def test_patch_alterar_cronograma_sucesso(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_fornecedor_ciente,
        cronograma_ponto_a_ponto_assinado,
    ):
        from src.dados_comuns.fluxo_status import CronogramaSemanalWorkflow

        client, _ = client_autenticado_vinculo_dilog_cronograma
        payload = {
            "cronograma_mensal": str(cronograma_ponto_a_ponto_assinado.uuid),
            "programacoes": [
                {
                    "mes_programado": "04/2026",
                    "data_inicio": "2026-04-01",
                    "data_fim": "2026-04-15",
                    "quantidade": 100.0,
                }
            ],
            "password": DJANGO_ADMIN_PASSWORD,
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_fornecedor_ciente.uuid}/alterar-cronograma/",
            payload,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_200_OK
        cronograma_semanal_fornecedor_ciente.refresh_from_db()
        assert (
            cronograma_semanal_fornecedor_ciente.status
            == CronogramaSemanalWorkflow.ENVIADO_AO_FORNECEDOR
        )

    def test_patch_alterar_cronograma_senha_invalida(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_fornecedor_ciente,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_fornecedor_ciente.uuid}/alterar-cronograma/",
            {"password": f"{DJANGO_ADMIN_PASSWORD}_invalido"},
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "Assinatura do cronograma não foi validada" in str(response.json())

    def test_patch_alterar_cronograma_sem_programacoes(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_fornecedor_ciente,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_fornecedor_ciente.uuid}/alterar-cronograma/",
            {"password": DJANGO_ADMIN_PASSWORD},
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_patch_alterar_cronograma_status_invalido_rascunho(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_rascunho,
        cronograma_ponto_a_ponto_assinado,
    ):
        """Não deve ser possível alterar um cronograma que está como RASCUNHO."""
        client, _ = client_autenticado_vinculo_dilog_cronograma
        payload = {
            "cronograma_mensal": str(cronograma_ponto_a_ponto_assinado.uuid),
            "programacoes": [
                {
                    "mes_programado": "04/2026",
                    "data_inicio": "2026-04-01",
                    "data_fim": "2026-04-15",
                    "quantidade": 100.0,
                }
            ],
            "password": DJANGO_ADMIN_PASSWORD,
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/alterar-cronograma/",
            payload,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_patch_alterar_cronograma_status_invalido_enviado(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_enviado_ao_fornecedor,
        cronograma_ponto_a_ponto_assinado,
    ):
        """Não deve ser possível alterar um cronograma que está como ENVIADO_AO_FORNECEDOR."""
        client, _ = client_autenticado_vinculo_dilog_cronograma
        payload = {
            "cronograma_mensal": str(cronograma_ponto_a_ponto_assinado.uuid),
            "programacoes": [
                {
                    "mes_programado": "04/2026",
                    "data_inicio": "2026-04-01",
                    "data_fim": "2026-04-15",
                    "quantidade": 100.0,
                }
            ],
            "password": DJANGO_ADMIN_PASSWORD,
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_enviado_ao_fornecedor.uuid}/alterar-cronograma/",
            payload,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_patch_alterar_cronograma_atualiza_programacoes(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_fornecedor_ciente,
        cronograma_ponto_a_ponto_assinado,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        payload = {
            "cronograma_mensal": str(cronograma_ponto_a_ponto_assinado.uuid),
            "programacoes": [
                {
                    "mes_programado": "04/2026",
                    "data_inicio": "2026-04-01",
                    "data_fim": "2026-04-07",
                    "quantidade": 30.0,
                },
                {
                    "mes_programado": "04/2026",
                    "data_inicio": "2026-04-08",
                    "data_fim": "2026-04-15",
                    "quantidade": 70.0,
                },
            ],
            "password": DJANGO_ADMIN_PASSWORD,
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_fornecedor_ciente.uuid}/alterar-cronograma/",
            payload,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_200_OK
        cronograma_semanal_fornecedor_ciente.refresh_from_db()
        assert cronograma_semanal_fornecedor_ciente.programacoes.count() == 2

    def test_patch_alterar_cronograma_permissao_negada_fornecedor(
        self,
        client_autenticado_vinculo_fornecedor,
        cronograma_semanal_fornecedor_ciente,
        cronograma_ponto_a_ponto_assinado,
    ):
        """Fornecedor não deve ter permissão para alterar cronograma."""
        client, _ = client_autenticado_vinculo_fornecedor
        payload = {
            "cronograma_mensal": str(cronograma_ponto_a_ponto_assinado.uuid),
            "programacoes": [
                {
                    "mes_programado": "04/2026",
                    "data_inicio": "2026-04-01",
                    "data_fim": "2026-04-15",
                    "quantidade": 100.0,
                }
            ],
            "password": DJANGO_ADMIN_PASSWORD,
        }
        response = client.patch(
            f"/cronogramas-semanais/{cronograma_semanal_fornecedor_ciente.uuid}/alterar-cronograma/",
            payload,
            content_type="application/json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_get_calendario_sucesso(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_com_programacao_marco,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/calendario/?mes=3&ano=2026")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    def test_get_calendario_campos_retornados(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_com_programacao_marco,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/calendario/?mes=3&ano=2026")
        assert response.status_code == status.HTTP_200_OK
        item = response.json()[0]
        assert "uuid" in item
        assert "numero" in item
        assert "produto" in item
        assert "fornecedor" in item
        assert "empenho" in item
        assert "unidade_medida" in item
        assert "programacoes" in item

    def test_get_calendario_sem_mes_e_ano(
        self, client_autenticado_vinculo_dilog_cronograma
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/calendario/")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_get_calendario_params_invalidos(
        self, client_autenticado_vinculo_dilog_cronograma
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        response = client.get("/cronogramas-semanais/calendario/?mes=abc&ano=xyz")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_gerar_pdf_apenas_para_fornecedor_ciente(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_rascunho,
        cronograma_semanal_enviado_ao_fornecedor,
        cronograma_semanal_fornecedor_ciente,
    ):
        """PDF deve ser gerado somente para cronogramas no status FORNECEDOR_CIENTE."""
        client, _ = client_autenticado_vinculo_dilog_cronograma

        # RASCUNHO: deve retornar 400
        response = client.get(
            f"/cronogramas-semanais/{cronograma_semanal_rascunho.uuid}/gerar-pdf-cronograma/"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

        # ENVIADO_AO_FORNECEDOR: deve retornar 400
        response = client.get(
            f"/cronogramas-semanais/{cronograma_semanal_enviado_ao_fornecedor.uuid}/gerar-pdf-cronograma/"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

        # FORNECEDOR_CIENTE: deve retornar 200 com PDF
        response = client.get(
            f"/cronogramas-semanais/{cronograma_semanal_fornecedor_ciente.uuid}/gerar-pdf-cronograma/"
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.headers["Content-Type"] == ContentTypesParaRequests.PDF.value

        pdf_reader = PdfReader(BytesIO(response.content))
        pdf_text = "\n".join(page.extract_text() for page in pdf_reader.pages)

        assert "PONTO A PONTO" in pdf_text
        assert "Nº do Empenho" in pdf_text
        assert "Quantidade Total do Empenho" in pdf_text
        assert "Custo Unitário do Produto" in pdf_text

        assert "Etapa" not in pdf_text or "Data Programada" in pdf_text

    def test_pdf_exibe_local_de_entrega_e_horario(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronograma_semanal_fornecedor_ciente,
    ):
        """O cabeçalho do PDF traz Local de Entrega e Horário, ambos fixos."""
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get(
            f"/cronogramas-semanais/{cronograma_semanal_fornecedor_ciente.uuid}"
            "/gerar-pdf-cronograma/"
        )

        assert response.status_code == status.HTTP_200_OK

        pdf_reader = PdfReader(BytesIO(response.content))
        pdf_text = "\n".join(page.extract_text() for page in pdf_reader.pages)

        assert "Local de Entrega: Unidade Educacional da RME" in pdf_text
        assert "Horário: 08:00 às 16:00" in pdf_text


class TestPermissoesDilogQualidade:
    """O perfil DILOG_QUALIDADE visualiza cronogramas semanais, mas não cria
    nem edita."""

    def test_lista_cronogramas_semanais(
        self, client_autenticado_qualidade, cronograma_semanal_fornecedor_ciente
    ):
        response = client_autenticado_qualidade.get("/cronogramas-semanais/")

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["count"] == 1

    def test_detalha_cronograma_semanal(
        self, client_autenticado_qualidade, cronograma_semanal_fornecedor_ciente
    ):
        response = client_autenticado_qualidade.get(
            f"/cronogramas-semanais/{cronograma_semanal_fornecedor_ciente.uuid}/"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["uuid"] == str(cronograma_semanal_fornecedor_ciente.uuid)

    def test_lista_cronogramas_mensal_assinados(
        self, client_autenticado_qualidade, cronograma_ponto_a_ponto_assinado
    ):
        response = client_autenticado_qualidade.get(
            "/cronogramas-semanais/cronogramas-mensal-assinados/"
        )

        assert response.status_code == status.HTTP_200_OK
        assert str(cronograma_ponto_a_ponto_assinado.uuid) in [
            item["uuid"] for item in response.json()
        ]

    def test_nao_pode_criar_rascunho(
        self, client_autenticado_qualidade, payload_cronograma_semanal_rascunho
    ):
        """A visualização foi liberada; a criação continua restrita a
        DILOG_CRONOGRAMA e COORDENADOR_CODAE_DILOG_LOGISTICA."""
        response = client_autenticado_qualidade.post(
            "/cronogramas-semanais/rascunho/",
            payload_cronograma_semanal_rascunho,
            content_type="application/json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN


class TestRelatorioCronogramaSemanalFiltros:
    """Filtros do endpoint ``GET /cronogramas-semanais/listagem-relatorio/``."""

    URL = "/cronogramas-semanais/listagem-relatorio/"

    def _numeros(self, response):
        return [linha["numero"] for linha in response.json()["results"]]

    def test_sem_filtros_retorna_todos(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get(self.URL)

        assert response.status_code == status.HTTP_200_OK
        assert sorted(self._numeros(response)) == ["001/2026", "002/2026"]

    def test_filtra_por_empresa(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        _, segundo = cronogramas_semanais_relatorio

        response = client.get(
            self.URL, {"empresa": str(segundo.cronograma_mensal.empresa.uuid)}
        )

        assert response.status_code == status.HTTP_200_OK
        assert self._numeros(response) == ["002/2026"]

    def test_filtra_por_varias_empresas(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        primeiro, segundo = cronogramas_semanais_relatorio

        response = client.get(
            self.URL,
            {
                "empresa": [
                    str(primeiro.cronograma_mensal.empresa.uuid),
                    str(segundo.cronograma_mensal.empresa.uuid),
                ]
            },
        )

        assert response.status_code == status.HTTP_200_OK
        assert sorted(self._numeros(response)) == ["001/2026", "002/2026"]

    def test_filtra_por_nome_do_produto(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        _, segundo = cronogramas_semanais_relatorio
        nome_produto = segundo.cronograma_mensal.ficha_tecnica.produto.nome

        response = client.get(self.URL, {"nome_produto": nome_produto.lower()})

        assert response.status_code == status.HTTP_200_OK
        assert self._numeros(response) == ["002/2026"]

    def test_filtra_por_numero_do_cronograma_mensal(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get(self.URL, {"numero_cronograma_mensal": "005"})

        assert response.status_code == status.HTTP_200_OK
        assert self._numeros(response) == ["002/2026"]

    def test_filtra_por_numero_do_cronograma_semanal(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get(self.URL, {"numero_cronograma_semanal": "002"})

        assert response.status_code == status.HTTP_200_OK
        assert self._numeros(response) == ["002/2026"]

    def test_filtra_por_status(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get(self.URL, {"status": "FORNECEDOR_CIENTE"})

        assert response.status_code == status.HTTP_200_OK
        assert self._numeros(response) == ["002/2026"]

    def test_mes_de_entrega_descarta_cronograma_sem_programacao_no_periodo(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get(
            self.URL, {"mes_inicial": "03/2026", "mes_final": "03/2026"}
        )

        assert response.status_code == status.HTTP_200_OK
        assert self._numeros(response) == ["001/2026"]

    def test_mes_de_entrega_recorta_as_programacoes_exibidas(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get(
            self.URL, {"mes_inicial": "03/2026", "mes_final": "03/2026"}
        )

        assert response.status_code == status.HTTP_200_OK
        programacoes = response.json()["results"][0]["programacoes"]
        assert [p["mes_programado"] for p in programacoes] == ["03/2026"]

    def test_mes_de_entrega_aceita_data_do_front(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        """O front envia o primeiro dia do mês; o dia é descartado."""
        client, _ = client_autenticado_vinculo_dilog_cronograma

        response = client.get(
            self.URL, {"mes_inicial": "2026-04-01", "mes_final": "2026-04-01"}
        )

        assert response.status_code == status.HTTP_200_OK
        assert self._numeros(response) == ["002/2026"]

    def test_filtros_sao_combinados(
        self,
        client_autenticado_vinculo_dilog_cronograma,
        cronogramas_semanais_relatorio,
    ):
        client, _ = client_autenticado_vinculo_dilog_cronograma
        _, segundo = cronogramas_semanais_relatorio

        response = client.get(
            self.URL,
            {
                "empresa": str(segundo.cronograma_mensal.empresa.uuid),
                "status": "ENVIADO_AO_FORNECEDOR",
            },
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["results"] == []

    @pytest.mark.parametrize(
        "mes, quantidade_esperada",
        [("03/2026", 1), ("04/2026", 0)],
        ids=["produto_no_mes", "outro_produto_no_mes"]
    )
    def test_dilog_abastecimento_filtra_relatorio_por_produto_e_mes(
        self,
        client_autenticado_dilog_abastecimento,
        cronogramas_semanais_relatorio,
        mes,
        quantidade_esperada
    ):
        cliente = client_autenticado_dilog_abastecimento
        cronograma = cronogramas_semanais_relatorio[0]
        produto = cronograma.cronograma_mensal.ficha_tecnica.produto

        resposta = cliente.get(
            self.URL,
            {
                "nome_produto": produto.nome.lower(),
                "mes_inicial": mes,
                "mes_final": mes
            }
        )

        assert resposta.status_code == status.HTTP_200_OK
        dados = resposta.json()
        assert dados["count"] == quantidade_esperada
        assert len(dados["results"]) == quantidade_esperada

        if quantidade_esperada == 0:
            assert dados["results"] == []
            return

        linha = dados["results"][0]
        assert linha["uuid"] == str(cronograma.uuid)
        assert linha["produto"] == produto.nome
        assert linha["programacoes"] == [
            {
                "quantidade": 50.0,
                "data_inicio": "01/03/2026",
                "data_fim": "15/03/2026",
                "mes_programado": "03/2026"
            }
        ]
