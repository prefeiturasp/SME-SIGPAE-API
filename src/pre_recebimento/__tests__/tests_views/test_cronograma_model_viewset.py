import pytest
from django.urls import reverse
from rest_framework import status

from src.dados_comuns.constants import DJANGO_ADMIN_PASSWORD
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.pre_recebimento.cronograma_entrega.models import (
    Cronograma,
    SolicitacaoAlteracaoCronograma,
)
from src.terceirizada.models import Terceirizada

pytestmark = pytest.mark.django_db


def test_post_cronogramas(
    client_autenticado_vinculo_dilog_cronograma,
    contrato_factory,
    empresa_factory,
    ficha_tecnica_factory,
    unidade_medida_factory,
    tipo_embalagem_qld_factory,
):
    client, _ = client_autenticado_vinculo_dilog_cronograma
    empresa = empresa_factory(tipo_servico=Terceirizada.FORNECEDOR)
    contrato = contrato_factory(terceirizada=empresa)
    ficha_tecnica = ficha_tecnica_factory()
    armazem = empresa_factory(tipo_servico=Terceirizada.DISTRIBUIDOR_ARMAZEM)
    unidade_medida = unidade_medida_factory()
    tipo_embalagem_qld = tipo_embalagem_qld_factory()

    payload = {
        "cadastro_finalizado": True,
        "contrato": f"{contrato.uuid}",
        "empresa": f"{empresa.uuid}",
        "ficha_tecnica": f"{ficha_tecnica.uuid}",
        "armazem": f"{armazem.uuid}",
        "qtd_total_programada": "10",
        "unidade_medida": f"{unidade_medida.uuid}",
        "tipo_embalagem_secundaria": f"{tipo_embalagem_qld.uuid}",
        "custo_unitario_produto": 1.59,
        "etapas": [
            {
                "numero_empenho": "10",
                "qtd_total_empenho": 10,
                "etapa": 1,
                "data_programada": "2024-07-29",
                "quantidade": "10",
                "total_embalagens": "10",
            }
        ],
        "programacoes_de_recebimento": [{}],
        "password": DJANGO_ADMIN_PASSWORD,
    }
    response = client.post("/cronogramas/", payload)

    assert response.status_code == status.HTTP_201_CREATED


def test_fornecedor_ciente_nao_aplica_alteracoes_se_ja_assinado_codae(
    client_user_autenticado_fornecedor,
    solicitacao_alteracao_cronograma,
):
    client, user = client_user_autenticado_fornecedor
    solicitacao = solicitacao_alteracao_cronograma
    cronograma = solicitacao.cronograma

    cronograma.status = Cronograma.workflow_class.ASSINADO_CODAE
    cronograma.save(update_fields=["status"])

    solicitacao.status = (
        SolicitacaoAlteracaoCronograma.workflow_class.ALTERACAO_ENVIADA_FORNECEDOR
    )
    solicitacao.save(update_fields=["status"])

    qtd_antes = cronograma.qtd_total_programada
    etapas_antes = list(cronograma.etapas.values_list("id", flat=True))
    programacoes_antes = list(
        cronograma.programacoes_de_recebimento.values_list("id", flat=True)
    )

    url = reverse(
        "solicitacao-de-alteracao-de-cronograma-fornecedor-ciente",
        kwargs={"uuid": solicitacao.uuid},
    )

    response = client.patch(
        url,
        data={"password": DJANGO_ADMIN_PASSWORD},
    )

    assert response.status_code == status.HTTP_200_OK, response.data

    cronograma.refresh_from_db()

    assert cronograma.status == Cronograma.workflow_class.ASSINADO_CODAE
    assert cronograma.qtd_total_programada == qtd_antes
    assert list(cronograma.etapas.values_list("id", flat=True)) == etapas_antes
    assert (
        list(cronograma.programacoes_de_recebimento.values_list("id", flat=True))
        == programacoes_antes
    )


def test_fornecedor_ciente_finaliza_cronograma_legado_em_alteracao_codae(
    client_user_autenticado_fornecedor,
    solicitacao_alteracao_cronograma,
    django_user_model,
):
    from src.pre_recebimento.cronograma_entrega.models import (
        Cronograma,
        SolicitacaoAlteracaoCronograma,
    )

    client, user = client_user_autenticado_fornecedor
    solicitacao = solicitacao_alteracao_cronograma
    cronograma = solicitacao.cronograma

    cronograma.status = Cronograma.workflow_class.ALTERACAO_CODAE
    cronograma.save(update_fields=["status"])

    solicitacao.status = (
        SolicitacaoAlteracaoCronograma.workflow_class.ALTERACAO_ENVIADA_FORNECEDOR
    )
    solicitacao.save(update_fields=["status"])

    cronograma.salvar_log_transicao(
        status_evento=LogSolicitacoesUsuario.CODAE_ALTERA_CRONOGRAMA,
        usuario=user,
    )

    usuario_codae = django_user_model.objects.create_user(
        username="codae@test.com",
        password=DJANGO_ADMIN_PASSWORD,
        email="codae@test.com",
    )
    cronograma.salvar_log_transicao(
        status_evento=LogSolicitacoesUsuario.CRONOGRAMA_ASSINADO_PELA_CODAE,
        usuario=usuario_codae,
    )

    url = reverse(
        "solicitacao-de-alteracao-de-cronograma-fornecedor-ciente",
        kwargs={"uuid": solicitacao.uuid},
    )

    response = client.patch(
        url,
        data={"password": DJANGO_ADMIN_PASSWORD},
    )

    assert response.status_code == status.HTTP_200_OK, response.data

    cronograma.refresh_from_db()

    assert cronograma.status == Cronograma.workflow_class.ASSINADO_CODAE
    assert cronograma.qtd_total_programada == solicitacao.qtd_total_programada
    assert list(cronograma.etapas.values_list("id", flat=True)) == list(
        solicitacao.etapas_novas.values_list("id", flat=True)
    )
    assert list(
        cronograma.programacoes_de_recebimento.values_list("id", flat=True)
    ) == list(solicitacao.programacoes_novas.values_list("id", flat=True))


def test_analise_dilog_aprova_migra_etapas_e_programacoes(
    client_autenticado_dilog_diretoria,
    solicitacao_alteracao_cronograma,
):
    import json

    solicitacao = solicitacao_alteracao_cronograma
    cronograma = solicitacao.cronograma

    solicitacao.status = (
        SolicitacaoAlteracaoCronograma.workflow_class.APROVADO_DILOG_ABASTECIMENTO
    )
    solicitacao.save(update_fields=["status"])

    data = json.dumps({"aprovado": True})
    response = client_autenticado_dilog_diretoria.patch(
        f"/solicitacao-de-alteracao-de-cronograma/{solicitacao.uuid}/analise-dilog/",
        data,
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK, response.data

    solicitacao.refresh_from_db()
    cronograma.refresh_from_db()

    assert solicitacao.status == "APROVADO_DILOG"
    assert cronograma.status == Cronograma.workflow_class.ASSINADO_CODAE
    assert cronograma.qtd_total_programada == solicitacao.qtd_total_programada

    assert list(cronograma.etapas.values_list("id", flat=True)) == list(
        solicitacao.etapas_novas.values_list("id", flat=True)
    )
    assert list(
        cronograma.programacoes_de_recebimento.values_list("id", flat=True)
    ) == list(solicitacao.programacoes_novas.values_list("id", flat=True))


def test_dilog_cria_alteracao_e_aplica_no_cronograma(
    client_autenticado_vinculo_dilog_cronograma,
    cronograma_factory,
    etapas_do_cronograma_factory,
):
    import json

    from src.pre_recebimento.cronograma_entrega.models import (
        Cronograma,
        ProgramacaoDoRecebimentoDoCronograma,
        SolicitacaoAlteracaoCronograma,
    )

    client, _ = client_autenticado_vinculo_dilog_cronograma

    cronograma = cronograma_factory.create(
        status=Cronograma.workflow_class.ASSINADO_CODAE
    )
    etapa_antiga = etapas_do_cronograma_factory.create(cronograma=cronograma)
    cronograma.etapas.set([etapa_antiga])

    programacao_antiga = ProgramacaoDoRecebimentoDoCronograma.objects.create(
        data_programada="01/01/2026 - Etapa 1",
        tipo_carga=ProgramacaoDoRecebimentoDoCronograma.PALETIZADA,
    )
    cronograma.programacoes_de_recebimento.set([programacao_antiga])

    payload = {
        "cronograma": f"{cronograma.uuid}",
        "qtd_total_programada": "999.0",
        "etapas": [
            {
                "numero_empenho": "10",
                "qtd_total_empenho": 10,
                "etapa": 1,
                "data_programada": "2026-08-01",
                "quantidade": "999",
                "total_embalagens": "10",
            }
        ],
        "programacoes_de_recebimento": [
            {
                "data_programada": "01/08/2026 - Etapa 1 - Parte 1",
                "tipo_carga": ProgramacaoDoRecebimentoDoCronograma.PALETIZADA,
            }
        ],
        "justificativa": "teste alteracao dilog",
    }

    response = client.post(
        "/solicitacao-de-alteracao-de-cronograma/",
        json.dumps(payload),
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_201_CREATED, response.data

    solicitacao = SolicitacaoAlteracaoCronograma.objects.get(uuid=response.data["uuid"])
    cronograma.refresh_from_db()

    assert (
        solicitacao.status
        == SolicitacaoAlteracaoCronograma.workflow_class.ALTERACAO_ENVIADA_FORNECEDOR
    )
    assert cronograma.status == Cronograma.workflow_class.ASSINADO_CODAE
    assert cronograma.qtd_total_programada == pytest.approx(999.0)

    assert list(cronograma.etapas.values_list("id", flat=True)) == list(
        solicitacao.etapas_novas.values_list("id", flat=True)
    )
    assert list(
        cronograma.programacoes_de_recebimento.values_list("id", flat=True)
    ) == list(solicitacao.programacoes_novas.values_list("id", flat=True))

    # Etapas novas devem estar vinculadas ao cronograma (FK preenchida)
    assert cronograma.etapas.exclude(cronograma__isnull=True).count() > 0
    assert all(
        etapa.cronograma_id == cronograma.id for etapa in cronograma.etapas.all()
    )


def test_dilog_cria_alteracao_migra_ficha_para_nova_etapa(
    client_autenticado_vinculo_dilog_cronograma,
    cronograma_factory,
    etapas_do_cronograma_factory,
    ficha_de_recebimento_factory,
):
    import json

    client, _ = client_autenticado_vinculo_dilog_cronograma
    cronograma = cronograma_factory.create(
        status=Cronograma.workflow_class.ASSINADO_CODAE
    )
    etapa_antiga = etapas_do_cronograma_factory.create(
        cronograma=cronograma, etapa=1, parte=1
    )
    cronograma.etapas.set([etapa_antiga])
    ficha = ficha_de_recebimento_factory.create(etapa=etapa_antiga)

    payload = {
        "cronograma": f"{cronograma.uuid}",
        "qtd_total_programada": "999.0",
        "etapas": [
            {
                "numero_empenho": "10",
                "qtd_total_empenho": 10,
                "etapa": 1,
                "parte": 1,
                "data_programada": "2026-08-01",
                "quantidade": "999",
                "total_embalagens": "10",
            }
        ],
        "programacoes_de_recebimento": [{}],
        "justificativa": "teste alteracao codae",
    }

    response = client.post(
        "/solicitacao-de-alteracao-de-cronograma/",
        json.dumps(payload),
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_201_CREATED, response.data

    solicitacao = SolicitacaoAlteracaoCronograma.objects.get(uuid=response.data["uuid"])
    etapa_nova = solicitacao.etapas_novas.get()

    ficha.refresh_from_db()
    etapa_antiga.refresh_from_db()

    assert ficha.etapa_id == etapa_nova.id
    assert etapa_antiga.cronograma_id is None


def test_post_cronograma_ponto_a_ponto(
    client_autenticado_vinculo_dilog_cronograma,
    contrato_factory,
    empresa_factory,
    ficha_tecnica_factory,
    unidade_medida_factory,
):
    from src.pre_recebimento.ficha_tecnica.models import FichaTecnicaDoProduto

    client, _ = client_autenticado_vinculo_dilog_cronograma
    empresa = empresa_factory(tipo_servico=Terceirizada.FORNECEDOR)
    contrato = contrato_factory(terceirizada=empresa)
    # Ficha técnica que ativa o fluxo ponto a ponto
    ficha_tecnica = ficha_tecnica_factory(
        categoria=FichaTecnicaDoProduto.CATEGORIA_FLV,
        tipo_entrega=FichaTecnicaDoProduto.PONTO_A_PONTO,
    )
    unidade_medida = unidade_medida_factory()
    payload = {
        "ponto_a_ponto": True,
        "cadastro_finalizado": False,
        "contrato": f"{contrato.uuid}",
        "empresa": f"{empresa.uuid}",
        "ficha_tecnica": f"{ficha_tecnica.uuid}",
        "qtd_total_programada": "50",
        "unidade_medida": f"{unidade_medida.uuid}",
        "custo_unitario_produto": 5.0,
        "etapas": [
            {
                "etapa": 1,
                "data_programada": "05/2026",
                "quantidade": "50",
            }
        ],
    }
    import json

    response = client.post(
        "/cronogramas/", json.dumps(payload), content_type="application/json"
    )

    assert response.status_code == status.HTTP_201_CREATED, response.data
    cronograma = Cronograma.objects.get(numero=response.data["numero"])
    assert cronograma.ponto_a_ponto is True
    assert cronograma.armazem is None
    # Verifica se a data foi salva como o primeiro dia do mês
    etapa = cronograma.etapas.first()
    assert etapa.data_programada.year == 2026
    assert etapa.data_programada.month == 5
    assert etapa.data_programada.day == 1
