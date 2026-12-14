import math

from django.db.models import FloatField, Q, Sum
from django.db.models.functions import Cast

from src.core.models import PeriodoEscolar
from src.dados_comuns.constants import (
    DIETA_ESPECIAL_TIPO_A,
    DIETA_ESPECIAL_TIPO_B,
    NOMES_CAMPOS,
    ORDEM_CAMPOS,
    ORDEM_HEADERS_EMEI_EMEF,
    ORDEM_UNIDADES_GRUPO_EMEF,
    ORDEM_UNIDADES_GRUPO_EMEI,
)
from src.escola_aberta.services import obter_unidade_escola_aberta_por_mes_ano
from src.medicao_inicial.models import GrupoMedicao
from src.medicao_inicial.services.ordenacao_unidades import ordenar_unidades
from src.medicao_inicial.services.utils import (
    calcula_soma_medicoes,
    filtra_queryset_pelo_intervalo_de_dias,
    generate_columns,
    gera_colunas_alimentacao,
    get_categorias_dietas,
    get_lista_dias_periodo,
    get_medicoes_para_campo_solicitacoes,
    get_nome_periodo_consolidado,
    get_valores_iniciais,
    todas_medicoes_sem_lancamentos,
    update_dietas_alimentacoes,
    update_periodos_alimentacoes,
)

from ..models import CategoriaMedicao

MEDICAO_CATEGORIA_ALIMENTACAO = CategoriaMedicao.ALIMENTACAO

CAMPOS_PAGAMENTO_ESCOLA_ABERTA = {
    "total_refeicoes_pagamento": ("refeicao", "repeticao_refeicao"),
    "total_sobremesas_pagamento": ("sobremesa", "repeticao_sobremesa"),
}


def get_alimentacoes_por_periodo(solicitacoes, query_params=None):
    periodos_alimentacoes = {}
    dietas_alimentacoes = {}

    for solicitacao in solicitacoes:
        for medicao in solicitacao.medicoes.all():
            nome_periodo = get_nome_periodo_consolidado(medicao)
            lista_alimentacoes = _get_lista_alimentacoes(
                medicao, nome_periodo, query_params
            )
            periodos_alimentacoes = update_periodos_alimentacoes(
                periodos_alimentacoes, nome_periodo, lista_alimentacoes
            )

            categorias_dietas = get_categorias_dietas(
                filtra_queryset_pelo_intervalo_de_dias(
                    medicao.valores_medicao, query_params
                )
            )

            for categoria in categorias_dietas:
                lista_alimentacoes_dietas = _get_lista_alimentacoes_dietas(
                    medicao, categoria, query_params
                )
                dietas_alimentacoes = update_dietas_alimentacoes(
                    dietas_alimentacoes, categoria, lista_alimentacoes_dietas
                )

    dietas_alimentacoes = _unificar_dietas_tipo_a(dietas_alimentacoes)
    dict_periodos_dietas = _sort_and_merge(periodos_alimentacoes, dietas_alimentacoes)
    columns = generate_columns(dict_periodos_dietas)

    return columns


def _get_lista_alimentacoes(medicao, nome_periodo, query_params=None):
    if nome_periodo == GrupoMedicao.ESCOLA_ABERTA:
        return _get_lista_alimentacoes_escola_aberta(medicao, query_params)

    lista_alimentacoes = _get_campos_com_apontamentos(medicao, query_params)

    if nome_periodo != GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO:
        lista_alimentacoes += [
            "total_refeicoes_pagamento",
            "total_sobremesas_pagamento",
        ]

    return lista_alimentacoes


def _get_campos_com_apontamentos(medicao, query_params=None):
    return sorted(
        filtra_queryset_pelo_intervalo_de_dias(medicao.valores_medicao, query_params)
        .exclude(
            Q(
                nome_campo__in=[
                    "observacoes",
                    "dietas_autorizadas",
                    "matriculados",
                    "frequencia",
                    "numero_de_alunos",
                ]
            )
            | Q(
                categoria_medicao__nome__icontains=CategoriaMedicao.CATEGORIA_CONTEM_DIETA_ESPECIAL
            )
        )
        .values_list("nome_campo", flat=True)
        .distinct()
    )


def _get_lista_alimentacoes_escola_aberta(medicao, query_params=None):
    """Campos do agrupamento Escola Aberta para o consolidado.

    Usa os tipos de alimentação cadastrados na unidade para garantir que
    colunas como Sobremesa apareçam mesmo quando não há apontamento no mês.
    Quando o cadastro não está mais disponível, usa os campos lançados.
    """
    from src.medicao_inicial.utils import _obter_campos_escola_aberta

    solicitacao = medicao.solicitacao_medicao_inicial
    unidade = obter_unidade_escola_aberta_por_mes_ano(
        solicitacao.escola.uuid,
        int(solicitacao.mes),
        int(solicitacao.ano),
    )

    if unidade:
        campos = _obter_campos_escola_aberta(unidade)[1:]
    else:
        campos = [
            campo
            for campo in _get_campos_com_apontamentos(medicao, query_params)
            if campo != "participantes"
        ]
        if "refeicao" in campos:
            campos.append("total_refeicoes_pagamento")
        if "sobremesa" in campos:
            campos.append("total_sobremesas_pagamento")

    return [campo for campo in campos if campo in ORDEM_CAMPOS]


def _get_lista_alimentacoes_dietas(medicao, categoria, query_params=None):
    return sorted(
        filtra_queryset_pelo_intervalo_de_dias(medicao.valores_medicao, query_params)
        .filter(categoria_medicao__nome=categoria)
        .exclude(
            nome_campo__in=[
                "dietas_autorizadas",
                "observacoes",
                "frequencia",
                "matriculados",
                "numero_de_alunos",
            ]
        )
        .values_list("nome_campo", flat=True)
        .distinct()
    )


def _unificar_dietas_tipo_a(dietas_alimentacoes):
    dieta_principal = DIETA_ESPECIAL_TIPO_A
    dieta_alternativa = (
        CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS
    )
    valor_principal = dietas_alimentacoes.get(dieta_principal, [])
    valor_alternativo = dietas_alimentacoes.get(dieta_alternativa, [])
    if valor_alternativo:
        dietas_alimentacoes[dieta_principal] = valor_principal + valor_alternativo
        dietas_alimentacoes.pop(dieta_alternativa, None)
    return dietas_alimentacoes


def _sort_and_merge(periodos_alimentacoes, dietas_alimentacoes):
    periodos_alimentacoes = {
        chave: sorted(list(set(valores)), key=lambda valor: ORDEM_CAMPOS.index(valor))
        for chave, valores in periodos_alimentacoes.items()
    }

    dietas_alimentacoes = {
        chave: sorted(list(set(valores)), key=lambda valor: ORDEM_CAMPOS.index(valor))
        for chave, valores in dietas_alimentacoes.items()
    }

    dict_periodos_dietas = {**periodos_alimentacoes, **dietas_alimentacoes}

    dict_periodos_dietas = dict(
        sorted(
            dict_periodos_dietas.items(),
            key=lambda item: ORDEM_HEADERS_EMEI_EMEF[item[0]],
        )
    )

    return dict_periodos_dietas


def get_valores_tabela(solicitacoes, colunas, query_params=None):
    dietas_especiais = CategoriaMedicao.objects.filter(
        nome__icontains=CategoriaMedicao.CATEGORIA_CONTEM_DIETA_ESPECIAL
    ).values_list("nome", flat=True)
    periodos_escolares = PeriodoEscolar.objects.all().values_list("nome", flat=True)
    valores = []
    for solicitacao in ordenar_unidades(solicitacoes):
        solictacao_sem_lancamento = todas_medicoes_sem_lancamentos(solicitacao)
        valores_solicitacao_atual = []
        valores_solicitacao_atual += get_valores_iniciais(solicitacao)
        for periodo, campo in colunas:
            valores_solicitacao_atual = _processa_periodo_campo(
                solicitacao,
                periodo,
                campo,
                valores_solicitacao_atual,
                dietas_especiais,
                periodos_escolares,
                solictacao_sem_lancamento,
                query_params,
            )
        valores.append(valores_solicitacao_atual)
    return valores


def get_solicitacoes_ordenadas(solicitacoes, tipos_de_unidade):
    if set(tipos_de_unidade).issubset(ORDEM_UNIDADES_GRUPO_EMEF):
        ordem_unidades = ORDEM_UNIDADES_GRUPO_EMEF
    else:
        ordem_unidades = ORDEM_UNIDADES_GRUPO_EMEI

    return sorted(
        solicitacoes,
        key=lambda k: ordem_unidades[k.escola.tipo_unidade.iniciais],
    )


def _processa_periodo_campo(
    solicitacao,
    periodo,
    campo,
    valores,
    dietas_especiais,
    periodos_escolares,
    solictacao_sem_lancamento,
    query_params=None,
):

    if solictacao_sem_lancamento:
        valores.append("SL")
        return valores

    filtros = _define_filtro(periodo, dietas_especiais, periodos_escolares)

    try:
        if periodo in dietas_especiais:
            total = processa_dieta_especial(
                solicitacao, filtros, campo, periodo, query_params
            )
        else:
            total = processa_periodo_regular(
                solicitacao, filtros, campo, periodo, query_params=query_params
            )
        valores.append(total)
    except Exception:
        valores.append("-")
    return valores


def _define_filtro(periodo, dietas_especiais, periodos_escolares):
    filtros = {}
    if periodo in [
        GrupoMedicao.PROGRAMAS_E_PROJETOS,
        "ETEC",
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
        GrupoMedicao.ESCOLA_ABERTA,
    ]:
        filtros["grupo__nome"] = periodo
    elif periodo in dietas_especiais:
        filtros["periodo_escolar__nome__in"] = periodos_escolares
        filtros["grupo__nome__in"] = [GrupoMedicao.PROGRAMAS_E_PROJETOS, "ETEC"]
    else:
        filtros["periodo_escolar__nome"] = periodo
    return filtros


def processa_dieta_especial(solicitacao, filtros, campo, periodo, query_params=None):
    condicoes = Q()
    for filtro, valor in filtros.items():
        condicoes = condicoes | Q(**{filtro: valor})

    medicoes = solicitacao.medicoes.filter(condicoes)
    if not medicoes.exists():
        return "-"

    categorias = (
        [
            DIETA_ESPECIAL_TIPO_A,
            CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
        ]
        if periodo == DIETA_ESPECIAL_TIPO_A
        else [periodo]
    )
    total = 0.0
    for medicao in medicoes:
        soma = _calcula_soma_medicao(medicao, campo, categorias, query_params)
        if soma is not None:
            total += soma

    return "-" if math.isclose(total, 0.0, rel_tol=1e-9) else total


def processa_periodo_regular(
    solicitacao, filtros, campo, periodo, query_params=None, tipo_unidade=None
):
    if periodo == GrupoMedicao.ESCOLA_ABERTA:
        return processa_escola_aberta(solicitacao, campo, query_params)

    if periodo == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO:
        medicoes = get_medicoes_para_campo_solicitacoes(solicitacao, campo)
        soma = calcula_soma_medicoes(medicoes, campo, [periodo.upper()], query_params)
        return soma if soma is not None else "-"

    medicao = solicitacao.medicoes.get(**filtros)

    iniciais = (
        solicitacao.escola.tipo_unidade.iniciais
        if tipo_unidade is None
        else tipo_unidade
    )
    if campo in ["total_refeicoes_pagamento", "total_sobremesas_pagamento"]:
        return _get_total_pagamento(medicao, campo, iniciais, query_params)

    soma = _calcula_soma_medicao(
        medicao, campo, [MEDICAO_CATEGORIA_ALIMENTACAO], query_params
    )
    return soma if soma is not None else "-"


def processa_escola_aberta(solicitacao, campo, query_params=None):
    from src.medicao_inicial.utils import _obter_valores_escola_aberta

    valores = _obter_valores_escola_aberta(solicitacao)
    if not valores:
        return "-"

    dias = get_lista_dias_periodo(solicitacao.mes, solicitacao.ano, query_params)
    if campo in CAMPOS_PAGAMENTO_ESCOLA_ABERTA:
        return _total_pagamento_escola_aberta(valores, campo, dias)

    return _total_campo_escola_aberta(valores, campo, dias)


def _total_campo_escola_aberta(valores, campo, dias):
    from src.medicao_inicial.utils import _valor_inteiro_escola_aberta

    if not _possui_apontamento_escola_aberta(valores, (campo,), dias):
        return "-"

    return sum(
        _valor_inteiro_escola_aberta(valores, campo, f"{dia:02d}") for dia in dias
    )


def _total_pagamento_escola_aberta(valores, campo, dias):
    from src.medicao_inicial.utils import (
        _valor_campo_escola_aberta,
        _valor_inteiro_escola_aberta,
    )

    campos_oferta = CAMPOS_PAGAMENTO_ESCOLA_ABERTA[campo]
    if not _possui_apontamento_escola_aberta(valores, campos_oferta, dias):
        return "-"

    total = 0
    for dia in dias:
        dia_formatado = f"{dia:02d}"
        participantes = _valor_inteiro_escola_aberta(
            valores, "participantes", dia_formatado
        )
        total += _valor_campo_escola_aberta(
            campo, valores, dia_formatado, participantes
        )
    return total


def _possui_apontamento_escola_aberta(valores, campos, dias):
    return any((campo, f"{dia:02d}") in valores for dia in dias for campo in campos)


def _calcula_soma_medicao(medicao, campo, categorias, query_params=None):
    return (
        filtra_queryset_pelo_intervalo_de_dias(medicao.valores_medicao, query_params)
        .filter(nome_campo=campo, categoria_medicao__nome__in=categorias)
        .annotate(valor_float=Cast("valor", output_field=FloatField()))
        .aggregate(total=Sum("valor_float"))["total"]
    )


def _get_total_pagamento(medicao, nome_campo, tipo_unidade, query_params=None):
    if tipo_unidade in ORDEM_UNIDADES_GRUPO_EMEF.keys():
        return _total_pagamento_emef(medicao, nome_campo, query_params)
    elif tipo_unidade in ORDEM_UNIDADES_GRUPO_EMEI.keys():
        return _total_pagamento_emei(medicao, nome_campo, query_params)


def _obter_valor_comparativo(matriculados, numero_de_alunos):
    if matriculados:
        return matriculados.valor
    return numero_de_alunos.valor if numero_de_alunos else 0


def calcula_totais_pagamento_emef(
    primeira_oferta, repeticao_primeira, segunda_oferta, repeticao_segunda, medicao, dia
):
    categoria = MEDICAO_CATEGORIA_ALIMENTACAO
    if medicao.solicitacao_medicao_inicial.recreio_nas_ferias is None:
        matriculados = medicao.valores_medicao.filter(
            nome_campo="matriculados", dia=f"{dia:02d}"
        ).first()
        numero_de_alunos = medicao.valores_medicao.filter(
            nome_campo="numero_de_alunos", dia=f"{dia:02d}"
        ).first()
        valor_comparativo = _obter_valor_comparativo(matriculados, numero_de_alunos)
    else:
        participantes = medicao.valores_medicao.filter(
            nome_campo="participantes", dia=f"{dia:02d}"
        ).first()
        valor_comparativo = participantes.valor if participantes else 0

    refeicao = medicao.valores_medicao.filter(
        nome_campo=primeira_oferta, dia=f"{dia:02d}", categoria_medicao__nome=categoria
    ).first()
    repeticao_refeicao = medicao.valores_medicao.filter(
        nome_campo=repeticao_primeira,
        dia=f"{dia:02d}",
        categoria_medicao__nome=categoria,
    ).first()

    valor_refeicao = refeicao.valor if refeicao else 0
    valor_repeticao_refeicao = repeticao_refeicao.valor if repeticao_refeicao else 0

    total_refeicao = int(valor_refeicao) + int(valor_repeticao_refeicao)
    total_refeicao = min(int(total_refeicao), int(valor_comparativo))

    segunda_refeicao = medicao.valores_medicao.filter(
        nome_campo=segunda_oferta, dia=f"{dia:02d}", categoria_medicao__nome=categoria
    ).first()
    repeticao_segunda_refeicao = medicao.valores_medicao.filter(
        nome_campo=repeticao_segunda,
        dia=f"{dia:02d}",
        categoria_medicao__nome=categoria,
    ).first()

    valor_segunda_refeicao = segunda_refeicao.valor if segunda_refeicao else 0
    valor_repeticao_segunda_refeicao = (
        repeticao_segunda_refeicao.valor if repeticao_segunda_refeicao else 0
    )

    total_segunda_refeicao = int(valor_segunda_refeicao) + int(
        valor_repeticao_segunda_refeicao
    )
    total_segunda_refeicao = min(int(total_segunda_refeicao), int(valor_comparativo))

    return total_refeicao + total_segunda_refeicao


def _total_pagamento_emef(medicao, nome_campo, query_params=None):
    """
    Para EMEF: O total é sempre menor valor entre os matriculados e o que foi servido.
    """
    mes = medicao.solicitacao_medicao_inicial.mes
    ano = medicao.solicitacao_medicao_inicial.ano
    total_pagamento = 0

    for dia in get_lista_dias_periodo(mes, ano, query_params):
        if nome_campo == "total_refeicoes_pagamento":
            total_pagamento += calcula_totais_pagamento_emef(
                "refeicao",
                "repeticao_refeicao",
                "2_refeicao_1_oferta",
                "repeticao_2_refeicao",
                medicao,
                dia,
            )
        elif nome_campo == "total_sobremesas_pagamento":
            total_pagamento += calcula_totais_pagamento_emef(
                "sobremesa",
                "repeticao_sobremesa",
                "2_sobremesa_1_oferta",
                "repeticao_2_sobremesa",
                medicao,
                dia,
            )

    return total_pagamento


def _total_pagamento_emei(medicao, nome_campo, query_params=None):
    """
    Para EMEI: o que vai pagamento é só o que foi servido em "refeicao" e "2_refeicao_1_oferta"
    """
    campos_refeicoes = [
        "refeicao",
        "2_refeicao_1_oferta",
    ]
    campos_sobremesas = [
        "sobremesa",
        "2_sobremesa_1_oferta",
    ]
    lista_campos = (
        campos_refeicoes
        if nome_campo == "total_refeicoes_pagamento"
        else campos_sobremesas
    )

    total_pagamento = (
        filtra_queryset_pelo_intervalo_de_dias(medicao.valores_medicao, query_params)
        .filter(
            nome_campo__in=lista_campos,
            categoria_medicao__nome=MEDICAO_CATEGORIA_ALIMENTACAO,
        )
        .annotate(valor_float=Cast("valor", output_field=FloatField()))
        .aggregate(total=Sum("valor_float"))
    )

    return total_pagamento["total"]


def insere_tabela_periodos_na_planilha(aba, colunas, linhas, writer):
    df = gera_colunas_alimentacao(aba, colunas, linhas, writer, NOMES_CAMPOS)
    return df


def ajusta_layout_tabela(workbook, worksheet, df):

    estilo_base = {
        "align": "center",
        "valign": "vcenter",
        "border": 1,
        "border_color": "#999999",
    }
    formatacao_base = {
        **estilo_base,
        "font_color": "#FFFFFF",
        "bold": True,
    }

    formatacao_manha = workbook.add_format({**formatacao_base, "bg_color": "#198459"})
    formatacao_tarde = workbook.add_format({**formatacao_base, "bg_color": "#D06D12"})
    formatacao_integral = workbook.add_format(
        {**formatacao_base, "bg_color": "#2F80ED"}
    )
    formatacao_noite = workbook.add_format({**formatacao_base, "bg_color": "#B40C02"})
    formatacao_vespertino = workbook.add_format(
        {**formatacao_base, "bg_color": "#C13FD6"}
    )
    formatacao_intermediario = workbook.add_format(
        {**formatacao_base, "bg_color": "#2F80ED"}
    )
    formatacao_programas = workbook.add_format(
        {**formatacao_base, "bg_color": "#72BC17"}
    )
    formatacao_escola_aberta = workbook.add_format(
        {**formatacao_base, "bg_color": "#3D9DAD"}
    )
    formatacao_etec = workbook.add_format({**formatacao_base, "bg_color": "#DE9524"})
    formatacao_dieta_a = workbook.add_format({**formatacao_base, "bg_color": "#198459"})
    formatacao_dieta_b = workbook.add_format({**formatacao_base, "bg_color": "#20AA73"})

    formatacao_level2 = workbook.add_format(
        {
            **formatacao_base,
            "bg_color": "#F7FBF9",
            "font_color": "#000000",
            "text_wrap": True,
        }
    )

    formatacao_level1 = {
        "": formatacao_level2,
        "MANHA": formatacao_manha,
        "TARDE": formatacao_tarde,
        "INTEGRAL": formatacao_integral,
        "NOITE": formatacao_noite,
        "VESPERTINO": formatacao_vespertino,
        "INTERMEDIARIO": formatacao_intermediario,
        "PROGRAMAS E PROJETOS": formatacao_programas,
        "ESCOLA ABERTA": formatacao_escola_aberta,
        "ETEC": formatacao_etec,
        DIETA_ESPECIAL_TIPO_A: formatacao_dieta_a,
        DIETA_ESPECIAL_TIPO_B: formatacao_dieta_b,
    }

    for col_num, value in enumerate(df.columns.values):
        worksheet.write(2, col_num, value[0], formatacao_level1[value[0]])
        worksheet.write(3, col_num, value[1], formatacao_level2)

    formato_dados = workbook.add_format(estilo_base)

    worksheet.set_column(0, len(df.columns) - 1, 15, formato_dados)
    worksheet.set_column(2, 2, 30, formato_dados)

    worksheet.set_row(4, None, None, {"hidden": True})
    worksheet.set_row(2, 25)
    worksheet.set_row(3, 40)
