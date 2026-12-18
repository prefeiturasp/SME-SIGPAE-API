import base64
import json
from io import BytesIO

import pytest
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from freezegun import freeze_time
from model_bakery import baker
from openpyxl import Workbook
from pypdf import PdfReader, PdfWriter
from rest_framework import status

from src.medicao_inicial.models import OcorrenciaMedicaoInicial

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def ambiente_finalizacao(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    with freeze_time("2025-10-01"):
        yield


@pytest.fixture
def solicitacao_para_finalizar(
    solicitacao_medicao_inicial_teste_salvar_logs, usuario_admin
):
    return solicitacao_medicao_inicial_teste_salvar_logs


@pytest.fixture
def contrato_imr(solicitacao_para_finalizar):
    edital = baker.make("Edital", eh_imr=True)
    contrato = baker.make("Contrato", edital=edital, encerrado=False)
    contrato.lotes.add(solicitacao_para_finalizar.escola.lote)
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
def url_finalizacao(solicitacao_para_finalizar):
    return (
        "/medicao-inicial/solicitacao-medicao-inicial/"
        f"{solicitacao_para_finalizar.uuid}/"
    )


@pytest.fixture
def dados_finalizacao(solicitacao_para_finalizar):
    return {
        "escola": str(solicitacao_para_finalizar.escola.uuid),
        "com_ocorrencias": True,
        "finaliza_medicao": True,
    }


@pytest.mark.parametrize("com_ocorrencias", [True, "true"])
def test_endpoint_finaliza_imr_salva_pdf_e_excel(
    client_autenticado_da_escola,
    solicitacao_para_finalizar,
    contrato_imr,
    anexos,
    url_finalizacao,
    dados_finalizacao,
    com_ocorrencias,
):
    dados_finalizacao["com_ocorrencias"] = com_ocorrencias
    dados_finalizacao["anexos"] = json.dumps(anexos)
    assert not OcorrenciaMedicaoInicial.objects.filter(
        solicitacao_medicao_inicial=solicitacao_para_finalizar
    ).exists()

    resposta = client_autenticado_da_escola.patch(
        url_finalizacao,
        data=encode_multipart(BOUNDARY, dados_finalizacao),
        content_type=MULTIPART_CONTENT,
    )

    assert resposta.status_code == status.HTTP_200_OK
    resultado = resposta.json()
    assert resultado["status"] == "MEDICAO_ENVIADA_PELA_UE"
    assert resultado["com_ocorrencias"] is True
    assert resultado["ocorrencia"]["status"] == "MEDICAO_ENVIADA_PELA_UE"
    consulta = client_autenticado_da_escola.get(url_finalizacao)
    assert consulta.status_code == status.HTTP_200_OK
    anexos_resposta = consulta.json()["ocorrencia"]["logs"][-1]["anexos"]
    assert {anexo["nome"] for anexo in anexos_resposta} == {
        "ocorrencias.pdf",
        "ocorrencias.xlsx",
    }
    assert all(anexo["arquivo_url"] for anexo in anexos_resposta)

    solicitacao_para_finalizar.refresh_from_db()
    assert solicitacao_para_finalizar.status == "MEDICAO_ENVIADA_PELA_UE"
    assert solicitacao_para_finalizar.com_ocorrencias is True
    for medicao in solicitacao_para_finalizar.medicoes.all():
        assert medicao.status == "MEDICAO_ENVIADA_PELA_UE"
    ocorrencia = solicitacao_para_finalizar.ocorrencia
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
        with anexo.arquivo.open("rb") as conteudo:
            if anexo.nome.endswith(".pdf"):
                assert len(PdfReader(conteudo).pages) == 1
            else:
                excel_base64 = anexos[1]["base64"].split(";base64,", 1)[1]
                assert conteudo.read() == base64.b64decode(excel_base64)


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
def test_endpoint_finaliza_imr_rejeita_anexos_faltantes_e_preserva_status(
    client_autenticado_da_escola,
    solicitacao_para_finalizar,
    contrato_imr,
    anexos,
    url_finalizacao,
    dados_finalizacao,
    arquivo_presente,
    mensagens,
):
    status_inicial = solicitacao_para_finalizar.status
    logs_antes = solicitacao_para_finalizar.logs.count()
    status_medicoes = dict(
        solicitacao_para_finalizar.medicoes.values_list("uuid", "status")
    )
    if arquivo_presente:
        arquivos = [
            anexo
            for anexo in anexos
            if anexo["nome"].endswith(f".{arquivo_presente}")
        ]
        dados_finalizacao["anexos"] = json.dumps(arquivos)

    resposta = client_autenticado_da_escola.patch(
        url_finalizacao,
        data=json.dumps(dados_finalizacao),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert resposta.json() == [
        {"periodo_escolar": "OCORRENCIAS", "erro": mensagem}
        for mensagem in mensagens
    ]
    solicitacao_para_finalizar.refresh_from_db()
    assert solicitacao_para_finalizar.status == status_inicial
    assert solicitacao_para_finalizar.logs.count() == logs_antes
    assert dict(
        solicitacao_para_finalizar.medicoes.values_list("uuid", "status")
    ) == status_medicoes
    assert not OcorrenciaMedicaoInicial.objects.filter(
        solicitacao_medicao_inicial=solicitacao_para_finalizar
    ).exists()


@pytest.mark.parametrize("com_ocorrencias", [False, "false"])
def test_endpoint_finaliza_imr_sem_ocorrencias_dispensa_anexos(
    client_autenticado_da_escola,
    solicitacao_para_finalizar,
    contrato_imr,
    url_finalizacao,
    dados_finalizacao,
    com_ocorrencias,
):
    dados_finalizacao["com_ocorrencias"] = com_ocorrencias

    resposta = client_autenticado_da_escola.patch(
        url_finalizacao,
        data=json.dumps(dados_finalizacao),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.json()["status"] == "MEDICAO_ENVIADA_PELA_UE"
    assert resposta.json()["com_ocorrencias"] is False
    solicitacao_para_finalizar.refresh_from_db()
    assert solicitacao_para_finalizar.status == "MEDICAO_ENVIADA_PELA_UE"
    assert solicitacao_para_finalizar.com_ocorrencias is False
    assert not OcorrenciaMedicaoInicial.objects.filter(
        solicitacao_medicao_inicial=solicitacao_para_finalizar
    ).exists()


def test_endpoint_finaliza_sem_imr_mantem_envio_somente_com_pdf(
    client_autenticado_da_escola,
    solicitacao_para_finalizar,
    anexos,
    url_finalizacao,
    dados_finalizacao,
):
    dados_finalizacao["anexos"] = json.dumps([anexos[0]])

    resposta = client_autenticado_da_escola.patch(
        url_finalizacao,
        data=json.dumps(dados_finalizacao),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.json()["status"] == "MEDICAO_ENVIADA_PELA_UE"
    assert resposta.json()["com_ocorrencias"] is True
    consulta = client_autenticado_da_escola.get(url_finalizacao)
    assert consulta.status_code == status.HTTP_200_OK
    anexos_resposta = consulta.json()["ocorrencia"]["logs"][-1]["anexos"]
    assert len(anexos_resposta) == 1
    assert anexos_resposta[0]["nome"] == "ocorrencias.pdf"


def test_endpoint_finaliza_imr_rejeita_json_invalido_sem_enviar_medicao(
    client_autenticado_da_escola,
    solicitacao_para_finalizar,
    contrato_imr,
    url_finalizacao,
    dados_finalizacao,
):
    status_inicial = solicitacao_para_finalizar.status
    dados_finalizacao["anexos"] = "json invalido"

    resposta = client_autenticado_da_escola.patch(
        url_finalizacao,
        data=json.dumps(dados_finalizacao),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert resposta.json() == {"anexos": "Formato inválido para os anexos."}
    solicitacao_para_finalizar.refresh_from_db()
    assert solicitacao_para_finalizar.status == status_inicial
    assert not OcorrenciaMedicaoInicial.objects.filter(
        solicitacao_medicao_inicial=solicitacao_para_finalizar
    ).exists()


def test_endpoint_salva_imr_sem_finalizar_nao_exige_anexos(
    client_autenticado_da_escola,
    solicitacao_para_finalizar,
    contrato_imr,
    url_finalizacao,
    dados_finalizacao,
):
    status_inicial = solicitacao_para_finalizar.status
    dados_finalizacao["finaliza_medicao"] = False

    resposta = client_autenticado_da_escola.patch(
        url_finalizacao,
        data=json.dumps(dados_finalizacao),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    solicitacao_para_finalizar.refresh_from_db()
    assert solicitacao_para_finalizar.status == status_inicial
    assert solicitacao_para_finalizar.com_ocorrencias is True
    assert not OcorrenciaMedicaoInicial.objects.filter(
        solicitacao_medicao_inicial=solicitacao_para_finalizar
    ).exists()
