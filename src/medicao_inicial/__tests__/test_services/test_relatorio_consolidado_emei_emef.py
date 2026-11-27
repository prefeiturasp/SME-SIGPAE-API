import datetime
import math
from io import BytesIO

import openpyxl
import pandas as pd
import pytest
from model_bakery import baker

from src.core.models import PeriodoEscolar
from src.dados_comuns.constants import (
    DIETA_ESPECIAL_TIPO_A,
    DIETA_ESPECIAL_TIPO_B,
    ORDEM_HEADERS_EMEI_EMEF,
    TIPOS_ALIMENTACAO,
    TIPOS_UNIDADE_ESCOLAR,
    NomesParaTesteEscola,
)
from src.medicao_inicial.models import CategoriaMedicao, GrupoMedicao
from src.medicao_inicial.services.relatorio_consolidado_emei_emef import (
    _calcula_soma_medicao,
    _define_filtro,
    _get_lista_alimentacoes,
    _get_lista_alimentacoes_dietas,
    _get_total_pagamento,
    _processa_periodo_campo,
    _sort_and_merge,
    _total_pagamento_emef,
    _total_pagamento_emei,
    _unificar_dietas_tipo_a,
    ajusta_layout_tabela,
    get_alimentacoes_por_periodo,
    get_solicitacoes_ordenadas,
    get_valores_tabela,
    insere_tabela_periodos_na_planilha,
    processa_dieta_especial,
    processa_escola_aberta,
    processa_periodo_regular,
)

pytestmark = pytest.mark.django_db


def test_get_alimentacoes_por_periodo(relatorio_consolidado_xlsx_emef):
    colunas = get_alimentacoes_por_periodo([relatorio_consolidado_xlsx_emef])
    assert isinstance(colunas, list)
    assert len(colunas) == 13
    assert sum(1 for tupla in colunas if tupla[0] == "MANHA") == 6
    assert sum(1 for tupla in colunas if tupla[0] == DIETA_ESPECIAL_TIPO_A) == 3
    assert sum(1 for tupla in colunas if tupla[0] == DIETA_ESPECIAL_TIPO_B) == 2
    assert (
        sum(
            1
            for tupla in colunas
            if tupla[0] == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
        == 2
    )

    assert sum(1 for tupla in colunas if tupla[1] == "kit_lanche") == 1
    assert sum(1 for tupla in colunas if tupla[1] == "lanche_emergencial") == 1
    assert sum(1 for tupla in colunas if tupla[1] == "lanche") == 3
    assert sum(1 for tupla in colunas if tupla[1] == "lanche_4h") == 3
    assert sum(1 for tupla in colunas if tupla[1] == "refeicao") == 2
    assert sum(1 for tupla in colunas if tupla[1] == "sobremesa") == 1
    assert sum(1 for tupla in colunas if tupla[1] == "total_refeicoes_pagamento") == 1
    assert sum(1 for tupla in colunas if tupla[1] == "total_sobremesas_pagamento") == 1


def test_get_valores_tabela_unidade_emef(relatorio_consolidado_xlsx_emef, mock_colunas):
    tipos_unidade = [TIPOS_UNIDADE_ESCOLAR.EMEF.value]
    linhas = get_valores_tabela(
        [relatorio_consolidado_xlsx_emef], mock_colunas, tipos_unidade
    )
    assert isinstance(linhas, list)
    assert len(linhas) == 1
    assert isinstance(linhas[0], list)
    assert len(linhas[0]) == 16
    assert linhas[0] == [
        TIPOS_UNIDADE_ESCOLAR.EMEF.value,
        "123456",
        NomesParaTesteEscola.EMEF_TESTE.value,
        10.0,
        10.0,
        125.0,
        125.0,
        125.0,
        125,
        125.0,
        125,
        20.0,
        20.0,
        10.0,
        10.0,
        10.0,
    ]


def test_get_valores_tabela_unidade_emei(relatorio_consolidado_xlsx_emei, mock_colunas):
    tipos_unidade = [TIPOS_UNIDADE_ESCOLAR.EMEI.value]
    linhas = get_valores_tabela(
        [relatorio_consolidado_xlsx_emei], mock_colunas, tipos_unidade
    )
    assert isinstance(linhas, list)
    assert len(linhas) == 1
    assert isinstance(linhas[0], list)
    assert len(linhas[0]) == 16
    assert linhas[0] == [
        TIPOS_UNIDADE_ESCOLAR.EMEI.value,
        "987654",
        NomesParaTesteEscola.EMEI_TESTE.value,
        5.0,
        5.0,
        150.0,
        150.0,
        150.0,
        150.0,
        150.0,
        150.0,
        40.0,
        40.0,
        20.0,
        20.0,
        20.0,
    ]


def test_insere_tabela_periodos_na_planilha_unidade_emef(
    mock_colunas,
    mock_linhas_emef,
    relatorio_consolidado_xlsx_emef,
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {relatorio_consolidado_xlsx_emef.mes}-{ relatorio_consolidado_xlsx_emef.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")

    df = insere_tabela_periodos_na_planilha(aba, mock_colunas, mock_linhas_emef, writer)
    assert isinstance(df, pd.DataFrame)
    colunas_df = df.columns.tolist()
    assert len(colunas_df) == 16
    assert sum(1 for tupla in colunas_df if tupla[0] == "MANHA") == 6
    assert sum(1 for tupla in colunas_df if tupla[0] == DIETA_ESPECIAL_TIPO_A) == 3
    assert sum(1 for tupla in colunas_df if tupla[0] == DIETA_ESPECIAL_TIPO_B) == 2
    assert sum(1 for tupla in colunas_df if tupla[1] == "Tipo") == 1
    assert sum(1 for tupla in colunas_df if tupla[1] == "Cód. EOL") == 1
    assert sum(1 for tupla in colunas_df if tupla[1] == "Unidade Escolar") == 1
    assert sum(1 for tupla in colunas_df if tupla[1] == "Kit Lanche") == 1
    assert sum(1 for tupla in colunas_df if tupla[1] == "Lanche Emerg.") == 1
    assert (
        sum(1 for tupla in colunas_df if tupla[1] == TIPOS_ALIMENTACAO.LANCHE.value)
        == 3
    )
    assert (
        sum(1 for tupla in colunas_df if tupla[1] == TIPOS_ALIMENTACAO.LANCHE_4H.value)
        == 3
    )
    assert (
        sum(1 for tupla in colunas_df if tupla[1] == TIPOS_ALIMENTACAO.REFEICAO.value)
        == 2
    )
    assert (
        sum(
            1 for tupla in colunas_df if tupla[1] == "Total de Refeições para Pagamento"
        )
        == 1
    )
    assert (
        sum(1 for tupla in colunas_df if tupla[1] == TIPOS_ALIMENTACAO.SOBREMESA.value)
        == 1
    )
    assert (
        sum(
            1
            for tupla in colunas_df
            if tupla[1] == "Total de Sobremesas para Pagamento"
        )
        == 1
    )

    assert df.iloc[0].tolist() == [
        TIPOS_UNIDADE_ESCOLAR.EMEF.value,
        "123456",
        NomesParaTesteEscola.EMEF_TESTE.value,
        10.0,
        10.0,
        125.0,
        125.0,
        125.0,
        125.0,
        125.0,
        125.0,
        20.0,
        20.0,
        10.0,
        10.0,
        10.0,
    ]
    assert df.iloc[1].tolist() == [
        0.0,
        123456.0,
        0.0,
        10.0,
        10.0,
        125.0,
        125.0,
        125.0,
        125.0,
        125.0,
        125.0,
        20.0,
        20.0,
        10.0,
        10.0,
        10.0,
    ]


def test_insere_tabela_periodos_na_planilha_unidade_emei(
    relatorio_consolidado_xlsx_emei, mock_colunas, mock_linhas_emei
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {relatorio_consolidado_xlsx_emei.mes}-{ relatorio_consolidado_xlsx_emei.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")

    df = insere_tabela_periodos_na_planilha(aba, mock_colunas, mock_linhas_emei, writer)
    assert isinstance(df, pd.DataFrame)
    colunas_df = df.columns.tolist()
    assert len(colunas_df) == 16
    assert sum(1 for tupla in colunas_df if tupla[0] == "MANHA") == 6
    assert sum(1 for tupla in colunas_df if tupla[0] == DIETA_ESPECIAL_TIPO_A) == 3
    assert sum(1 for tupla in colunas_df if tupla[0] == DIETA_ESPECIAL_TIPO_B) == 2
    assert sum(1 for tupla in colunas_df if tupla[1] == "Tipo") == 1
    assert sum(1 for tupla in colunas_df if tupla[1] == "Cód. EOL") == 1
    assert sum(1 for tupla in colunas_df if tupla[1] == "Unidade Escolar") == 1
    assert sum(1 for tupla in colunas_df if tupla[1] == "Kit Lanche") == 1
    assert sum(1 for tupla in colunas_df if tupla[1] == "Lanche Emerg.") == 1
    assert (
        sum(1 for tupla in colunas_df if tupla[1] == TIPOS_ALIMENTACAO.LANCHE.value)
        == 3
    )
    assert (
        sum(1 for tupla in colunas_df if tupla[1] == TIPOS_ALIMENTACAO.LANCHE_4H.value)
        == 3
    )
    assert (
        sum(1 for tupla in colunas_df if tupla[1] == TIPOS_ALIMENTACAO.REFEICAO.value)
        == 2
    )
    assert (
        sum(
            1 for tupla in colunas_df if tupla[1] == "Total de Refeições para Pagamento"
        )
        == 1
    )
    assert (
        sum(1 for tupla in colunas_df if tupla[1] == TIPOS_ALIMENTACAO.SOBREMESA.value)
        == 1
    )
    assert (
        sum(
            1
            for tupla in colunas_df
            if tupla[1] == "Total de Sobremesas para Pagamento"
        )
        == 1
    )

    assert df.iloc[0].tolist() == [
        TIPOS_UNIDADE_ESCOLAR.EMEI.value,
        "987654",
        NomesParaTesteEscola.EMEI_TESTE.value,
        5.0,
        5.0,
        150.0,
        150.0,
        150.0,
        150.0,
        150.0,
        150.0,
        40.0,
        40.0,
        20.0,
        20.0,
        20.0,
    ]
    assert df.iloc[1].tolist() == [
        0.0,
        987654.0,
        0.0,
        5.0,
        5.0,
        150.0,
        150.0,
        150.0,
        150.0,
        150.0,
        150.0,
        40.0,
        40.0,
        20.0,
        20.0,
        20.0,
    ]


def test_ajusta_layout_tabela(informacoes_excel_writer_emef):
    aba, writer, workbook, worksheet, df, arquivo = informacoes_excel_writer_emef
    ajusta_layout_tabela(workbook, worksheet, df)
    writer.close()
    workbook_openpyxl = openpyxl.load_workbook(arquivo)
    sheet = workbook_openpyxl[aba]
    merged_ranges = sheet.merged_cells.ranges
    assert len(merged_ranges) == 4
    esperados = {"A3:E3", "F3:K3", "L3:N3", "O3:P3"}
    assert {str(r) for r in merged_ranges} == esperados

    assert sheet["A3"].value is None
    assert sheet["F3"].value == "MANHA"
    assert sheet["F3"].fill.fgColor.rgb == "FF198459"
    assert sheet["L3"].value == DIETA_ESPECIAL_TIPO_A
    assert sheet["L3"].fill.fgColor.rgb == "FF198459"
    assert sheet["O3"].value == DIETA_ESPECIAL_TIPO_B
    assert sheet["O3"].fill.fgColor.rgb == "FF20AA73"
    workbook_openpyxl.close()


def test_get_lista_alimentacoes(relatorio_consolidado_xlsx_emef):
    medicoes = relatorio_consolidado_xlsx_emef.medicoes.all().order_by(
        "periodo_escolar__nome"
    )
    medicao_manha = medicoes[0]
    medicao_solicitacao = medicoes[1]

    lista_alimentacoes_manha = _get_lista_alimentacoes(medicao_manha, "MANHA")
    assert isinstance(lista_alimentacoes_manha, list)
    assert lista_alimentacoes_manha == [
        "lanche",
        "lanche_4h",
        "refeicao",
        "sobremesa",
        "total_refeicoes_pagamento",
        "total_sobremesas_pagamento",
    ]

    lista_alimentacoes_solicitacao = _get_lista_alimentacoes(
        medicao_solicitacao, GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    )
    assert isinstance(lista_alimentacoes_solicitacao, list)
    assert lista_alimentacoes_solicitacao == ["kit_lanche", "lanche_emergencial"]


def test_get_lista_alimentacoes_dietas(relatorio_consolidado_xlsx_emef):
    medicoes = relatorio_consolidado_xlsx_emef.medicoes.all().order_by(
        "periodo_escolar__nome"
    )
    medicao_manha = medicoes[0]
    dieta_a = DIETA_ESPECIAL_TIPO_A
    dieta_a_enteral_restricao = (
        CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS
    )
    dieta_b = DIETA_ESPECIAL_TIPO_B

    lista_dietas_a = _get_lista_alimentacoes_dietas(medicao_manha, dieta_a)
    assert isinstance(lista_dietas_a, list)
    assert len(lista_dietas_a) == 2
    assert lista_dietas_a == ["lanche", "lanche_4h"]

    lista_dietas_a_er = _get_lista_alimentacoes_dietas(
        medicao_manha, dieta_a_enteral_restricao
    )
    assert isinstance(lista_dietas_a_er, list)
    assert len(lista_dietas_a_er) == 3
    assert lista_dietas_a_er == ["lanche", "lanche_4h", "refeicao"]

    lista_dietas_b = _get_lista_alimentacoes_dietas(medicao_manha, dieta_b)
    assert isinstance(lista_dietas_b, list)
    assert len(lista_dietas_b) == 2
    assert lista_dietas_b == ["lanche", "lanche_4h"]


def test_sort_and_merge():
    periodos_alimentacoes = {
        "MANHA": [
            "lanche",
            "lanche_4h",
            "refeicao",
            "sobremesa",
            "total_refeicoes_pagamento",
            "total_sobremesas_pagamento",
        ],
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO: ["kit_lanche", "lanche_emergencial"],
    }
    dietas_alimentacoes = {
        DIETA_ESPECIAL_TIPO_A: ["lanche", "lanche_4h", "refeicao"],
        DIETA_ESPECIAL_TIPO_B: ["lanche", "lanche_4h"],
    }
    dict_periodos_dietas = _sort_and_merge(periodos_alimentacoes, dietas_alimentacoes)
    assert isinstance(dict_periodos_dietas, dict)

    assert DIETA_ESPECIAL_TIPO_A in dict_periodos_dietas
    assert len(dict_periodos_dietas[DIETA_ESPECIAL_TIPO_A]) == 3
    assert dict_periodos_dietas[DIETA_ESPECIAL_TIPO_A] == [
        "lanche",
        "lanche_4h",
        "refeicao",
    ]

    assert DIETA_ESPECIAL_TIPO_B in dict_periodos_dietas
    assert len(dict_periodos_dietas[DIETA_ESPECIAL_TIPO_B]) == 2
    assert dict_periodos_dietas[DIETA_ESPECIAL_TIPO_B] == ["lanche", "lanche_4h"]

    assert "MANHA" in dict_periodos_dietas
    assert len(dict_periodos_dietas["MANHA"]) == 6
    assert dict_periodos_dietas["MANHA"] == [
        "lanche",
        "lanche_4h",
        "refeicao",
        "total_refeicoes_pagamento",
        "sobremesa",
        "total_sobremesas_pagamento",
    ]

    assert GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO in dict_periodos_dietas
    assert len(dict_periodos_dietas[GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO]) == 2
    assert dict_periodos_dietas[GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO] == [
        "kit_lanche",
        "lanche_emergencial",
    ]


def test_get_solicitacoes_ordenadas_unidade_emef(
    solicitacao_medicao_inicial_varios_valores_ceu_gestao,
    solicitacao_relatorio_consolidado_grupo_emef,
):
    tipos_de_unidade = [TIPOS_UNIDADE_ESCOLAR.EMEF.value]
    solicitacoes = [
        solicitacao_medicao_inicial_varios_valores_ceu_gestao,
        solicitacao_relatorio_consolidado_grupo_emef,
    ]
    ordenados = get_solicitacoes_ordenadas(solicitacoes, tipos_de_unidade)
    assert isinstance(ordenados, list)
    assert (
        ordenados[0].escola.nome
        == solicitacao_relatorio_consolidado_grupo_emef.escola.nome
    )
    assert (
        ordenados[1].escola.nome
        == solicitacao_medicao_inicial_varios_valores_ceu_gestao.escola.nome
    )


def test_get_solicitacoes_ordenadas_unidade_emei(
    solicitacao_escola_ceuemei,
    relatorio_consolidado_xlsx_emei,
):
    tipos_de_unidade = [TIPOS_UNIDADE_ESCOLAR.EMEI.value]
    solicitacoes = [
        solicitacao_escola_ceuemei,
        relatorio_consolidado_xlsx_emei,
    ]
    ordenados = get_solicitacoes_ordenadas(solicitacoes, tipos_de_unidade)
    assert isinstance(ordenados, list)
    assert ordenados[0].escola.nome == relatorio_consolidado_xlsx_emei.escola.nome
    assert ordenados[1].escola.nome == solicitacao_escola_ceuemei.escola.nome


def test_processa_periodo_campo_unidade_emef(relatorio_consolidado_xlsx_emef):
    valores_iniciais = [
        relatorio_consolidado_xlsx_emef.escola.tipo_unidade.iniciais,
        relatorio_consolidado_xlsx_emef.escola.codigo_eol,
        relatorio_consolidado_xlsx_emef.escola.nome,
    ]
    periodos_escolares = PeriodoEscolar.objects.all().values_list("nome", flat=True)
    dietas_especiais = CategoriaMedicao.objects.filter(
        nome__icontains=CategoriaMedicao.CATEGORIA_CONTEM_DIETA_ESPECIAL
    ).values_list("nome", flat=True)

    manha_refeicao = _processa_periodo_campo(
        relatorio_consolidado_xlsx_emef,
        "MANHA",
        "refeicao",
        valores_iniciais,
        dietas_especiais,
        periodos_escolares,
        False,
    )
    assert isinstance(manha_refeicao, list)
    assert len(manha_refeicao) == 4
    assert manha_refeicao == [
        TIPOS_UNIDADE_ESCOLAR.EMEF.value,
        "123456",
        NomesParaTesteEscola.EMEF_TESTE.value,
        125.0,
    ]

    solicitacao_kit_lanche = _processa_periodo_campo(
        relatorio_consolidado_xlsx_emef,
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
        "kit_lanche",
        valores_iniciais,
        dietas_especiais,
        periodos_escolares,
        False,
    )
    assert isinstance(solicitacao_kit_lanche, list)
    assert len(solicitacao_kit_lanche) == 5
    assert solicitacao_kit_lanche == [
        TIPOS_UNIDADE_ESCOLAR.EMEF.value,
        "123456",
        NomesParaTesteEscola.EMEF_TESTE.value,
        125.0,
        10,
    ]

    dieta_a_lanche = _processa_periodo_campo(
        relatorio_consolidado_xlsx_emef,
        DIETA_ESPECIAL_TIPO_A,
        "lanche_4h",
        valores_iniciais,
        dietas_especiais,
        periodos_escolares,
        False,
    )
    assert isinstance(dieta_a_lanche, list)
    assert len(dieta_a_lanche) == 6
    assert dieta_a_lanche == [
        TIPOS_UNIDADE_ESCOLAR.EMEF.value,
        "123456",
        NomesParaTesteEscola.EMEF_TESTE.value,
        125.0,
        10.0,
        20.0,
    ]


def test_processa_periodo_campo_unidade_emei(relatorio_consolidado_xlsx_emei):
    valores_iniciais = [
        relatorio_consolidado_xlsx_emei.escola.tipo_unidade.iniciais,
        relatorio_consolidado_xlsx_emei.escola.codigo_eol,
        relatorio_consolidado_xlsx_emei.escola.nome,
    ]
    periodos_escolares = PeriodoEscolar.objects.all().values_list("nome", flat=True)
    dietas_especiais = CategoriaMedicao.objects.filter(
        nome__icontains=CategoriaMedicao.CATEGORIA_CONTEM_DIETA_ESPECIAL
    ).values_list("nome", flat=True)

    manha_refeicao = _processa_periodo_campo(
        relatorio_consolidado_xlsx_emei,
        "MANHA",
        "refeicao",
        valores_iniciais,
        dietas_especiais,
        periodos_escolares,
        False,
    )
    assert isinstance(manha_refeicao, list)
    assert len(manha_refeicao) == 4
    assert manha_refeicao == [
        TIPOS_UNIDADE_ESCOLAR.EMEI.value,
        "987654",
        NomesParaTesteEscola.EMEI_TESTE.value,
        150.0,
    ]

    solicitacao_kit_lanche = _processa_periodo_campo(
        relatorio_consolidado_xlsx_emei,
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
        "kit_lanche",
        valores_iniciais,
        dietas_especiais,
        periodos_escolares,
        False,
    )
    assert isinstance(solicitacao_kit_lanche, list)
    assert len(solicitacao_kit_lanche) == 5
    assert solicitacao_kit_lanche == [
        TIPOS_UNIDADE_ESCOLAR.EMEI.value,
        "987654",
        NomesParaTesteEscola.EMEI_TESTE.value,
        150.0,
        5.0,
    ]

    dieta_a_lanche = _processa_periodo_campo(
        relatorio_consolidado_xlsx_emei,
        DIETA_ESPECIAL_TIPO_A,
        "lanche_4h",
        valores_iniciais,
        dietas_especiais,
        periodos_escolares,
        False,
    )
    assert isinstance(dieta_a_lanche, list)
    assert len(dieta_a_lanche) == 6
    assert dieta_a_lanche == [
        TIPOS_UNIDADE_ESCOLAR.EMEI.value,
        "987654",
        NomesParaTesteEscola.EMEI_TESTE.value,
        150.0,
        5.0,
        40.0,
    ]


def test_define_filtro(relatorio_consolidado_xlsx_emef):
    periodos_escolares = PeriodoEscolar.objects.all().values_list("nome", flat=True)
    dietas_especiais = CategoriaMedicao.objects.filter(
        nome__icontains=CategoriaMedicao.CATEGORIA_CONTEM_DIETA_ESPECIAL
    ).values_list("nome", flat=True)

    manha = _define_filtro("MANHA", dietas_especiais, periodos_escolares)
    assert isinstance(manha, dict)
    assert "grupo__nome" not in manha
    assert "periodo_escolar__nome" in manha
    assert manha["periodo_escolar__nome"] == "MANHA"

    dieta_especial = _define_filtro(
        DIETA_ESPECIAL_TIPO_A, dietas_especiais, periodos_escolares
    )
    assert isinstance(dieta_especial, dict)
    assert "grupo__nome" not in dieta_especial
    assert "periodo_escolar__nome__in" in dieta_especial
    assert "grupo__nome__in" in dieta_especial
    assert dieta_especial["periodo_escolar__nome__in"] == periodos_escolares
    assert dieta_especial["grupo__nome__in"] == [
        GrupoMedicao.PROGRAMAS_E_PROJETOS,
        "ETEC",
    ]

    solicitacao = _define_filtro(
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO, dietas_especiais, periodos_escolares
    )
    assert isinstance(solicitacao, dict)
    assert "periodo_escolar__nome" not in solicitacao
    assert "grupo__nome" in solicitacao
    assert solicitacao["grupo__nome"] == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO


def test_get_total_pagamento_unidade_emef(relatorio_consolidado_xlsx_emef):
    medicoes = relatorio_consolidado_xlsx_emef.medicoes.all().order_by(
        "periodo_escolar__nome"
    )
    medicao_manha = medicoes[0]
    tipos_unidades = TIPOS_UNIDADE_ESCOLAR.EMEF.value
    total_refeicao = _get_total_pagamento(
        medicao_manha, "total_refeicoes_pagamento", tipos_unidades
    )
    assert total_refeicao == 125
    total_sobremesa = _get_total_pagamento(
        medicao_manha, "total_sobremesas_pagamento", tipos_unidades
    )
    assert total_sobremesa == 125


def test_get_total_pagamento_unidade_emei(relatorio_consolidado_xlsx_emei):
    medicoes = relatorio_consolidado_xlsx_emei.medicoes.all().order_by(
        "periodo_escolar__nome"
    )
    medicao_manha = medicoes[0]
    tipos_unidades = TIPOS_UNIDADE_ESCOLAR.EMEI.value
    total_refeicao = _get_total_pagamento(
        medicao_manha, "total_refeicoes_pagamento", tipos_unidades
    )
    assert total_refeicao == 150
    total_sobremesa = _get_total_pagamento(
        medicao_manha, "total_sobremesas_pagamento", tipos_unidades
    )
    assert total_sobremesa == 150


def test_processa_dieta_especial(relatorio_consolidado_xlsx_emef):
    periodo = "MANHA"
    filtros = {"periodo_escolar__nome": periodo}
    campo = "refeicao"
    total = processa_dieta_especial(
        relatorio_consolidado_xlsx_emef, filtros, campo, periodo
    )
    assert total == "-"

    periodo = GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    filtros = {"grupo__nome": periodo}
    campo = "kit_lanche"
    total = processa_dieta_especial(
        relatorio_consolidado_xlsx_emef, filtros, campo, periodo
    )
    assert total == "-"

    periodos_escolares = PeriodoEscolar.objects.all().values_list("nome", flat=True)
    filtros = {"periodo_escolar__nome__in": periodos_escolares}
    periodo = DIETA_ESPECIAL_TIPO_A
    campo = "lanche_4h"
    total = processa_dieta_especial(
        relatorio_consolidado_xlsx_emef, filtros, campo, periodo
    )
    assert math.isclose(total, 20.0, rel_tol=1e-9)


def test_pocessa_dieta_especial_etc_programas_e_projetos(
    solicitacao_medicao_inicial_dietas,
):
    periodos_escolares = PeriodoEscolar.objects.all().values_list("nome", flat=True)
    filtros = {
        "periodo_escolar__nome__in": periodos_escolares,
        "grupo__nome__in": [GrupoMedicao.PROGRAMAS_E_PROJETOS, "ETEC"],
    }
    campo = "lanche_4h"
    total = processa_dieta_especial(
        solicitacao_medicao_inicial_dietas, filtros, campo, DIETA_ESPECIAL_TIPO_A
    )
    assert math.isclose(total, 80.0, rel_tol=1e-9)
    total = processa_dieta_especial(
        solicitacao_medicao_inicial_dietas, filtros, campo, DIETA_ESPECIAL_TIPO_B
    )
    assert math.isclose(total, 80.0, rel_tol=1e-9)

    campo = "refeicao"
    total = processa_dieta_especial(
        solicitacao_medicao_inicial_dietas, filtros, campo, DIETA_ESPECIAL_TIPO_A
    )
    assert math.isclose(total, 80.0, rel_tol=1e-9)
    total = processa_dieta_especial(
        solicitacao_medicao_inicial_dietas, filtros, campo, DIETA_ESPECIAL_TIPO_B
    )
    assert total == "-"


def test_processa_periodo_regular(relatorio_consolidado_xlsx_emef):
    periodo = "MANHA"
    filtros = {"periodo_escolar__nome": periodo}
    campo = "refeicao"
    total = processa_periodo_regular(
        relatorio_consolidado_xlsx_emef, filtros, campo, periodo
    )
    assert math.isclose(total, 125.0, rel_tol=1e-9)

    periodo = GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    filtros = {"grupo__nome": periodo}
    campo = "kit_lanche"
    total = processa_periodo_regular(
        relatorio_consolidado_xlsx_emef, filtros, campo, periodo
    )
    assert total == 10


def test_calcula_soma_medicao(relatorio_consolidado_xlsx_emef):
    medicoes = relatorio_consolidado_xlsx_emef.medicoes.all().order_by(
        "periodo_escolar__nome"
    )
    medicao_manha = medicoes[0]
    medicao_solicitacao = medicoes[1]

    campo = "refeicao"
    categoria = [CategoriaMedicao.ALIMENTACAO]
    total = _calcula_soma_medicao(medicao_manha, campo, categoria)
    assert math.isclose(total, 125.0, rel_tol=1e-9)

    campo = "kit_lanche"
    categoria = [CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO]
    total = _calcula_soma_medicao(medicao_solicitacao, campo, categoria)
    assert math.isclose(total, 10.0, rel_tol=1e-9)

    campo = "lanche_4h"
    categoria = [
        DIETA_ESPECIAL_TIPO_A,
        CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
    ]
    total = _calcula_soma_medicao(medicao_manha, campo, categoria)
    assert math.isclose(total, 20.0, rel_tol=1e-9)


def test_total_pagamento_emef(relatorio_consolidado_xlsx_emef):
    medicoes = relatorio_consolidado_xlsx_emef.medicoes.all().order_by(
        "periodo_escolar__nome"
    )
    medicao_manha = medicoes[0]
    total_refeicao = _total_pagamento_emef(medicao_manha, "total_refeicoes_pagamento")
    assert total_refeicao == 125
    total_sobremesa = _total_pagamento_emef(medicao_manha, "total_sobremesas_pagamento")
    assert total_sobremesa == 125


def test_total_pagamento_emei(relatorio_consolidado_xlsx_emei):
    medicoes = relatorio_consolidado_xlsx_emei.medicoes.all().order_by(
        "periodo_escolar__nome"
    )
    medicao_manha = medicoes[0]
    total_refeicao = _total_pagamento_emei(medicao_manha, "total_refeicoes_pagamento")
    assert total_refeicao == 150
    total_sobremesa = _total_pagamento_emei(medicao_manha, "total_sobremesas_pagamento")
    assert total_sobremesa == 150


def test_unificar_dietas_tipo_a():
    dietas_alimentacoes = {
        DIETA_ESPECIAL_TIPO_A: ["lanche", "lanche_4h"],
        CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS: [
            "lanche",
            "lanche_4h",
            "refeicao",
        ],
        DIETA_ESPECIAL_TIPO_B: ["lanche", "lanche_4h"],
    }
    resultado = _unificar_dietas_tipo_a(dietas_alimentacoes)
    assert DIETA_ESPECIAL_TIPO_A in resultado
    assert DIETA_ESPECIAL_TIPO_B in resultado
    assert (
        CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS
        not in resultado
    )
    assert len(resultado[DIETA_ESPECIAL_TIPO_A]) == 5


def test_unificar_dietas_tipo_a_sem_dieta_enteral():
    dietas_alimentacoes = {
        DIETA_ESPECIAL_TIPO_A: ["lanche", "lanche_4h"],
        DIETA_ESPECIAL_TIPO_B: ["lanche", "lanche_4h"],
    }
    resultado = _unificar_dietas_tipo_a(dietas_alimentacoes)
    assert DIETA_ESPECIAL_TIPO_A in resultado
    assert DIETA_ESPECIAL_TIPO_B in resultado
    assert (
        CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS
        not in resultado
    )
    assert len(resultado[DIETA_ESPECIAL_TIPO_A]) == 2


def test_unificar_dietas_tipo_a_sem_dieta_principal():
    dietas_alimentacoes = {
        CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS: [
            "lanche",
            "lanche_4h",
            "refeicao",
        ],
        DIETA_ESPECIAL_TIPO_B: ["lanche", "lanche_4h"],
    }
    resultado = _unificar_dietas_tipo_a(dietas_alimentacoes)
    assert DIETA_ESPECIAL_TIPO_A in resultado
    assert DIETA_ESPECIAL_TIPO_B in resultado
    assert (
        CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS
        not in resultado
    )
    assert len(resultado[DIETA_ESPECIAL_TIPO_A]) == 3


def test_unificar_dietas_tipo_a_sem_dietas_do_tipo_a():
    dietas_alimentacoes = {
        DIETA_ESPECIAL_TIPO_B: ["lanche", "lanche_4h"],
    }
    resultado = _unificar_dietas_tipo_a(dietas_alimentacoes)
    assert DIETA_ESPECIAL_TIPO_A not in resultado
    assert DIETA_ESPECIAL_TIPO_B in resultado
    assert (
        CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS
        not in resultado
    )


def _cria_medicao_extraordinaria(solicitacao, categoria, valor="7"):
    grupo = baker.make(
        "GrupoMedicao",
        nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
    )
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
    )
    baker.make(
        "ValorMedicao",
        dia="05",
        nome_campo="lanche_emergencial",
        medicao=medicao,
        categoria_medicao=categoria,
        valor=valor,
    )
    return medicao


def test_processa_solicitacoes_soma_lanche_emergencial_extraordinario(
    relatorio_consolidado_xlsx_emef, categoria_medicao_solicitacoes_alimentacao
):
    solicitacao = relatorio_consolidado_xlsx_emef
    _cria_medicao_extraordinaria(
        solicitacao, categoria_medicao_solicitacoes_alimentacao, valor="7"
    )

    filtros = {"grupo__nome": GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO}
    total = processa_periodo_regular(
        solicitacao,
        filtros,
        "lanche_emergencial",
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
    )

    assert math.isclose(total, 17.0, rel_tol=1e-9)


def test_processa_solicitacoes_kit_lanche_nao_soma_extraordinario(
    relatorio_consolidado_xlsx_emef, categoria_medicao_solicitacoes_alimentacao
):
    solicitacao = relatorio_consolidado_xlsx_emef
    _cria_medicao_extraordinaria(
        solicitacao, categoria_medicao_solicitacoes_alimentacao, valor="7"
    )

    filtros = {"grupo__nome": GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO}
    total = processa_periodo_regular(
        solicitacao, filtros, "kit_lanche", GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    )

    assert math.isclose(total, 10.0, rel_tol=1e-9)


def test_get_alimentacoes_por_periodo_ignora_medicao_extraordinaria(
    relatorio_consolidado_xlsx_emef, categoria_medicao_solicitacoes_alimentacao
):
    solicitacao = relatorio_consolidado_xlsx_emef
    _cria_medicao_extraordinaria(
        solicitacao, categoria_medicao_solicitacoes_alimentacao
    )

    colunas = get_alimentacoes_por_periodo([solicitacao])

    assert not any(
        tupla[0] == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
        for tupla in colunas
    )
    assert sum(1 for tupla in colunas if tupla[1] == "lanche_emergencial") == 1


def test_get_alimentacoes_por_periodo_cria_coluna_extraordinaria_sem_solicitacoes(
    solicitacao_relatorio_consolidado_grupo_emef,
    categoria_medicao_solicitacoes_alimentacao,
):
    solicitacao = solicitacao_relatorio_consolidado_grupo_emef
    _cria_medicao_extraordinaria(
        solicitacao, categoria_medicao_solicitacoes_alimentacao
    )

    colunas = get_alimentacoes_por_periodo([solicitacao])

    assert not any(
        tupla[0] == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
        for tupla in colunas
    )
    assert (
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
        "lanche_emergencial",
    ) in colunas


def _criar_escola_aberta_no_relatorio(solicitacao, categoria_medicao, valores_por_dia):
    tipos_alimentacao = [
        baker.make("TipoAlimentacao", nome=nome)
        for nome in ["Lanche", "Lanche 4h", "Refeição", "Sobremesa"]
    ]
    cadastro = baker.make(
        "EscolaAberta",
        data_inicial=datetime.date(2025, 4, 1),
        data_final=datetime.date(2025, 4, 30),
        dias_semana=["0", "1", "2", "3", "4"],
    )
    unidade = baker.make(
        "EscolaAbertaUnidadeParticipante",
        escola_aberta=cadastro,
        lote=solicitacao.escola.lote,
        unidade_educacional=solicitacao.escola,
        num_participantes=10,
    )
    unidade.tipos_alimentacao.set(tipos_alimentacao)

    grupo, _ = GrupoMedicao.objects.get_or_create(
        nome=GrupoMedicao.ESCOLA_ABERTA,
        defaults={"ativo": True},
    )
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )

    for dia, valores in valores_por_dia.items():
        for nome_campo, valor in valores.items():
            baker.make(
                "ValorMedicao",
                medicao=medicao,
                dia=dia,
                nome_campo=nome_campo,
                categoria_medicao=categoria_medicao,
                valor=str(valor),
            )

    return medicao


def test_ordem_do_agrupamento_escola_aberta_no_consolidado():
    ordem = ORDEM_HEADERS_EMEI_EMEF

    assert (
        ordem[GrupoMedicao.PROGRAMAS_E_PROJETOS]
        < ordem[GrupoMedicao.ESCOLA_ABERTA]
        < ordem[DIETA_ESPECIAL_TIPO_A]
    )


def test_get_alimentacoes_por_periodo_inclui_escola_aberta(
    relatorio_consolidado_xlsx_emef,
    categoria_medicao,
    grupo_programas_e_projetos,
):
    solicitacao = relatorio_consolidado_xlsx_emef
    _criar_escola_aberta_no_relatorio(
        solicitacao,
        categoria_medicao,
        {
            "01": {
                "participantes": 10,
                "lanche": 6,
                "lanche_4h": 4,
                "refeicao": 8,
                "repeticao_refeicao": 5,
                "sobremesa": 7,
                "repeticao_sobremesa": 6,
            }
        },
    )
    medicao_programas = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo_programas_e_projetos,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    baker.make(
        "ValorMedicao",
        medicao=medicao_programas,
        dia="01",
        nome_campo="lanche",
        categoria_medicao=categoria_medicao,
        valor="1",
    )

    colunas = get_alimentacoes_por_periodo([solicitacao])

    campos_escola_aberta = [
        campo for grupo, campo in colunas if grupo == GrupoMedicao.ESCOLA_ABERTA
    ]
    assert campos_escola_aberta == [
        "lanche",
        "lanche_4h",
        "refeicao",
        "repeticao_refeicao",
        "total_refeicoes_pagamento",
        "sobremesa",
        "repeticao_sobremesa",
        "total_sobremesas_pagamento",
    ]

    grupos = list(dict.fromkeys(grupo for grupo, _ in colunas))
    assert (
        grupos.index(GrupoMedicao.PROGRAMAS_E_PROJETOS)
        < grupos.index(GrupoMedicao.ESCOLA_ABERTA)
        < grupos.index(DIETA_ESPECIAL_TIPO_A)
    )


def test_processa_escola_aberta_aplica_regras_de_pagamento(
    relatorio_consolidado_xlsx_emef, categoria_medicao
):
    solicitacao = relatorio_consolidado_xlsx_emef
    _criar_escola_aberta_no_relatorio(
        solicitacao,
        categoria_medicao,
        {
            "01": {
                "participantes": 10,
                "lanche": 6,
                "lanche_4h": 4,
                "refeicao": 8,
                "repeticao_refeicao": 5,
                "sobremesa": 7,
                "repeticao_sobremesa": 6,
            },
            "02": {
                "participantes": 5,
                "lanche": 1,
                "lanche_4h": 1,
                "refeicao": 3,
                "repeticao_refeicao": 4,
                "sobremesa": 2,
                "repeticao_sobremesa": 4,
            },
        },
    )

    assert processa_escola_aberta(solicitacao, "lanche") == 7
    assert processa_escola_aberta(solicitacao, "refeicao") == 11
    assert processa_escola_aberta(solicitacao, "repeticao_refeicao") == 9
    assert processa_escola_aberta(solicitacao, "sobremesa") == 9
    assert processa_escola_aberta(solicitacao, "repeticao_sobremesa") == 10
    assert processa_escola_aberta(solicitacao, "total_refeicoes_pagamento") == 15
    assert processa_escola_aberta(solicitacao, "total_sobremesas_pagamento") == 15
    assert processa_escola_aberta(solicitacao, "campo_sem_apontamento") == "-"


def test_processa_escola_aberta_respeita_intervalo_de_dias(
    relatorio_consolidado_xlsx_emef, categoria_medicao
):
    solicitacao = relatorio_consolidado_xlsx_emef
    _criar_escola_aberta_no_relatorio(
        solicitacao,
        categoria_medicao,
        {
            "01": {
                "participantes": 10,
                "refeicao": 8,
                "repeticao_refeicao": 5,
            },
            "02": {
                "participantes": 10,
                "refeicao": 6,
                "repeticao_refeicao": 6,
            },
        },
    )

    query_params = {"data_inicial": "2025-04-01", "data_final": "2025-04-01"}

    assert (
        processa_escola_aberta(solicitacao, "total_refeicoes_pagamento", query_params)
        == 10
    )


def test_consolidado_escola_aberta_para_ceu_gestao(
    escola_ceu_gestao, categoria_medicao
):
    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_ceu_gestao,
        mes="04",
        ano="2025",
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    _criar_escola_aberta_no_relatorio(
        solicitacao,
        categoria_medicao,
        {
            "01": {
                "participantes": 10,
                "refeicao": 8,
                "repeticao_refeicao": 5,
            }
        },
    )

    colunas = get_alimentacoes_por_periodo([solicitacao])

    assert any(grupo == GrupoMedicao.ESCOLA_ABERTA for grupo, _ in colunas)
    assert processa_escola_aberta(solicitacao, "refeicao") == 8
    assert processa_escola_aberta(solicitacao, "total_refeicoes_pagamento") == 10
