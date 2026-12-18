import json

import pytest
from model_bakery import baker
from rest_framework import serializers

from src.medicao_inicial.services.anexos_ocorrencia import (
    escola_possui_imr,
    obter_anexos_ocorrencia,
    obter_erros_anexos_ocorrencia,
    validar_anexos_ocorrencia,
)


@pytest.fixture
def anexo_pdf():
    return {
        "nome": "ocorrencias.pdf",
        "base64": "data:application/pdf;base64,JVBERi0xLjQKVGVzdGU=",
    }


@pytest.fixture
def anexo_excel():
    return {
        "nome": "ocorrencias.xls",
        "base64": "data:application/vnd.ms-excel;base64,UGxhbmlsaGE=",
    }


@pytest.fixture
def erro_pdf():
    return {
        "periodo_escolar": "OCORRENCIAS",
        "erro": "Falta anexar o arquivo em PDF",
    }


@pytest.fixture
def erro_excel():
    return {
        "periodo_escolar": "OCORRENCIAS",
        "erro": "Falta anexar o arquivo em Excel",
    }


@pytest.mark.parametrize("anexos_json", [None, "", "[]"])
def test_obter_anexos_ocorrencia_retorna_lista_vazia(anexos_json):
    assert obter_anexos_ocorrencia(anexos_json) == []


def test_obter_anexos_ocorrencia_converte_json_em_lista(
    anexo_pdf, anexo_excel
):
    anexos = [anexo_pdf, anexo_excel]

    assert obter_anexos_ocorrencia(json.dumps(anexos)) == anexos


@pytest.mark.parametrize(
    "anexos_json", ["json invalido", "[{", [{"nome": "a.pdf"}]]
)
def test_obter_anexos_ocorrencia_rejeita_json_invalido(anexos_json):
    with pytest.raises(serializers.ValidationError) as erro:
        obter_anexos_ocorrencia(anexos_json)

    assert erro.value.detail == {"anexos": "Formato inválido para os anexos."}


@pytest.mark.parametrize("conteudo", [{}, "arquivo", 1, None])
def test_obter_anexos_ocorrencia_exige_lista(conteudo):
    with pytest.raises(serializers.ValidationError) as erro:
        obter_anexos_ocorrencia(json.dumps(conteudo))

    assert erro.value.detail == {
        "anexos": "Os anexos devem ser enviados em uma lista."
    }


@pytest.mark.parametrize("item", ["arquivo.pdf", None, []])
def test_obter_anexos_ocorrencia_exige_objetos_na_lista(item, anexo_pdf):
    with pytest.raises(serializers.ValidationError) as erro:
        obter_anexos_ocorrencia(json.dumps([anexo_pdf, item]))

    assert erro.value.detail == {"anexos": "Formato inválido para os anexos."}


def test_obter_erros_anexos_ocorrencia_informa_as_duas_pendencias(
    erro_pdf, erro_excel
):
    assert obter_erros_anexos_ocorrencia([]) == [erro_pdf, erro_excel]


def test_obter_erros_anexos_ocorrencia_informa_falta_do_excel(
    anexo_pdf, erro_excel
):
    assert obter_erros_anexos_ocorrencia([anexo_pdf]) == [erro_excel]


def test_obter_erros_anexos_ocorrencia_informa_falta_do_pdf(
    anexo_excel, erro_pdf
):
    assert obter_erros_anexos_ocorrencia([anexo_excel]) == [erro_pdf]


@pytest.mark.parametrize("extensao", ["xlsb", "csv", "txt"])
def test_obter_erros_anexos_ocorrencia_nao_aceita_outros_formatos_de_planilha(
    extensao, anexo_pdf, anexo_excel, erro_excel
):
    anexo_excel["nome"] = f"ocorrencias.{extensao}"

    erros = obter_erros_anexos_ocorrencia([anexo_pdf, anexo_excel])
    assert erros == [erro_excel]


def test_obter_erros_anexos_ocorrencia_exige_formato_pdf(
    anexo_pdf, anexo_excel, erro_pdf
):
    anexo_pdf["nome"] = "ocorrencias.docx"

    erros = obter_erros_anexos_ocorrencia([anexo_pdf, anexo_excel])
    assert erros == [erro_pdf]


@pytest.mark.parametrize("nome", [None, 123, ""])
def test_obter_erros_anexos_ocorrencia_nao_conta_arquivo_sem_nome_valido(
    nome, anexo_pdf, anexo_excel, erro_pdf
):
    anexo_pdf["nome"] = nome

    erros = obter_erros_anexos_ocorrencia([anexo_pdf, anexo_excel])
    assert erros == [erro_pdf]


@pytest.mark.parametrize("conteudo", [None, ""])
def test_obter_erros_anexos_ocorrencia_nao_conta_arquivo_sem_conteudo(
    conteudo, anexo_pdf, anexo_excel, erro_pdf
):
    anexo_pdf["base64"] = conteudo

    erros = obter_erros_anexos_ocorrencia([anexo_pdf, anexo_excel])
    assert erros == [erro_pdf]


def test_obter_erros_anexos_ocorrencia_nao_conta_arquivo_sem_campos(
    anexo_excel, erro_pdf
):
    assert obter_erros_anexos_ocorrencia([{}, anexo_excel]) == [erro_pdf]


def test_obter_erros_anexos_ocorrencia_exige_excel_com_dois_pdfs(
    anexo_pdf, erro_excel
):
    outro_pdf = {**anexo_pdf, "nome": "outras_ocorrencias.pdf"}

    erros = obter_erros_anexos_ocorrencia([anexo_pdf, outro_pdf])
    assert erros == [erro_excel]


def test_obter_erros_anexos_ocorrencia_exige_pdf_com_dois_arquivos_excel(
    anexo_excel, erro_pdf
):
    outro_excel = {**anexo_excel, "nome": "outras_ocorrencias.xls"}

    erros = obter_erros_anexos_ocorrencia([anexo_excel, outro_excel])
    assert erros == [erro_pdf]


def test_obter_erros_anexos_ocorrencia_limita_a_dois_arquivos(
    anexo_pdf, anexo_excel
):
    outro_pdf = {**anexo_pdf, "nome": "outras_ocorrencias.pdf"}

    erros = obter_erros_anexos_ocorrencia([anexo_pdf, anexo_excel, outro_pdf])
    assert erros == [
        {
            "periodo_escolar": "OCORRENCIAS",
            "erro": "Anexe somente um arquivo PDF e um arquivo Excel.",
        }
    ]


def test_obter_erros_anexos_ocorrencia_aceita_extensoes_maiusculas(
    anexo_pdf, anexo_excel
):
    anexo_pdf["nome"] = "ocorrencias.PDF"
    anexo_excel["nome"] = "ocorrencias.XLS"

    assert obter_erros_anexos_ocorrencia([anexo_pdf, anexo_excel]) == []


@pytest.mark.parametrize(
    "extensao, tipo",
    [
        ("xls", "application/vnd.ms-excel"),
        (
            "xlsx",
            (
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
        ),
        ("xlsm", "application/vnd.ms-excel.sheet.macroEnabled.12"),
    ],
)
def test_validar_anexos_ocorrencia_aceita_pdf_e_excel(
    extensao, tipo, anexo_pdf, anexo_excel
):
    anexo_excel["nome"] = f"ocorrencias.{extensao}"
    anexo_excel["base64"] = f"data:{tipo};base64,UGxhbmlsaGE="
    anexos_json = json.dumps([anexo_pdf, anexo_excel])

    assert validar_anexos_ocorrencia(anexos_json) is None


def test_validar_anexos_ocorrencia_retorna_as_duas_pendencias(
    erro_pdf, erro_excel
):
    with pytest.raises(serializers.ValidationError) as erro:
        validar_anexos_ocorrencia(None)

    assert erro.value.detail == [erro_pdf, erro_excel]


def test_validar_anexos_ocorrencia_retorna_erro_de_json_invalido():
    with pytest.raises(serializers.ValidationError) as erro:
        validar_anexos_ocorrencia("json invalido")

    assert erro.value.detail == {"anexos": "Formato inválido para os anexos."}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "eh_imr, encerrado, esperado",
    [
        (True, False, True),
        (True, True, False),
        (False, False, False),
        (False, True, False),
    ],
)
def test_escola_possui_imr_considera_apenas_contrato_ativo_com_imr(
    escola, eh_imr, encerrado, esperado
):
    edital = baker.make("Edital", eh_imr=eh_imr)
    contrato = baker.make("Contrato", edital=edital, encerrado=encerrado)
    contrato.lotes.add(escola.lote)

    assert escola_possui_imr(escola) is esperado


@pytest.mark.django_db
def test_escola_possui_imr_retorna_falso_sem_lote(escola):
    escola.lote = None

    assert escola_possui_imr(escola) is False


@pytest.mark.django_db
def test_escola_possui_imr_retorna_falso_sem_contratos(escola):
    assert escola_possui_imr(escola) is False


@pytest.mark.django_db
def test_escola_possui_imr_ignora_contrato_de_outro_lote(escola):
    outro_lote = baker.make("Lote")
    edital = baker.make("Edital", eh_imr=True)
    contrato = baker.make("Contrato", edital=edital, encerrado=False)
    contrato.lotes.add(outro_lote)

    assert escola_possui_imr(escola) is False
