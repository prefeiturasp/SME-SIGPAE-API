import datetime
import re
from unittest.mock import patch

import pytest
from django.template.loader import render_to_string
from freezegun import freeze_time
from model_bakery import baker

from src.dados_comuns.constants import (
    FORMATO_DATA_BRASILEIRO,
    TIPOS_ALIMENTACAO,
    TIPOS_UNIDADE_ESCOLAR,
    ContentTypesParaRequests,
)
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.medicao_inicial.models import CategoriaMedicao, GrupoMedicao
from src.medicao_inicial.utils import (
    build_tabela_escola_aberta,
    build_tabela_somatorio_body,
    get_nome_campo,
)
from src.pre_recebimento.documento_recebimento.api.serializers.serializers import (
    DocRecebimentoFichaDeRecebimentoSerializer,
)
from src.pre_recebimento.ficha_tecnica.api.helpers import (
    formata_cnpj_ficha_tecnica,
    formata_telefone_ficha_tecnica,
)
from src.pre_recebimento.ficha_tecnica.models import FichaTecnicaDoProduto
from src.pre_recebimento.tasks import gerar_relatorio_cronogramas_pdf_async
from src.produto.models import Fabricante, HomologacaoProduto, Marca, Produto
from src.recebimento.models import VeiculoFichaDeRecebimento
from src.relatorios.templatetags.index import formatar_observacoes
from src.relatorios.utils import extrair_texto_de_pdf
from src.terceirizada.models import Terceirizada

from ..relatorios import (
    cabecalho_reclamacao_produto,
    formata_informacoes_ficha_tecnica,
    get_pdf_cronograma,
    get_pdf_ficha_recebimento,
    get_pdf_ficha_tecnica,
    get_pdf_relatorio_solicitacao_alteracao_cronograma,
    get_total_por_periodo,
    obter_justificativa_dieta,
    obter_relatorio_da_unidade,
    relatorio_dieta_especial_protocolo,
    relatorio_reclamacao_produtos,
    relatorio_solicitacao_medicao_por_escola,
    relatorio_solicitacao_medicao_por_escola_cemei_recreio_nas_ferias,
    relatorio_solicitacao_medicao_por_escola_recreio_nas_ferias,
    relatorio_suspensao_de_alimentacao,
)

pytestmark = pytest.mark.django_db


def _contem_trecho(texto: str, trecho: str) -> bool:
    """Verifica se o trecho está no texto ignorando espaços.

    A partir do pypdf 6.20 o extrator pode não inserir espaço entre trechos
    que estão lado a lado no PDF (ex.: "ArmazémCentral").
    """
    return trecho.replace(" ", "") in texto.replace(" ", "")


def _criar_log_atualizacao_protocolo(solicitacao, usuario, data):
    log = baker.make(
        LogSolicitacoesUsuario,
        status_evento=LogSolicitacoesUsuario.CODAE_ATUALIZOU_PROTOCOLO,
        uuid_original=solicitacao.uuid,
        usuario=usuario,
    )
    log.criado_em = data
    log.save()
    return log


@pytest.fixture
def usuario_atualizacao_protocolo():
    return baker.make("Usuario", email="nutri.protocolo@teste.com", is_superuser=True)


def test_relatorio_dieta_especial_protocolo(solicitacao_dieta_especial_autorizada):
    html_string = relatorio_dieta_especial_protocolo(
        None, solicitacao_dieta_especial_autorizada
    )

    assert ("Orientações Gerais" in html_string) is True
    assert (
        solicitacao_dieta_especial_autorizada.orientacoes_gerais in html_string
    ) is True
    assert "PROTOCOLO PADRÃO DE DIETA ESPECIAL" in html_string
    assert "Dieta cancelada em" not in html_string
    assert "Justificativa" not in html_string
    assert "1. Orientações Gerais" in html_string
    assert "2. Relação de Alimentos para Substituição" in html_string
    assert (
        "3. Termo de Ciência do Responsável e Autorização de Uso de Imagem"
        in html_string
    )
    assert "Lei Geral de Proteção de Dados Pessoais (Lei nº 13.709/2018)" in html_string
    assert "Data da autorização da Dieta" in html_string
    assert "Data da última atualização" not in html_string


def test_relatorio_dieta_especial_protocolo_com_data_da_ultima_atualizacao(
    solicitacao_dieta_especial_autorizada, usuario_atualizacao_protocolo
):
    _criar_log_atualizacao_protocolo(
        solicitacao_dieta_especial_autorizada,
        usuario_atualizacao_protocolo,
        datetime.date(2026, 5, 15),
    )
    _criar_log_atualizacao_protocolo(
        solicitacao_dieta_especial_autorizada,
        usuario_atualizacao_protocolo,
        datetime.date(2026, 11, 20),
    )

    html_string = relatorio_dieta_especial_protocolo(
        None, solicitacao_dieta_especial_autorizada
    )

    assert "Data da última atualização" in html_string
    assert "20/11/2026" in html_string
    assert "15/05/2026" not in html_string
    assert html_string.index("Data da autorização da Dieta") < html_string.index(
        "Data da última atualização"
    )
    assert html_string.index("Data da última atualização") < html_string.index(
        "20/11/2026"
    )


def test_relatorio_suspensao_de_alimentacao(grupo_suspensao_alimentacao):
    pdf_response = relatorio_suspensao_de_alimentacao(None, grupo_suspensao_alimentacao)

    assert pdf_response.status_code == 200
    assert pdf_response.headers["Content-Type"] == ContentTypesParaRequests.PDF.value
    assert (
        pdf_response.headers["Content-Disposition"]
        == f'filename="solicitacao_suspensao_{grupo_suspensao_alimentacao.id_externo}.pdf"'
    )

    texto = extrair_texto_de_pdf(pdf_response.content)

    assert grupo_suspensao_alimentacao.escola.nome in texto
    assert f"Observações: {grupo_suspensao_alimentacao.observacao}" in texto
    # r"Justi.*cativa": '.*' significa qualquer sequência de caracteres, incluindo quebras de linha
    assert not re.search(r"Justi.*cativa", texto)
    assert "Histórico de cancelamento" not in texto

    for (
        sustentacao_alimentacao
    ) in grupo_suspensao_alimentacao.suspensoes_alimentacao.all():
        assert sustentacao_alimentacao.data.strftime(FORMATO_DATA_BRASILEIRO) in texto
        assert sustentacao_alimentacao.motivo.nome in texto
        assert sustentacao_alimentacao.cancelado_justificativa == ""


def test_relatorio_suspensao_de_alimentacao_parcialmente_cancelado(
    grupo_suspensao_alimentacao_cancelamento_parcial,
):
    pdf_response = relatorio_suspensao_de_alimentacao(
        None, grupo_suspensao_alimentacao_cancelamento_parcial
    )

    assert pdf_response.status_code == 200
    assert pdf_response.headers["Content-Type"] == ContentTypesParaRequests.PDF.value
    assert (
        pdf_response.headers["Content-Disposition"]
        == f'filename="solicitacao_suspensao_{grupo_suspensao_alimentacao_cancelamento_parcial.id_externo}.pdf"'
    )
    texto = extrair_texto_de_pdf(pdf_response.content)

    assert grupo_suspensao_alimentacao_cancelamento_parcial.escola.nome in texto
    assert (
        f"Observações: {grupo_suspensao_alimentacao_cancelamento_parcial.observacao}"
        in texto
    )
    # r"Justi.*cativa": '.*' significa qualquer sequência de caracteres, incluindo quebras de linha
    assert re.search(r"Justi.*cativa", texto)
    assert "Histórico de cancelamento" in texto

    for (
        sustentacao_alimentacao
    ) in grupo_suspensao_alimentacao_cancelamento_parcial.suspensoes_alimentacao.all():
        assert sustentacao_alimentacao.data.strftime(FORMATO_DATA_BRASILEIRO) in texto
        assert sustentacao_alimentacao.motivo.nome in texto
        if sustentacao_alimentacao.cancelado:
            assert sustentacao_alimentacao.cancelado_justificativa in texto
            assert texto.count(sustentacao_alimentacao.cancelado_justificativa) == 2


def test_relatorio_suspensao_de_alimentacao_totalmente_cancelado(
    grupo_suspensao_alimentacao_cancelamento_total,
):
    pdf_response = relatorio_suspensao_de_alimentacao(
        None, grupo_suspensao_alimentacao_cancelamento_total
    )

    assert pdf_response.status_code == 200
    assert pdf_response.headers["Content-Type"] == ContentTypesParaRequests.PDF.value
    assert (
        pdf_response.headers["Content-Disposition"]
        == f'filename="solicitacao_suspensao_{grupo_suspensao_alimentacao_cancelamento_total.id_externo}.pdf"'
    )

    texto = extrair_texto_de_pdf(pdf_response.content)

    assert grupo_suspensao_alimentacao_cancelamento_total.escola.nome in texto
    assert (
        f"Observações: {grupo_suspensao_alimentacao_cancelamento_total.observacao}"
        in texto
    )
    # r"Justi.*cativa": '.*' significa qualquer sequência de caracteres, incluindo quebras de linha
    assert re.search(r"Justi.*cativa", texto)
    assert "Histórico de cancelamento" in texto

    for (
        sustentacao_alimentacao
    ) in grupo_suspensao_alimentacao_cancelamento_total.suspensoes_alimentacao.all():
        assert sustentacao_alimentacao.data.strftime(FORMATO_DATA_BRASILEIRO) in texto
        assert sustentacao_alimentacao.motivo.nome in texto
        assert sustentacao_alimentacao.cancelado_justificativa in texto
        assert texto.count(sustentacao_alimentacao.cancelado_justificativa) == 2


def test_relatorio_dieta_especial_protocolo_cancelada(
    solicitacao_dieta_especial_cancelada,
):
    html_string = relatorio_dieta_especial_protocolo(
        None, solicitacao_dieta_especial_cancelada
    )
    assert ("Orientações Gerais" in html_string) is True
    assert (
        solicitacao_dieta_especial_cancelada.orientacoes_gerais in html_string
    ) is True

    assert "PROTOCOLO PADRÃO DE DIETA ESPECIAL" in html_string
    assert "Dieta cancelada em" in html_string
    assert "Justificativa" in html_string
    assert "1. Orientações Gerais" in html_string
    assert "2. Relação de Alimentos para Substituição" in html_string
    assert (
        "3. Termo de Ciência do Responsável e Autorização de Uso de Imagem"
        in html_string
    )
    assert "Lei Geral de Proteção de Dados Pessoais (Lei nº 13.709/2018)" in html_string


def test_get_total_por_periodo_unico_periodo():
    tabelas = [
        {
            "periodos": [GrupoMedicao.INFANTIL_INTEGRAL],
            "nomes_campos": [
                "matriculados",
                "frequencia",
                "lanche",
                "lanche_4h",
                "refeicao",
                "repeticao_refeicao",
                "total_refeicoes_pagamento",
                "sobremesa",
                "repeticao_sobremesa",
                "total_sobremesas_pagamento",
            ],
            "len_periodos": [10],
            "valores_campos": [
                [
                    "Total",
                    "-",
                    "-",
                    40,
                    50,
                    60,
                    70,
                    80,
                    90,
                    100,
                    110,
                ]
            ],
        }
    ]
    total_refeicao = get_total_por_periodo(tabelas, "total_refeicoes_pagamento")
    assert total_refeicao == {GrupoMedicao.INFANTIL_INTEGRAL: 80}

    total_sobremesa = get_total_por_periodo(tabelas, "total_sobremesas_pagamento")
    assert total_sobremesa == {GrupoMedicao.INFANTIL_INTEGRAL: 110}


def test_get_total_por_periodo_multiplos_periodos():
    tabelas = [
        {
            "periodos": ["PARCIAL", GrupoMedicao.INFANTIL_INTEGRAL],
            "nomes_campos": [
                "matriculados",
                "frequencia",
                "lanche",
                "lanche_4h",
                "refeicao",
                "repeticao_refeicao",
                "total_refeicoes_pagamento",
                "sobremesa",
                "repeticao_sobremesa",
                "total_sobremesas_pagamento",
            ],
            "len_periodos": [5, 10],
            "valores_campos": [
                [
                    "Total",
                    "-",
                    "10",
                    "-",
                    "20",
                    30,
                    "-",
                    "-",
                    40,
                    50,
                    60,
                    70,
                    80,
                    90,
                    100,
                    110,
                ]
            ],
        }
    ]
    total_refeicao = get_total_por_periodo(tabelas, "total_refeicoes_pagamento", True)
    assert total_refeicao == {GrupoMedicao.INFANTIL_INTEGRAL: 80}

    total_sobremesa = get_total_por_periodo(tabelas, "total_sobremesas_pagamento", True)
    assert total_sobremesa == {GrupoMedicao.INFANTIL_INTEGRAL: 110}


def test_relatorio_dieta_especial_protocolo_alteracao_ue(
    solicitacao_dieta_especial_autorizada_alteracao_ue,
):
    html_string = relatorio_dieta_especial_protocolo(
        None, solicitacao_dieta_especial_autorizada_alteracao_ue
    )
    assert "PROTOCOLO PADRÃO DE DIETA ESPECIAL" in html_string
    assert (
        solicitacao_dieta_especial_autorizada_alteracao_ue.escola_destino.nome
        in html_string
    )
    assert (
        solicitacao_dieta_especial_autorizada_alteracao_ue.rastro_escola.nome
        not in html_string
    )
    assert "Alteração de UE - <b>Recreio nas Férias</b>" in html_string
    assert solicitacao_dieta_especial_autorizada_alteracao_ue.aluno.nome in html_string
    assert "Orientações Gerais" in html_string
    assert "Relação de Alimentos para Substituição" in html_string
    assert "Dieta cancelada em" not in html_string
    assert "Justificativa" not in html_string
    assert "1. Orientações Gerais" in html_string
    assert "2. Relação de Alimentos para Substituição" in html_string
    assert "3. Termo de Ciência do Responsável" in html_string
    assert "e Autorização de Uso de Imagem" not in html_string
    assert (
        "Lei Geral de Proteção de Dados Pessoais (Lei nº 13.709/2018)"
        not in html_string
    )


def test_relatorio_dieta_especial_protocolo_inativa(
    solicitacao_dieta_especial_inativa,
):
    html_string = relatorio_dieta_especial_protocolo(
        None, solicitacao_dieta_especial_inativa
    )
    assert ("Orientações Gerais" in html_string) is True
    assert (
        solicitacao_dieta_especial_inativa.orientacoes_gerais in html_string
    ) is True

    assert "PROTOCOLO PADRÃO DE DIETA ESPECIAL" in html_string
    assert "Dieta Inativada em" in html_string
    assert (
        "Justificativa: Autorização de novo protocolo de dieta especial" in html_string
    )
    assert "Dieta cancelada em" not in html_string
    assert "1. Orientações Gerais" in html_string
    assert "2. Relação de Alimentos para Substituição" in html_string
    assert (
        "3. Termo de Ciência do Responsável e Autorização de Uso de Imagem"
        in html_string
    )
    assert "Lei Geral de Proteção de Dados Pessoais (Lei nº 13.709/2018)" in html_string


def test_obter_justificativa_dieta_dieta_autorizada(
    solicitacao_dieta_especial_autorizada,
):
    justificativa = obter_justificativa_dieta(solicitacao_dieta_especial_autorizada)
    assert justificativa is None


def test_obter_justificativa_dieta_cancelada(
    solicitacao_dieta_especial_cancelada,
):
    log_recente = solicitacao_dieta_especial_cancelada.logs.last()
    justificativa = obter_justificativa_dieta(solicitacao_dieta_especial_cancelada)
    assert (
        justificativa
        == f"Dieta cancelada em: {log_recente.criado_em.strftime(FORMATO_DATA_BRASILEIRO)} | Justificativa: Escola cancelou"
    )


def test_obter_justificativa_dieta_dieta_inativa_sem_log_inativacao(
    solicitacao_dieta_especial_inativa,
):
    justificativa = obter_justificativa_dieta(solicitacao_dieta_especial_inativa)
    assert (
        justificativa
        == "Dieta Inativada em: 26/01/2026 | Justificativa: Autorização de novo protocolo de dieta especial"
    )


def test_obter_justificativa_dieta_dieta_inativa_com_log_inativacao(
    solicitacao_dieta_especial_inativa_com_log,
):
    justificativa = obter_justificativa_dieta(
        solicitacao_dieta_especial_inativa_com_log
    )
    assert (
        justificativa
        == "Dieta Inativada em: 01/02/2026 | Justificativa: Autorização de novo protocolo de dieta especial"
    )


def test_get_pdf_ficha_tecnica(ficha_tecnica):

    response = get_pdf_ficha_tecnica(None, ficha_tecnica)
    nome_pdf = f"ficha_tecnica_{ficha_tecnica.numero}.pdf"
    texto = extrair_texto_de_pdf(response.content)

    assert response["Content-Type"] == ContentTypesParaRequests.PDF.value
    assert f'filename="{nome_pdf}"' in response["Content-Disposition"]

    assert ficha_tecnica.numero in texto
    assert ficha_tecnica.produto.nome in texto
    assert ficha_tecnica.marca.nome in texto

    assert ficha_tecnica.empresa.nome_fantasia in texto
    assert ficha_tecnica.empresa.razao_social in texto

    assert formata_cnpj_ficha_tecnica(ficha_tecnica.empresa.cnpj) in texto
    assert ficha_tecnica.empresa.endereco in texto

    assert "FABRICANTE E/OU ENVASADOR/DISTRIBUIDOR" in texto
    assert ficha_tecnica.fabricante.fabricante.nome in texto
    assert ficha_tecnica.fabricante.endereco in texto
    assert formata_cnpj_ficha_tecnica(ficha_tecnica.fabricante.cnpj) in texto

    assert formata_telefone_ficha_tecnica(ficha_tecnica.fabricante.telefone) in texto
    assert ficha_tecnica.fabricante.email in texto

    assert ficha_tecnica.envasador_distribuidor.fabricante.nome in texto
    assert ficha_tecnica.envasador_distribuidor.endereco in texto
    assert (
        formata_cnpj_ficha_tecnica(ficha_tecnica.envasador_distribuidor.cnpj) in texto
    )
    assert (
        formata_telefone_ficha_tecnica(ficha_tecnica.envasador_distribuidor.telefone)
        in texto
    )
    assert ficha_tecnica.envasador_distribuidor.email in texto

    assert "O Produto é agroecológico?" not in texto
    assert (
        "Informações de Armazenamento que deverão constar na Embalagem Primária"
        in texto
    )
    assert (
        "Informações de Armazenamento que deverão constar na Embalagem Secundária"
        in texto
    )


def test_formata_informacoes_ficha_tecnica(ficha_tecnica):
    cnpj, telefone = formata_informacoes_ficha_tecnica(ficha_tecnica.empresa)
    assert cnpj == formata_cnpj_ficha_tecnica(ficha_tecnica.empresa.cnpj)
    assert telefone == formata_telefone_ficha_tecnica(
        ficha_tecnica.empresa.responsavel_telefone
    )


def test_formata_informacoes_ficha_tecnica_retorna_none():
    cnpj, telefone = formata_informacoes_ficha_tecnica(None)
    assert cnpj is None
    assert telefone is None


def test_get_pdf_ficha_tecnica_sem_envasador(ficha_tecnica_sem_envasador):

    response = get_pdf_ficha_tecnica(None, ficha_tecnica_sem_envasador)
    nome_pdf = f"ficha_tecnica_{ficha_tecnica_sem_envasador.numero}.pdf"
    texto = extrair_texto_de_pdf(response.content)

    assert response["Content-Type"] == ContentTypesParaRequests.PDF.value
    assert f'filename="{nome_pdf}"' in response["Content-Disposition"]

    assert "Envasador/Distribuidor" not in texto


def test_get_pdf_ficha_tecnica_flv_ponto_a_ponto_sem_fabricante(
    ficha_tecnica_flv_ponto_a_ponto_sem_fabricante,
):
    response = get_pdf_ficha_tecnica(
        None, ficha_tecnica_flv_ponto_a_ponto_sem_fabricante
    )
    texto = extrair_texto_de_pdf(response.content)

    assert response["Content-Type"] == ContentTypesParaRequests.PDF.value
    assert "FABRICANTE E/OU ENVASADOR/DISTRIBUIDOR" not in texto
    assert "Nº do Registro do Rótulo" not in texto
    assert "DETALHES DO PRODUTO" in texto


def test_get_pdf_ficha_tecnica_flv_ponto_a_ponto_com_fabricante(
    ficha_tecnica_flv_ponto_a_ponto_com_fabricante,
):
    ficha = ficha_tecnica_flv_ponto_a_ponto_com_fabricante

    response = get_pdf_ficha_tecnica(None, ficha)
    texto = extrair_texto_de_pdf(response.content)

    assert response["Content-Type"] == ContentTypesParaRequests.PDF.value
    assert "FABRICANTE E/OU ENVASADOR/DISTRIBUIDOR" in texto
    assert ficha.fabricante.fabricante.nome in texto
    assert "Nº do Registro do Rótulo" in texto
    assert "987654" in texto


@freeze_time("2024-12-27")
def test_relatorio_reclamacao_produtos(
    mock_produtos_relatorio_reclamacao, mock_filtros_relatorio_reclamacao
):
    relatorio = relatorio_reclamacao_produtos(
        produtos=mock_produtos_relatorio_reclamacao,
        quantidade_reclamacoes=1,
        filtros=mock_filtros_relatorio_reclamacao,
    )
    texto = extrair_texto_de_pdf(relatorio)
    assert "RELATÓRIO DE ACOMPANHAMENTO DE RECLAMAÇÕES DE PRODUTOS" in texto
    assert "Total de Reclamações de Produtos: 1" in texto
    assert "Período: 01/01/2022 até 19/08/2025" in texto
    assert "Data de extração do relatório: 27/12/2024" in texto
    assert "Para os editais:" in texto
    assert texto.count("Edital de Pregão 001") == 2
    assert texto.count("Edital de Pregão 002") == 1
    assert texto.count("Edital de Pregão 003") == 1
    assert texto.count("Edital de Pregão 004") == 2
    assert "IP - 3567-3, LPSD - 1235-8" in texto
    assert "Reclamação #93C77" in texto
    assert "Status Reclamação: CODAE recusou" in texto
    assert "DRE/LOTE: IP - 3567-3" in texto
    assert "Empresa: ALIMENTAR GESTÃO DE SERVIÇOS" in texto
    assert "RF e Nome do Reclamante: 8115257 - SUPER USUARIO ESCOLA EMEF" in texto
    assert (
        "Cód EOL e Nome da Escola: 017981 - EMEF PERICLES EUGENIO DA SILVA RAMOS"
        in texto
    )
    assert " Data da reclamação: 15/07/2022" in texto
    assert "Justificativa da reclamação:" in texto
    assert "produto vencido" in texto
    assert "Data avaliação CODAE: 05/08/2022" in texto
    assert "Justificativa avaliação CODAE:" in texto
    assert "deu certooo" in texto


@freeze_time("2024-12-27")
def test_relatorio_reclamacao_produtos_sem_dre_lote_selecionadas(
    mock_produtos_relatorio_reclamacao, mock_filtros_relatorio_reclamacao
):
    mock_filtros_relatorio_reclamacao.pop("lotes")
    relatorio = relatorio_reclamacao_produtos(
        produtos=mock_produtos_relatorio_reclamacao,
        quantidade_reclamacoes=1,
        filtros=mock_filtros_relatorio_reclamacao,
    )
    texto = extrair_texto_de_pdf(relatorio)
    assert "RELATÓRIO DE ACOMPANHAMENTO DE RECLAMAÇÕES DE PRODUTOS" in texto
    assert "Total de Reclamações de Produtos: 1" in texto
    assert "Período: 01/01/2022 até 19/08/2025" in texto
    assert "Data de extração do relatório: 27/12/2024" in texto
    assert "Para os editais:" in texto
    assert texto.count("Edital de Pregão 001") == 2
    assert texto.count("Edital de Pregão 002") == 1
    assert texto.count("Edital de Pregão 003") == 1
    assert texto.count("Edital de Pregão 004") == 2
    assert "IP - 3567-3, LPSD - 1235-8" not in texto
    assert "Reclamação #93C77" in texto
    assert "Status Reclamação: CODAE recusou" in texto
    assert "DRE/LOTE: IP - 3567-3" in texto
    assert "Empresa: ALIMENTAR GESTÃO DE SERVIÇOS" in texto
    assert "RF e Nome do Reclamante: 8115257 - SUPER USUARIO ESCOLA EMEF" in texto
    assert (
        "Cód EOL e Nome da Escola: 017981 - EMEF PERICLES EUGENIO DA SILVA RAMOS"
        in texto
    )
    assert " Data da reclamação: 15/07/2022" in texto
    assert "Justificativa da reclamação:" in texto
    assert "produto vencido" in texto
    assert "Data avaliação CODAE: 05/08/2022" in texto
    assert "Justificativa avaliação CODAE:" in texto
    assert "deu certooo" in texto


@freeze_time("2024-12-27")
def test_relatorio_reclamacao_produtos_sem_data_selecionadas(
    mock_produtos_relatorio_reclamacao, mock_filtros_relatorio_reclamacao
):
    mock_filtros_relatorio_reclamacao.pop("data_inicial_reclamacao")
    mock_filtros_relatorio_reclamacao.pop("data_final_reclamacao")
    relatorio = relatorio_reclamacao_produtos(
        produtos=mock_produtos_relatorio_reclamacao,
        quantidade_reclamacoes=1,
        filtros=mock_filtros_relatorio_reclamacao,
    )
    texto = extrair_texto_de_pdf(relatorio)
    assert "RELATÓRIO DE ACOMPANHAMENTO DE RECLAMAÇÕES DE PRODUTOS" in texto
    assert "Total de Reclamações de Produtos: 1" in texto
    assert "Período: 01/01/2022 até 19/08/2025" not in texto
    assert "Data de extração do relatório: 27/12/2024" in texto
    assert "Para os editais:" in texto
    assert texto.count("Edital de Pregão 001") == 2
    assert texto.count("Edital de Pregão 002") == 1
    assert texto.count("Edital de Pregão 003") == 1
    assert texto.count("Edital de Pregão 004") == 2
    assert "IP - 3567-3, LPSD - 1235-8" in texto
    assert "Reclamação #93C77" in texto
    assert "Status Reclamação: CODAE recusou" in texto
    assert "DRE/LOTE: IP - 3567-3" in texto
    assert "Empresa: ALIMENTAR GESTÃO DE SERVIÇOS" in texto
    assert "RF e Nome do Reclamante: 8115257 - SUPER USUARIO ESCOLA EMEF" in texto
    assert (
        "Cód EOL e Nome da Escola: 017981 - EMEF PERICLES EUGENIO DA SILVA RAMOS"
        in texto
    )
    assert " Data da reclamação: 15/07/2022" in texto
    assert "Justificativa da reclamação:" in texto
    assert "produto vencido" in texto
    assert "Data avaliação CODAE: 05/08/2022" in texto
    assert "Justificativa avaliação CODAE:" in texto
    assert "deu certooo" in texto


@freeze_time("2024-12-27")
def test_cabecalho_reclamacao_produto(mock_filtros_relatorio_reclamacao):
    cabecalho = cabecalho_reclamacao_produto(mock_filtros_relatorio_reclamacao)
    assert isinstance(cabecalho, dict)
    assert cabecalho == {
        "data_extracao": "27/12/2024",
        "editais": "Edital de Pregão 001, Edital de Pregão 002, Edital de Pregão 003, Edital de Pregão 004",
        "lotes": "IP - 3567-3, LPSD - 1235-8",
        "periodo": "01/01/2022 até 19/08/2025",
    }


@freeze_time("2024-12-27")
def test_cabecalho_reclamacao_produto_sem_dre_lote(mock_filtros_relatorio_reclamacao):
    mock_filtros_relatorio_reclamacao.pop("lotes")
    cabecalho = cabecalho_reclamacao_produto(mock_filtros_relatorio_reclamacao)
    assert isinstance(cabecalho, dict)
    assert cabecalho == {
        "data_extracao": "27/12/2024",
        "editais": "Edital de Pregão 001, Edital de Pregão 002, Edital de Pregão 003, Edital de Pregão 004",
        "periodo": "01/01/2022 até 19/08/2025",
    }


@freeze_time("2024-12-27")
def test_cabecalho_reclamacao_produto_sem_data(mock_filtros_relatorio_reclamacao):
    mock_filtros_relatorio_reclamacao.pop("data_inicial_reclamacao")
    mock_filtros_relatorio_reclamacao.pop("data_final_reclamacao")
    cabecalho = cabecalho_reclamacao_produto(mock_filtros_relatorio_reclamacao)
    assert isinstance(cabecalho, dict)
    assert cabecalho == {
        "data_extracao": "27/12/2024",
        "editais": "Edital de Pregão 001, Edital de Pregão 002, Edital de Pregão 003, Edital de Pregão 004",
        "lotes": "IP - 3567-3, LPSD - 1235-8",
    }


@freeze_time("2024-12-27")
def test_cabecalho_reclamacao_produto_sem_data_final(mock_filtros_relatorio_reclamacao):
    mock_filtros_relatorio_reclamacao.pop("data_final_reclamacao")
    cabecalho = cabecalho_reclamacao_produto(mock_filtros_relatorio_reclamacao)
    assert isinstance(cabecalho, dict)
    assert cabecalho == {
        "data_extracao": "27/12/2024",
        "editais": "Edital de Pregão 001, Edital de Pregão 002, Edital de Pregão 003, Edital de Pregão 004",
        "lotes": "IP - 3567-3, LPSD - 1235-8",
        "periodo": "A partir de 01/01/2022",
    }


@freeze_time("2024-12-27")
def test_cabecalho_reclamacao_produto_sem_data_inicial(
    mock_filtros_relatorio_reclamacao,
):
    mock_filtros_relatorio_reclamacao.pop("data_inicial_reclamacao")
    cabecalho = cabecalho_reclamacao_produto(mock_filtros_relatorio_reclamacao)
    assert isinstance(cabecalho, dict)
    assert cabecalho == {
        "data_extracao": "27/12/2024",
        "editais": "Edital de Pregão 001, Edital de Pregão 002, Edital de Pregão 003, Edital de Pregão 004",
        "lotes": "IP - 3567-3, LPSD - 1235-8",
        "periodo": "Até 19/08/2025",
    }


def test_template_relatorio_ficha_recebimento_exibe_numero_chamada_publica_quando_ata_nao_existe(
    ficha_recebimento_com_ocorrencia,
):
    ficha = ficha_recebimento_com_ocorrencia
    contrato = ficha.etapa.cronograma.contrato
    contrato.ata = ""
    contrato.numero_chamada_publica = "CHAMADA PUBLICA 123/2026"
    contrato.save(update_fields=["ata", "numero_chamada_publica"])

    documentos_serializer = DocRecebimentoFichaDeRecebimentoSerializer(
        ficha.documentos_recebimento.all(),
        many=True,
        context={"ficha_recebimento": ficha},
    )

    html = render_to_string(
        "recebimento/relatorio_ficha_recebimento.html",
        {
            "ficha": ficha,
            "etapa": ficha.etapa,
            "cronograma": ficha.etapa.cronograma,
            "reposicao_cronograma": ficha.reposicao_cronograma,
            "ficha_tecnica": ficha.etapa.cronograma.ficha_tecnica,
            "documentos": documentos_serializer.data,
            "veiculos": ficha.veiculos.all(),
            "questoes_primarias": ficha.questaoficharecebimento_set.filter(
                tipo_questao="PRIMARIA"
            ),
            "questoes_secundarias": ficha.questaoficharecebimento_set.filter(
                tipo_questao="SECUNDARIA"
            ),
            "ocorrencias": ficha.ocorrencias.all(),
            "arquivos": ", ".join(
                [str(objeto.nome) for objeto in ficha.arquivos.all() if objeto.nome]
            ),
            "assinatura": ficha.logs.last(),
        },
    )

    assert contrato.numero_chamada_publica in html


def test_relatorio_ficha_recebimento(
    ficha_recebimento_com_ocorrencia,
    ficha_recebimento_reposicao,
    ficha_recebimento_carta_credito,
):
    pdf_response = get_pdf_ficha_recebimento(None, ficha_recebimento_com_ocorrencia)

    assert pdf_response.status_code == 200
    assert pdf_response.headers["Content-Type"] == ContentTypesParaRequests.PDF.value

    texto = extrair_texto_de_pdf(pdf_response.content)

    assert (
        ficha_recebimento_com_ocorrencia.etapa.cronograma.ficha_tecnica.produto.nome
        in texto
    )
    assert ficha_recebimento_com_ocorrencia.observacao in texto
    assert (
        ficha_recebimento_com_ocorrencia.data_entrega.strftime(FORMATO_DATA_BRASILEIRO)
        in texto
    )
    assert "HOUVE OCORRÊNCIA(S) NO RECEBIMENTO: SIM" in texto
    assert "Faltaram 5 unidades do produto" in texto

    assert "Qtde Recebida" in texto
    assert "10,00 kg" in texto

    assert "Quantidade da Nota Fiscal" in texto
    assert "2.000,00 kg" in texto

    assert "Quantidade Recebida" in texto
    assert "1.000,00 kg" in texto

    assert "Embalagens da Nota Fiscal" in texto
    assert "3.000" in texto

    assert "Embalagens Recebidas" in texto
    assert "1.500" in texto

    assert (
        ficha_recebimento_com_ocorrencia.etapa.cronograma.unidade_medida.abreviacao
        in texto
    )

    # Teste para Ficha de Recebimento de Reposição
    pdf_response_reposicao = get_pdf_ficha_recebimento(
        None, ficha_recebimento_reposicao
    )

    assert pdf_response_reposicao.status_code == 200
    assert (
        pdf_response_reposicao.headers["Content-Type"]
        == ContentTypesParaRequests.PDF.value
    )

    texto_reposicao = extrair_texto_de_pdf(pdf_response_reposicao.content)

    assert "REPOSIÇÃO / PAGAMENTO DE NOTIFICAÇÃO" in texto_reposicao
    assert (
        "Referente a ocorrência registrada nesta etapa, o Fornecedor optou por: REPOR OS PRODUTOS"
        in texto_reposicao
    )
    assert (
        ficha_recebimento_reposicao.data_entrega.strftime(FORMATO_DATA_BRASILEIRO)
        in texto_reposicao
    )

    # Teste para caso de Carta de Crédito
    pdf_response_carta_credito = get_pdf_ficha_recebimento(
        None, ficha_recebimento_carta_credito
    )

    assert pdf_response_carta_credito.status_code == 200
    assert (
        pdf_response_carta_credito.headers["Content-Type"]
        == ContentTypesParaRequests.PDF.value
    )

    texto_carta_credito = extrair_texto_de_pdf(pdf_response_carta_credito.content)

    assert "FAZER UMA CARTA DE CRÉDITO DO VALOR PAGO" in texto_carta_credito
    assert (
        ficha_recebimento_carta_credito.data_entrega.strftime(FORMATO_DATA_BRASILEIRO)
        in texto_carta_credito
    )


def test_relatorio_cronograma_entrega(cronograma):
    pdf_response_cronograma = get_pdf_cronograma(None, cronograma)

    assert pdf_response_cronograma.status_code == 200
    assert (
        pdf_response_cronograma.headers["Content-Type"]
        == ContentTypesParaRequests.PDF.value
    )

    texto_pdf = extrair_texto_de_pdf(pdf_response_cronograma.content)

    nome_produto = re.sub(r"\s+", "", cronograma.ficha_tecnica.produto.nome)
    texto_pdf_sem_espacos = re.sub(r"\s+", "", texto_pdf)

    assert nome_produto in texto_pdf_sem_espacos
    assert cronograma.ficha_tecnica.marca.nome in texto_pdf
    assert cronograma.numero in texto_pdf
    assert cronograma.contrato.numero in texto_pdf

    assert cronograma.unidade_medida.abreviacao in texto_pdf

    assert "Produto:" in texto_pdf
    assert "LEVE LEITE - PLL" in texto_pdf
    assert "Marca:" in texto_pdf
    assert "Quantidade Total Programada:" in texto_pdf

    # CNPJ formatado
    cnpj_regex = r"[A-Z0-9]{2}\.[A-Z0-9]{3}\.[A-Z0-9]{3}/[A-Z0-9]{4}-\d{2}"
    assert re.search(cnpj_regex, texto_pdf), "CNPJ deve estar formatado corretamente"

    etapas = cronograma.etapas.all()
    if etapas.exists():
        for etapa in etapas:
            if etapa.numero_empenho:
                assert etapa.numero_empenho in texto_pdf


def test_relatorio_cronograma_lista_com_leve_leite(cronograma, usuario):
    cronograma.ficha_tecnica.programa = FichaTecnicaDoProduto.LEVE_LEITE
    cronograma.ficha_tecnica.save()

    pdf_content = gerar_relatorio_cronogramas_pdf_async(
        usuario.username, [cronograma.id], {}
    )
    texto_pdf = extrair_texto_de_pdf(pdf_content)

    assert "LEVE LEITE - PLL" in texto_pdf


def test_relatorio_cronograma_lista_sem_leve_leite(cronograma, usuario):
    cronograma.ficha_tecnica.programa = FichaTecnicaDoProduto.ALIMENTACAO_ESCOLAR
    cronograma.ficha_tecnica.save()

    pdf_content = gerar_relatorio_cronogramas_pdf_async(
        usuario.username, [cronograma.id], {}
    )
    texto_pdf = extrair_texto_de_pdf(pdf_content)

    assert "LEVE LEITE - PLL" not in texto_pdf

    if cronograma.armazem and cronograma.armazem.nome_fantasia:
        nome_armazem = cronograma.armazem.nome_fantasia
        assert _contem_trecho(texto_pdf, nome_armazem) or _contem_trecho(
            texto_pdf, nome_armazem.upper()
        )


def test_relatorio_cronograma_pdf_modalidade_nao_informada(cronograma, usuario):
    pdf_content = gerar_relatorio_cronogramas_pdf_async(
        usuario.username, [cronograma.id], {}
    )
    texto_pdf = extrair_texto_de_pdf(pdf_content)

    assert _contem_trecho(texto_pdf, "Não Informado")


def test_relatorio_cronograma_pdf_modalidade_pregao_eletronico(cronograma, usuario):
    modalidade = baker.make("terceirizada.Modalidade", nome="Pregão Eletrônico")
    cronograma.contrato.modalidade = modalidade
    cronograma.contrato.save()

    pdf_content = gerar_relatorio_cronogramas_pdf_async(
        usuario.username, [cronograma.id], {}
    )
    texto_pdf = extrair_texto_de_pdf(pdf_content)

    assert _contem_trecho(texto_pdf, "Pregão Eletrônico")


def test_obter_relatorio_da_unidade_emef():
    with patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEF",
        {TIPOS_UNIDADE_ESCOLAR.EMEF.value, TIPOS_UNIDADE_ESCOLAR.EMEFM.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEI",
        {TIPOS_UNIDADE_ESCOLAR.EMEI.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEI",
        {TIPOS_UNIDADE_ESCOLAR.CEI.value, TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value},
    ), patch(
        "src.relatorios.relatorios.relatorio_solicitacao_medicao_por_escola"
    ) as mock_modulo_emef:

        tipos_unidade = [TIPOS_UNIDADE_ESCOLAR.EMEF.value]
        resultado = obter_relatorio_da_unidade(tipos_unidade)

        assert resultado == mock_modulo_emef


def test_obter_relatorio_da_unidade_emei():
    with patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEF",
        {TIPOS_UNIDADE_ESCOLAR.EMEF.value, TIPOS_UNIDADE_ESCOLAR.EMEFM.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEI",
        {TIPOS_UNIDADE_ESCOLAR.EMEI.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEI",
        {TIPOS_UNIDADE_ESCOLAR.CEI.value, TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value},
    ), patch(
        "src.relatorios.relatorios.relatorio_solicitacao_medicao_por_escola"
    ) as mock_modulo_emei:

        tipos_unidade = [TIPOS_UNIDADE_ESCOLAR.EMEI.value]
        resultado = obter_relatorio_da_unidade(tipos_unidade)

        assert resultado == mock_modulo_emei


def test_obter_relatorio_da_unidade_cei():
    with patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEF",
        {TIPOS_UNIDADE_ESCOLAR.EMEF.value, TIPOS_UNIDADE_ESCOLAR.EMEFM.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEI",
        {TIPOS_UNIDADE_ESCOLAR.EMEI.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEI",
        {TIPOS_UNIDADE_ESCOLAR.CEI.value, TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value},
    ), patch(
        "src.relatorios.relatorios.relatorio_solicitacao_medicao_por_escola_cei"
    ) as mock_modulo_cei:

        tipos_unidade = [TIPOS_UNIDADE_ESCOLAR.CEI.value]
        resultado = obter_relatorio_da_unidade(tipos_unidade)

        assert resultado == mock_modulo_cei


def test_obter_relatorio_da_unidade_pertencem_a_nenhum_grupo():
    with patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEF",
        {TIPOS_UNIDADE_ESCOLAR.EMEF.value, TIPOS_UNIDADE_ESCOLAR.EMEFM.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEI",
        {TIPOS_UNIDADE_ESCOLAR.EMEI.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEI",
        {TIPOS_UNIDADE_ESCOLAR.CEI.value, TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value},
    ):

        tipos_unidade = ["TIPO_INEXISTENTE", "OUTRO_TIPO"]

        with pytest.raises(ValueError) as exc_info:
            obter_relatorio_da_unidade(tipos_unidade)

        assert "Unidades inválidas:" in str(exc_info.value)
        assert "TIPO_INEXISTENTE" in str(exc_info.value)


def test_relatorio_solicitacao_medicao_rodape_aprovacao(
    solicitacao_medicao_inicial_aprovada_codae,
):
    relatorio = relatorio_solicitacao_medicao_por_escola(
        solicitacao_medicao_inicial_aprovada_codae
    )
    texto = extrair_texto_de_pdf(relatorio)

    assert "INFORMAÇÕES BÁSICAS DA MEDIÇÃO" in texto
    assert "EMEF JOAO MENDES" in texto

    assert "Aprovado por CODAE em" in texto
    assert "27/11/2025" in texto
    assert "Usuário TESTE" in texto


def test_relatorio_solicitacao_medicao_mostra_cpf_quando_responsavel_tem_11_digitos(
    solicitacao_medicao_inicial_aprovada_codae,
):
    baker.make(
        "medicao_inicial.Responsavel",
        solicitacao_medicao_inicial=solicitacao_medicao_inicial_aprovada_codae,
        nome="Responsável PFOM",
        rf="12345678901",
    )

    relatorio = relatorio_solicitacao_medicao_por_escola(
        solicitacao_medicao_inicial_aprovada_codae
    )
    texto = extrair_texto_de_pdf(relatorio)

    assert "CPF: 12345678901" in texto
    assert "RF: 12345678901" not in texto


def test_relatorio_solicitacao_medicao_exibe_outros_com_descricao_metodo(
    solicitacao_medicao_inicial_aprovada_codae,
):
    solicitacao = solicitacao_medicao_inicial_aprovada_codae
    solicitacao.descricao_metodo = "Contagem manual por planilha"
    solicitacao.save(update_fields=["descricao_metodo"])

    relatorio = relatorio_solicitacao_medicao_por_escola(solicitacao)
    texto = extrair_texto_de_pdf(relatorio)

    assert "Outros: Contagem manual por planilha" in texto


def test_obter_relatorio_da_unidade_cemei():
    with patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEF",
        {TIPOS_UNIDADE_ESCOLAR.EMEF.value, TIPOS_UNIDADE_ESCOLAR.EMEFM.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEI",
        {TIPOS_UNIDADE_ESCOLAR.EMEI.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEI",
        {TIPOS_UNIDADE_ESCOLAR.CEI.value, TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEMEI",
        {TIPOS_UNIDADE_ESCOLAR.CEMEI.value, TIPOS_UNIDADE_ESCOLAR.CEU_CEMEI.value},
    ), patch(
        "src.relatorios.relatorios.relatorio_solicitacao_medicao_por_escola_cemei"
    ) as mock_modulo_cemei:

        tipos_unidade = [TIPOS_UNIDADE_ESCOLAR.CEMEI.value]
        resultado = obter_relatorio_da_unidade(tipos_unidade)

        assert resultado == mock_modulo_cemei


def test_obter_relatorio_da_unidade_emebs():
    with patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEF",
        {TIPOS_UNIDADE_ESCOLAR.EMEF.value, TIPOS_UNIDADE_ESCOLAR.EMEFM.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEI",
        {TIPOS_UNIDADE_ESCOLAR.EMEI.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEI",
        {TIPOS_UNIDADE_ESCOLAR.CEI.value, TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEMEI",
        {TIPOS_UNIDADE_ESCOLAR.CEMEI.value, TIPOS_UNIDADE_ESCOLAR.CEU_CEMEI.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEBS",
        {TIPOS_UNIDADE_ESCOLAR.EMEBS.value},
    ), patch(
        "src.relatorios.relatorios.relatorio_solicitacao_medicao_por_escola_emebs"
    ) as mock_modulo_emebs:

        tipos_unidade = [TIPOS_UNIDADE_ESCOLAR.EMEBS.value]
        resultado = obter_relatorio_da_unidade(tipos_unidade)

        assert resultado == mock_modulo_emebs


def test_obter_relatorio_da_unidade_cieja_cmct():
    with patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEF",
        {TIPOS_UNIDADE_ESCOLAR.EMEF.value, TIPOS_UNIDADE_ESCOLAR.EMEFM.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEI",
        {TIPOS_UNIDADE_ESCOLAR.EMEI.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEI",
        {TIPOS_UNIDADE_ESCOLAR.CEI.value, TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CEMEI",
        {TIPOS_UNIDADE_ESCOLAR.CEMEI.value, TIPOS_UNIDADE_ESCOLAR.CEU_CEMEI.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_EMEBS",
        {TIPOS_UNIDADE_ESCOLAR.EMEBS.value},
    ), patch(
        "src.dados_comuns.constants.ORDEM_UNIDADES_GRUPO_CIEJA_CMCT",
        {TIPOS_UNIDADE_ESCOLAR.CIEJA.value, TIPOS_UNIDADE_ESCOLAR.CMCT.value},
    ), patch(
        "src.relatorios.relatorios.relatorio_solicitacao_medicao_por_escola"
    ) as mock_modulo_emebs:

        tipos_unidade = [
            TIPOS_UNIDADE_ESCOLAR.CIEJA.value,
            TIPOS_UNIDADE_ESCOLAR.CMCT.value,
        ]
        resultado = obter_relatorio_da_unidade(tipos_unidade)

        assert resultado == mock_modulo_emebs


def test_relatorio_ficha_recebimento_observacao_none(
    ficha_recebimento_observacao_com_none,
):
    pdf_response = get_pdf_ficha_recebimento(
        None, ficha_recebimento_observacao_com_none
    )

    texto = extrair_texto_de_pdf(pdf_response.content)

    assert "Descreva as observações necessárias: None" not in texto


def test_relatorio_ficha_recebimento_observacao_com_texto(
    ficha_recebimento_observacao_com_none,
):

    ficha_recebimento_observacao_com_none.observacao = "Ajustar as embalagens"
    ficha_recebimento_observacao_com_none.save()

    pdf_response2 = get_pdf_ficha_recebimento(
        None, ficha_recebimento_observacao_com_none
    )
    texto2 = extrair_texto_de_pdf(pdf_response2.content)
    assert "Descreva as observações necessárias: Ajustar as embalagens" in texto2


def test_relatorio_historico_ocorrencias_renderiza_todos_os_tipos_de_logs(
    solicitacao_com_historico_completo,
):
    solicitacao = solicitacao_com_historico_completo
    logs = LogSolicitacoesUsuario.objects.filter(
        uuid_original=solicitacao.uuid
    ).order_by("criado_em")

    html = render_to_string(
        "relatorio_historico_ocorrencias_medicao_inicial.html",
        {
            "solicitacao": solicitacao,
            "logs": logs,
            "data_referencia": solicitacao.data_referencia,
            "logo_sme": "",
        },
    )

    # --- Validação do Log de Envio (UE) ---
    assert "Recebido para Análise" in html
    assert solicitacao.escola.nome in html
    assert solicitacao.escola.diretoria_regional.nome in html

    # --- Validação do Log de Correção (DRE) ---
    assert "DEVOLVIDO PARA AJUSTES PELA DRE" in html
    assert "Precisa ajustar o valor." in html

    # --- Validação do Log de Correção para CODAE ---
    assert "Corrigido para CODAE" in html
    assert "Corrigido ocorrências" in html

    # --- Validação do Log de Aprovação (CODAE) ---
    assert "Aprovado pela CODAE" in html

    # --- Validação Geral ---
    assert "RELATÓRIO DE HISTÓRICO DO FORMULÁRIO DE OCORRÊNCIAS" in html
    assert f"{solicitacao.mes}/{solicitacao.ano}" in html


def test_relatorio_solicitacao_medicao_recreio_nas_ferias_rodape_aprovacao(
    solicitacao_medicao_inicial_recreio_nas_ferias_aprovada_codae,
):
    relatorio = relatorio_solicitacao_medicao_por_escola_recreio_nas_ferias(
        solicitacao_medicao_inicial_recreio_nas_ferias_aprovada_codae
    )
    texto = extrair_texto_de_pdf(relatorio)

    assert "INFORMAÇÕES BÁSICAS DA MEDIÇÃO" in texto
    assert "EMEF JOAO MENDES" in texto
    assert _contem_trecho(texto, "Recreio nas Férias - Julho 2025")
    assert "SOMATÓRIO DE ALIMENTAÇÕES E DIETAS OFERTADAS" in texto
    assert "Aprovado por CODAE em" in texto
    assert "05/08/2025" in texto
    assert "Usuário TESTE" in texto


def test_relatorio_solicitacao_medicao_recreio_nas_ferias_exibe_outros_com_descricao_metodo(
    solicitacao_medicao_inicial_recreio_nas_ferias_aprovada_codae,
):
    solicitacao = solicitacao_medicao_inicial_recreio_nas_ferias_aprovada_codae
    solicitacao.descricao_metodo = "Contagem manual por planilha"
    solicitacao.save(update_fields=["descricao_metodo"])

    relatorio = relatorio_solicitacao_medicao_por_escola_recreio_nas_ferias(solicitacao)
    texto = extrair_texto_de_pdf(relatorio)

    assert "Outros: Contagem manual por planilha" in texto


def test_relatorio_solicitacao_medicao_recreio_nas_ferias_cei_rodape_aprovacao(
    solicitacao_medicao_inicial_recreio_nas_ferias_cei_aprovada_codae,
):
    relatorio = relatorio_solicitacao_medicao_por_escola_recreio_nas_ferias(
        solicitacao_medicao_inicial_recreio_nas_ferias_cei_aprovada_codae
    )
    texto = extrair_texto_de_pdf(relatorio)

    assert "INFORMAÇÕES BÁSICAS DA MEDIÇÃO" in texto
    assert "CEI DIRET JOAO MENDES" in texto
    assert _contem_trecho(texto, "Recreio nas Férias - Julho 2025")
    assert "SOMATÓRIO DE ALIMENTAÇÕES E DIETAS OFERTADAS" in texto
    assert "Aprovado por CODAE em" in texto
    assert "05/08/2025" in texto
    assert "Usuário TESTE" in texto


def test_relatorio_solicitacao_medicao_recreio_nas_ferias_cemei_rodape_aprovacao(
    solicitacao_medicao_inicial_recreio_nas_ferias_cemei_aprovada_codae,
):
    relatorio = relatorio_solicitacao_medicao_por_escola_cemei_recreio_nas_ferias(
        solicitacao_medicao_inicial_recreio_nas_ferias_cemei_aprovada_codae
    )
    texto = extrair_texto_de_pdf(relatorio)

    assert "INFORMAÇÕES BÁSICAS DA MEDIÇÃO" in texto
    assert "CEMEI JOAO MENDES" in texto
    assert _contem_trecho(texto, "Recreio nas Férias - Julho 2025")
    assert "SOMATÓRIO DE ALIMENTAÇÕES E DIETAS OFERTADAS" in texto
    assert "Aprovado por CODAE em" in texto
    assert "05/08/2025" in texto
    assert "Usuário TESTE" in texto


def test_render_homologacao_produto_com_sucesso():
    marca = baker.make(Marca, nome="Marca Teste Alimentos")
    fabricante = baker.make(Fabricante, nome="Fabricante Teste S/A")
    terceirizada = baker.make(
        Terceirizada,
        nome_fantasia="Empresa Terceirizada XYZ",
        representante_email="contato@terceirizada.com",
        representante_telefone="(11) 99999-9999",
    )

    produto = baker.make(
        Produto,
        nome="Arroz Integral Tipo 1",
        marca=marca,
        fabricante=fabricante,
        componentes="Arroz integral em grãos",
        tipo="Alimento Seco",
        embalagem="Pacote Plástico 1kg",
        prazo_validade="12 meses",
        info_armazenamento="Local seco e arejado",
        numero_registro="REG-123456/2026",
        porcao="50g",
        unidade_caseira="1/4 xícara",
        tem_gluten=False,
        tem_aditivos_alergenicos=False,
    )

    contexto = {
        "terceirizada": terceirizada,
        "produto": produto,
    }
    html_string = render_to_string("homologacao_produto.html", contexto)

    assert produto.nome in html_string
    assert produto.componentes in html_string
    assert produto.tipo in html_string
    assert produto.embalagem in html_string
    assert produto.prazo_validade in html_string
    assert produto.info_armazenamento in html_string
    assert produto.numero_registro in html_string
    assert produto.porcao in html_string
    assert produto.unidade_caseira in html_string

    assert marca.nome in html_string
    assert terceirizada.nome_fantasia in html_string
    assert terceirizada.representante_email in html_string


def test_render_homologacao_produto_com_aditivos_alergenicos():
    produto = baker.make(
        Produto,
        nome="Biscoito Recheado",
        tem_aditivos_alergenicos=True,
        aditivos="Contém derivados de trigo, soja e leite.",
    )

    html_string = render_to_string(
        "homologacao_produto.html",
        {"terceirizada": None, "produto": produto},
    )

    assert produto.nome in html_string
    assert "SIM" in html_string
    assert produto.aditivos in html_string


def test_get_pdf_relatorio_solicitacao_alteracao_cronograma_dados_basicos(
    solicitacao_alteracao_cronograma_base,
):
    solicitacao = solicitacao_alteracao_cronograma_base
    etapa = baker.make(
        "pre_recebimento.EtapasDoCronograma",
        cronograma=solicitacao.cronograma,
        numero_empenho="EMP-123",
        etapa=1,
    )
    solicitacao.etapas_antigas.add(etapa)
    solicitacao.etapas_novas.add(etapa)

    relatorio = get_pdf_relatorio_solicitacao_alteracao_cronograma(solicitacao)
    texto_normalizado = re.sub(r"\s+", "", extrair_texto_de_pdf(relatorio.content))

    assert "ALTERAÇÃODECRONOGRAMA" in texto_normalizado
    assert "ProdutoTeste" in texto_normalizado
    assert "MarcaTeste" in texto_normalizado
    assert "FornecedorTeste" in texto_normalizado
    assert re.sub(r"\s+", "", solicitacao.numero_solicitacao) in texto_normalizado
    assert re.sub(r"\s+", "", solicitacao.cronograma.numero) in texto_normalizado
    assert "Justificativadetestedasolicitação" in texto_normalizado
    assert "Documentogeradoem" in texto_normalizado
    assert "AprovadoDILOG" not in texto_normalizado


def test_get_pdf_relatorio_solicitacao_alteracao_cronograma_exibe_etapas_antigas_e_novas_com_diferenca(
    solicitacao_alteracao_cronograma_base,
):
    solicitacao = solicitacao_alteracao_cronograma_base
    etapa_antiga = baker.make(
        "pre_recebimento.EtapasDoCronograma",
        cronograma=solicitacao.cronograma,
        numero_empenho="EMP-123",
        qtd_total_empenho=3000,
        etapa=1,
        parte=1,
        quantidade=1000,
        total_embalagens=100,
    )
    etapa_nova = baker.make(
        "pre_recebimento.EtapasDoCronograma",
        cronograma=solicitacao.cronograma,
        numero_empenho="EMP-123",
        qtd_total_empenho=3000,
        etapa=1,
        parte=1,
        quantidade=2000,
        total_embalagens=200,
    )
    solicitacao.etapas_antigas.add(etapa_antiga)
    solicitacao.etapas_novas.add(etapa_nova)

    relatorio = get_pdf_relatorio_solicitacao_alteracao_cronograma(solicitacao)
    texto_normalizado = re.sub(r"\s+", "", extrair_texto_de_pdf(relatorio.content))

    assert "1.000" in texto_normalizado
    assert "2.000" in texto_normalizado


def test_get_pdf_relatorio_solicitacao_alteracao_cronograma_exibe_aprovado_dilog_quando_nao_fornecedor_ciente(
    solicitacao_alteracao_cronograma_base,
):
    solicitacao = solicitacao_alteracao_cronograma_base
    etapa = baker.make(
        "pre_recebimento.EtapasDoCronograma",
        cronograma=solicitacao.cronograma,
        numero_empenho="EMP-123",
        etapa=1,
    )
    solicitacao.etapas_antigas.add(etapa)
    solicitacao.etapas_novas.add(etapa)

    status_field = solicitacao._meta.get_field("status")
    status_nao_fornecedor_ciente = next(
        valor
        for valor, descricao in status_field.flatchoices
        if descricao != "Fornecedor Ciente"
    )
    solicitacao.status = status_nao_fornecedor_ciente

    relatorio = get_pdf_relatorio_solicitacao_alteracao_cronograma(solicitacao)
    texto_normalizado = re.sub(r"\s+", "", extrair_texto_de_pdf(relatorio.content))

    assert "AprovadoDILOG" in texto_normalizado


@pytest.mark.parametrize(
    "categoria",
    [
        FichaTecnicaDoProduto.CATEGORIA_PERECIVEIS,
        FichaTecnicaDoProduto.CATEGORIA_NAO_PERECIVEIS,
    ],
    ids=["perecivel", "nao_perecivel"],
)
def test_relatorio_ficha_recebimento_placas_por_veiculo(
    ficha_recebimento_com_ocorrencia, categoria
):
    ficha = ficha_recebimento_com_ocorrencia
    ficha_tecnica = ficha.etapa.cronograma.ficha_tecnica
    ficha_tecnica.categoria = categoria
    ficha_tecnica.save(update_fields=["categoria"])

    primeiro_veiculo = ficha.veiculos.get()
    primeiro_veiculo.numero = "Veículo 1"
    primeiro_veiculo.placa = "ABC1D23"
    primeiro_veiculo.save(update_fields=["numero", "placa"])
    baker.make(
        VeiculoFichaDeRecebimento,
        ficha_recebimento=ficha,
        numero="Veículo 2",
        placa="DEF4G56",
        numero_nota_fiscal="654321",
        quantidade_nota_fiscal=500,
        embalagens_nota_fiscal=50,
        quantidade_recebida=400,
        embalagens_recebidas=40,
        estado_higienico_adequado=False,
        temperatura_recebimento="20°C",
        temperatura_produto="3°C",
        lacre="100002",
        numero_sif_sisbi_sisp="5678",
        termografo=False,
    )

    resposta = get_pdf_ficha_recebimento(None, ficha)
    texto = re.sub(r"\s+", " ", extrair_texto_de_pdf(resposta.content))

    assert resposta.status_code == 200
    assert resposta.headers["Content-Type"] == "application/pdf"
    assert texto.count("Placa do Veículo:") == 2
    assert (
        texto.index("Veículo 1")
        < texto.index("ABC1D23")
        < texto.index("Veículo 2")
        < texto.index("DEF4G56")
    )
    for campo in [
        "Nº Nota Fiscal",
        "Quantidade da Nota Fiscal",
        "Embalagens da Nota Fiscal",
        "Quantidade Recebida",
        "Embalagens Recebidas",
        "Estado Higiênico-Sanitário",
    ]:
        assert texto.count(campo) == 2

    for campo in [
        "T °C(Área do Recebimento)",
        "T °C(Produto)",
        "Lacre:",
        "Nº SIF, SISBI ou SISP",
        "Termógrafo:",
    ]:
        if categoria == FichaTecnicaDoProduto.CATEGORIA_PERECIVEIS:
            assert texto.count(campo) == 2
        else:
            assert campo not in texto


@pytest.mark.parametrize(
    "categoria",
    [
        FichaTecnicaDoProduto.CATEGORIA_PERECIVEIS,
        FichaTecnicaDoProduto.CATEGORIA_NAO_PERECIVEIS,
    ],
    ids=["perecivel", "nao_perecivel"],
)
@pytest.mark.parametrize("placa", [None, ""], ids=["placa_nula", "placa_vazia"])
def test_relatorio_ficha_recebimento_placa_nao_informada(
    ficha_recebimento_com_ocorrencia, categoria, placa
):
    ficha = ficha_recebimento_com_ocorrencia
    ficha_tecnica = ficha.etapa.cronograma.ficha_tecnica
    ficha_tecnica.categoria = categoria
    ficha_tecnica.save(update_fields=["categoria"])
    veiculo = ficha.veiculos.get()
    veiculo.placa = placa
    veiculo.save(update_fields=["placa"])

    resposta = get_pdf_ficha_recebimento(None, ficha)
    texto = re.sub(r"\s+", " ", extrair_texto_de_pdf(resposta.content))

    assert resposta.status_code == 200
    assert resposta.headers["Content-Type"] == "application/pdf"
    assert texto.count("Placa do Veículo:") == 1
    assert veiculo.numero in texto
    assert "Placa do Veículo: None" not in texto
    assert "Placa do Veículo: null" not in texto


def _criar_cadastro_escola_aberta_para_pdf(solicitacao):
    tipo_unidade = baker.make(
        "TipoUnidadeEscolar", iniciais=TIPOS_UNIDADE_ESCOLAR.EMEF.value
    )
    solicitacao.escola.tipo_unidade = tipo_unidade
    solicitacao.escola.save()

    cadastro = baker.make(
        "EscolaAberta",
        data_inicial=datetime.date(2025, 10, 6),
        data_final=datetime.date(2025, 10, 7),
        dias_semana=["0", "1"],
    )
    tipos_alimentacao = [
        baker.make("TipoAlimentacao", nome=TIPOS_ALIMENTACAO.LANCHE.value),
        baker.make("TipoAlimentacao", nome=TIPOS_ALIMENTACAO.LANCHE_4H.value),
        baker.make("TipoAlimentacao", nome=TIPOS_ALIMENTACAO.REFEICAO.value),
        baker.make("TipoAlimentacao", nome=TIPOS_ALIMENTACAO.SOBREMESA.value),
    ]
    unidade = baker.make(
        "EscolaAbertaUnidadeParticipante",
        escola_aberta=cadastro,
        lote=solicitacao.escola.lote,
        unidade_educacional=solicitacao.escola,
        num_participantes=200,
    )
    unidade.tipos_alimentacao.set(tipos_alimentacao)
    return unidade


def _criar_medicao_escola_aberta_para_pdf(solicitacao):
    grupo, _ = GrupoMedicao.objects.get_or_create(
        nome=GrupoMedicao.ESCOLA_ABERTA,
        defaults={"ativo": True},
    )
    categoria, _ = CategoriaMedicao.objects.get_or_create(
        nome=CategoriaMedicao.ALIMENTACAO,
        defaults={"ativo": True},
    )
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        grupo=grupo,
    )
    valores_por_dia = {
        "06": {
            "participantes": 200,
            "lanche": 95,
            "lanche_4h": 126,
            "refeicao": 115,
            "repeticao_refeicao": 250,
            "sobremesa": 135,
            "repeticao_sobremesa": 250,
        },
        "07": {
            "participantes": 200,
            "lanche": 95,
            "lanche_4h": 126,
            "refeicao": 115,
            "repeticao_refeicao": 188,
            "sobremesa": 135,
            "repeticao_sobremesa": 188,
        },
    }
    for dia, valores in valores_por_dia.items():
        for nome_campo, valor in valores.items():
            baker.make(
                "ValorMedicao",
                medicao=medicao,
                dia=dia,
                nome_campo=nome_campo,
                categoria_medicao=categoria,
                valor=str(valor),
            )

    baker.make(
        "ValorMedicao",
        medicao=medicao,
        dia="06",
        nome_campo="observacoes",
        categoria_medicao=categoria,
        valor="<p>Observação da Escola Aberta</p>",
    )
    return medicao


def test_relatorio_medicao_inicial_inclui_bloco_escola_aberta(
    solicitacao_medicao_inicial_aprovada_codae,
):
    solicitacao = solicitacao_medicao_inicial_aprovada_codae
    _criar_cadastro_escola_aberta_para_pdf(solicitacao)
    _criar_medicao_escola_aberta_para_pdf(solicitacao)

    relatorio = relatorio_solicitacao_medicao_por_escola(solicitacao)
    texto = extrair_texto_de_pdf(relatorio)

    assert _contem_trecho(texto, "ESCOLA ABERTA")
    assert _contem_trecho(texto, "Participantes")
    assert _contem_trecho(texto, "Lanche 4h")
    assert _contem_trecho(texto, "Repetição de Refeição")
    assert _contem_trecho(texto, "Total de Refeições para Pagamento")
    assert _contem_trecho(texto, "Repetição de Sobremesa")
    assert _contem_trecho(texto, "Total de Sobremesas para Pagamento")

    assert "400" in texto
    assert "190" in texto
    assert "252" in texto
    assert "230" in texto
    assert "438" in texto
    assert "270" in texto
    assert _contem_trecho(texto, "OBSERVAÇÕES DIÁRIAS DOS LANÇAMENTOS")
    assert _contem_trecho(texto, "Observação da Escola Aberta")


def test_tabela_escola_aberta_marca_dias_sem_participantes_e_total_como_cinza(
    solicitacao_medicao_inicial_aprovada_codae,
):
    solicitacao = solicitacao_medicao_inicial_aprovada_codae
    _criar_cadastro_escola_aberta_para_pdf(solicitacao)
    _criar_medicao_escola_aberta_para_pdf(solicitacao)

    tabela = build_tabela_escola_aberta(solicitacao)

    # Índices 5 e 6 correspondem aos dias 06 e 07, que possuem participantes.
    assert tabela["dias_letivos"][5] is True
    assert tabela["dias_letivos"][6] is True
    # Demais dias, sem participantes, e a linha Total recebem o fundo cinza.
    assert tabela["dias_letivos"][0] is False
    assert tabela["dias_letivos"][7] is False
    assert tabela["dias_letivos"][-1] is False


def test_somatorio_inclui_coluna_escola_aberta_e_valores_no_total(
    solicitacao_medicao_inicial_aprovada_codae,
):
    solicitacao = solicitacao_medicao_inicial_aprovada_codae
    _criar_cadastro_escola_aberta_para_pdf(solicitacao)
    _criar_medicao_escola_aberta_para_pdf(solicitacao)

    primeira_tabela, _ = build_tabela_somatorio_body(solicitacao, {}, {})

    header = primeira_tabela["header"]
    indice_escola_aberta = header.index(GrupoMedicao.ESCOLA_ABERTA)

    def obter_linha(campo):
        return next(
            linha
            for linha in primeira_tabela["body"]
            if linha[0] == get_nome_campo(campo)
        )

    linha_lanche = obter_linha("lanche")
    linha_lanche_4h = obter_linha("lanche_4h")
    linha_refeicao = obter_linha("refeicao")
    linha_sobremesa = obter_linha("sobremesa")

    assert linha_lanche[indice_escola_aberta] == 190
    assert linha_lanche_4h[indice_escola_aberta] == 252
    assert linha_refeicao[indice_escola_aberta] == 400
    assert linha_sobremesa[indice_escola_aberta] == 400

    for linha in [linha_lanche, linha_lanche_4h, linha_refeicao, linha_sobremesa]:
        assert linha[-1] == sum(linha[1:-1])


def test_formatar_observacoes_escola_aberta_sem_key_error():
    observacoes = [
        (
            "06",
            None,
            CategoriaMedicao.ALIMENTACAO,
            "<p>Observação da Escola Aberta</p>",
            GrupoMedicao.ESCOLA_ABERTA,
        )
    ]

    tabelas = formatar_observacoes(observacoes)

    assert len(tabelas) == 1
    assert tabelas[0][0][4] == GrupoMedicao.ESCOLA_ABERTA
    assert tabelas[0][0][2] == CategoriaMedicao.ALIMENTACAO
    assert tabelas[0][0][3] == "Observação da Escola Aberta"


def test_relatorio_medicao_inicial_nao_inclui_escola_aberta_sem_cadastro(
    solicitacao_medicao_inicial_aprovada_codae,
):
    relatorio = relatorio_solicitacao_medicao_por_escola(
        solicitacao_medicao_inicial_aprovada_codae
    )
    texto = extrair_texto_de_pdf(relatorio)

    assert not _contem_trecho(texto, "ESCOLA ABERTA")
