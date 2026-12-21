import base64
import json
from io import BytesIO

import pytest
from freezegun import freeze_time
from model_bakery import baker
from openpyxl import Workbook
from pypdf import PdfWriter
from rest_framework import status

from src.dados_comuns.models import AnexoLogSolicitacoesUsuario

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def ambiente_historico(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    with freeze_time("2025-10-01", auto_tick_seconds=1):
        yield


def _criar_anexos(descricao, sufixo=""):
    conteudo_pdf = BytesIO()
    documento = PdfWriter()
    documento.add_blank_page(width=595, height=842)
    documento.add_metadata({"/Title": descricao})
    documento.write(conteudo_pdf)
    pdf_base64 = base64.b64encode(conteudo_pdf.getvalue()).decode("ascii")

    conteudo_excel = BytesIO()
    planilha = Workbook()
    planilha.active.append(["Descrição"])
    planilha.active.append([descricao])
    planilha.save(conteudo_excel)
    planilha.close()
    excel_base64 = base64.b64encode(conteudo_excel.getvalue()).decode("ascii")
    tipo_excel = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    return [
        {
            "nome": f"ocorrencias{sufixo}.pdf",
            "base64": f"data:application/pdf;base64,{pdf_base64}",
        },
        {
            "nome": f"ocorrencias{sufixo}.xlsx",
            "base64": f"data:{tipo_excel};base64,{excel_base64}",
        },
    ]


def _url_medicao(solicitacao):
    return (
        "/medicao-inicial/solicitacao-medicao-inicial/"
        f"{solicitacao.uuid}/"
    )


def _consultar_logs(cliente, solicitacao):
    resposta = cliente.get(_url_medicao(solicitacao))
    assert resposta.status_code == status.HTTP_200_OK
    return resposta.json()["ocorrencia"]["logs"]


def _ler_arquivos_salvos(solicitacao):
    arquivos = {}
    anexos = AnexoLogSolicitacoesUsuario.objects.filter(
        log__uuid_original=solicitacao.ocorrencia.uuid
    )
    for anexo in anexos:
        assert anexo.arquivo.storage.exists(anexo.arquivo.name)
        with anexo.arquivo.open("rb") as conteudo:
            dados = conteudo.read()
        assert dados
        arquivos[anexo.pk] = (anexo.nome, anexo.arquivo.name, dados)
    return arquivos


def _preparar_devolucao(solicitacao, status_correcao):
    solicitacao.refresh_from_db()
    solicitacao.status = status_correcao
    solicitacao.save(update_fields=["status"])
    ocorrencia = solicitacao.ocorrencia
    ocorrencia.status = status_correcao
    ocorrencia.save(update_fields=["status"])


def _enviar_correcao(cliente, solicitacao, anexos, justificativa):
    dados = {
        "com_ocorrencias": "true",
        "anexos": json.dumps(anexos),
        "justificativa": justificativa,
    }
    resposta = cliente.patch(
        f"{_url_medicao(solicitacao)}ue-atualiza-ocorrencia/",
        data=json.dumps(dados),
        content_type="application/json",
    )
    assert resposta.status_code == status.HTTP_200_OK


@pytest.fixture
def medicao_enviada(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_teste_salvar_logs,
    usuario_admin,
):
    solicitacao = solicitacao_medicao_inicial_teste_salvar_logs
    edital = baker.make("Edital", eh_imr=True)
    contrato = baker.make("Contrato", edital=edital, encerrado=False)
    contrato.lotes.add(solicitacao.escola.lote)
    dados = {
        "escola": str(solicitacao.escola.uuid),
        "com_ocorrencias": True,
        "finaliza_medicao": True,
        "anexos": json.dumps(_criar_anexos("Envio inicial")),
    }
    resposta = client_autenticado_da_escola.patch(
        _url_medicao(solicitacao),
        data=json.dumps(dados),
        content_type="application/json",
    )
    assert resposta.status_code == status.HTTP_200_OK
    solicitacao.refresh_from_db()
    assert solicitacao.status == "MEDICAO_ENVIADA_PELA_UE"
    return solicitacao


@pytest.fixture(
    params=[
        pytest.param(
            ("MEDICAO_CORRECAO_SOLICITADA", "Corrigido para DRE"), id="dre"
        ),
        pytest.param(
            ("MEDICAO_CORRECAO_SOLICITADA_CODAE", "Corrigido para CODAE"),
            id="codae",
        ),
    ]
)
def destino_correcao(request):
    return request.param


def test_historico_imr_retorna_anexos_do_envio_inicial(
    client_autenticado_da_escola, medicao_enviada
):
    logs = _consultar_logs(client_autenticado_da_escola, medicao_enviada)

    assert len(logs) == 1
    assert {anexo["nome"] for anexo in logs[0]["anexos"]} == {
        "ocorrencias.pdf",
        "ocorrencias.xlsx",
    }
    assert all(anexo["arquivo_url"] for anexo in logs[0]["anexos"])
    arquivos = _ler_arquivos_salvos(medicao_enviada)
    assert len(arquivos) == 2
    assert _consultar_logs(
        client_autenticado_da_escola, medicao_enviada
    ) == logs


@pytest.mark.parametrize("mesmos_nomes", [False, True])
def test_historico_imr_preserva_envio_inicial_apos_correcao(
    client_autenticado_da_escola,
    medicao_enviada,
    destino_correcao,
    mesmos_nomes,
):
    logs_antes = _consultar_logs(
        client_autenticado_da_escola, medicao_enviada
    )
    arquivos_antes = _ler_arquivos_salvos(medicao_enviada)
    status_correcao, evento = destino_correcao
    _preparar_devolucao(medicao_enviada, status_correcao)
    sufixo = "" if mesmos_nomes else "_corrigidas"
    anexos = _criar_anexos("Primeira correção", sufixo)

    _enviar_correcao(
        client_autenticado_da_escola,
        medicao_enviada,
        anexos,
        "Primeira correção",
    )

    logs_depois = _consultar_logs(
        client_autenticado_da_escola, medicao_enviada
    )
    assert len(logs_depois) == 2
    assert logs_depois[0] == logs_antes[0]
    assert logs_depois[1]["status_evento_explicacao"] == evento
    assert logs_depois[1]["justificativa"] == "Primeira correção"
    assert {anexo["nome"] for anexo in logs_depois[1]["anexos"]} == {
        anexo["nome"] for anexo in anexos
    }
    urls_anteriores = {
        anexo["arquivo_url"] for anexo in logs_antes[0]["anexos"]
    }
    urls_novas = {
        anexo["arquivo_url"] for anexo in logs_depois[1]["anexos"]
    }
    assert len(urls_novas) == 2
    assert all(urls_novas)
    assert urls_anteriores.isdisjoint(urls_novas)
    arquivos_depois = _ler_arquivos_salvos(medicao_enviada)
    assert len(arquivos_depois) == 4
    for identificador, dados in arquivos_antes.items():
        assert arquivos_depois[identificador] == dados


def test_historico_imr_preserva_arquivos_apos_segunda_correcao(
    client_autenticado_da_escola, medicao_enviada, destino_correcao
):
    status_correcao, evento = destino_correcao
    _preparar_devolucao(medicao_enviada, status_correcao)
    _enviar_correcao(
        client_autenticado_da_escola,
        medicao_enviada,
        _criar_anexos("Primeira correção", "_primeira"),
        "Primeira correção",
    )
    logs_antes = _consultar_logs(
        client_autenticado_da_escola, medicao_enviada
    )
    arquivos_antes = _ler_arquivos_salvos(medicao_enviada)
    assert len(logs_antes) == 2
    assert len(arquivos_antes) == 4
    _preparar_devolucao(medicao_enviada, status_correcao)
    anexos = _criar_anexos("Segunda correção", "_segunda")

    _enviar_correcao(
        client_autenticado_da_escola,
        medicao_enviada,
        anexos,
        "Segunda correção",
    )

    logs_depois = _consultar_logs(
        client_autenticado_da_escola, medicao_enviada
    )
    assert len(logs_depois) == 3
    assert logs_depois[:2] == logs_antes
    assert logs_depois[2]["status_evento_explicacao"] == evento
    assert logs_depois[2]["justificativa"] == "Segunda correção"
    assert {anexo["nome"] for anexo in logs_depois[2]["anexos"]} == {
        anexo["nome"] for anexo in anexos
    }
    assert all(anexo["arquivo_url"] for anexo in logs_depois[2]["anexos"])
    arquivos_depois = _ler_arquivos_salvos(medicao_enviada)
    assert len(arquivos_depois) == 6
    for identificador, dados in arquivos_antes.items():
        assert arquivos_depois[identificador] == dados
