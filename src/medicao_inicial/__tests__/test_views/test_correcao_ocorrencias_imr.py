import base64
import json
from io import BytesIO

import pytest
from model_bakery import baker
from openpyxl import Workbook
from pypdf import PdfWriter
from rest_framework import status

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def arquivos_temporarios(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)


@pytest.fixture(
    params=[
        pytest.param("sol_med_inicial_devolvida_pela_dre_para_ue", id="dre"),
        pytest.param(
            "sol_med_inicial_devolvida_pela_codae_para_ue", id="codae"
        ),
    ]
)
def solicitacao_em_correcao(request):
    return request.getfixturevalue(request.param)


@pytest.fixture
def contrato_imr(solicitacao_em_correcao):
    edital = baker.make("Edital", eh_imr=True)
    contrato = baker.make("Contrato", edital=edital, encerrado=False)
    contrato.lotes.add(solicitacao_em_correcao.escola.lote)
    return contrato


@pytest.fixture
def anexos():
    conteudo_pdf = BytesIO()
    documento = PdfWriter()
    documento.add_blank_page(width=595, height=842)
    documento.write(conteudo_pdf)
    pdf_base64 = base64.b64encode(conteudo_pdf.getvalue()).decode("ascii")

    conteudo_excel = BytesIO()
    planilha = Workbook()
    planilha.active.append(["Ocorrência", "Descrição"])
    planilha.active.append([1, "Registro de teste"])
    planilha.save(conteudo_excel)
    planilha.close()
    excel_base64 = base64.b64encode(conteudo_excel.getvalue()).decode("ascii")
    tipo_excel = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    return [
        {
            "nome": "ocorrencias.pdf",
            "base64": f"data:application/pdf;base64,{pdf_base64}",
        },
        {
            "nome": "ocorrencias.xlsx",
            "base64": f"data:{tipo_excel};base64,{excel_base64}",
        },
    ]


@pytest.fixture
def url_correcao(solicitacao_em_correcao):
    return (
        "/medicao-inicial/solicitacao-medicao-inicial/"
        f"{solicitacao_em_correcao.uuid}/ue-atualiza-ocorrencia/"
    )


@pytest.mark.parametrize(
    "arquivo_presente, mensagens",
    [
        (
            None,
            [
                "Falta anexar o arquivo em PDF",
                "Falta anexar o arquivo em Excel",
            ],
        ),
        ("pdf", ["Falta anexar o arquivo em Excel"]),
        ("xlsx", ["Falta anexar o arquivo em PDF"]),
    ],
)
def test_correcao_imr_rejeita_anexos_faltantes_sem_alterar_ocorrencia(
    client_autenticado_da_escola,
    solicitacao_em_correcao,
    contrato_imr,
    anexos,
    url_correcao,
    arquivo_presente,
    mensagens,
):
    solicitacao = solicitacao_em_correcao
    ocorrencia = solicitacao.ocorrencia
    status_inicial = ocorrencia.status
    status_solicitacao = solicitacao.status
    logs_antes = ocorrencia.logs.count()
    arquivo_anterior = ocorrencia.ultimo_arquivo.name
    arquivos = [
        anexo
        for anexo in anexos
        if anexo["nome"].endswith(f".{arquivo_presente}")
    ]
    dados = {"com_ocorrencias": "true", "justificativa": "Correção de teste"}
    if arquivo_presente:
        dados["anexos"] = json.dumps(arquivos)

    resposta = client_autenticado_da_escola.patch(
        url_correcao, data=json.dumps(dados), content_type="application/json"
    )

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert resposta.json() == [
        {"periodo_escolar": "OCORRENCIAS", "erro": mensagem}
        for mensagem in mensagens
    ]
    solicitacao.refresh_from_db()
    ocorrencia.refresh_from_db()
    assert solicitacao.status == status_solicitacao
    assert solicitacao.com_ocorrencias is True
    assert ocorrencia.status == status_inicial
    assert ocorrencia.logs.count() == logs_antes
    assert ocorrencia.ultimo_arquivo.name == arquivo_anterior


@pytest.mark.parametrize("com_ocorrencias", [True, "true"])
def test_correcao_imr_salva_pdf_e_excel_no_log(
    client_autenticado_da_escola,
    solicitacao_em_correcao,
    contrato_imr,
    anexos,
    url_correcao,
    com_ocorrencias,
):
    solicitacao = solicitacao_em_correcao
    destino = (
        "CODAE"
        if solicitacao.status == "MEDICAO_CORRECAO_SOLICITADA_CODAE"
        else "DRE"
    )
    dados = {
        "com_ocorrencias": com_ocorrencias,
        "justificativa": "Anexos corrigidos pela escola",
        "anexos": json.dumps(anexos),
    }

    resposta = client_autenticado_da_escola.patch(
        url_correcao, data=json.dumps(dados), content_type="application/json"
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.json()["com_ocorrencias"] is True
    ultimo_log = resposta.json()["ocorrencia"]["logs"][-1]
    assert (
        ultimo_log["status_evento_explicacao"] == f"Corrigido para {destino}"
    )
    assert ultimo_log["justificativa"] == dados["justificativa"]
    assert {anexo["nome"] for anexo in ultimo_log["anexos"]} == {
        "ocorrencias.pdf",
        "ocorrencias.xlsx",
    }
    assert all(anexo["arquivo_url"] for anexo in ultimo_log["anexos"])

    solicitacao.refresh_from_db()
    ocorrencia = solicitacao.ocorrencia
    assert solicitacao.com_ocorrencias is True
    assert ocorrencia.nome_ultimo_arquivo == "ocorrencias.pdf"
    assert ocorrencia.ultimo_arquivo.storage.exists(
        ocorrencia.ultimo_arquivo.name
    )
    anexos_salvos = ocorrencia.logs.last().anexos.all()
    assert anexos_salvos.count() == 2
    assert {anexo.nome for anexo in anexos_salvos} == {
        "ocorrencias.pdf",
        "ocorrencias.xlsx",
    }
    for anexo in anexos_salvos:
        assert anexo.arquivo.storage.exists(anexo.arquivo.name)
        assert anexo.arquivo.size > 0


@pytest.mark.parametrize("com_ocorrencias", [False, "false"])
def test_correcao_imr_sem_ocorrencias_dispensa_anexos(
    client_autenticado_da_escola,
    solicitacao_em_correcao,
    contrato_imr,
    url_correcao,
    com_ocorrencias,
):
    dados = {
        "com_ocorrencias": com_ocorrencias,
        "justificativa": "Serviço sem ocorrências",
    }

    resposta = client_autenticado_da_escola.patch(
        url_correcao, data=json.dumps(dados), content_type="application/json"
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.json()["com_ocorrencias"] is False
    ultimo_log = resposta.json()["ocorrencia"]["logs"][-1]
    evento = ultimo_log["status_evento_explicacao"]
    assert evento == "Ocorrência excluída pela Escola"
    assert ultimo_log["anexos"] == []
    solicitacao_em_correcao.refresh_from_db()
    assert solicitacao_em_correcao.com_ocorrencias is False


def test_correcao_sem_imr_mantem_envio_somente_com_pdf(
    client_autenticado_da_escola,
    solicitacao_em_correcao,
    anexos,
    url_correcao,
):
    dados = {
        "com_ocorrencias": "true",
        "justificativa": "Correção sem contrato IMR",
        "anexos": json.dumps([anexos[0]]),
    }

    resposta = client_autenticado_da_escola.patch(
        url_correcao, data=json.dumps(dados), content_type="application/json"
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.json()["com_ocorrencias"] is True
    anexos_log = resposta.json()["ocorrencia"]["logs"][-1]["anexos"]
    assert len(anexos_log) == 1
    assert anexos_log[0]["nome"] == "ocorrencias.pdf"


def test_correcao_imr_rejeita_json_invalido(
    client_autenticado_da_escola,
    solicitacao_em_correcao,
    contrato_imr,
    url_correcao,
):
    dados = {"com_ocorrencias": "true", "anexos": "json invalido"}
    ocorrencia = solicitacao_em_correcao.ocorrencia
    status_inicial = ocorrencia.status
    logs_antes = ocorrencia.logs.count()

    resposta = client_autenticado_da_escola.patch(
        url_correcao, data=json.dumps(dados), content_type="application/json"
    )

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert resposta.json() == {"anexos": "Formato inválido para os anexos."}
    ocorrencia.refresh_from_db()
    assert ocorrencia.status == status_inicial
    assert ocorrencia.logs.count() == logs_antes
