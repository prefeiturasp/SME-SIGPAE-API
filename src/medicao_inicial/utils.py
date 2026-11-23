import calendar
import copy
import datetime
import json
import logging
import re
import unicodedata
from calendar import monthrange
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from functools import reduce
from typing import Any, Dict

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import FloatField, IntegerField, Q, QuerySet, Sum
from django.db.models.functions import Cast
from django.db.utils import IntegrityError
from django.template.loader import render_to_string
from django.utils import timezone
from unidecode import unidecode

from src.core.dias_letivos.models import DiaLetivoSIGPAE
from src.core.models import (
    Aluno,
    DiaCalendario,
    Escola,
    FaixaEtaria,
    GrupoUnidadeEscolar,
    LogAlunosMatriculadosFaixaEtariaDia,
    LogAlunosMatriculadosPeriodoEscola,
    Lote,
    PeriodoEscolar,
)
from src.core.utils import string_to_faixa
from src.dados_comuns.constants import (
    DIETA_ESPECIAL_TIPO_A,
    DIETA_ESPECIAL_TIPO_B,
    FORMATO_DATA_BRASILEIRO,
    MAX_COLUNAS,
    NOMES_CAMPOS,
    ORDEM_CAMPOS,
    ORDEM_PERIODOS_GRUPOS,
    ORDEM_PERIODOS_GRUPOS_CEI,
    ORDEM_PERIODOS_GRUPOS_CEMEI,
    ORDEM_PERIODOS_GRUPOS_EMEBS,
    ORDEM_UNIDADES_GRUPO_CEMEI,
    ORDEM_UNIDADES_GRUPO_CIEJA_CMCT,
    ORDEM_UNIDADES_GRUPO_EMEBS,
    ORDEM_UNIDADES_GRUPO_EMEF,
    ORDEM_UNIDADES_GRUPO_EMEI,
    TIPOS_ALIMENTACAO,
    TIPOS_TURMAS_EMEBS,
    TIPOS_UNIDADE_ESCOLAR,
    StringsHeadersTabelasSolicitacaoMedicaoPDF,
)
from src.dados_comuns.data_simulada import obter_data_atual
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.dados_comuns.utils import (
    convert_base64_to_contentfile,
    convert_image_to_base64,
)
from src.dieta_especial.logs_models.models import (
    LogQuantidadeDietasAutorizadas,
    LogQuantidadeDietasAutorizadasCEI,
    LogQuantidadeDietasAutorizadasRecreioNasFerias,
    LogQuantidadeDietasAutorizadasRecreioNasFeriasCEI,
)
from src.dieta_especial.solicitacao_dieta_especial.models import (
    ClassificacaoDieta,
    SolicitacaoDietaEspecial,
)
from src.escola_aberta.services import obter_unidade_escola_aberta_por_mes_ano
from src.inclusao_alimentacao.models import (
    GrupoInclusaoAlimentacaoNormal,
    InclusaoAlimentacaoNormal,
)
from src.kit_lanche.models import SolicitacaoKitLancheUnificada
from src.medicao_inicial.models import (
    AlimentacaoLancamentoEspecial,
    CategoriaMedicao,
    GrupoMedicao,
    Medicao,
    RelatorioFinanceiro,
    SolicitacaoMedicaoInicial,
    ValorMedicao,
)
from src.medicao_inicial.services.relatorio_consolidado_emebs import (
    _get_total_pagamento as _get_total_pagamento_emebs,
)
from src.medicao_inicial.services.relatorio_consolidado_emei_emef import (
    _total_pagamento_emef,
    _total_pagamento_emei,
)
from src.medicao_inicial.services.utils import (
    get_categorias_dietas,
)
from src.medicao_inicial.services.utils import get_nome_periodo as obter_nome_periodo
from src.paineis_consolidados.models import SolicitacoesEscola
from src.perfil.models.usuario import Usuario
from src.relatorios.utils import merge_pdf_com_rodape_assinatura
from src.terceirizada.models import Edital

logger = logging.getLogger(__name__)

CHAVE_ALIMENTACAO_REGULAR = CategoriaMedicao.ALIMENTACAO
TURMAS_EMEBS = ["INFANTIL", "FUNDAMENTAL"]
LANCHE_EMERGENCIAL = TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value.upper()
KIT_LANCHE = "KIT LANCHE"


GRUPO_COLABORADORES = "Colaboradores"


def process_single_anexo(anexo, usuario):
    anexo_proc = dict(anexo)
    nome = anexo_proc.get("nome", "")
    base64_str = anexo_proc.get("base64", "")

    if not should_process_pdf(nome, base64_str):
        return anexo_proc

    try:
        arquivo = convert_base64_to_contentfile(base64_str)
        logo_sipae = convert_image_to_base64(
            "src/relatorios/static/images/logo-sigpae.png", "png"
        )
        string_pdf_rodape = render_to_string(
            "rodape_assinatura_medicao_com_ocorrencia.html",
            {
                "imagem_convertida": logo_sipae,
                "usuario": usuario,
                "time": timezone.now(),
            },
        )
        arquivo_com_assinatura_base64 = merge_pdf_com_rodape_assinatura(
            arquivo, string_pdf_rodape
        )
        anexo_proc["base64"] = arquivo_com_assinatura_base64
    except Exception as e:
        # mantém o anexo original para que a lógica de negócio prossiga
        logger.warning(f"Falha ao processar assinatura do anexo: {e}", exc_info=True)

    return anexo_proc


def should_process_pdf(nome, base64_str):
    if ".pdf" not in nome.lower() or not base64_str:
        return False

    parts = base64_str.split(",", 1)
    has_payload = len(parts) == 2 and parts[1].strip() != ""
    return has_payload


def process_anexos_from_request(request):
    anexos_string = request.data.get("anexos")
    if not anexos_string:
        return []

    anexos = json.loads(anexos_string)
    usuario = request.user
    anexos_processados = [process_single_anexo(anexo, usuario) for anexo in anexos]
    return anexos_processados


def _eh_grupo_extraordinario(medicao) -> bool:
    return bool(
        medicao.grupo
        and medicao.grupo.nome
        == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
    )


def _nome_grupo_medicao(medicao, grupo_override=None):
    if grupo_override:
        return grupo_override
    return medicao.grupo.nome if medicao.grupo else None


def _grupo_override_medicao(medicao):
    """Extraordinárias são exibidas como Solicitações de Alimentação no relatório."""
    if _eh_grupo_extraordinario(medicao):
        return GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    return None


def _solicitacao_tem_medicao_grupo(solicitacao, nome_grupo):
    return solicitacao.medicoes.filter(grupo__nome=nome_grupo).exists()


def _get_medicao_extraordinaria(solicitacao):
    return solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
    ).first()


def _medicao_tem_campo_solicitacoes(medicao, nome_campo, tipo_turma=None):
    if medicao is None:
        return False
    valores = medicao.valores_medicao.filter(
        nome_campo=nome_campo,
        categoria_medicao__nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO,
    )
    if tipo_turma:
        valores = valores.filter(infantil_ou_fundamental=tipo_turma)
    return valores.exists()


def _medicao_extra_para_headers(medicao, medicao_extraordinaria):
    """Medição extraordinária usada para completar as colunas de Solicitações."""
    if medicao_extraordinaria is None or _eh_grupo_extraordinario(medicao):
        return None
    if _nome_grupo_medicao(medicao) == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO:
        return medicao_extraordinaria
    return None


def get_lista_categorias_campos(
    medicao, tipo_turma=None, grupo_override=None, medicao_extra=None
):
    queryset = medicao.valores_medicao

    if tipo_turma:
        queryset = medicao.valores_medicao.filter(infantil_ou_fundamental=tipo_turma)

    lista_categorias_campos = sorted(
        list(
            queryset.exclude(
                nome_campo__in=[
                    "observacoes",
                    "dietas_autorizadas",
                    "matriculados",
                    "participantes",
                ]
            )
            .values_list("categoria_medicao__nome", "nome_campo")
            .distinct()
        )
    )
    if _nome_grupo_medicao(medicao, grupo_override) == (
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    ):
        lista_ = []
        if (
            CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO,
            "lanche_emergencial",
        ) in lista_categorias_campos or _medicao_tem_campo_solicitacoes(
            medicao_extra, "lanche_emergencial", tipo_turma
        ):
            lista_ += [
                (LANCHE_EMERGENCIAL, "solicitado"),
                (LANCHE_EMERGENCIAL, "consumido"),
            ]
        if (
            CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO,
            "kit_lanche",
        ) in lista_categorias_campos:
            lista_ += [(KIT_LANCHE, "solicitado"), (KIT_LANCHE, "consumido")]
        lista_categorias_campos = lista_
    return lista_categorias_campos


def get_lista_categorias_campos_cei(medicao):
    valores = (
        medicao.valores_medicao.exclude(
            nome_campo__in=["observacoes", "dietas_autorizadas", "matriculados"]
        )
        .exclude(faixa_etaria__isnull=True)
        .values("categoria_medicao__nome", "faixa_etaria__fim", "faixa_etaria_id")
        .distinct()
    )

    faixa_etaria_ids = [v["faixa_etaria_id"] for v in valores]
    faixas_etarias = FaixaEtaria.objects.filter(id__in=faixa_etaria_ids, ativo=True)
    faixa_etaria_dict = {fe.id: str(fe) for fe in faixas_etarias}

    valores_ordenados = sorted(
        valores, key=lambda x: (x["categoria_medicao__nome"], x["faixa_etaria__fim"])
    )

    lista_categorias_campos = [
        (v["categoria_medicao__nome"], faixa_etaria_dict[v["faixa_etaria_id"]])
        for v in valores_ordenados
    ]

    return lista_categorias_campos


def _get_campos_iniciais_categoria(
    categoria: str, medicao, grupo_override=None
) -> list:
    """Retorna os campos iniciais de uma categoria conforme o tipo de medição."""
    GRUPOS_PROGRAMAS = [GrupoMedicao.PROGRAMAS_E_PROJETOS, "ETEC"]
    GRUPOS_RECREIO = [GrupoMedicao.RECREIO_NAS_FERIAS, GRUPO_COLABORADORES]

    if "DIETA" in categoria:
        return ["aprovadas"]

    grupo_nome = _nome_grupo_medicao(medicao, grupo_override)

    if grupo_nome == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO:
        return []
    if grupo_nome in GRUPOS_PROGRAMAS:
        return ["total_refeicoes_pagamento", "total_sobremesas_pagamento"]
    if grupo_nome in GRUPOS_RECREIO:
        return [
            "participantes",
            "total_refeicoes_pagamento",
            "total_sobremesas_pagamento",
        ]

    return ["matriculados", "total_refeicoes_pagamento", "total_sobremesas_pagamento"]


def build_dict_relacao_categorias_e_campos(
    medicao, tipo_turma=None, grupo_override=None, medicao_extra=None
):
    CATEGORIA = 0
    CAMPO = 1

    lista_categorias_campos = get_lista_categorias_campos(
        medicao, tipo_turma, grupo_override, medicao_extra
    )
    dict_categorias_campos = {}

    for categoria_campo in lista_categorias_campos:
        categoria = categoria_campo[CATEGORIA]
        campo = categoria_campo[CAMPO]

        if categoria not in dict_categorias_campos:
            dict_categorias_campos[categoria] = _get_campos_iniciais_categoria(
                categoria, medicao, grupo_override
            )

        dict_categorias_campos[categoria].append(campo)

    return dict_categorias_campos


def build_dict_relacao_categorias_e_campos_cei(medicao):
    CATEGORIA = 0
    FAIXA = 1

    lista_categorias_campos = get_lista_categorias_campos_cei(medicao)
    dict_categorias_campos = {}
    for categoria_campo in lista_categorias_campos:
        if categoria_campo[CATEGORIA] not in dict_categorias_campos.keys():
            dict_categorias_campos[categoria_campo[CATEGORIA]] = [
                categoria_campo[FAIXA]
            ]
        else:
            dict_categorias_campos[categoria_campo[CATEGORIA]] += [
                categoria_campo[FAIXA]
            ]
    return dict_categorias_campos


PERIODOS_CEMEI_COM_FAIXAS_ETARIAS = [
    "INTEGRAL",
    "PARCIAL",
    "de 0 a 3 anos e 11 meses",
]


def _nome_periodo_tem_faixas_etarias_cemei(nome_periodo: str) -> bool:
    """Verifica se um período da CEMEI deve exibir faixas etárias."""
    return any(
        nome_periodo == p or nome_periodo.endswith(f" - {p}")
        for p in PERIODOS_CEMEI_COM_FAIXAS_ETARIAS
    )


def _get_total_colunas_periodo(tabela, periodo, tipo_unidade=None):
    recreio = tabela.get("recreio", False)
    categorias = tabela["categorias_dos_periodos"][periodo]

    if tipo_unidade == TIPOS_UNIDADE_ESCOLAR.CEMEI.value and periodo in [
        "INTEGRAL",
        "PARCIAL",
    ]:
        return sum((x["numero_campos"] * 2) + 1 for x in categorias)

    if recreio and _nome_periodo_tem_faixas_etarias_cemei(periodo):
        return sum(
            (
                x["numero_campos"] + 2
                if x["categoria"] == CHAVE_ALIMENTACAO_REGULAR
                else (x["numero_campos"] * 2) + 1
            )
            for x in categorias
        )

    return sum(x["numero_campos"] for x in categorias)


def get_tamanho_colunas_periodos(tabelas, ordem_periodos_grupos, tipo_unidade=None):
    for tabela in tabelas:
        for periodo in tabela["periodos"]:
            tabela["len_periodos"] += [
                _get_total_colunas_periodo(tabela, periodo, tipo_unidade)
            ]
            tabela["ordem_periodos_grupos"] += [ordem_periodos_grupos[periodo]]


def get_ordem_grupos_cei(tabelas, ORDEM_PERIODOS_GRUPOS_CEI):
    for tabela in tabelas:
        for periodo in tabela["periodos"]:
            tabela["ordem_periodos_grupos"] += [ORDEM_PERIODOS_GRUPOS_CEI[periodo]]


def get_categorias_dos_periodos(
    nome_periodo,
    tabelas,
    indice_atual,
    categoria,
    dict_categorias_campos,
    segunda_tabela=False,
    limite_campos=0,
):
    numero_campos = len(dict_categorias_campos[categoria])
    if numero_campos > MAX_COLUNAS:
        if segunda_tabela:
            numero_campos = (
                (numero_campos - limite_campos)
                if limite_campos
                else (numero_campos - MAX_COLUNAS)
            )
        else:
            numero_campos = limite_campos if limite_campos else MAX_COLUNAS
    if nome_periodo in tabelas[indice_atual]["categorias_dos_periodos"].keys():
        tabelas[indice_atual]["categorias_dos_periodos"][nome_periodo].append(
            {
                "categoria": categoria,
                "numero_campos": numero_campos,
            }
        )
    else:
        tabelas[indice_atual]["categorias_dos_periodos"][nome_periodo] = [
            {
                "categoria": categoria,
                "numero_campos": numero_campos,
            }
        ]


def append_tabela(
    tabelas,
    indice_atual,
    nome_periodo,
    categoria,
    dict_categorias_campos,
    segunda_tabela=False,
    tipo_unidade=None,
    limite_campos=None,
):
    tabelas[indice_atual]["periodos"] += [nome_periodo]
    tabelas[indice_atual]["categorias"] += [categoria]
    if tipo_unidade == TIPOS_UNIDADE_ESCOLAR.CEMEI.value:
        tabelas[indice_atual]["periodo_por_categoria"] += [nome_periodo]
        if not segunda_tabela:
            faixas_etarias = tabelas[indice_atual]["faixas_etarias"]
            len_faixas = (len(faixas_etarias) * 2) - 1 if faixas_etarias else 0

            len_colunas = len(tabelas[indice_atual]["nomes_campos"]) + len_faixas
            limite_campos = MAX_COLUNAS - len_colunas
    elif limite_campos is None:
        limite_campos = MAX_COLUNAS - len(tabelas[indice_atual]["nomes_campos"])

    if segunda_tabela:
        tabelas = append_segunda_tabela(
            tipo_unidade,
            nome_periodo,
            tabelas,
            indice_atual,
            dict_categorias_campos,
            categoria,
            limite_campos,
        )
    else:
        if tipo_unidade == TIPOS_UNIDADE_ESCOLAR.CEMEI.value and nome_periodo in [
            "INTEGRAL",
            "PARCIAL",
        ]:
            tabelas[indice_atual]["faixas_etarias"] += [
                faixa for faixa in dict_categorias_campos[categoria]
            ][:limite_campos]
        else:
            tabelas[indice_atual]["nomes_campos"] += [
                campo
                for campo in ORDEM_CAMPOS
                if campo in dict_categorias_campos[categoria]
            ][:limite_campos]

        tabelas[indice_atual]["len_categorias"] += [limite_campos]
    get_categorias_dos_periodos(
        nome_periodo,
        tabelas,
        indice_atual,
        categoria,
        dict_categorias_campos,
        segunda_tabela,
        limite_campos,
    )
    return tabelas, limite_campos


def append_segunda_tabela(
    tipo_unidade,
    nome_periodo,
    tabelas,
    indice_atual,
    dict_categorias_campos,
    categoria,
    limite_campos,
):
    if tipo_unidade == TIPOS_UNIDADE_ESCOLAR.CEMEI.value and nome_periodo in [
        "INTEGRAL",
        "PARCIAL",
    ]:
        tabelas[indice_atual]["faixas_etarias"] += [
            faixa for faixa in dict_categorias_campos[categoria]
        ][limite_campos:]

        tabelas[indice_atual]["len_categorias"] += [
            (len(dict_categorias_campos[categoria][limite_campos:]) * 2) - 1
        ]
    else:
        tabelas[indice_atual]["nomes_campos"] += [
            campo
            for campo in ORDEM_CAMPOS
            if campo in dict_categorias_campos[categoria]
        ][limite_campos:]
        tabelas[indice_atual]["len_categorias"] += [
            len(dict_categorias_campos[categoria][limite_campos:])
        ]
    return tabelas


def _nova_tabela_vazia():
    return {
        "periodos": [],
        "categorias": [],
        "nomes_campos": [],
        "len_periodos": [],
        "len_categorias": [],
        "valores_campos": [],
        "ordem_periodos_grupos": [],
        "dias_letivos": [],
        "categorias_dos_periodos": {},
    }


def _nome_periodo_com_grupo(medicao):
    if not medicao.grupo:
        return medicao.periodo_escolar.nome
    if medicao.periodo_escolar:
        return f"{medicao.grupo.nome} - {medicao.periodo_escolar.nome}"
    return medicao.grupo.nome


def _nome_periodo_medicao(medicao, grupo_override=None):
    grupo_nome = _nome_grupo_medicao(medicao, grupo_override)
    if not grupo_nome:
        return medicao.periodo_escolar.nome
    if medicao.periodo_escolar:
        return f"{grupo_nome} - {medicao.periodo_escolar.nome}"
    return grupo_nome


def _nome_periodo_medicao_turma(medicao, tipo_turma, grupo_override=None):
    grupo_nome = _nome_grupo_medicao(medicao, grupo_override)
    if not grupo_nome:
        return f"{medicao.periodo_escolar.nome} - {tipo_turma}"
    if medicao.periodo_escolar:
        return f"{grupo_nome} - {medicao.periodo_escolar.nome} - {tipo_turma}"
    return f"{grupo_nome} - {tipo_turma}"


def _processa_categoria_emebs(
    tabelas, indice_atual, nome_periodo, categoria, dict_categorias_campos
):
    if (
        len(tabelas[indice_atual]["nomes_campos"])
        + len(dict_categorias_campos[categoria])
        > MAX_COLUNAS
    ) or (
        "total_refeicoes_pagamento" in tabelas[indice_atual]["nomes_campos"]
        and "total_refeicoes_pagamento" in dict_categorias_campos[categoria]
    ):
        if len(dict_categorias_campos[categoria]) > MAX_COLUNAS:
            tabelas, limite = append_tabela(
                tabelas,
                indice_atual,
                nome_periodo,
                categoria,
                dict_categorias_campos,
            )
            indice_atual += 1
            tabelas += [_nova_tabela_vazia()]
            append_tabela(
                tabelas,
                indice_atual,
                nome_periodo,
                categoria,
                dict_categorias_campos,
                True,
                limite_campos=limite,
            )
        else:
            indice_atual += 1
            tabelas += [_nova_tabela_vazia()]
        _adiciona_categoria_na_tabela_atual(
            tabelas,
            indice_atual,
            nome_periodo,
            categoria,
            dict_categorias_campos,
        )
    else:
        adiciona_valores_header(
            nome_periodo,
            tabelas,
            dict_categorias_campos,
            indice_atual,
            categoria,
        )
        get_categorias_dos_periodos(
            nome_periodo,
            tabelas,
            indice_atual,
            categoria,
            dict_categorias_campos,
        )
    return tabelas, indice_atual


def _adiciona_categoria_na_tabela_atual(
    tabelas, indice_atual, nome_periodo, categoria, dict_categorias_campos
):
    tabelas[indice_atual]["periodos"] += [nome_periodo]
    tabelas[indice_atual]["categorias"] += [categoria]
    tabelas[indice_atual]["nomes_campos"] += [
        campo for campo in ORDEM_CAMPOS if campo in dict_categorias_campos[categoria]
    ]
    tabelas[indice_atual]["len_categorias"] += [len(dict_categorias_campos[categoria])]
    get_categorias_dos_periodos(
        nome_periodo,
        tabelas,
        indice_atual,
        categoria,
        dict_categorias_campos,
    )


def get_medicoes_para_relatorio_nao_cei(solicitacao, ordem_campos):
    """Ordena as medições para relatórios não-CEI.

    Quando a medição de Solicitações de Alimentação existe, a de
    Solicitações de Alimentação Extraordinárias é omitida (suas quantidades
    são mescladas na coluna consumido). Quando não existe, a extraordinária
    é mantida e renderizada como a tabela de Solicitações de Alimentação.
    """
    medicoes = [
        medicao
        for medicao in get_medicoes_ordenadas(solicitacao, ordem_campos)
        if medicao.nome_periodo_grupo != GrupoMedicao.ESCOLA_ABERTA
    ]
    if _solicitacao_tem_medicao_grupo(
        solicitacao, GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    ):
        return [
            medicao for medicao in medicoes if not _eh_grupo_extraordinario(medicao)
        ]
    return medicoes


def build_headers_tabelas(solicitacao, ordem_periodos=None):
    if ordem_periodos is None:
        ordem_periodos = ORDEM_PERIODOS_GRUPOS
    tabelas = [_nova_tabela_vazia()]

    indice_atual = 0
    medicao_extraordinaria = _get_medicao_extraordinaria(solicitacao)
    for medicao in get_medicoes_para_relatorio_nao_cei(solicitacao, ordem_periodos):
        grupo_override = _grupo_override_medicao(medicao)
        medicao_extra = _medicao_extra_para_headers(medicao, medicao_extraordinaria)
        dict_categorias_campos = build_dict_relacao_categorias_e_campos(
            medicao, grupo_override=grupo_override, medicao_extra=medicao_extra
        )
        for categoria in dict_categorias_campos.keys():
            nome_periodo = _nome_periodo_medicao(medicao, grupo_override)
            if (
                len(tabelas[indice_atual]["nomes_campos"])
                + len(dict_categorias_campos[categoria])
                > MAX_COLUNAS
            ) or (
                "total_refeicoes_pagamento" in tabelas[indice_atual]["nomes_campos"]
                and "total_refeicoes_pagamento" in dict_categorias_campos[categoria]
            ):
                if len(dict_categorias_campos[categoria]) > MAX_COLUNAS:
                    tabelas, limite = append_tabela(
                        tabelas,
                        indice_atual,
                        nome_periodo,
                        categoria,
                        dict_categorias_campos,
                    )
                    indice_atual += 1
                    tabelas += [_nova_tabela_vazia()]
                    append_tabela(
                        tabelas,
                        indice_atual,
                        nome_periodo,
                        categoria,
                        dict_categorias_campos,
                        True,
                        limite_campos=limite,
                    )
                else:
                    indice_atual += 1
                    tabelas += [_nova_tabela_vazia()]
                    _adiciona_categoria_na_tabela_atual(
                        tabelas,
                        indice_atual,
                        nome_periodo,
                        categoria,
                        dict_categorias_campos,
                    )
            else:
                adiciona_valores_header(
                    nome_periodo,
                    tabelas,
                    dict_categorias_campos,
                    indice_atual,
                    categoria,
                )
                get_categorias_dos_periodos(
                    nome_periodo,
                    tabelas,
                    indice_atual,
                    categoria,
                    dict_categorias_campos,
                )

    get_tamanho_colunas_periodos(tabelas, ordem_periodos)
    return tabelas


def build_headers_tabelas_emebs(solicitacao):
    tabelas = [_nova_tabela_vazia()]

    indice_atual = 0

    medicao_extraordinaria = _get_medicao_extraordinaria(solicitacao)
    for medicao in get_medicoes_para_relatorio_nao_cei(
        solicitacao, ORDEM_PERIODOS_GRUPOS
    ):
        grupo_override = _grupo_override_medicao(medicao)
        medicao_extra = _medicao_extra_para_headers(medicao, medicao_extraordinaria)
        for tipo_turma in TIPOS_TURMAS_EMEBS:
            dict_categorias_campos = build_dict_relacao_categorias_e_campos(
                medicao, tipo_turma, grupo_override, medicao_extra
            )

            for categoria in dict_categorias_campos.keys():
                nome_periodo = _nome_periodo_medicao_turma(
                    medicao, tipo_turma, grupo_override
                )
                tabelas, indice_atual = _processa_categoria_emebs(
                    tabelas,
                    indice_atual,
                    nome_periodo,
                    categoria,
                    dict_categorias_campos,
                )

    get_tamanho_colunas_periodos(tabelas, ORDEM_PERIODOS_GRUPOS_EMEBS)
    return tabelas


def create_new_table():
    return {
        "periodos": [],
        "categorias": [],
        "len_periodos": [],
        "len_categorias": [],
        "valores_campos": [],
        "ordem_periodos_grupos": [],
    }


def _adiciona_faixa(
    table,
    categoria_obj,
    nome_periodo,
    categoria,
    faixa,
    len_faixas,
    dict_categorias_campos,
):
    categoria_obj["faixas_etarias"].append(faixa)
    table["periodo_values"][nome_periodo] += 2
    nome_categoria = f"{categoria}__PARCIAL" if nome_periodo == "PARCIAL" else categoria
    table["categoria_values"][nome_categoria] += 2
    if len_faixas == len(dict_categorias_campos[categoria]):
        categoria_obj["faixas_etarias"].append("total")
        table["periodo_values"][nome_periodo] += 1
        table["categoria_values"][nome_categoria] += 1


def add_periodo_to_table(
    table, nome_periodo, categoria, faixa, len_faixas, dict_categorias_campos
):
    if nome_periodo not in table["periodos"]:
        table["periodos"].append(nome_periodo)

    categoria_obj = next(
        (
            item
            for item in table["categorias"]
            if item["categoria"] == categoria and item["periodo"] == nome_periodo
        ),
        None,
    )

    table.setdefault("periodo_values", defaultdict(int))
    table.setdefault("categoria_values", defaultdict(int))

    if not categoria_obj:
        categoria_obj = {
            "categoria": categoria,
            "faixas_etarias": [],
            "periodo": nome_periodo,
        }
        table["categorias"].append(categoria_obj)
        _adiciona_faixa(
            table,
            categoria_obj,
            nome_periodo,
            categoria,
            faixa,
            len_faixas,
            dict_categorias_campos,
        )
    elif faixa not in categoria_obj["faixas_etarias"]:
        _adiciona_faixa(
            table,
            categoria_obj,
            nome_periodo,
            categoria,
            faixa,
            len_faixas,
            dict_categorias_campos,
        )

    table["len_periodos"] = [
        table["periodo_values"][periodo] for periodo in table["periodos"]
    ]
    if nome_periodo == "PARCIAL":
        table["len_categorias"] = [
            (
                table["categoria_values"][f'{cat_obj["categoria"]}__PARCIAL']
                if cat_obj["periodo"] == "PARCIAL"
                else table["categoria_values"][cat_obj["categoria"]]
            )
            for cat_obj in table["categorias"]
        ]
    else:
        table["len_categorias"] = [
            table["categoria_values"][cat_obj["categoria"]]
            for cat_obj in table["categorias"]
        ]


def _cei_rnf_get_valor(valores, dia_str, nome_campo, faixa_id, cat_id):
    return int(
        valores.filter(
            dia=dia_str,
            nome_campo=nome_campo,
            faixa_etaria_id=faixa_id,
            categoria_medicao_id=cat_id,
        )
        .values_list("valor", flat=True)
        .first()
        or 0
    )


def _cei_rnf_calcular_dietas_dia(valores, dia_str, dietas_estrutura, totais):
    """Loop interno de dietas — extraído para reduzir complexidade."""
    dieta_aprov = {}
    dieta_freq_vals = {}
    dieta_total_dia = {}

    for dieta in dietas_estrutura:
        cat_id = dieta["cat_id"]
        soma_freq = 0
        for fid, _ in dieta["faixas"]:
            chave = (cat_id, fid)
            a = _cei_rnf_get_valor(valores, dia_str, "dietas_autorizadas", fid, cat_id)
            f = _cei_rnf_get_valor(valores, dia_str, "frequencia", fid, cat_id)
            dieta_aprov[chave] = a
            dieta_freq_vals[chave] = f
            totais["dieta_aprov"][chave] += a
            totais["dieta_freq"][chave] += f
            soma_freq += f
        dieta_total_dia[cat_id] = soma_freq
        totais["dieta_total"][cat_id] += soma_freq

    return dieta_aprov, dieta_freq_vals, dieta_total_dia


def _cei_rnf_calcular_dados_dias(valores, dias_no_mes, faixas_alim, dietas_estrutura):
    totais_alim = {fid: 0 for fid, _ in faixas_alim}
    totais_dieta_aprov = {}
    totais_dieta_freq = {}
    totais_dieta_total = {}
    for dieta in dietas_estrutura:
        totais_dieta_total[dieta["cat_id"]] = 0
        for fid, _ in dieta["faixas"]:
            totais_dieta_aprov[(dieta["cat_id"], fid)] = 0
            totais_dieta_freq[(dieta["cat_id"], fid)] = 0

    totais = {
        "alim": totais_alim,
        "dieta_aprov": totais_dieta_aprov,
        "dieta_freq": totais_dieta_freq,
        "dieta_total": totais_dieta_total,
        "geral": 0,
    }
    dados_dias = {}

    for dia in dias_no_mes:
        dia_str = f"{dia:02d}"
        participantes = (
            valores.filter(dia=dia_str, nome_campo="participantes")
            .values_list("valor", flat=True)
            .first()
            or "0"
        )
        freq_alim = {}
        for fid, _ in faixas_alim:
            v = _cei_rnf_get_valor(valores, dia_str, "frequencia", fid, 1)
            freq_alim[fid] = v
            totais["alim"][fid] += v
        total_dia = sum(freq_alim.values())
        totais["geral"] += total_dia

        dieta_aprov, dieta_freq_vals, dieta_total_dia = _cei_rnf_calcular_dietas_dia(
            valores, dia_str, dietas_estrutura, totais
        )
        dados_dias[dia] = {
            "participantes": participantes,
            "freq_alim": freq_alim,
            "total_dia": total_dia,
            "dieta_aprov": dieta_aprov,
            "dieta_freq": dieta_freq_vals,
            "dieta_total_dia": dieta_total_dia,
        }

    return dados_dias, totais


def _cei_rnf_adicionar_colunas_dieta(
    todos_blocos_colunas, bloco_atual, count_var, dietas_estrutura
):
    """Loop de dietas — extraído para reduzir complexidade de _cei_rnf_montar_blocos."""
    max_var_cols = 12

    def _flush(blocos, bloco, count):
        blocos.append(bloco)
        return [], 0

    for dieta in dietas_estrutura:
        cat_id = dieta["cat_id"]
        cat_nome = dieta["cat_nome"]
        for fid, fnome in dieta["faixas"]:
            if count_var + 2 > max_var_cols:
                bloco_atual, count_var = _flush(
                    todos_blocos_colunas, bloco_atual, count_var
                )
            bloco_atual.extend(
                [
                    {
                        "tipo": "dieta_aprovadas",
                        "cat_id": cat_id,
                        "cat_nome": cat_nome,
                        "faixa_id": fid,
                        "faixa_nome": fnome,
                    },
                    {
                        "tipo": "dieta_freq",
                        "cat_id": cat_id,
                        "cat_nome": cat_nome,
                        "faixa_id": fid,
                        "faixa_nome": fnome,
                    },
                ]
            )
            count_var += 2
        if count_var + 1 > max_var_cols:
            bloco_atual, count_var = _flush(
                todos_blocos_colunas, bloco_atual, count_var
            )
        bloco_atual.append(
            {"tipo": "dieta_total", "cat_id": cat_id, "cat_nome": cat_nome}
        )
        count_var += 1

    return todos_blocos_colunas, bloco_atual, count_var


def _cei_rnf_montar_blocos(faixas_alim, dietas_estrutura):
    max_var_cols = 12
    todos_blocos_colunas = []
    bloco_atual = []
    count_var = 0

    for fid, fnome in faixas_alim:
        if count_var >= max_var_cols:
            todos_blocos_colunas.append(bloco_atual)
            bloco_atual = []
            count_var = 0
        bloco_atual.append({"tipo": "alim_freq", "faixa_id": fid, "faixa_nome": fnome})
        count_var += 1
    bloco_atual.append({"tipo": "total"})

    todos_blocos_colunas, bloco_atual, count_var = _cei_rnf_adicionar_colunas_dieta(
        todos_blocos_colunas, bloco_atual, count_var, dietas_estrutura
    )

    if bloco_atual:
        todos_blocos_colunas.append(bloco_atual)

    return todos_blocos_colunas


def _cei_rnf_valor_coluna(col, dados_dia, totais, is_total):
    """Resolve o valor de uma coluna tanto para linha de dia quanto para linha Total."""
    tipo = col["tipo"]
    if tipo == "total":
        return str(totais["geral"] if is_total else dados_dia["total_dia"])
    if tipo == "alim_freq":
        src = totais["alim"] if is_total else dados_dia["freq_alim"]
        return str(src.get(col["faixa_id"], 0))
    if tipo == "dieta_aprovadas":
        if is_total:
            return "-"
        return str(dados_dia["dieta_aprov"].get((col["cat_id"], col["faixa_id"]), 0))
    if tipo == "dieta_freq":
        chave = (col["cat_id"], col["faixa_id"])
        src = totais["dieta_freq"] if is_total else dados_dia["dieta_freq"]
        return str(src.get(chave, 0))
    src = totais["dieta_total"] if is_total else dados_dia["dieta_total_dia"]
    return str(src.get(col["cat_id"], 0))


def _cei_rnf_montar_linhas(bloco, dias_no_mes, dados_dias, totais, tem_alim):
    linhas = []
    for dia in dias_no_mes:
        dados_dia = dados_dias[dia]
        linha = [dia] + ([dados_dia["participantes"]] if tem_alim else [])
        for col in bloco:
            linha.append(_cei_rnf_valor_coluna(col, dados_dia, totais, is_total=False))
        linhas.append(linha)

    linha_total = ["Total"] + (["-"] if tem_alim else [])
    for col in bloco:
        linha_total.append(_cei_rnf_valor_coluna(col, None, totais, is_total=True))
    linhas.append(linha_total)

    return linhas


def _cei_rnf_montar_grupos_dieta_no_bloco(bloco, dietas_estrutura):
    """Extraído para reduzir complexidade de build_tabela_recreio_nas_ferias_cei."""
    grupos = []
    for dieta in dietas_estrutura:
        cat_id = dieta["cat_id"]
        faixas_no_bloco = []
        seen = set()
        for col in bloco:
            if (
                col["tipo"] == "dieta_aprovadas"
                and col.get("cat_id") == cat_id
                and col["faixa_id"] not in seen
            ):
                faixas_no_bloco.append(col["faixa_nome"])
                seen.add(col["faixa_id"])
        if not faixas_no_bloco:
            continue
        tem_total = any(
            col["tipo"] == "dieta_total" and col.get("cat_id") == cat_id
            for col in bloco
        )
        num_colunas = len(faixas_no_bloco) * 2 + (1 if tem_total else 0)
        grupos.append(
            {
                "cat_id": cat_id,
                "cat_nome": dieta["cat_nome"],
                "faixas": faixas_no_bloco,
                "num_colunas": num_colunas,
            }
        )
    return grupos


def build_tabela_recreio_nas_ferias_cei(solicitacao, medicao_recreio):
    categorias_dieta_map = {
        2: DIETA_ESPECIAL_TIPO_A,
        4: DIETA_ESPECIAL_TIPO_B,
    }

    recreio = solicitacao.recreio_nas_ferias
    dias_no_mes = list(range(recreio.data_inicio.day, recreio.data_fim.day + 1))
    valores = medicao_recreio.valores_medicao.all()

    faixas_alim_objs = FaixaEtaria.objects.filter(
        id__in=valores.filter(nome_campo="frequencia", categoria_medicao_id=1)
        .exclude(faixa_etaria=None)
        .values_list("faixa_etaria_id", flat=True)
        .distinct(),
        ativo=True,
    ).order_by("fim")
    faixas_alim = [(fe.id, str(fe)) for fe in faixas_alim_objs]

    categorias_presentes = list(
        valores.filter(nome_campo="dietas_autorizadas")
        .values_list("categoria_medicao_id", flat=True)
        .distinct()
        .order_by("categoria_medicao_id")
    )
    categorias_dieta = [
        (cat_id, categorias_dieta_map[cat_id])
        for cat_id in categorias_presentes
        if cat_id in categorias_dieta_map
    ]

    dietas_estrutura = []
    for cat_id, cat_nome in categorias_dieta:
        faixas_dieta_objs = FaixaEtaria.objects.filter(
            id__in=valores.filter(
                nome_campo="dietas_autorizadas", categoria_medicao_id=cat_id
            )
            .exclude(faixa_etaria=None)
            .values_list("faixa_etaria_id", flat=True)
            .distinct(),
            ativo=True,
        ).order_by("fim")
        faixas = [(fe.id, str(fe)) for fe in faixas_dieta_objs]
        dietas_estrutura.append(
            {"cat_id": cat_id, "cat_nome": cat_nome, "faixas": faixas}
        )

    dados_dias, totais = _cei_rnf_calcular_dados_dias(
        valores, dias_no_mes, faixas_alim, dietas_estrutura
    )
    todos_blocos_colunas = _cei_rnf_montar_blocos(faixas_alim, dietas_estrutura)

    tabelas = []
    for bloco in todos_blocos_colunas:
        tem_alim = any(col["tipo"] == "alim_freq" for col in bloco)
        tem_total_alim = any(col["tipo"] == "total" for col in bloco)
        num_cols_alim = sum(1 for col in bloco if col["tipo"] == "alim_freq")
        grupos_dieta_no_bloco = _cei_rnf_montar_grupos_dieta_no_bloco(
            bloco, dietas_estrutura
        )
        linhas = _cei_rnf_montar_linhas(
            bloco, dias_no_mes, dados_dias, totais, tem_alim
        )
        colspan_titulo = (num_cols_alim + 2 if tem_alim else 0) + sum(
            g["num_colunas"] for g in grupos_dieta_no_bloco
        )
        tabelas.append(
            {
                "titulo": recreio.titulo,
                "bloco": bloco,
                "tem_alim": tem_alim,
                "tem_total": tem_total_alim,
                "num_cols_alim": num_cols_alim,
                "grupos_dieta_no_bloco": grupos_dieta_no_bloco,
                "valores_campos": linhas,
                "colspan_titulo": colspan_titulo,
            }
        )

    return tabelas


def _cei_colaboradores_linha_total(
    campos_ordenados, totais_raw, total_pgto_refeicao, total_pgto_sobremesa
):
    """Monta a linha 'Total' para a tabela de Colaboradores CEI."""
    _CEI_COLAB_CAMPOS_SOMAM_TOTAL = {"lanche", "lanche_4h"}
    _CEI_COLAB_CAMPOS_PGTO_TOTAL = {
        "total_refeicoes_pagamento",
        "total_sobremesas_pagamento",
    }

    linha = ["Total", "-"]
    for c in campos_ordenados:
        if c in _CEI_COLAB_CAMPOS_PGTO_TOTAL:
            valor = (
                total_pgto_refeicao
                if c == "total_refeicoes_pagamento"
                else total_pgto_sobremesa
            )
            linha.append(str(valor))
        elif c in _CEI_COLAB_CAMPOS_SOMAM_TOTAL:
            linha.append(str(totais_raw.get(c, 0)))
        else:
            linha.append("-")
    return linha


def _cei_colaboradores_linha_dia(
    dia_int, participantes, campos_ordenados, valores_dia, pgto_ref, pgto_sob
):
    """Monta a linha de um dia normal para a tabela de Colaboradores CEI."""
    linha = [dia_int, str(participantes)]
    for c in campos_ordenados:
        if c == "total_refeicoes_pagamento":
            linha.append(str(pgto_ref))
        elif c == "total_sobremesas_pagamento":
            linha.append(str(pgto_sob))
        else:
            linha.append(str(valores_dia.get(c, 0)))
    return linha


def _cei_colaboradores_ordenar_campos(campos_raw, tem_refeicao, tem_sobremesa):
    """Ordena os campos e insere os totais calculados no lugar correto."""
    ORDEM_BASE = [
        "frequencia",
        "lanche",
        "lanche_4h",
        "2_lanche_4h",
        "2_lanche_5h",
        "lanche_extra",
        "refeicao",
        "repeticao_refeicao",
        "2_refeicao_1_oferta",
        "repeticao_2_refeicao",
        "sobremesa",
        "repeticao_sobremesa",
        "2_sobremesa_1_oferta",
        "repeticao_2_sobremesa",
        "kit_lanche",
        "lanche_emergencial",
        "colacao",
        "desjejum",
    ]
    campos_raw_set = set(campos_raw)
    campos_raw_ordenados = [c for c in ORDEM_BASE if c in campos_raw_set]
    campos_raw_ordenados += [c for c in campos_raw if c not in ORDEM_BASE]

    campos_ordenados = []
    for c in campos_raw_ordenados:
        campos_ordenados.append(c)

        if tem_refeicao and c == "repeticao_refeicao":
            campos_ordenados.append("total_refeicoes_pagamento")
        if (
            tem_refeicao
            and "repeticao_refeicao" not in campos_raw_set
            and c == "refeicao"
        ):
            campos_ordenados.append("total_refeicoes_pagamento")

        if tem_sobremesa and c == "repeticao_sobremesa":
            campos_ordenados.append("total_sobremesas_pagamento")
        if (
            tem_sobremesa
            and "repeticao_sobremesa" not in campos_raw_set
            and c == "sobremesa"
        ):
            campos_ordenados.append("total_sobremesas_pagamento")

    return campos_ordenados


def _cei_colaboradores_processa_dia(
    dia_str,
    campos_raw,
    campos_ordenados,
    valores_medicao,
    totais_raw,
    total_participantes,
    tem_refeicao,
    tem_sobremesa,
    total_pgto_refeicao,
    total_pgto_sobremesa,
):
    valor_part = (
        valores_medicao.filter(
            dia=dia_str, nome_campo="participantes", faixa_etaria=None
        )
        .values_list("valor", flat=True)
        .first()
        or "0"
    )
    participantes = int(valor_part) if str(valor_part).isdigit() else 0
    total_participantes += participantes

    valores_dia = {}
    for c in campos_raw:
        v = (
            valores_medicao.filter(dia=dia_str, nome_campo=c, faixa_etaria=None)
            .values_list("valor", flat=True)
            .first()
            or "0"
        )
        v_int = int(v) if str(v).isdigit() else 0
        valores_dia[c] = v_int
        totais_raw[c] += v_int

    pgto_ref = 0
    if tem_refeicao:
        pgto_ref = valores_dia.get("refeicao", 0) + valores_dia.get(
            "repeticao_refeicao", 0
        )
        total_pgto_refeicao += pgto_ref

    pgto_sob = 0
    if tem_sobremesa:
        pgto_sob = valores_dia.get("sobremesa", 0) + valores_dia.get(
            "repeticao_sobremesa", 0
        )
        total_pgto_sobremesa += pgto_sob

    linha = _cei_colaboradores_linha_dia(
        int(dia_str), participantes, campos_ordenados, valores_dia, pgto_ref, pgto_sob
    )
    return (
        linha,
        total_participantes,
        total_pgto_refeicao,
        total_pgto_sobremesa,
    )


def build_tabela_colaboradores_cei(solicitacao, medicao_colaboradores):
    recreio = solicitacao.recreio_nas_ferias
    dias_range = range(recreio.data_inicio.day, recreio.data_fim.day + 1)

    campos_raw = list(
        medicao_colaboradores.valores_medicao.filter(faixa_etaria=None)
        .exclude(nome_campo__in=["observacoes", "participantes"])
        .values_list("nome_campo", flat=True)
        .distinct()
    )

    tem_refeicao = any(c in ["refeicao", "repeticao_refeicao"] for c in campos_raw)
    tem_sobremesa = any(c in ["sobremesa", "repeticao_sobremesa"] for c in campos_raw)
    campos_ordenados = _cei_colaboradores_ordenar_campos(
        campos_raw, tem_refeicao, tem_sobremesa
    )
    header_labels = ["Participantes"] + [
        NOMES_CAMPOS.get(c, c) for c in campos_ordenados
    ]

    totais_raw = {c: 0 for c in campos_raw}
    total_participantes = 0
    total_pgto_refeicao = 0
    total_pgto_sobremesa = 0
    valores_campos = []

    for dia_int in list(dias_range) + ["Total"]:
        if dia_int == "Total":
            linha = _cei_colaboradores_linha_total(
                campos_ordenados, totais_raw, total_pgto_refeicao, total_pgto_sobremesa
            )
            valores_campos.append(linha)
            continue

        dia_str = f"{dia_int:02d}"
        (
            linha,
            total_participantes,
            total_pgto_refeicao,
            total_pgto_sobremesa,
        ) = _cei_colaboradores_processa_dia(
            dia_str,
            campos_raw,
            campos_ordenados,
            medicao_colaboradores.valores_medicao,
            totais_raw,
            total_participantes,
            tem_refeicao,
            tem_sobremesa,
            total_pgto_refeicao,
            total_pgto_sobremesa,
        )
        valores_campos.append(linha)

    return {
        "campos": header_labels,
        "valores_campos": valores_campos,
    }


MAX_FAIXAS_CEI = 7


def _adiciona_faixas_da_categoria(
    tabelas,
    indice_atual,
    cont_faixas,
    medicao,
    categoria,
    faixas,
    dict_categorias_campos,
):
    nome_periodo = medicao.periodo_escolar.nome
    len_faixas = 0
    for faixa in faixas:
        len_faixas += 1
        if cont_faixas <= MAX_FAIXAS_CEI:
            cont_faixas += 1
        else:
            cont_faixas = 2
            indice_atual += 1
            tabelas.append(create_new_table())
        add_periodo_to_table(
            tabelas[indice_atual],
            nome_periodo,
            categoria,
            faixa,
            len_faixas,
            dict_categorias_campos,
        )
    return indice_atual, cont_faixas


def build_headers_tabelas_cei(solicitacao):
    tabelas = [create_new_table()]
    indice_atual = 0
    cont_faixas = 1
    for medicao in get_medicoes_ordenadas(solicitacao, ORDEM_PERIODOS_GRUPOS_CEI):
        dict_categorias_campos = build_dict_relacao_categorias_e_campos_cei(medicao)
        for categoria, faixas in dict_categorias_campos.items():
            indice_atual, cont_faixas = _adiciona_faixas_da_categoria(
                tabelas,
                indice_atual,
                cont_faixas,
                medicao,
                categoria,
                faixas,
                dict_categorias_campos,
            )

    get_ordem_grupos_cei(tabelas, ORDEM_PERIODOS_GRUPOS_CEI)

    return tabelas


def build_headers_tabelas_cemei(solicitacao):
    recreio = bool(getattr(solicitacao, "recreio_nas_ferias", None))
    tabelas = [cria_tabela_vazia_cemei()]
    tabelas[0]["recreio"] = recreio
    indice_atual = 0

    medicao_extraordinaria = _get_medicao_extraordinaria(solicitacao)
    for medicao in get_medicoes_para_relatorio_nao_cei(
        solicitacao, ORDEM_PERIODOS_GRUPOS_CEMEI
    ):
        grupo_override = _grupo_override_medicao(medicao)
        medicao_extra = _medicao_extra_para_headers(medicao, medicao_extraordinaria)
        dict_categorias_campos = build_dict_relacao_categorias_e_campos_cemei(
            medicao, grupo_override, medicao_extra
        )
        nome_periodo = _nome_periodo_medicao(medicao, grupo_override)

        for categoria in dict_categorias_campos.keys():
            indice_atual = _processa_categoria_cemei(
                tabelas,
                indice_atual,
                nome_periodo,
                categoria,
                dict_categorias_campos,
                recreio,
            )

    get_tamanho_colunas_periodos(
        tabelas, ORDEM_PERIODOS_GRUPOS_CEMEI, TIPOS_UNIDADE_ESCOLAR.CEMEI.value
    )
    return tabelas


def _processa_categoria_cemei(
    tabelas, indice_atual, nome_periodo, categoria, dict_categorias_campos, recreio
):
    """Posiciona a categoria na tabela atual, abrindo novas quando necessário."""
    campos_categoria = dict_categorias_campos[categoria]
    faixas_etarias = tabelas[indice_atual]["faixas_etarias"]
    len_faixas = sum(2 if faixa != "total" else 1 for faixa in faixas_etarias)
    len_colunas = _len_colunas_categoria_cemei(nome_periodo, len(campos_categoria))

    if _precisa_nova_tabela_cemei(
        tabelas[indice_atual], campos_categoria, len_faixas, len_colunas
    ):
        indice_atual = _abre_nova_tabela_cemei(
            tabelas,
            indice_atual,
            nome_periodo,
            categoria,
            dict_categorias_campos,
            recreio,
        )
    else:
        _adiciona_valores_na_tabela_cemei(
            tabelas,
            indice_atual,
            nome_periodo,
            categoria,
            dict_categorias_campos,
            recreio,
        )

    adiciona_campo_total_faixa_etaria(tabelas, nome_periodo, indice_atual)
    return indice_atual


def _len_colunas_categoria_cemei(nome_periodo, quantidade_campos):
    if _nome_periodo_tem_faixas_etarias_cemei(nome_periodo):
        return (quantidade_campos * 2) + 1
    return quantidade_campos


def _precisa_nova_tabela_cemei(tabela, campos_categoria, len_faixas, len_colunas):
    colunas_ocupadas = len(tabela["nomes_campos"]) + len_faixas + len_colunas
    if colunas_ocupadas > MAX_COLUNAS:
        return True

    total_refeicoes_pagamento = "total_refeicoes_pagamento"
    return (
        total_refeicoes_pagamento in tabela["nomes_campos"]
        and total_refeicoes_pagamento in campos_categoria
    )


def _abre_nova_tabela_cemei(
    tabelas, indice_atual, nome_periodo, categoria, dict_categorias_campos, recreio
):
    """Cria a tabela seguinte e distribui a categoria entre a atual e a nova."""
    if len(dict_categorias_campos[categoria]) > MAX_COLUNAS:
        return _divide_categoria_entre_tabelas_cemei(
            tabelas,
            indice_atual,
            nome_periodo,
            categoria,
            dict_categorias_campos,
            recreio,
        )

    indice_atual += 1
    tabelas += [cria_tabela_vazia_cemei()]
    tabelas[-1]["recreio"] = recreio
    _adiciona_valores_na_tabela_cemei(
        tabelas,
        indice_atual,
        nome_periodo,
        categoria,
        dict_categorias_campos,
        recreio,
    )
    return indice_atual


def _divide_categoria_entre_tabelas_cemei(
    tabelas, indice_atual, nome_periodo, categoria, dict_categorias_campos, recreio
):
    limite_campos = 0
    tabelas, limite_campos = append_tabela(
        tabelas,
        indice_atual,
        nome_periodo,
        categoria,
        dict_categorias_campos,
        False,
        TIPOS_UNIDADE_ESCOLAR.CEMEI.value,
        limite_campos,
    )
    indice_atual += 1
    tabelas += [cria_tabela_vazia_cemei()]
    tabelas[-1]["recreio"] = recreio
    append_tabela(
        tabelas,
        indice_atual,
        nome_periodo,
        categoria,
        dict_categorias_campos,
        True,
        TIPOS_UNIDADE_ESCOLAR.CEMEI.value,
        limite_campos,
    )
    return indice_atual


def _adiciona_valores_na_tabela_cemei(
    tabelas, indice_atual, nome_periodo, categoria, dict_categorias_campos, recreio
):
    adiciona_valores_header(
        nome_periodo,
        tabelas,
        dict_categorias_campos,
        indice_atual,
        categoria,
        TIPOS_UNIDADE_ESCOLAR.CEMEI.value,
        recreio=recreio,
    )
    get_categorias_dos_periodos(
        nome_periodo,
        tabelas,
        indice_atual,
        categoria,
        dict_categorias_campos,
    )


def _nome_periodo_recreio_4_14(nome_periodo):
    return (
        "4 a 14" in nome_periodo
        or nome_periodo == GrupoMedicao.RECREIO_NAS_FERIAS_4_A_14
    )


def adiciona_valores_header(
    nome_periodo,
    tabelas,
    dict_categorias_campos,
    indice_atual,
    categoria,
    tipo_unidade=None,
    recreio: bool = False,
):
    if nome_periodo not in tabelas[indice_atual]["periodos"]:
        tabelas[indice_atual]["periodos"] += [nome_periodo]
    if (
        _nome_periodo_tem_faixas_etarias_cemei(nome_periodo)
        and tipo_unidade == TIPOS_UNIDADE_ESCOLAR.CEMEI.value
    ):
        faixas_categoria = [faixa for faixa in dict_categorias_campos[categoria]]
        tabelas[indice_atual]["faixas_etarias"] += faixas_categoria
        n = len(dict_categorias_campos[categoria])
        tabelas[indice_atual]["len_categorias"] += [(n * 2) + 1]
    else:
        tabelas[indice_atual]["len_categorias"] += [
            len(dict_categorias_campos[categoria])
        ]
    tabelas[indice_atual]["categorias"] += [categoria]
    if tipo_unidade == TIPOS_UNIDADE_ESCOLAR.CEMEI.value:
        tabelas[indice_atual]["periodo_por_categoria"] += [nome_periodo]
    tabelas[indice_atual]["nomes_campos"] += [
        campo for campo in ORDEM_CAMPOS if campo in dict_categorias_campos[categoria]
    ]
    # No Recreio, substituir 'matriculados' por 'participantes' para períodos 4-14
    if recreio and _nome_periodo_recreio_4_14(nome_periodo):
        nomes = tabelas[indice_atual]["nomes_campos"]
        tabelas[indice_atual]["nomes_campos"] = [
            "participantes" if c == "matriculados" else c for c in nomes
        ]


def adiciona_campo_total_faixa_etaria(tabelas, nome_periodo, indice_atual):
    if _nome_periodo_tem_faixas_etarias_cemei(nome_periodo):
        tabelas[indice_atual]["faixas_etarias"].append("total")


def get_medicoes_ordenadas(solicitacao, ordem_campos):
    medicoes = [
        medicao
        for medicao in solicitacao.medicoes.all()
        if medicao.nome_periodo_grupo in ordem_campos
    ]
    return sorted(
        medicoes,
        key=lambda k: ordem_campos[k.nome_periodo_grupo],
    )


def _periodo_medicao_tem_faixas_etarias_cemei(medicao) -> bool:
    if not medicao.grupo and medicao.periodo_escolar:
        return medicao.periodo_escolar.nome in PERIODOS_CEMEI_COM_FAIXAS_ETARIAS

    if medicao.grupo:
        grupo_nome = medicao.grupo.nome
        if medicao.periodo_escolar:
            nome_completo = f"{grupo_nome} - {medicao.periodo_escolar.nome}"
            return _nome_periodo_tem_faixas_etarias_cemei(nome_completo)
        return _nome_periodo_tem_faixas_etarias_cemei(grupo_nome)

    return False


def build_dict_relacao_categorias_e_campos_cemei(
    medicao, grupo_override=None, medicao_extra=None
):
    if _periodo_medicao_tem_faixas_etarias_cemei(medicao):
        dict_categorias_campos = build_dict_relacao_categorias_e_campos_cei(medicao)
    else:
        dict_categorias_campos = build_dict_relacao_categorias_e_campos(
            medicao, grupo_override=grupo_override, medicao_extra=medicao_extra
        )
    return dict_categorias_campos


def cria_tabela_vazia_cemei():
    return {
        "periodos": [],
        "categorias": [],
        "periodo_por_categoria": [],
        "nomes_campos": [],
        "faixas_etarias": [],
        "len_periodos": [],
        "len_categorias": [],
        "valores_campos": [],
        "ordem_periodos_grupos": [],
        "dias_letivos": [],
        "categorias_dos_periodos": {},
        "recreio": False,
    }


def _filtro_cei_ou_emei_infantil_cemei(periodo_corrente, eh_cemei):
    """Define o log de alunos/dietas usado no bloco infantil de uma CEMEI.

    O período "Infantil INTEGRAL" representa o EMEI e usa os logs ``EMEI``;
    os demais períodos infantis usam o total (``N/A``). Sem essa distinção o
    período INTEGRAL da CEMEI possui três logs (CEI, EMEI e N/A) e o valor
    retornado fica indefinido.
    """
    if not eh_cemei or "Infantil" not in periodo_corrente:
        return {}
    if "INTEGRAL" in periodo_corrente:
        return {"cei_ou_emei": TIPOS_UNIDADE_ESCOLAR.EMEI.value}
    return {"cei_ou_emei": "N/A"}


def popula_campo_matriculados(
    dia,
    campo,
    indice_campo,
    valores_dia,
    logs_alunos_matriculados,
    categoria_corrente,
    periodo_corrente,
    eh_cemei=False,
):
    if campo == "matriculados":
        try:
            periodo = get_nome_periodo(periodo_corrente)

            log = logs_alunos_matriculados.filter(
                periodo_escolar__nome=periodo,
                criado_em__day=dia,
                **_filtro_cei_ou_emei_infantil_cemei(periodo_corrente, eh_cemei),
            ).first()
            if log:
                valores_dia += [log.quantidade_alunos]
            else:
                valores_dia += ["0"]
        except LogAlunosMatriculadosPeriodoEscola.DoesNotExist:
            valores_dia += ["0"]


def _get_unidade_participantes_recreio(
    solicitacao, categoria_corrente, periodo_corrente
):
    recreio = solicitacao.recreio_nas_ferias
    unidades = recreio.unidades_participantes.filter(
        unidade_educacional=solicitacao.escola
    )

    if GRUPO_COLABORADORES in periodo_corrente or "COLABORADORES" in categoria_corrente:
        return unidades.first(), True

    if unidades.count() == 1:
        return unidades.first(), False

    if "4 a 14" in periodo_corrente:
        unidade = unidades.filter(cei_ou_emei=TIPOS_UNIDADE_ESCOLAR.EMEI.value).first()
    else:
        unidade = unidades.filter(cei_ou_emei=TIPOS_UNIDADE_ESCOLAR.CEI.value).first()

    if unidade is None:
        unidade = unidades.first()

    return unidade, False


def popula_campo_participantes(
    dia,
    campo,
    valores_dia,
    solicitacao,
    categoria_corrente,
    periodo_corrente,
):
    if campo != "participantes":
        return

    try:
        unidade, eh_colaboradores = _get_unidade_participantes_recreio(
            solicitacao,
            categoria_corrente,
            periodo_corrente,
        )
        if eh_colaboradores:
            recreio = solicitacao.recreio_nas_ferias
            total = sum(
                u.num_colaboradores
                for u in recreio.unidades_participantes.filter(
                    unidade_educacional=solicitacao.escola
                )
            )
            valores_dia.append(total)
        else:
            valores_dia += [unidade.num_inscritos if unidade else 0]
    except Exception:
        valores_dia += [0]


def get_nome_periodo(periodo_corrente):
    if periodo_corrente in [
        GrupoMedicao.INFANTIL_INTEGRAL,
        GrupoMedicao.INFANTIL_MANHA,
        GrupoMedicao.INFANTIL_TARDE,
    ]:
        periodo = periodo_corrente.split(" ")[1]
    else:
        periodo = periodo_corrente.split(" - ")[0]

    return periodo


def popula_campo_matriculados_cei(
    solicitacao, tabela, faixa_id, dia, indice_periodo, categoria_corrente, valores_dia
):
    periodo = tabela["periodos"][indice_periodo]
    medicoes = solicitacao.medicoes.all()
    medicao = _get_medicao_por_periodo(medicoes, periodo)
    try:
        valores_dia += [
            medicao.valores_medicao.get(
                dia=f"{dia:02d}",
                categoria_medicao__nome=categoria_corrente,
                faixa_etaria=faixa_id,
                nome_campo="matriculados",
            ).valor
        ]
    except ValorMedicao.DoesNotExist:
        valores_dia += ["0"]
    except ValorMedicao.MultipleObjectsReturned:
        valor_para_nao_excluir = (
            medicao.valores_medicao.filter(
                dia=f"{dia:02d}",
                categoria_medicao__nome=categoria_corrente,
                faixa_etaria=faixa_id,
                nome_campo="matriculados",
            )
            .order_by("-valor")
            .first()
        )

        medicao.valores_medicao.filter(
            dia=f"{dia:02d}",
            categoria_medicao__nome=categoria_corrente,
            faixa_etaria=faixa_id,
            nome_campo="matriculados",
        ).exclude(uuid=valor_para_nao_excluir.uuid).delete()
        valores_dia += [valor_para_nao_excluir.valor]


def get_nomes_classificacoes(categoria_corrente):
    if "ENTERAL" in categoria_corrente:
        classificacoes_nomes = [
            ClassificacaoDieta.TIPO_A_RESTRICAO_AMINOACIDOS,
            ClassificacaoDieta.TIPO_A_ENTERAL,
        ]
    elif ClassificacaoDieta.TIPO_B.upper() in categoria_corrente:
        classificacoes_nomes = [
            ClassificacaoDieta.TIPO_B,
        ]
    else:
        classificacoes_nomes = [ClassificacaoDieta.TIPO_A]
    return classificacoes_nomes


def popula_campo_aprovadas(
    solicitacao,
    dia,
    campo,
    categoria_corrente,
    valores_dia,
    logs_dietas,
    periodo_corrente,
    eh_cemei=False,
):
    if campo == "aprovadas":
        try:
            periodo = get_nome_periodo(periodo_corrente)
            classificacoes_nomes = get_nomes_classificacoes(categoria_corrente)
            logs_dietas = logs_dietas.filter(
                data__day=dia,
                data__month=solicitacao.mes,
                data__year=solicitacao.ano,
                classificacao__nome__in=classificacoes_nomes,
                **_filtro_cei_ou_emei_infantil_cemei(periodo_corrente, eh_cemei),
            )
            if periodo in [GrupoMedicao.PROGRAMAS_E_PROJETOS, "ETEC"]:
                logs_dietas = logs_dietas.filter(periodo_escolar=None)
            elif periodo in [GrupoMedicao.RECREIO_NAS_FERIAS, GRUPO_COLABORADORES]:
                pass
            else:
                logs_dietas = logs_dietas.filter(periodo_escolar__nome=periodo)
            quantidade = logs_dietas.aggregate(Sum("quantidade")).get("quantidade__sum")
            valores_dia += [quantidade or "0"]
        except LogQuantidadeDietasAutorizadas.DoesNotExist:
            valores_dia += ["0"]


def popula_campo_aprovadas_cei(
    solicitacao,
    faixa_id,
    dia,
    categoria_corrente,
    valores_dia,
    logs_dietas,
    tabela,
    indice_periodo,
    recreio: bool = False,
):
    try:
        periodo = tabela["periodos"][indice_periodo]
        if ClassificacaoDieta.TIPO_A.upper() in categoria_corrente.upper():
            nomes_classificacoes = [
                ClassificacaoDieta.TIPO_A,
                ClassificacaoDieta.TIPO_A_RESTRICAO_AMINOACIDOS,
                ClassificacaoDieta.TIPO_A_ENTERAL,
            ]
        else:
            nomes_classificacoes = [ClassificacaoDieta.TIPO_B]

        filtros = dict(
            data__day=dia,
            data__month=solicitacao.mes,
            data__year=solicitacao.ano,
            faixa_etaria=faixa_id,
            classificacao__nome__in=nomes_classificacoes,
        )
        if not recreio:
            filtros["periodo_escolar__nome"] = periodo

        quantidade = (
            logs_dietas.filter(**filtros)
            .aggregate(Sum("quantidade"))
            .get("quantidade__sum")
        )
        valores_dia += [quantidade or "0"]
    except LogQuantidadeDietasAutorizadasCEI.DoesNotExist:
        valores_dia += ["0"]


def popula_campos_preenchidos_pela_escola(
    solicitacao, tabela, campo, dia, indice_periodo, categoria_corrente, valores_dia
):
    try:
        periodo_corrente = tabela["periodos"][indice_periodo]
        periodo = (
            get_nome_periodo(periodo_corrente)
            if solicitacao.escola.eh_emebs_data(solicitacao.data_referencia)
            else periodo_corrente
        )
        tipo_turma = (
            periodo_corrente.split(" - ")[1]
            if solicitacao.escola.eh_emebs_data(solicitacao.data_referencia)
            else "N/A"
        )

        medicoes = solicitacao.medicoes.all()
        if periodo in [
            "ETEC",
            GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
            GrupoMedicao.PROGRAMAS_E_PROJETOS,
            GrupoMedicao.INFANTIL_INTEGRAL,
            GrupoMedicao.INFANTIL_MANHA,
            GrupoMedicao.INFANTIL_TARDE,
        ]:
            medicao = medicoes.get(grupo__nome=periodo)
        elif (
            periodo.startswith(GrupoMedicao.RECREIO_NAS_FERIAS)
            or periodo == GRUPO_COLABORADORES
        ):
            medicao = medicoes.get(grupo__nome=periodo)
        else:
            medicao = _get_medicao_por_periodo(medicoes, periodo)

        resultado = medicao.valores_medicao.filter(
            dia=f"{dia:02d}",
            categoria_medicao__nome=categoria_corrente,
            nome_campo=campo,
            infantil_ou_fundamental=tipo_turma,
        ).first()
        valores_dia += [resultado.valor if resultado else "0"]
    except (ValorMedicao.DoesNotExist, AttributeError):
        valores_dia += ["0"]


def popula_campos_preenchidos_pela_escola_cei(
    solicitacao, tabela, faixa_id, dia, indice_periodo, categoria_corrente, valores_dia
):
    try:
        periodo = tabela["periodos"][indice_periodo]
        medicoes = solicitacao.medicoes.all()
        medicao = _get_medicao_por_periodo(medicoes, periodo)
        quantidade = (
            medicao.valores_medicao.filter(
                dia=f"{dia:02d}",
                categoria_medicao__nome=categoria_corrente,
                faixa_etaria=faixa_id,
                nome_campo="frequencia",
            )
            .first()
            .valor
        )
        valores_dia += [quantidade]
    except (ValorMedicao.DoesNotExist, AttributeError):
        valores_dia += ["0"]


def contador_frequencia_diaria_cei(
    solicitacao, tabela, dia, indice_periodo, categoria_corrente
):
    try:
        periodo = tabela["periodos"][indice_periodo]
        medicoes = solicitacao.medicoes.all()

        if (
            periodo.startswith(GrupoMedicao.RECREIO_NAS_FERIAS)
            or periodo == GRUPO_COLABORADORES
        ):
            medicao = medicoes.get(grupo__nome=periodo)
        elif periodo in [
            "ETEC",
            GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
            GrupoMedicao.PROGRAMAS_E_PROJETOS,
            GrupoMedicao.INFANTIL_INTEGRAL,
            GrupoMedicao.INFANTIL_MANHA,
            GrupoMedicao.INFANTIL_TARDE,
        ]:
            medicao = medicoes.get(grupo__nome=periodo)
        else:
            medicao = _get_medicao_por_periodo(medicoes, periodo)

        queryset = medicao.valores_medicao.filter(
            dia=f"{int(dia):02d}",
            categoria_medicao__nome=categoria_corrente,
            nome_campo="frequencia",
        )

        total = queryset.annotate(
            valor_numerico=Cast("valor", IntegerField())
        ).aggregate(soma_total=Sum("valor_numerico"))["soma_total"]

    except (ValorMedicao.DoesNotExist, Medicao.DoesNotExist):
        total = 0
    return total if total else 0


def contador_frequencia_total_cei(
    solicitacao, tabela, faixa_id, indice_periodo, categoria_corrente
):
    try:
        periodo = tabela["periodos"][indice_periodo]
        medicoes = solicitacao.medicoes.all()
        medicao = _get_medicao_por_periodo(medicoes, periodo)
        queryset = medicao.valores_medicao.filter(
            faixa_etaria=faixa_id,
            categoria_medicao__nome=categoria_corrente,
            nome_campo="frequencia",
        )

        total = queryset.annotate(
            valor_numerico=Cast("valor", IntegerField())
        ).aggregate(soma_total=Sum("valor_numerico"))["soma_total"]

    except ValorMedicao.DoesNotExist:
        total = 0
    return total if total else 0


def _soma_valores_medicao_grupo(
    solicitacao, nome_grupo, dia, nome_campo, tipo_turma=None
):
    filtros = {
        "grupo__nome": nome_grupo,
        "valores_medicao__dia": f"{dia:02d}",
        "valores_medicao__nome_campo": nome_campo,
    }
    if tipo_turma is not None:
        filtros["valores_medicao__infantil_ou_fundamental"] = tipo_turma
    valores = solicitacao.medicoes.filter(**filtros).values_list(
        "valores_medicao__valor", flat=True
    )
    total = 0
    for valor in valores:
        try:
            total += int(valor)
        except (TypeError, ValueError):
            continue
    return total


def popula_campo_consumido_solicitacoes_alimentacao(
    solicitacao, dia, campo, categoria_corrente, valores_dia, tipo_turma=None
):
    if campo != "consumido":
        return
    nome_campo = (
        "lanche_emergencial"
        if categoria_corrente == LANCHE_EMERGENCIAL
        else "kit_lanche"
    )
    total = _soma_valores_medicao_grupo(
        solicitacao,
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
        dia,
        nome_campo,
        tipo_turma,
    )
    if categoria_corrente == LANCHE_EMERGENCIAL:
        total += _soma_valores_medicao_grupo(
            solicitacao,
            GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
            dia,
            "lanche_emergencial",
            tipo_turma,
        )
    valores_dia += [str(total)]


def get_indice(indexes_refeicao, indice_periodo):
    if len(indexes_refeicao) > 1:
        index_refeicao = indexes_refeicao[indice_periodo]
    else:
        index_refeicao = indexes_refeicao[0]
    return index_refeicao


def get_numero_campos(tabela, periodo_corrente, categoria_corrente):
    indice_periodo = tabela["periodos"].index(periodo_corrente)

    indices_categoria = [
        i
        for i, categoria in enumerate(tabela["categorias"])
        if categoria == categoria_corrente
    ]
    indice_categoria = get_indice(indices_categoria, indice_periodo)

    len_categorias = tabela["len_categorias"]
    len_categoria_corrente = len_categorias[indice_categoria]

    soma_periodos_anteriores = reduce(
        lambda x, y: x + y, len_categorias[:indice_categoria], 0
    )

    indice_inicial = (
        soma_periodos_anteriores
        if (
            indice_categoria
            and "faixas_etarias" in tabela
            and len(tabela["faixas_etarias"]) == 0
        )
        else 0
    )
    indice_final = len_categoria_corrente + soma_periodos_anteriores

    return indice_inicial, indice_final


def _resolver_contexto_tabela_anterior(
    tabela,
    periodo_corrente,
    categoria_corrente,
    dia,
    valores_dia,
    tabelas,
    indice_tabela,
):
    indice_inicial, indice_final = get_numero_campos(
        tabela, periodo_corrente, categoria_corrente
    )
    campos = tabela["nomes_campos"][indice_inicial:indice_final]
    valores = valores_dia[indice_inicial + 1 : indice_final + 1]

    tabela_anterior = tabelas[indice_tabela - 1]
    campos_tabela_anterior = []
    valores_tabela_anterior = []
    if (
        indice_tabela > 0
        and periodo_corrente in tabela_anterior["periodos"]
        and categoria_corrente in tabela_anterior["categorias"]
    ):
        ia, ib = get_numero_campos(
            tabela_anterior, periodo_corrente, categoria_corrente
        )
        campos_tabela_anterior = tabela_anterior["nomes_campos"][ia:ib]
        valores_tabela_anterior = tabela_anterior["valores_campos"][int(dia - 1)][
            ia + 1 : ib + 1
        ]
    return (
        campos,
        campos_tabela_anterior,
        valores,
        valores_tabela_anterior,
        tabela_anterior,
    )


def _obter_valor_campo_ctx(ctx, indice_periodo, tabela, nome_campo):
    campos, campos_ta, valores, valores_ta, tabela_anterior = ctx
    return get_valor_campo(
        campos,
        campos_ta,
        indice_periodo,
        tabela,
        tabela_anterior,
        valores,
        valores_ta,
        nome_campo,
    )


def _get_valor_comparativo(
    valor_matriculados, valor_numero_de_alunos, valor_participantes
):
    if int(valor_matriculados) > 0:
        return valor_matriculados
    if int(valor_numero_de_alunos) > 0:
        return valor_numero_de_alunos
    return valor_participantes


def _calcular_total_pagamento(
    valor_principal,
    valor_repeticao,
    valor_segunda,
    valor_repeticao_segunda,
    valor_comparativo,
    eh_colaboradores,
):
    total = int(valor_principal) + int(valor_repeticao)
    total_2a = int(valor_segunda) + int(valor_repeticao_segunda)
    if not eh_colaboradores:
        total = min(total, int(valor_comparativo))
        total_2a = min(total_2a, int(valor_comparativo))
    return total + total_2a


def _eh_emei_ou_cemei_ou_infantil(solicitacao, tabela, indice_periodo):
    eh_emebs_infantil = (
        solicitacao.escola.eh_emebs_data(solicitacao.data_referencia)
        and tabela["periodos"][indice_periodo].split(" - ")[1] == "INFANTIL"
    )
    return (
        solicitacao.escola.eh_emei_data(solicitacao.data_referencia)
        or solicitacao.escola.eh_cemei_data(solicitacao.data_referencia)
        or eh_emebs_infantil
    )


def popula_campo_total_refeicoes_pagamento(
    solicitacao,
    tabela,
    campo,
    categoria_corrente,
    valores_dia,
    indice_periodo,
    tabelas,
    indice_tabela,
):
    if campo != "total_refeicoes_pagamento":
        return
    try:
        periodo_corrente = tabela["periodos"][indice_periodo]
        dia = valores_dia[0]
        ctx = _resolver_contexto_tabela_anterior(
            tabela,
            periodo_corrente,
            categoria_corrente,
            dia,
            valores_dia,
            tabelas,
            indice_tabela,
        )

        v_refeicao = _obter_valor_campo_ctx(ctx, indice_periodo, tabela, "refeicao")
        v_repeticao_refeicao = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "repeticao_refeicao"
        )
        v_segunda_refeicao = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "2_refeicao_1_oferta"
        )
        v_repeticao_segunda = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "repeticao_2_refeicao"
        )
        v_matriculados = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "matriculados"
        )
        v_numero_alunos = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "numero_de_alunos"
        )
        v_participantes = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "participantes"
        )

        eh_colaboradores = GRUPO_COLABORADORES in periodo_corrente
        if not eh_colaboradores and _eh_emei_ou_cemei_ou_infantil(
            solicitacao, tabela, indice_periodo
        ):
            valores_dia = get_valor_total_emei_cemei(
                solicitacao,
                valores_dia,
                v_refeicao,
                v_repeticao_refeicao,
                v_segunda_refeicao,
                v_repeticao_segunda,
                v_matriculados,
                v_numero_alunos,
                v_participantes,
            )
        else:
            valor_comparativo = _get_valor_comparativo(
                v_matriculados, v_numero_alunos, v_participantes
            )
            total = _calcular_total_pagamento(
                v_refeicao,
                v_repeticao_refeicao,
                v_segunda_refeicao,
                v_repeticao_segunda,
                valor_comparativo,
                eh_colaboradores,
            )
            valores_dia += [total]
    except Exception:
        valores_dia += ["0"]


def get_valor_total_emei_cemei(
    solicitacao,
    valores_dia,
    valor_refeicao,
    valor_repeticao_refeicao,
    valor_segunda_refeicao,
    valor_repeticao_segunda_refeicao,
    valor_matriculados,
    valor_numero_de_alunos,
    valor_participantes,
):
    editais = Edital.objects.filter(uuid__in=solicitacao.escola.editais)
    tem_edital_imr = editais.filter(eh_imr=True).exists()

    if tem_edital_imr and (
        solicitacao.escola.eh_emei_data(solicitacao.data_referencia)
        or solicitacao.escola.eh_cemei_data(solicitacao.data_referencia)
    ):
        valor_comparativo = (
            valor_matriculados
            if int(valor_matriculados) > 0
            else (
                valor_numero_de_alunos
                if int(valor_numero_de_alunos) > 0
                else valor_participantes
            )
        )

        total_refeicao = int(valor_refeicao) + int(valor_repeticao_refeicao)
        total_refeicao = min(int(total_refeicao), int(valor_comparativo))

        total_refeicao_2a_oferta = int(valor_segunda_refeicao) + int(
            valor_repeticao_segunda_refeicao
        )
        total_refeicao_2a_oferta = min(
            int(total_refeicao_2a_oferta), int(valor_comparativo)
        )

        valores_dia += [total_refeicao + total_refeicao_2a_oferta]
    else:
        valores_dia += [int(valor_refeicao) + int(valor_segunda_refeicao)]
    return valores_dia


def _get_len_faixas(tabela):
    if "faixas_etarias" not in tabela:
        return 0
    faixas_etarias = tabela["faixas_etarias"]
    return (len(faixas_etarias) * 2) - 1 if faixas_etarias else 0


def _get_valor_campo_em_tabela(campos, valores, tabela, nome_campo, indice_periodo):
    indexes_campo = [i for i, campo in enumerate(campos) if campo == nome_campo]
    index_campo = get_indice(indexes_campo, indice_periodo)
    len_faixas = _get_len_faixas(tabela)
    if nome_campo not in campos:
        return 0
    return valores[index_campo + len_faixas]


def get_valor_campo(
    campos,
    campos_tabela_anterior,
    indice_periodo,
    tabela,
    tabela_anterior,
    valores_dia,
    valores_tabela_anterior,
    nome_campo,
):
    if nome_campo in campos:
        return _get_valor_campo_em_tabela(
            campos, valores_dia, tabela, nome_campo, indice_periodo
        )
    if nome_campo not in campos_tabela_anterior:
        return 0
    if not len(tabela_anterior["valores_campos"]):
        return 0
    return _get_valor_campo_em_tabela(
        campos_tabela_anterior,
        valores_tabela_anterior,
        tabela_anterior,
        nome_campo,
        indice_periodo,
    )


def popula_campo_total_sobremesas_pagamento(
    solicitacao,
    tabela,
    campo,
    categoria_corrente,
    valores_dia,
    indice_periodo,
    tabelas,
    indice_tabela,
):
    if campo != "total_sobremesas_pagamento":
        return
    try:
        periodo_corrente = tabela["periodos"][indice_periodo]
        dia = valores_dia[0]
        ctx = _resolver_contexto_tabela_anterior(
            tabela,
            periodo_corrente,
            categoria_corrente,
            dia,
            valores_dia,
            tabelas,
            indice_tabela,
        )

        v_sobremesa = _obter_valor_campo_ctx(ctx, indice_periodo, tabela, "sobremesa")
        v_repeticao_sobremesa = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "repeticao_sobremesa"
        )
        v_segunda_sobremesa = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "2_sobremesa_1_oferta"
        )
        v_repeticao_segunda = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "repeticao_2_sobremesa"
        )
        v_matriculados = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "matriculados"
        )
        v_numero_alunos = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "numero_de_alunos"
        )
        v_participantes = _obter_valor_campo_ctx(
            ctx, indice_periodo, tabela, "participantes"
        )

        eh_colaboradores = GRUPO_COLABORADORES in periodo_corrente
        if not eh_colaboradores and _eh_emei_ou_cemei_ou_infantil(
            solicitacao, tabela, indice_periodo
        ):
            valores_dia = get_valor_total_emei_cemei(
                solicitacao,
                valores_dia,
                v_sobremesa,
                v_repeticao_sobremesa,
                v_segunda_sobremesa,
                v_repeticao_segunda,
                v_matriculados,
                v_numero_alunos,
                v_participantes,
            )
        else:
            valor_comparativo = _get_valor_comparativo(
                v_matriculados, v_numero_alunos, v_participantes
            )
            total = _calcular_total_pagamento(
                v_sobremesa,
                v_repeticao_sobremesa,
                v_segunda_sobremesa,
                v_repeticao_segunda,
                valor_comparativo,
                eh_colaboradores,
            )
            valores_dia += [total]
    except Exception:
        valores_dia += ["0"]


def popula_solicitado_total_lanche_emergencial(
    categoria_corrente, alteracoes_lanche_emergencial, valores_dia, dia
):
    if categoria_corrente != LANCHE_EMERGENCIAL:
        return valores_dia

    total_lanche_emergencial = sum(
        alt["numero_alunos"]
        for alt in alteracoes_lanche_emergencial
        if alt["dia"] == f"{dia:02d}"
    )
    valores_dia += [total_lanche_emergencial]
    return valores_dia


def popula_solicitado_total_kit_lanche(
    categoria_corrente, kits_lanches, valores_dia, dia
):
    if categoria_corrente != KIT_LANCHE:
        return valores_dia

    total_kits = sum(
        [kit["numero_alunos"] for kit in kits_lanches if kit["dia"] == f"{dia:02d}"]
    )
    valores_dia += [total_kits]
    return valores_dia


def popula_campo_solicitado(
    solicitacao,
    tabela,
    campo,
    dia,
    categoria_corrente,
    valores_dia,
    alteracoes_lanche_emergencial,
    kits_lanches,
):
    if campo != "solicitado":
        return
    if not _solicitacao_tem_medicao_grupo(
        solicitacao, GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    ):
        valores_dia += ["0"]
        return
    try:
        valores_dia = popula_solicitado_total_lanche_emergencial(
            categoria_corrente, alteracoes_lanche_emergencial, valores_dia, dia
        )
        valores_dia = popula_solicitado_total_kit_lanche(
            categoria_corrente, kits_lanches, valores_dia, dia
        )
    except Exception:
        valores_dia += ["0"]


def _campo_sem_total(campo, categoria_corrente):
    campos_fixos = [
        "matriculados",
        "numero_de_alunos",
        "frequencia",
        "aprovadas",
        "repeticao_refeicao",
        "repeticao_sobremesa",
        "sobremesa",
    ]
    if campo in campos_fixos:
        return True
    if campo == "refeicao":
        return "DIETA" not in categoria_corrente.upper()
    return False


def popula_campo_total(
    tabela, campo, valores_dia, indice_categoria, indice_campo, categoria_corrente
):
    if _campo_sem_total(campo, categoria_corrente):
        valores_dia += ["-"]
        return
    try:
        if indice_categoria == 0:
            values = [
                valores[tabela["nomes_campos"].index(campo) + 1]
                for valores in tabela["valores_campos"]
            ]
        else:
            i = 1
            indice_valor_campo = 0
            while i <= indice_categoria:
                indice_valor_campo += tabela["len_categorias"][indice_categoria - i]
                i += 1
            indice_valor_campo += indice_campo
            values = [
                valores[indice_valor_campo + 1] for valores in tabela["valores_campos"]
            ]
        valores_dia += [sum(int(x) for x in values)]
    except Exception:
        valores_dia += ["0"]


def _tem_dia_letivo_sigpae(dia, solicitacao, periodo_escolar):
    if not periodo_escolar:
        return False

    periodo_tratado = periodo_escolar.split()[-1]
    return DiaLetivoSIGPAE.objects.filter(
        escolas=solicitacao.escola,
        data__day=dia,
        data__month=solicitacao.mes,
        data__year=solicitacao.ano,
        periodos_escolares__nome__iexact=periodo_tratado,
    ).exists()


def get_eh_dia_letivo(dia, solicitacao, periodo_escolar=None):
    if dia == "Total":
        return False

    eh_recreio = (
        hasattr(solicitacao, "recreio_nas_ferias") and solicitacao.recreio_nas_ferias
    )

    if eh_recreio:
        recreio = solicitacao.recreio_nas_ferias
        mes = recreio.data_inicio.month
        ano = recreio.data_inicio.year
        data = datetime.date(ano, mes, dia)
        return data.weekday() < 5

    if _tem_dia_letivo_sigpae(dia, solicitacao, periodo_escolar):
        return True

    try:
        return DiaCalendario.objects.get(
            escola=solicitacao.escola,
            data__day=dia,
            data__month=solicitacao.mes,
            data__year=solicitacao.ano,
        ).dia_letivo
    except Exception:
        return False


def popula_campos(
    solicitacao,
    tabela,
    dia,
    indice_periodo,
    logs_alunos_matriculados,
    logs_dietas,
    alteracoes_lanche_emergencial,
    kits_lanches,
    tabelas,
    indice_tabela,
):
    valores_dia = [dia]
    periodos = tabela.get("periodos", [])
    periodo_escolar = periodos[0] if len(periodos) == 1 else None
    eh_dia_letivo = get_eh_dia_letivo(dia, solicitacao, periodo_escolar)
    indice_campo = 0
    indice_categoria = 0
    popula_campos_nomes(
        solicitacao,
        tabela,
        dia,
        indice_campo,
        indice_categoria,
        indice_periodo,
        valores_dia,
        logs_alunos_matriculados,
        logs_dietas,
        tabelas,
        indice_tabela,
        alteracoes_lanche_emergencial,
        kits_lanches,
    )
    tabela["valores_campos"] += [valores_dia]
    tabela["dias_letivos"] += [eh_dia_letivo if not dia == "Total" else False]


def avalia_soma_total_com_dados_tabela_anterior(
    valores_para_soma,
    todas_faixas_anterior,
    index,
    index_primeira_coluna_total,
    tabela_anterior,
):
    if (
        todas_faixas_anterior
        and todas_faixas_anterior[-1] != "total"
        and index == index_primeira_coluna_total
    ):
        valores_campos_linha_total_tabela_anterior = tabela_anterior["valores_campos"][
            -1
        ]
        qtd_items_antes_total = todas_faixas_anterior[::-1].index("total")
        valores_tabela_anterior_para_somar = valores_campos_linha_total_tabela_anterior[
            -(qtd_items_antes_total * 2) :
        ]
        valores_para_soma += valores_tabela_anterior_para_somar
    return valores_para_soma


def popula_campos_cei(  # noqa C901
    solicitacao,
    tabela,
    dia,
    indice_periodo,
    logs_dietas,
    total_mensal_categoria,
    tabela_anterior,
):
    valores_dia = [dia]
    indice_campo = 0
    indice_categoria = 0
    indice_faixa = 0
    todas_faixas = []
    todas_faixas_anterior = []

    for categoria in tabela["categorias"]:
        todas_faixas += categoria["faixas_etarias"]
    if tabela_anterior:
        for categoria in tabela_anterior["categorias"]:
            todas_faixas_anterior += categoria["faixas_etarias"]

    categoria_corrente = tabela["categorias"][indice_categoria]["categoria"]
    faixas_etarias = tabela["categorias"][indice_categoria]["faixas_etarias"]
    len_faixas = len([item for item in faixas_etarias if "total" not in item])

    for index, faixa in enumerate(todas_faixas):
        if faixa == "total":
            indice_campo += 1
            if dia != "Total":
                total = contador_frequencia_diaria_cei(
                    solicitacao, tabela, dia, indice_periodo, categoria_corrente
                )
                total_mensal_categoria = total_mensal_categoria + total
                valores_dia += [str(total if total else 0)]
            else:
                indice_inicial = 0
                indice_final = 0
                for i, faixa in enumerate(todas_faixas[:index]):
                    if faixa != "total":
                        indice_final += 2
                    else:
                        indice_final += 1
                        indice_inicial = indice_final
                valores_dia_ = [valor for valor in valores_dia if valor != "Total"]
                valores_para_soma = valores_dia_[indice_inicial:indice_final]
                index_primeira_coluna_total = todas_faixas.index("total")
                valores_para_soma = avalia_soma_total_com_dados_tabela_anterior(
                    valores_para_soma,
                    todas_faixas_anterior,
                    index,
                    index_primeira_coluna_total,
                    tabela_anterior,
                )
                valores_dia += [
                    str(sum([int(v) for v in valores_para_soma if v.isdigit()]))
                ]
                total_mensal_categoria = 0

        else:
            if indice_faixa > len_faixas - 1:
                indice_faixa = 0
                indice_categoria += 1
                categoria_corrente = tabela["categorias"][indice_categoria]["categoria"]
                faixas_etarias = tabela["categorias"][indice_categoria][
                    "faixas_etarias"
                ]
                len_faixas = len(
                    [item for item in faixas_etarias if "total" not in item]
                )

                if indice_campo > tabela["len_periodos"][
                    indice_periodo
                ] - 1 and indice_periodo + 1 < len(tabela["periodos"]):
                    indice_periodo += 1
            popula_faixas_dias(
                dia,
                solicitacao,
                tabela,
                faixa,
                indice_periodo,
                categoria_corrente,
                valores_dia,
                logs_dietas,
            )
            indice_campo += 2
            indice_faixa += 1
    tabela["valores_campos"] += [valores_dia]
    return total_mensal_categoria


def get_alteracoes_lanche_emergencial(solicitacao):
    escola_uuid = solicitacao.escola.uuid
    mes = solicitacao.mes
    ano = solicitacao.ano
    query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola_uuid)
    query_set = query_set.filter(data_evento__month=mes, data_evento__year=ano)
    query_set = query_set.filter(data_evento__lt=obter_data_atual())
    query_set = query_set.filter(motivo__icontains="Emergencial")
    aux = []
    sem_uuid_repetido = []
    for resultado in query_set:
        if resultado.uuid not in aux:
            aux.append(resultado.uuid)
            sem_uuid_repetido.append(resultado)
    query_set = sem_uuid_repetido
    alteracoes_lanche_emergencial = []
    for alteracao_alimentacao in query_set:
        alteracao = alteracao_alimentacao.get_raw_model.objects.get(
            uuid=alteracao_alimentacao.uuid
        )
        if solicitacao.escola.eh_cemei_data(solicitacao.data_referencia):
            alteracoes_lanche_emergencial.append(
                {
                    "dia": f"{alteracao.data.day:02d}",
                    "numero_alunos": alteracao.numero_alunos,
                }
            )
        else:
            alteracoes_lanche_emergencial.append(
                {
                    "dia": f"{alteracao.data.day:02d}",
                    "numero_alunos": sum(
                        [
                            sub.qtd_alunos
                            for sub in alteracao.substituicoes_periodo_escolar.all()
                        ]
                    ),
                }
            )
    return alteracoes_lanche_emergencial


def remover_duplicados(query_set):
    aux = []
    sem_uuid_repetido = []
    for resultado in query_set:
        if resultado.uuid not in aux:
            aux.append(resultado.uuid)
            sem_uuid_repetido.append(resultado)
    return sem_uuid_repetido


def _get_numero_alunos_kit_lanche(kit_lanche, eh_cemei):
    numero_alunos = kit_lanche.quantidade_alimentacoes
    if isinstance(kit_lanche, SolicitacaoKitLancheUnificada):
        return numero_alunos
    if not eh_cemei:
        return numero_alunos
    if kit_lanche.tem_solicitacao_emei:
        return kit_lanche.solicitacao_emei.quantidade_alimentacoes
    return 0


def get_kit_lanche(solicitacao):
    escola_uuid = solicitacao.escola.uuid
    mes = solicitacao.mes
    ano = solicitacao.ano
    query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola_uuid)
    query_set = query_set.filter(data_evento__month=mes, data_evento__year=ano)
    query_set = query_set.filter(data_evento__lt=obter_data_atual())
    query_set = query_set.filter(desc_doc__icontains="Kit Lanche")
    query_set = remover_duplicados(query_set)

    eh_cemei = solicitacao.escola.eh_cemei_data(solicitacao.data_referencia)
    kits_lanches = []
    for kit_lanche in query_set:
        kit_lanche = kit_lanche.get_raw_model.objects.get(uuid=kit_lanche.uuid)
        solicitacao_kit_lanche = (
            kit_lanche if eh_cemei else kit_lanche.solicitacao_kit_lanche
        )
        if kit_lanche:
            numero_alunos = _get_numero_alunos_kit_lanche(kit_lanche, eh_cemei)
            kits_lanches.append(
                {
                    "dia": f"{solicitacao_kit_lanche.data.day:02d}",
                    "numero_alunos": numero_alunos,
                }
            )

    return kits_lanches


def popula_tabelas(solicitacao, tabelas):
    dias_no_mes = range(
        1, monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1
    )
    recreio = getattr(solicitacao, "recreio_nas_ferias", None)
    dias_recreio = (
        range(recreio.data_inicio.day, recreio.data_fim.day + 1) if recreio else None
    )

    logs_alunos_matriculados = LogAlunosMatriculadosPeriodoEscola.objects.filter(
        escola=solicitacao.escola,
        criado_em__month=solicitacao.mes,
        criado_em__year=solicitacao.ano,
        tipo_turma="REGULAR",
    )
    if recreio:
        logs_dietas = LogQuantidadeDietasAutorizadasRecreioNasFerias.objects.filter(
            escola=solicitacao.escola,
            data__range=(recreio.data_inicio, recreio.data_fim),
        )
    else:
        logs_dietas = LogQuantidadeDietasAutorizadas.objects.filter(
            escola=solicitacao.escola,
            data__month=solicitacao.mes,
            data__year=solicitacao.ano,
        )
    alteracoes_lanche_emergencial = get_alteracoes_lanche_emergencial(solicitacao)
    kits_lanches = get_kit_lanche(solicitacao)
    indice_periodo = 0
    quantidade_tabelas = range(0, len(tabelas))
    for indice_tabela in quantidade_tabelas:
        tabela = tabelas[indice_tabela]

        eh_recreio = bool(
            set(tabela.get("periodos", []))
            & {GrupoMedicao.RECREIO_NAS_FERIAS, GRUPO_COLABORADORES}
        )
        dias = dias_recreio if (eh_recreio and dias_recreio) else dias_no_mes

        for dia in list(dias) + ["Total"]:
            popula_campos(
                solicitacao,
                tabela,
                dia,
                indice_periodo,
                logs_alunos_matriculados,
                logs_dietas,
                alteracoes_lanche_emergencial,
                kits_lanches,
                tabelas,
                indice_tabela,
            )
    return tabelas


def popula_tabelas_emebs(solicitacao, tabelas):
    dias_no_mes = range(
        1, monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1
    )
    indice_periodo = 0
    quantidade_tabelas = range(0, len(tabelas))

    alteracoes_lanche_emergencial = get_alteracoes_lanche_emergencial(solicitacao)
    kits_lanches = get_kit_lanche(solicitacao)

    for indice_tabela in quantidade_tabelas:
        tabela = tabelas[indice_tabela]
        for dia in list(dias_no_mes) + ["Total"]:
            valores_dia = [dia]
            periodos = tabela.get("periodos", [])
            periodo_escolar = periodos[0] if len(periodos) == 1 else None
            eh_dia_letivo = get_eh_dia_letivo(dia, solicitacao, periodo_escolar)
            indice_campo = 0
            indice_categoria = 0

            popula_valores_campos(
                solicitacao,
                tabela,
                dia,
                indice_campo,
                indice_categoria,
                indice_periodo,
                valores_dia,
                tabelas,
                indice_tabela,
                alteracoes_lanche_emergencial,
                kits_lanches,
            )
            tabela["valores_campos"] += [valores_dia]
            tabela["dias_letivos"] += [eh_dia_letivo if not dia == "Total" else False]
    return tabelas


def _turma_do_periodo_emebs(periodo_corrente):
    partes = periodo_corrente.split(" - ")
    return partes[1] if len(partes) > 1 else None


def popula_valores_campos(
    solicitacao,
    tabela,
    dia,
    indice_campo,
    indice_categoria,
    indice_periodo,
    valores_dia,
    tabelas,
    indice_tabela,
    alteracoes_lanche_emergencial,
    kits_lanches,
):
    categoria_corrente = tabela["categorias"][indice_categoria]
    periodo_corrente = tabela["periodos"][indice_periodo]
    logs_alunos_matriculados = get_logs_emebs(
        solicitacao, "alunos_matriculados", periodo_corrente
    )
    logs_dietas = get_logs_emebs(solicitacao, "dietas", periodo_corrente)
    for campo in tabela["nomes_campos"]:
        if indice_campo > tabela["len_categorias"][indice_categoria] - 1:
            indice_campo = 0
            indice_categoria += 1
            categoria_corrente = tabela["categorias"][indice_categoria]
            periodo_corrente = tabela["periodos"][indice_periodo]

            logs_alunos_matriculados = get_logs_emebs(
                solicitacao, "alunos_matriculados", periodo_corrente
            )
            logs_dietas = get_logs_emebs(solicitacao, "dietas", periodo_corrente)

            if indice_categoria > len(
                tabela["categorias_dos_periodos"][periodo_corrente]
            ) - 1 and indice_periodo + 1 < len(tabela["periodos"]):
                indice_periodo += 1
                periodo_corrente = tabela["periodos"][indice_periodo]

                logs_alunos_matriculados = get_logs_emebs(
                    solicitacao, "alunos_matriculados", periodo_corrente
                )
                logs_dietas = get_logs_emebs(solicitacao, "dietas", periodo_corrente)
        if dia == "Total":
            popula_campo_total(
                tabela,
                campo,
                valores_dia,
                indice_categoria,
                indice_campo,
                categoria_corrente,
            )
        else:
            popula_campo_matriculados(
                dia,
                campo,
                indice_campo,
                valores_dia,
                logs_alunos_matriculados,
                categoria_corrente,
                periodo_corrente,
            )

            popula_campo_aprovadas(
                solicitacao,
                dia,
                campo,
                categoria_corrente,
                valores_dia,
                logs_dietas,
                periodo_corrente,
            )

            popula_campo_total_refeicoes_pagamento(
                solicitacao,
                tabela,
                campo,
                categoria_corrente,
                valores_dia,
                indice_periodo,
                tabelas,
                indice_tabela,
            )

            popula_campo_total_sobremesas_pagamento(
                solicitacao,
                tabela,
                campo,
                categoria_corrente,
                valores_dia,
                indice_periodo,
                tabelas,
                indice_tabela,
            )
            popula_campo_solicitado(
                solicitacao,
                tabela,
                campo,
                dia,
                categoria_corrente,
                valores_dia,
                alteracoes_lanche_emergencial,
                kits_lanches,
            )
            popula_campo_consumido_solicitacoes_alimentacao(
                solicitacao,
                dia,
                campo,
                categoria_corrente,
                valores_dia,
                _turma_do_periodo_emebs(periodo_corrente),
            )

            if campo not in [
                "participantes",
                "matriculados",
                "aprovadas",
                "total_refeicoes_pagamento",
                "total_sobremesas_pagamento",
                "solicitado",
                "consumido",
            ]:
                popula_campos_preenchidos_pela_escola(
                    solicitacao,
                    tabela,
                    campo,
                    dia,
                    indice_periodo,
                    categoria_corrente,
                    valores_dia,
                )
        indice_campo += 1


def get_logs_emebs(solicitacao, tipo_log, periodo_corrente):
    tipo_turma = periodo_corrente.split(" - ")[1]
    logs = None

    if tipo_log == "dietas":
        logs = LogQuantidadeDietasAutorizadas.objects.filter(
            escola=solicitacao.escola,
            data__month=solicitacao.mes,
            data__year=solicitacao.ano,
            infantil_ou_fundamental=tipo_turma,
        )
    elif tipo_log == "alunos_matriculados":
        logs = LogAlunosMatriculadosPeriodoEscola.objects.filter(
            escola=solicitacao.escola,
            criado_em__month=solicitacao.mes,
            criado_em__year=solicitacao.ano,
            tipo_turma="REGULAR",
            infantil_ou_fundamental=tipo_turma,
        )
    return logs


def get_lista_dias_letivos(solicitacao, periodo_escolar=None):
    eh_recreio = (
        hasattr(solicitacao, "recreio_nas_ferias") and solicitacao.recreio_nas_ferias
    )

    if eh_recreio:
        recreio = solicitacao.recreio_nas_ferias
        return [
            get_eh_dia_letivo(dia, solicitacao)
            for dia in range(recreio.data_inicio.day, recreio.data_fim.day + 1)
        ]

    _, num_dias = monthrange(int(solicitacao.ano), int(solicitacao.mes))
    return [
        get_eh_dia_letivo(dia, solicitacao, periodo_escolar)
        for dia in range(1, num_dias + 1)
    ]


def popula_tabelas_cei(solicitacao, tabelas):
    dias_no_mes = range(
        1, monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1
    )
    logs_dietas = LogQuantidadeDietasAutorizadasCEI.objects.filter(
        escola=solicitacao.escola,
        data__month=solicitacao.mes,
        data__year=solicitacao.ano,
    )

    indice_periodo = 0
    quantidade_tabelas = range(0, len(tabelas))
    total_mensal_categoria = 0

    for indice_tabela in quantidade_tabelas:
        tabela = tabelas[indice_tabela]
        tabela_anterior = tabelas[indice_tabela - 1] if indice_tabela > 0 else None

        periodos = tabela.get("periodos", [])
        periodo_escolar = periodos[0] if len(periodos) == 1 else None

        tabela["dias_letivos"] = []
        for dia in list(dias_no_mes) + ["Total"]:
            tabela["dias_letivos"] += [
                (
                    get_eh_dia_letivo(dia, solicitacao, periodo_escolar)
                    if dia != "Total"
                    else False
                )
            ]

            total_mensal_categoria = popula_campos_cei(
                solicitacao,
                tabela,
                dia,
                indice_periodo,
                logs_dietas,
                total_mensal_categoria,
                tabela_anterior,
            )

    return tabelas


def popula_tabelas_cemei(solicitacao, tabelas, recreio: bool = False):
    if recreio:
        recreio_obj = solicitacao.recreio_nas_ferias
        dias_no_mes = range(
            recreio_obj.data_inicio.day,
            recreio_obj.data_fim.day + 1,
        )
    else:
        dias_no_mes = range(
            1,
            monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1,
        )
    logs_alunos_matriculados = LogAlunosMatriculadosPeriodoEscola.objects.filter(
        escola=solicitacao.escola,
        criado_em__month=solicitacao.mes,
        criado_em__year=solicitacao.ano,
        tipo_turma="REGULAR",
    )

    alteracoes_lanche_emergencial = get_alteracoes_lanche_emergencial(solicitacao)
    kits_lanches = get_kit_lanche(solicitacao)

    quantidade_tabelas = range(0, len(tabelas))

    for indice_tabela in quantidade_tabelas:
        tabela = tabelas[indice_tabela]
        for dia in list(dias_no_mes) + ["Total"]:
            popula_campos_cemei(
                solicitacao,
                tabela,
                dia,
                logs_alunos_matriculados,
                alteracoes_lanche_emergencial,
                kits_lanches,
                tabelas,
                indice_tabela,
                recreio=recreio,
            )
    return tabelas


def _indices_campos_sem_faixas(tabela):
    """Retorna (período, categoria) do primeiro bloco sem faixas etárias.

    Após popular as faixas etárias, os campos restantes (``nomes_campos``) não
    começam no índice zero quando a mesma tabela mescla períodos com e sem
    faixas (ex.: INTEGRAL + Infantil INTEGRAL em uma CEMEI).
    """
    for indice_categoria, periodo in enumerate(tabela.get("periodo_por_categoria", [])):
        if not _nome_periodo_tem_faixas_etarias_cemei(periodo):
            return tabela["periodos"].index(periodo), indice_categoria
    return 0, 0


def popula_campos_cemei(
    solicitacao,
    tabela,
    dia,
    logs_alunos_matriculados,
    alteracoes_lanche_emergencial,
    kits_lanches,
    tabelas,
    indice_tabela,
    recreio: bool = False,
):
    valores_dia = [dia]
    periodos = tabela.get("periodos", [])
    periodo_escolar = periodos[0] if len(periodos) == 1 else None
    eh_dia_letivo = get_eh_dia_letivo(dia, solicitacao, periodo_escolar)
    indice_campo = 0
    indice_categoria = 0
    indice_periodo = 0

    faixas_etarias = tabela["faixas_etarias"]
    periodo_corrente = tabela["periodos"][indice_periodo]

    if recreio:
        modelo = (
            LogQuantidadeDietasAutorizadasRecreioNasFeriasCEI
            if _nome_periodo_tem_faixas_etarias_cemei(periodo_corrente)
            else LogQuantidadeDietasAutorizadasRecreioNasFerias
        )
    else:
        modelo = (
            LogQuantidadeDietasAutorizadasCEI
            if _nome_periodo_tem_faixas_etarias_cemei(periodo_corrente)
            else LogQuantidadeDietasAutorizadas
        )

    logs_dietas = modelo.objects.filter(
        escola=solicitacao.escola,
        data__month=solicitacao.mes,
        data__year=solicitacao.ano,
    )

    if len(faixas_etarias):
        popula_campos_faixas_etarias(
            solicitacao,
            tabela,
            dia,
            indice_periodo,
            logs_dietas,
            indice_campo,
            faixas_etarias,
            valores_dia,
            indice_categoria,
            recreio=recreio,
        )

    if len(tabela["nomes_campos"]):
        indice_periodo_nomes, indice_categoria_nomes = _indices_campos_sem_faixas(
            tabela
        )
        popula_campos_nomes(
            solicitacao,
            tabela,
            dia,
            indice_campo,
            indice_categoria_nomes,
            indice_periodo_nomes,
            valores_dia,
            logs_alunos_matriculados,
            logs_dietas,
            tabelas,
            indice_tabela,
            alteracoes_lanche_emergencial,
            kits_lanches,
            eh_cemei=True,
        )

    tabela["valores_campos"] += [valores_dia]
    tabela["dias_letivos"] += [eh_dia_letivo if not dia == "Total" else False]


def popula_campos_nomes(
    solicitacao,
    tabela,
    dia,
    indice_campo,
    indice_categoria,
    indice_periodo,
    valores_dia,
    logs_alunos_matriculados,
    logs_dietas,
    tabelas,
    indice_tabela,
    alteracoes_lanche_emergencial,
    kits_lanches,
    eh_cemei=False,
):
    categoria_corrente = tabela["categorias"][indice_categoria]
    periodo_corrente = tabela["periodos"][indice_periodo]
    indice_nome_por_periodo = 0
    for campo in tabela["nomes_campos"]:
        if indice_campo > tabela["len_categorias"][indice_categoria] - 1:
            indice_campo = 0
            indice_categoria += 1
            categoria_corrente = tabela["categorias"][indice_categoria]
            if indice_nome_por_periodo > tabela["len_periodos"][indice_periodo] - 1:
                indice_periodo += 1
                periodo_corrente = tabela["periodos"][indice_periodo]
                indice_nome_por_periodo = 0
        if dia == "Total":
            popula_campo_total(
                tabela,
                campo,
                valores_dia,
                indice_categoria,
                indice_campo,
                categoria_corrente,
            )
        else:
            popula_campo_matriculados(
                dia,
                campo,
                indice_campo,
                valores_dia,
                logs_alunos_matriculados,
                categoria_corrente,
                periodo_corrente,
                eh_cemei=eh_cemei,
            )
            popula_campo_participantes(
                dia,
                campo,
                valores_dia,
                solicitacao,
                categoria_corrente,
                periodo_corrente,
            )
            popula_campo_aprovadas(
                solicitacao,
                dia,
                campo,
                categoria_corrente,
                valores_dia,
                logs_dietas,
                periodo_corrente,
                eh_cemei=eh_cemei,
            )
            popula_campo_consumido_solicitacoes_alimentacao(
                solicitacao, dia, campo, categoria_corrente, valores_dia
            )
            popula_campo_total_refeicoes_pagamento(
                solicitacao,
                tabela,
                campo,
                categoria_corrente,
                valores_dia,
                indice_periodo,
                tabelas,
                indice_tabela,
            )
            popula_campo_total_sobremesas_pagamento(
                solicitacao,
                tabela,
                campo,
                categoria_corrente,
                valores_dia,
                indice_periodo,
                tabelas,
                indice_tabela,
            )
            popula_campo_solicitado(
                solicitacao,
                tabela,
                campo,
                dia,
                categoria_corrente,
                valores_dia,
                alteracoes_lanche_emergencial,
                kits_lanches,
            )
            if campo not in [
                "participantes",
                "matriculados",
                "aprovadas",
                "total_refeicoes_pagamento",
                "total_sobremesas_pagamento",
                "solicitado",
                "consumido",
            ]:
                popula_campos_preenchidos_pela_escola(
                    solicitacao,
                    tabela,
                    campo,
                    dia,
                    indice_periodo,
                    categoria_corrente,
                    valores_dia,
                )
        indice_campo += 1
        indice_nome_por_periodo += 1


def _atualiza_indices_categoria(
    tabela, indice_faixa, len_faixa, indice_categoria, indice_periodo
):
    if len_faixa > tabela["len_categorias"][indice_categoria] - 1:
        indice_faixa = 0
        len_faixa = 0
        indice_categoria += 1
        periodo_corrente = tabela["periodos"][indice_periodo]
        categorias_do_periodo = tabela["categorias_dos_periodos"][periodo_corrente]
        if indice_categoria > len(
            categorias_do_periodo
        ) - 1 and indice_periodo + 1 < len(tabela["periodos"]):
            indice_periodo += 1
    return indice_faixa, len_faixa, indice_categoria, indice_periodo


def _popula_faixa_ou_total(
    faixa,
    dia,
    solicitacao,
    tabela,
    indice_periodo,
    categoria_corrente,
    valores_dia,
    logs_dietas,
    indice_categoria,
    indice_faixa,
    recreio,
):
    if faixa == "total":
        if dia != "Total":
            return popula_total_faixas(
                tabela,
                indice_periodo,
                valores_dia,
                solicitacao,
                dia,
                categoria_corrente,
            )
        popula_campo_total_cemei(tabela, valores_dia, indice_categoria, indice_faixa)
    else:
        popula_faixas_dias(
            dia,
            solicitacao,
            tabela,
            faixa,
            indice_periodo,
            categoria_corrente,
            valores_dia,
            logs_dietas,
            recreio=recreio,
            primeira_faixa=(indice_faixa == 0),
        )
    return valores_dia


def popula_campos_faixas_etarias(
    solicitacao,
    tabela,
    dia,
    indice_periodo,
    logs_dietas,
    indice_campo,
    faixas_etarias,
    valores_dia,
    indice_categoria,
    recreio: bool = False,
):
    indice_faixa = 0
    len_faixa = 0

    for faixa in faixas_etarias:
        if recreio:
            len_faixa = 0 if indice_faixa == 0 else len_faixa + 1
        else:
            len_faixa = get_indice_faixa(len_faixa, faixa, indice_faixa)

        indice_faixa, len_faixa, indice_categoria, indice_periodo = (
            _atualiza_indices_categoria(
                tabela, indice_faixa, len_faixa, indice_categoria, indice_periodo
            )
        )
        categoria_corrente = tabela["categorias"][indice_categoria]

        valores_dia = _popula_faixa_ou_total(
            faixa,
            dia,
            solicitacao,
            tabela,
            indice_periodo,
            categoria_corrente,
            valores_dia,
            logs_dietas,
            indice_categoria,
            indice_faixa,
            recreio,
        )
        indice_faixa += 1

    indice_periodo += 1
    indice_categoria += 1
    return indice_periodo, indice_categoria


def _get_total_categoria_recreio(tabela, valores_dia, indice_categoria):
    inicio_categoria = 1
    for i in range(indice_categoria):
        inicio_categoria += tabela["len_categorias"][i]
    largura_sem_total = tabela["len_categorias"][indice_categoria] - 1
    segmento = valores_dia[inicio_categoria : inicio_categoria + largura_sem_total]
    return sum(int(valor) for valor in segmento if valor.isdigit())


def popula_campo_total_cemei(tabela, valores_dia, indice_categoria, indice_faixa):
    try:
        if tabela.get("recreio", False):
            valores_dia += [
                str(_get_total_categoria_recreio(tabela, valores_dia, indice_categoria))
            ]
            return

        indice_valor_campo = tabela["len_categorias"][indice_categoria]
        if indice_categoria != 0:
            for i in range(indice_categoria):
                indice_valor_campo += tabela["len_categorias"][i]

        values = [valores[indice_valor_campo] for valores in tabela["valores_campos"]]
        valores_dia += [sum(int(x) for x in values)]
    except Exception:
        valores_dia += ["0"]


def get_indice_faixa(len_faixa, faixa, indice_faixa):
    if indice_faixa == 0:
        len_faixa = 0
    else:
        len_faixa += 2 if faixa != "total" else 1

    return len_faixa


def popula_total_faixas(
    tabela,
    indice_periodo,
    valores_dia,
    solicitacao,
    dia,
    categoria_corrente,
):
    total = contador_frequencia_diaria_cei(
        solicitacao, tabela, dia, indice_periodo, categoria_corrente
    )

    valores_dia += [str(total if total else 0)]

    return valores_dia


def _get_medicao_por_periodo(medicoes, periodo: str):
    if periodo.startswith(GRUPO_COLABORADORES) or periodo.startswith(
        GrupoMedicao.RECREIO_NAS_FERIAS
    ):
        return medicoes.get(grupo__nome=periodo)
    return medicoes.get(periodo_escolar__nome=periodo, grupo=None)


def _popula_faixas_dias_total(
    solicitacao,
    tabela,
    faixa_id,
    indice_periodo,
    categoria_corrente,
    valores_dia,
    recreio,
    primeira_faixa,
):
    total = contador_frequencia_total_cei(
        solicitacao,
        tabela,
        faixa_id,
        indice_periodo,
        categoria_corrente,
    )
    valor_total = str(total or 0)
    if not recreio:
        valores_dia += ["-", valor_total]
        return
    if categoria_corrente == CategoriaMedicao.ALIMENTACAO:
        if primeira_faixa:
            valores_dia += ["-"]
        valores_dia += [valor_total]
        return
    valores_dia += ["-", valor_total]


def _popula_faixas_dias_recreio(
    solicitacao,
    tabela,
    faixa_id,
    dia,
    indice_periodo,
    categoria_corrente,
    valores_dia,
    primeira_faixa,
    logs_dietas,
):
    if primeira_faixa and categoria_corrente == CHAVE_ALIMENTACAO_REGULAR:
        valores_dia += [
            _get_participantes_recreio_cei(solicitacao, tabela, indice_periodo, dia)
        ]
    if categoria_corrente != CHAVE_ALIMENTACAO_REGULAR:
        popula_campo_aprovadas_cei(
            solicitacao,
            faixa_id,
            dia,
            categoria_corrente,
            valores_dia,
            logs_dietas,
            tabela,
            indice_periodo,
            recreio=True,
        )
    popula_campos_preenchidos_pela_escola_cei(
        solicitacao,
        tabela,
        faixa_id,
        dia,
        indice_periodo,
        categoria_corrente,
        valores_dia,
    )


def _popula_faixas_dias_normal(
    solicitacao,
    tabela,
    faixa_id,
    dia,
    indice_periodo,
    categoria_corrente,
    valores_dia,
    logs_dietas,
):
    if categoria_corrente == CHAVE_ALIMENTACAO_REGULAR:
        popula_campo_matriculados_cei(
            solicitacao,
            tabela,
            faixa_id,
            dia,
            indice_periodo,
            categoria_corrente,
            valores_dia,
        )
    else:
        popula_campo_aprovadas_cei(
            solicitacao,
            faixa_id,
            dia,
            categoria_corrente,
            valores_dia,
            logs_dietas,
            tabela,
            indice_periodo,
        )
    popula_campos_preenchidos_pela_escola_cei(
        solicitacao,
        tabela,
        faixa_id,
        dia,
        indice_periodo,
        categoria_corrente,
        valores_dia,
    )


def popula_faixas_dias(
    dia,
    solicitacao,
    tabela,
    faixa,
    indice_periodo,
    categoria_corrente,
    valores_dia,
    logs_dietas,
    recreio: bool = False,
    primeira_faixa: bool = False,
):
    if not faixa:
        return
    inicio, fim = string_to_faixa(faixa)
    faixa_id = FaixaEtaria.objects.get(inicio=inicio, fim=fim, ativo=True).id

    if dia == "Total":
        _popula_faixas_dias_total(
            solicitacao,
            tabela,
            faixa_id,
            indice_periodo,
            categoria_corrente,
            valores_dia,
            recreio,
            primeira_faixa,
        )
    elif recreio:
        _popula_faixas_dias_recreio(
            solicitacao,
            tabela,
            faixa_id,
            dia,
            indice_periodo,
            categoria_corrente,
            valores_dia,
            primeira_faixa,
            logs_dietas,
        )
    else:
        _popula_faixas_dias_normal(
            solicitacao,
            tabela,
            faixa_id,
            dia,
            indice_periodo,
            categoria_corrente,
            valores_dia,
            logs_dietas,
        )


def _get_participantes_recreio_cei(solicitacao, tabela, indice_periodo, dia):
    periodo = tabela["periodos"][indice_periodo]
    medicao = _get_medicao_por_periodo(solicitacao.medicoes.all(), periodo)
    if medicao is None:
        return "0"
    valor = (
        medicao.valores_medicao.filter(
            dia=f"{dia:02d}",
            nome_campo="participantes",
        )
        .values_list("valor", flat=True)
        .first()
    )
    return valor if valor is not None else "0"


def build_tabelas_relatorio_medicao(solicitacao, ordem_periodos=None):
    tabelas_com_headers = build_headers_tabelas(solicitacao, ordem_periodos)
    tabelas_populadas = popula_tabelas(solicitacao, tabelas_com_headers)
    return tabelas_populadas


def _normalizar_nome_campo_escola_aberta(nome):
    nome_sem_acentos = "".join(
        caractere
        for caractere in unicodedata.normalize("NFD", nome)
        if not unicodedata.combining(caractere)
    )
    return nome_sem_acentos.lower().replace(" ", "_")


def _obter_campos_escola_aberta(unidade):
    tipos_alimentacao = [
        _normalizar_nome_campo_escola_aberta(nome)
        for nome in unidade.tipos_alimentacao.values_list("nome", flat=True)
    ]
    campos = ["participantes"]

    for campo in ["lanche", "lanche_4h"]:
        if campo in tipos_alimentacao:
            campos.append(campo)

    if "refeicao" in tipos_alimentacao:
        campos += [
            "refeicao",
            "repeticao_refeicao",
            "total_refeicoes_pagamento",
        ]

    if "sobremesa" in tipos_alimentacao:
        campos += [
            "sobremesa",
            "repeticao_sobremesa",
            "total_sobremesas_pagamento",
        ]

    campos_padrao = {
        "lanche",
        "lanche_4h",
        "refeicao",
        "sobremesa",
        "repeticao_refeicao",
        "repeticao_sobremesa",
        "total_refeicoes_pagamento",
        "total_sobremesas_pagamento",
    }
    campos += [campo for campo in tipos_alimentacao if campo not in campos_padrao]

    return campos


def _obter_valores_escola_aberta(solicitacao):
    medicao = solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.ESCOLA_ABERTA
    ).first()
    if not medicao:
        return {}

    return {
        (valor["nome_campo"], valor["dia"]): valor["valor"]
        for valor in medicao.valores_medicao.filter(
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO
        ).values("nome_campo", "dia", "valor")
    }


def _valor_inteiro_escola_aberta(valores, nome_campo, dia):
    try:
        return int(valores.get((nome_campo, dia), 0))
    except (TypeError, ValueError):
        return 0


def _valor_campo_escola_aberta(campo, valores, dia, participantes):
    if campo == "total_refeicoes_pagamento":
        refeicao = _valor_inteiro_escola_aberta(valores, "refeicao", dia)
        repeticao = _valor_inteiro_escola_aberta(valores, "repeticao_refeicao", dia)
        return min(refeicao + repeticao, participantes)

    if campo == "total_sobremesas_pagamento":
        sobremesa = _valor_inteiro_escola_aberta(valores, "sobremesa", dia)
        repeticao = _valor_inteiro_escola_aberta(valores, "repeticao_sobremesa", dia)
        return min(sobremesa + repeticao, participantes)

    return _valor_inteiro_escola_aberta(valores, campo, dia)


def _montar_linhas_escola_aberta(campos, valores, quantidade_dias):
    linhas = []

    for dia in range(1, quantidade_dias + 1):
        dia_formatado = f"{dia:02d}"
        participantes = _valor_inteiro_escola_aberta(
            valores, "participantes", dia_formatado
        )
        linha = [dia, participantes]
        linha += [
            _valor_campo_escola_aberta(campo, valores, dia_formatado, participantes)
            for campo in campos[1:]
        ]
        linhas.append(linha)

    return linhas


def build_tabela_escola_aberta(solicitacao):
    escola = solicitacao.escola
    if not (escola.eh_emef or escola.eh_ceu_gestao):
        return None

    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)
    unidade = obter_unidade_escola_aberta_por_mes_ano(escola.uuid, mes, ano)
    if not unidade:
        return None

    campos = _obter_campos_escola_aberta(unidade)
    valores = _obter_valores_escola_aberta(solicitacao)
    quantidade_dias = calendar.monthrange(ano, mes)[1]
    linhas = _montar_linhas_escola_aberta(campos, valores, quantidade_dias)

    linha_total = ["Total"] + [
        sum(linha[indice] for linha in linhas) for indice in range(1, len(campos) + 1)
    ]

    return {
        "periodos": [GrupoMedicao.ESCOLA_ABERTA],
        "categorias": [CategoriaMedicao.ALIMENTACAO],
        "nomes_campos": campos,
        "len_periodos": [len(campos)],
        "len_categorias": [len(campos)],
        "valores_campos": linhas + [linha_total],
        "ordem_periodos_grupos": [11],
        "dias_letivos": [linha[1] > 0 for linha in linhas] + [False],
        "categorias_dos_periodos": {
            GrupoMedicao.ESCOLA_ABERTA: [
                {
                    "categoria": CategoriaMedicao.ALIMENTACAO,
                    "numero_campos": len(campos),
                }
            ]
        },
    }


def build_tabelas_relatorio_medicao_cei(solicitacao):
    tabelas_com_headers = build_headers_tabelas_cei(solicitacao)
    tabelas_populadas = popula_tabelas_cei(solicitacao, tabelas_com_headers)

    return tabelas_populadas


def build_tabelas_relatorio_medicao_cei_recreio_nas_ferias(solicitacao):
    medicao_recreio = solicitacao.medicoes.get(
        grupo__nome=GrupoMedicao.RECREIO_NAS_FERIAS
    )
    medicao_colaboradores = solicitacao.medicoes.filter(
        grupo__nome=GRUPO_COLABORADORES
    ).first()

    tabela_recreio = build_tabela_recreio_nas_ferias_cei(solicitacao, medicao_recreio)
    tabela_colaboradores = (
        build_tabela_colaboradores_cei(solicitacao, medicao_colaboradores)
        if medicao_colaboradores
        else None
    )

    recreio = solicitacao.recreio_nas_ferias
    dias_letivos = [
        get_eh_dia_letivo(dia, solicitacao)
        for dia in range(recreio.data_inicio.day, recreio.data_fim.day + 1)
    ]

    return tabela_recreio, tabela_colaboradores, dias_letivos


def build_tabelas_relatorio_medicao_cemei(solicitacao):
    tabelas_com_headers = build_headers_tabelas_cemei(solicitacao)
    recreio = bool(getattr(solicitacao, "recreio_nas_ferias", False))
    tabelas_populadas = popula_tabelas_cemei(
        solicitacao, tabelas_com_headers, recreio=recreio
    )
    return tabelas_populadas


def build_tabelas_relatorio_medicao_emebs(solicitacao):
    tabelas_com_headers = build_headers_tabelas_emebs(solicitacao)
    tabelas_populadas = popula_tabelas_emebs(solicitacao, tabelas_com_headers)
    return tabelas_populadas


def build_lista_campos_observacoes(solicitacao, tipo_turma=None):
    observacoes = list(
        solicitacao.medicoes.filter(
            valores_medicao__nome_campo="observacoes",
            valores_medicao__infantil_ou_fundamental=(
                tipo_turma if tipo_turma is not None else "N/A"
            ),
        )
        .values_list(
            "valores_medicao__dia",
            "periodo_escolar__nome",
            "valores_medicao__categoria_medicao__nome",
            "valores_medicao__valor",
            "grupo__nome",
        )
        .order_by(
            "valores_medicao__dia",
            "grupo__nome",
            "periodo_escolar__nome",
            "valores_medicao__categoria_medicao__nome",
        )
    )
    return observacoes


def tratar_lanches_de_permissoes_lancamentos(total_por_nome_campo: dict):
    total_por_nome_campo["lanche"] = total_por_nome_campo.pop(
        "lanche", 0
    ) + total_por_nome_campo.pop("2_lanche_5h", 0)
    total_por_nome_campo["lanche_4h"] = total_por_nome_campo.pop(
        "lanche_4h", 0
    ) + total_por_nome_campo.pop("2_lanche_4h", 0)
    return total_por_nome_campo


def tratar_segunda_refeicao_permissoes_lancamentos(
    total_por_nome_campo: dict, eh_emei=False
):
    total_por_nome_campo["refeicao"] = total_por_nome_campo.pop(
        "refeicao", 0
    ) + total_por_nome_campo.pop("2_refeicao_1_oferta", 0)

    total_repeticao_2_refeicao = total_por_nome_campo.pop("repeticao_2_refeicao", 0)

    if not eh_emei:
        total_por_nome_campo["refeicao"] += total_repeticao_2_refeicao

    return total_por_nome_campo


def tratar_segunda_sobremesa_permissoes_lancamentos(
    total_por_nome_campo: dict, eh_emei=False
):
    total_por_nome_campo["sobremesa"] = total_por_nome_campo.pop(
        "sobremesa", 0
    ) + total_por_nome_campo.pop("2_sobremesa_1_oferta", 0)

    total_repeticao_2_sobremesa = total_por_nome_campo.pop("repeticao_2_sobremesa", 0)

    if not eh_emei:
        total_por_nome_campo["sobremesa"] += total_repeticao_2_sobremesa

    return total_por_nome_campo


def get_total_refeicao_tratado_cemei(total_por_nome_campo) -> int:
    total_por_nome_campo.pop("repeticao_refeicao", None)
    total_por_nome_campo.pop("repeticao_2_refeicao", None)
    return total_por_nome_campo.pop("refeicao", 0) + total_por_nome_campo.pop(
        "2_refeicao_1_oferta", 0
    )


def get_total_sobremesa_tratado_cemei(total_por_nome_campo) -> int:
    total_por_nome_campo.pop("repeticao_sobremesa", None)
    total_por_nome_campo.pop("repeticao_2_sobremesa", None)
    return total_por_nome_campo.pop("sobremesa", 0) + total_por_nome_campo.pop(
        "2_sobremesa_1_oferta", 0
    )


def get_total_lanche_tratado_cemei(total_por_nome_campo) -> int:
    return (
        total_por_nome_campo.pop("lanche", 0)
        + total_por_nome_campo.pop("2_lanche_4h", 0)
        + total_por_nome_campo.pop("2_lanche_5h", 0)
    )


def tratar_valores_cemei(total_por_nome_campo: dict):
    total_por_nome_campo["refeicao"] = get_total_refeicao_tratado_cemei(
        total_por_nome_campo
    )
    total_por_nome_campo["sobremesa"] = get_total_sobremesa_tratado_cemei(
        total_por_nome_campo
    )
    total_por_nome_campo["lanche"] = get_total_lanche_tratado_cemei(
        total_por_nome_campo
    )

    return total_por_nome_campo


def tratar_valores(solicitacao, escola, total_por_nome_campo: dict):
    _total_por_nome_campo = total_por_nome_campo.copy()

    if escola.eh_cemei_data(solicitacao.data_referencia):
        return tratar_valores_cemei(_total_por_nome_campo)

    _total_por_nome_campo = tratar_lanches_de_permissoes_lancamentos(
        _total_por_nome_campo
    )

    total_repeticao_refeicao = _total_por_nome_campo.pop("repeticao_refeicao", 0)
    total_repeticao_sobremesa = _total_por_nome_campo.pop("repeticao_sobremesa", 0)

    if escola.eh_emei_data(solicitacao.data_referencia):
        _total_por_nome_campo = tratar_segunda_refeicao_permissoes_lancamentos(
            _total_por_nome_campo, True
        )
        _total_por_nome_campo = tratar_segunda_sobremesa_permissoes_lancamentos(
            _total_por_nome_campo, True
        )
    else:
        _total_por_nome_campo["refeicao"] = (
            _total_por_nome_campo.pop("refeicao", 0) + total_repeticao_refeicao
        )
        _total_por_nome_campo["sobremesa"] = (
            _total_por_nome_campo.pop("sobremesa", 0) + total_repeticao_sobremesa
        )

        _total_por_nome_campo = tratar_segunda_refeicao_permissoes_lancamentos(
            _total_por_nome_campo
        )
        _total_por_nome_campo = tratar_segunda_sobremesa_permissoes_lancamentos(
            _total_por_nome_campo
        )

    return _total_por_nome_campo


def get_nome_campo(campo):
    campos = {
        "desjejum": TIPOS_ALIMENTACAO.DESJEJUM.value,
        "colacao": TIPOS_ALIMENTACAO.COLACAO.value,
        "refeicao_tarde": "Refeição da tarde",
        "almoco": "Almoco",
        "lanche": TIPOS_ALIMENTACAO.LANCHE.value,
        "lanche_4h": TIPOS_ALIMENTACAO.LANCHE_4H.value,
        "lanche_extra": "Lanche Extra",
        "refeicao": TIPOS_ALIMENTACAO.REFEICAO.value,
        "repeticao_refeicao": "Repetição de Refeição",
        "lanche_emergencial": TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value,
        "kit_lanche": "Kit Lanche",
        "sobremesa": TIPOS_ALIMENTACAO.SOBREMESA.value,
        "repeticao_sobremesa": "Repetição de Sobremesa",
    }
    return campos.get(campo, campo)


def somar_lanches(values, medicao, campo, tipo_turma=None):
    if campo == "lanche":
        values_lanche_e_2_lanche_5h = medicao.valores_medicao.filter(
            categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
            nome_campo__in=["lanche", "2_lanche_5h"],
            infantil_ou_fundamental=tipo_turma if tipo_turma is not None else "N/A",
        )
        values = values_lanche_e_2_lanche_5h
    if campo == "lanche_4h":
        values_lanche_4h_e_2_lanche_4h = medicao.valores_medicao.filter(
            categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
            nome_campo__in=["lanche_4h", "2_lanche_4h"],
            infantil_ou_fundamental=tipo_turma if tipo_turma is not None else "N/A",
        )
        values = values_lanche_4h_e_2_lanche_4h
    return values


def somar_valores_semelhantes(
    values,
    medicao,
    campo,
    solicitacao,
    dict_total_refeicoes,
    dict_total_sobremesas,
    tipo_turma=None,
):
    medicao_nome = get_medicao_nome(solicitacao, medicao, tipo_turma)

    if campo == "refeicao":
        if medicao_nome in dict_total_refeicoes.keys():
            values = dict_total_refeicoes[medicao_nome]
        else:
            values_repeticao_refeicao = medicao.valores_medicao.filter(
                categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
                nome_campo__in=[
                    "repeticao_refeicao",
                    "2_refeicao_1_oferta",
                    "repeticao_2_refeicao",
                ],
                infantil_ou_fundamental=(
                    tipo_turma if tipo_turma is not None else "N/A"
                ),
            )
            values = values | values_repeticao_refeicao
    if campo == "sobremesa":
        if medicao_nome in dict_total_sobremesas.keys():
            values = dict_total_sobremesas[medicao_nome]
        else:
            values_repeticao_sobremesa = medicao.valores_medicao.filter(
                categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
                nome_campo__in=[
                    "repeticao_sobremesa",
                    "2_sobremesa_1_oferta",
                    "repeticao_2_sobremesa",
                ],
                infantil_ou_fundamental=(
                    tipo_turma if tipo_turma is not None else "N/A"
                ),
            )
            values = values | values_repeticao_sobremesa
    values = somar_lanches(values, medicao, campo, tipo_turma)
    return values


def get_medicao_nome(solicitacao, medicao, tipo_turma):
    nome_periodo_escolar = (
        medicao.periodo_escolar.nome if medicao.periodo_escolar else None
    )
    nome_grupo = medicao.grupo.nome if medicao.grupo else None

    if solicitacao.escola.eh_emebs_data(solicitacao.data_referencia):
        medicao_nome = (
            f"{nome_periodo_escolar} - {tipo_turma}"
            if nome_periodo_escolar
            else f"{nome_grupo} - {tipo_turma}"
        )
    else:
        medicao_nome = nome_periodo_escolar or nome_grupo

    return medicao_nome


def get_somatorio_manha(
    campo, solicitacao, dict_total_refeicoes, dict_total_sobremesas, tipo_turma=None
):
    try:
        if solicitacao.escola.eh_cemei_data(solicitacao.data_referencia):
            medicao = solicitacao.medicoes.get(grupo__nome=GrupoMedicao.INFANTIL_MANHA)
        else:
            medicao = solicitacao.medicoes.get(
                periodo_escolar__nome="MANHA",
                grupo=None,
            )
        values = medicao.valores_medicao.filter(
            categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
            nome_campo=campo,
            infantil_ou_fundamental=tipo_turma if tipo_turma is not None else "N/A",
        )
        values = somar_valores_semelhantes(
            values,
            medicao,
            campo,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
            tipo_turma,
        )
        somatorio_manha = (
            values if type(values) is int else sum([int(v.valor) for v in values])
        )
        if somatorio_manha == 0:
            somatorio_manha = 0
    except Exception:
        somatorio_manha = 0
    return somatorio_manha


def get_somatorio_tarde(
    campo, solicitacao, dict_total_refeicoes, dict_total_sobremesas, tipo_turma=None
):
    try:
        if solicitacao.escola.eh_cemei_data(solicitacao.data_referencia):
            medicao = solicitacao.medicoes.get(grupo__nome=GrupoMedicao.INFANTIL_TARDE)
        else:
            medicao = solicitacao.medicoes.get(
                periodo_escolar__nome="TARDE", grupo=None
            )
        values = medicao.valores_medicao.filter(
            categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
            nome_campo=campo,
            infantil_ou_fundamental=tipo_turma if tipo_turma is not None else "N/A",
        )
        values = somar_valores_semelhantes(
            values,
            medicao,
            campo,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
            tipo_turma,
        )
        somatorio_tarde = (
            values if type(values) is int else sum([int(v.valor) for v in values])
        )
        if somatorio_tarde == 0:
            somatorio_tarde = 0
    except Exception:
        somatorio_tarde = 0
    return somatorio_tarde


def get_somatorio_integral(
    campo, solicitacao, dict_total_refeicoes, dict_total_sobremesas, tipo_turma=None
):
    try:
        if solicitacao.escola.eh_cemei_data(solicitacao.data_referencia):
            medicao = solicitacao.medicoes.get(
                grupo__nome=GrupoMedicao.INFANTIL_INTEGRAL
            )
        else:
            medicao = solicitacao.medicoes.get(
                periodo_escolar__nome="INTEGRAL", grupo=None
            )
        values = medicao.valores_medicao.filter(
            categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
            nome_campo=campo,
            infantil_ou_fundamental=tipo_turma if tipo_turma is not None else "N/A",
        )
        values = somar_valores_semelhantes(
            values,
            medicao,
            campo,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
            tipo_turma,
        )
        somatorio_integral = (
            values if type(values) is int else sum([int(v.valor) for v in values])
        )
        if somatorio_integral == 0:
            somatorio_integral = 0
    except Exception:
        somatorio_integral = 0
    return somatorio_integral


def get_somatorio_programas_e_projetos(
    campo, solicitacao, dict_total_refeicoes, dict_total_sobremesas, tipo_turma=None
):
    try:
        medicoes = solicitacao.medicoes.filter(
            grupo__nome=GrupoMedicao.PROGRAMAS_E_PROJETOS
        )
        somatorio_programas_e_projetos = 0
        for medicao in medicoes:
            qs_values = medicao.valores_medicao.filter(
                categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
                nome_campo=campo,
                infantil_ou_fundamental=tipo_turma if tipo_turma is not None else "N/A",
            )
            qs_values = somar_valores_semelhantes(
                qs_values,
                medicao,
                campo,
                solicitacao,
                dict_total_refeicoes,
                dict_total_sobremesas,
                tipo_turma,
            )
            if type(qs_values) is int:
                somatorio_programas_e_projetos = qs_values
            else:
                somatorio_programas_e_projetos = sum([int(v.valor) for v in qs_values])
        if somatorio_programas_e_projetos == 0:
            somatorio_programas_e_projetos = 0
    except Exception:
        somatorio_programas_e_projetos = 0
    return somatorio_programas_e_projetos


def _somar_valores_campo(medicao, campo):
    total = 0
    valores = medicao.valores_medicao.filter(nome_campo=campo).values_list(
        "valor", flat=True
    )
    for valor in valores:
        try:
            total += int(valor)
        except (TypeError, ValueError):
            continue
    return total


def get_somatorio_solicitacoes_de_alimentacao(campo, solicitacao):
    somatorio = 0
    medicoes = solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    )
    for medicao in medicoes:
        somatorio += _somar_valores_campo(medicao, campo)

    if campo == "lanche_emergencial":
        extraordinarias = solicitacao.medicoes.filter(
            grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
        )
        for medicao in extraordinarias:
            somatorio += _somar_valores_campo(medicao, "lanche_emergencial")

    return somatorio


def get_somatorio_total_tabela(valores_somatorios_tabela):
    valores_somatorio = []
    [valores_somatorio.append(v) for v in valores_somatorios_tabela if v != " - "]
    try:
        somatorio_total_tabela = sum([int(v) for v in valores_somatorio])
        if somatorio_total_tabela == 0:
            somatorio_total_tabela = 0
    except Exception:
        somatorio_total_tabela = 0
    return somatorio_total_tabela


def get_somatorio_eja_helper(
    periodo_nome,
    tipo_alimentacao,
    solicitacao,
    dict_total_refeicoes,
    dict_total_sobremesas,
    tipo_turma=None,
):
    try:
        medicao = solicitacao.medicoes.get(
            periodo_escolar__nome=periodo_nome, grupo=None
        )
        values = medicao.valores_medicao.filter(
            categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
            nome_campo=tipo_alimentacao,
            infantil_ou_fundamental=tipo_turma if tipo_turma is not None else "N/A",
        )
        values = somar_valores_semelhantes(
            values,
            medicao,
            tipo_alimentacao,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
            tipo_turma,
        )
        somatorio = (
            values if type(values) is int else sum([int(v.valor) for v in values])
        )
        if somatorio == 0:
            somatorio = 0
    except Exception:
        somatorio = 0
    return somatorio


def get_somatorio_noite_eja(
    tipo_alimentacao,
    solicitacao,
    dict_total_refeicoes,
    dict_total_sobremesas,
    tipo_turma=None,
):
    return get_somatorio_eja_helper(
        "NOITE",
        tipo_alimentacao,
        solicitacao,
        dict_total_refeicoes,
        dict_total_sobremesas,
        tipo_turma,
    )


def get_somatorio_intermediario_eja(
    tipo_alimentacao,
    solicitacao,
    dict_total_refeicoes,
    dict_total_sobremesas,
    tipo_turma=None,
):
    return get_somatorio_eja_helper(
        "INTERMEDIARIO",
        tipo_alimentacao,
        solicitacao,
        dict_total_refeicoes,
        dict_total_sobremesas,
        tipo_turma,
    )


def get_somatorio_vespertino_eja(
    tipo_alimentacao,
    solicitacao,
    dict_total_refeicoes,
    dict_total_sobremesas,
    tipo_turma=None,
):
    return get_somatorio_eja_helper(
        "VESPERTINO",
        tipo_alimentacao,
        solicitacao,
        dict_total_refeicoes,
        dict_total_sobremesas,
        tipo_turma,
    )


def get_somatorio_etec(campo, solicitacao, dict_total_refeicoes, dict_total_sobremesas):
    try:
        medicao = solicitacao.medicoes.get(grupo__nome="ETEC")
        values = medicao.valores_medicao.filter(
            categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR, nome_campo=campo
        )
        values = somar_valores_semelhantes(
            values,
            medicao,
            campo,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
        )
        somatorio_etec = (
            values if type(values) is int else sum([int(v.valor) for v in values])
        )
        if somatorio_etec == 0:
            somatorio_etec = 0
    except Exception:
        somatorio_etec = 0
    return somatorio_etec


def get_somatorio_recreio_nas_ferias(
    campo, solicitacao, dict_total_refeicoes, dict_total_sobremesas
):
    try:
        medicao = solicitacao.medicoes.get(grupo__nome=GrupoMedicao.RECREIO_NAS_FERIAS)
        values = medicao.valores_medicao.filter(
            categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR, nome_campo=campo
        )
        values = somar_valores_semelhantes(
            values,
            medicao,
            campo,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
        )
        somatorio_recreio_nas_ferias = (
            values if type(values) is int else sum([int(v.valor) for v in values])
        )
        if somatorio_recreio_nas_ferias == 0:
            somatorio_recreio_nas_ferias = 0
    except Exception:
        somatorio_recreio_nas_ferias = 0
    return somatorio_recreio_nas_ferias


def get_somatorio_colaboradores(
    campo, solicitacao, dict_total_refeicoes, dict_total_sobremesas
):
    try:
        medicao = solicitacao.medicoes.get(grupo__nome=GRUPO_COLABORADORES)
        values = medicao.valores_medicao.filter(
            categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR, nome_campo=campo
        )
        values = somar_valores_semelhantes(
            values,
            medicao,
            campo,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
        )
        somatorio_colaboradores = (
            values if type(values) is int else sum([int(v.valor) for v in values])
        )
        if somatorio_colaboradores == 0:
            somatorio_colaboradores = 0
    except Exception:
        somatorio_colaboradores = 0
    return somatorio_colaboradores


def get_somatorio_escola_aberta(
    campo, solicitacao, dict_total_refeicoes, dict_total_sobremesas, tipo_turma=None
):
    medicao = solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.ESCOLA_ABERTA
    ).first()
    if not medicao:
        return 0

    valores = _obter_valores_escola_aberta(solicitacao)
    if not valores:
        return 0

    quantidade_dias = calendar.monthrange(int(solicitacao.ano), int(solicitacao.mes))[1]
    campo_total = {
        "refeicao": "total_refeicoes_pagamento",
        "sobremesa": "total_sobremesas_pagamento",
    }.get(campo)

    if campo_total:
        total = 0
        for dia in range(1, quantidade_dias + 1):
            dia_formatado = f"{dia:02d}"
            participantes = _valor_inteiro_escola_aberta(
                valores, "participantes", dia_formatado
            )
            total += _valor_campo_escola_aberta(
                campo_total, valores, dia_formatado, participantes
            )
        return total

    return sum(
        _valor_inteiro_escola_aberta(valores, campo, f"{dia:02d}")
        for dia in range(1, quantidade_dias + 1)
    )


def _get_nome_periodo(medicao):
    if not medicao.grupo:
        return medicao.periodo_escolar.nome
    if medicao.periodo_escolar:
        return f"{medicao.grupo.nome} - {medicao.periodo_escolar.nome}"
    return medicao.grupo.nome


def _get_header_somatorio(nome_periodo, categoria):
    nome_upper = nome_periodo.upper()
    if categoria == "DIETA":
        if nome_upper in ["ETEC", CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO]:
            return None
        return "segunda" if nome_upper == "NOITE" else "primeira"
    return "segunda" if nome_upper in ["NOITE", "ETEC"] else "primeira"


def build_tabela_somatorio_header(
    medicao, primeira_tabela_header, segunda_tabela_header=None, categoria=None
):
    if segunda_tabela_header is None:
        segunda_tabela_header = []
    nome_periodo = _get_nome_periodo(medicao)
    destino = _get_header_somatorio(nome_periodo, categoria)
    if destino == "primeira":
        primeira_tabela_header.append(nome_periodo)
    elif destino == "segunda":
        segunda_tabela_header.append(nome_periodo)

    return primeira_tabela_header, segunda_tabela_header


def _adicionar_campos_somatorio(medicao, tipo_turma, campos_tipos_alimentacao):
    queryset = (
        medicao.valores_medicao.filter(infantil_ou_fundamental=tipo_turma)
        if tipo_turma is not None
        else medicao.valores_medicao
    )
    campos = (
        queryset.exclude(
            nome_campo__in=[
                "observacoes",
                "dietas_autorizadas",
                "frequencia",
                "matriculados",
                "participantes",
                "numero_de_alunos",
                "repeticao_refeicao",
                "repeticao_sobremesa",
                "2_lanche_4h",
                "2_lanche_5h",
                "2_refeicao_1_oferta",
                "repeticao_2_refeicao",
                "2_sobremesa_1_oferta",
                "repeticao_2_sobremesa",
            ]
        )
        .values_list("nome_campo", flat=True)
        .distinct()
    )
    [
        campos_tipos_alimentacao.append(campo)
        for campo in campos
        if campo not in campos_tipos_alimentacao
    ]


def _adicionar_campos_somatorio_escola_aberta(unidade, campos_tipos_alimentacao):
    for nome in unidade.tipos_alimentacao.values_list("nome", flat=True):
        campo = _normalizar_nome_campo_escola_aberta(nome)
        if campo not in campos_tipos_alimentacao:
            campos_tipos_alimentacao.append(campo)


def _adicionar_somatorio_escola_aberta(
    solicitacao,
    primeira_tabela_header,
    segunda_tabela_header,
    campos_tipos_alimentacao,
):
    if not (solicitacao.escola.eh_emef or solicitacao.escola.eh_ceu_gestao):
        return

    unidade = obter_unidade_escola_aberta_por_mes_ano(
        solicitacao.escola.uuid,
        int(solicitacao.mes),
        int(solicitacao.ano),
    )
    if not unidade:
        return

    if GrupoMedicao.ESCOLA_ABERTA not in (
        primeira_tabela_header + segunda_tabela_header
    ):
        primeira_tabela_header.append(GrupoMedicao.ESCOLA_ABERTA)

    _adicionar_campos_somatorio_escola_aberta(unidade, campos_tipos_alimentacao)


def _selecionar_medicoes_somatorio(solicitacao, ordem_periodos):
    todas_medicoes = list(solicitacao.medicoes.all())
    medicoes = sorted(
        [
            medicao
            for medicao in todas_medicoes
            if medicao.nome_periodo_grupo in list(ordem_periodos)
            and not _eh_grupo_extraordinario(medicao)
        ],
        key=lambda k: ordem_periodos[k.nome_periodo_grupo],
    )
    medicoes_extraordinarias = [
        medicao for medicao in todas_medicoes if _eh_grupo_extraordinario(medicao)
    ]
    tem_periodo_solicitacoes = any(
        medicao.nome_periodo_grupo == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
        for medicao in medicoes
    )
    return medicoes, medicoes_extraordinarias, tem_periodo_solicitacoes


def _obter_ordem_periodos_somatorio(solicitacao):
    ordem_periodos_cemei = {
        GrupoMedicao.INFANTIL_INTEGRAL: 1,
        GrupoMedicao.INFANTIL_MANHA: 2,
        GrupoMedicao.INFANTIL_TARDE: 3,
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO: 4,
    }
    if solicitacao.escola.eh_cemei_data(solicitacao.data_referencia):
        return ordem_periodos_cemei

    return ORDEM_PERIODOS_GRUPOS


def _ordenar_campos_somatorio(campos_tipos_alimentacao):
    return [campo for campo in ORDEM_CAMPOS if campo in campos_tipos_alimentacao]


def _montar_corpo_somatorio(
    primeira_tabela_somatorio,
    segunda_tabela_somatorio,
    campos_tipos_alimentacao,
    solicitacao,
    dict_total_refeicoes,
    dict_total_sobremesas,
    tipo_turma,
):
    for tipo_alimentacao in campos_tipos_alimentacao:
        primeira_tabela_somatorio, segunda_tabela_somatorio = somatorio_periodo(
            tipo_alimentacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
            solicitacao,
            primeira_tabela_somatorio,
            segunda_tabela_somatorio,
            tipo_turma,
        )
    return primeira_tabela_somatorio, segunda_tabela_somatorio


def build_tabela_somatorio_body(
    solicitacao, dict_total_refeicoes, dict_total_sobremesas, tipo_turma=None
):
    campos_tipos_alimentacao = []
    primeira_tabela_header = []
    segunda_tabela_header = []

    ordem_periodos = _obter_ordem_periodos_somatorio(solicitacao)

    (
        medicoes,
        medicoes_extraordinarias,
        tem_periodo_solicitacoes,
    ) = _selecionar_medicoes_somatorio(solicitacao, ordem_periodos)

    for medicao in medicoes:
        primeira_tabela_header, segunda_tabela_header = build_tabela_somatorio_header(
            medicao,
            primeira_tabela_header,
            segunda_tabela_header,
            CHAVE_ALIMENTACAO_REGULAR,
        )
        _adicionar_campos_somatorio(medicao, tipo_turma, campos_tipos_alimentacao)

    if medicoes_extraordinarias and not tem_periodo_solicitacoes:
        primeira_tabela_header.append(GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO)

    for medicao in medicoes_extraordinarias:
        _adicionar_campos_somatorio(medicao, tipo_turma, campos_tipos_alimentacao)

    _adicionar_somatorio_escola_aberta(
        solicitacao,
        primeira_tabela_header,
        segunda_tabela_header,
        campos_tipos_alimentacao,
    )

    campos_tipos_alimentacao = _ordenar_campos_somatorio(campos_tipos_alimentacao)
    primeira_tabela_somatorio = {"header": primeira_tabela_header, "body": []}
    segunda_tabela_somatorio = {"header": segunda_tabela_header, "body": []}
    (
        primeira_tabela_somatorio,
        segunda_tabela_somatorio,
    ) = _montar_corpo_somatorio(
        primeira_tabela_somatorio,
        segunda_tabela_somatorio,
        campos_tipos_alimentacao,
        solicitacao,
        dict_total_refeicoes,
        dict_total_sobremesas,
        tipo_turma,
    )
    primeira_tabela_somatorio, segunda_tabela_somatorio = adiciona_nomes_header(
        primeira_tabela_somatorio,
        segunda_tabela_somatorio,
        CHAVE_ALIMENTACAO_REGULAR,
        "TIPOS DE ALIMENTAÇÃO",
    )

    if solicitacao.escola.eh_cemei_data(solicitacao.data_referencia):
        if campos_tipos_alimentacao:
            campos_tipos_alimentacao.append("Total por Períodos")
            primeira_tabela_somatorio = total_por_periodos_cemei(
                primeira_tabela_somatorio
            )
            return primeira_tabela_somatorio

    return primeira_tabela_somatorio, segunda_tabela_somatorio


def somar_campos_somatorio_recreio_nas_ferias(
    medicao, campo, dict_total_refeicoes, dict_total_sobremesas
):
    medicao_nome = medicao.grupo.nome

    if campo == "refeicao":
        return dict_total_refeicoes.get(medicao_nome, 0)

    if campo == "sobremesa":
        return dict_total_sobremesas.get(medicao_nome, 0)

    values = medicao.valores_medicao.filter(
        categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
        nome_campo=campo,
    )
    return sum(int(v.valor) for v in values)


def _get_total_dieta_por_tipo(medicao, nome_categoria: str, campo: str) -> int:
    if not medicao:
        return 0

    values = medicao.valores_medicao.filter(
        categoria_medicao__nome=nome_categoria,
        nome_campo=campo,
    )

    return sum(int(v.valor) for v in values)


def _get_total_solicitacoes(medicao_solicitacoes, campo):
    if not (medicao_solicitacoes and campo in ("kit_lanche", "lanche_emergencial")):
        return 0
    values = medicao_solicitacoes.valores_medicao.filter(
        categoria_medicao__nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO,
        nome_campo=campo,
    )
    return sum(int(v.valor) for v in values)


def _tem_valor_positivo(valores):
    return any(v > 0 for v in valores)


def _build_linha_participantes(
    campo, total_alim, total_solicitacoes, totais_dietas, medicao_solicitacoes
):
    if not medicao_solicitacoes:
        total_alim += total_solicitacoes
        if _tem_valor_positivo([total_alim] + totais_dietas):
            return [get_nome_campo(campo), total_alim, *totais_dietas]
        return None
    if campo in ("kit_lanche", "lanche_emergencial"):
        total_alim_col, total_sol_col = 0, total_solicitacoes
    else:
        total_alim_col, total_sol_col = total_alim, 0
    if _tem_valor_positivo([total_alim_col, total_sol_col] + totais_dietas):
        return [get_nome_campo(campo), total_alim_col, total_sol_col] + totais_dietas
    return None


def _build_body_tabela_participantes(
    medicao_recreio,
    campos_alimentacao: list,
    dict_total_refeicoes,
    dict_total_sobremesas,
    dietas_ativas: dict,
    medicao_solicitacoes=None,
) -> list:
    body = []

    for campo in campos_alimentacao:
        total_alim = (
            somar_campos_somatorio_recreio_nas_ferias(
                medicao_recreio, campo, dict_total_refeicoes, dict_total_sobremesas
            )
            if medicao_recreio
            else 0
        )
        total_solicitacoes = _get_total_solicitacoes(medicao_solicitacoes, campo)
        totais_dietas = [
            _get_total_dieta_por_tipo(medicao_recreio, nome_categoria, campo)
            for nome_categoria in dietas_ativas.values()
        ]
        linha = _build_linha_participantes(
            campo, total_alim, total_solicitacoes, totais_dietas, medicao_solicitacoes
        )
        if linha is not None:
            body.append(linha)

    return body


def _build_body_tabela_colaboradores(
    medicao_colaboradores,
    campos_alimentacao: list,
    dict_total_refeicoes,
    dict_total_sobremesas,
) -> list:
    body = []
    for campo in campos_alimentacao:
        total_colab = (
            somar_campos_somatorio_recreio_nas_ferias(
                medicao_colaboradores,
                campo,
                dict_total_refeicoes,
                dict_total_sobremesas,
            )
            if medicao_colaboradores
            else 0
        )
        if total_colab > 0:
            body.append([get_nome_campo(campo), total_colab])
    return body


def build_tabela_somatorio_recreio_nas_ferias(
    solicitacao, dict_total_refeicoes, dict_total_sobremesas
):
    medicao_recreio = solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.RECREIO_NAS_FERIAS
    ).first()
    medicao_colaboradores = solicitacao.medicoes.filter(
        grupo__nome=GRUPO_COLABORADORES
    ).first()
    medicao_solicitacoes = solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    ).first()

    campos_alimentacao = [
        c
        for c in ORDEM_CAMPOS
        if c
        not in [
            "observacoes",
            "dietas_autorizadas",
            "frequencia",
            "matriculados",
            "participantes",
            "numero_de_alunos",
            "repeticao_refeicao",
            "repeticao_sobremesa",
            "aprovadas",
        ]
    ]

    MAPA_TIPO_DIETA = {
        ClassificacaoDieta.TIPO_A.upper(): DIETA_ESPECIAL_TIPO_A,
        "ENTERAL": CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
        ClassificacaoDieta.TIPO_B.upper(): DIETA_ESPECIAL_TIPO_B,
    }

    categorias_existentes = (
        set(
            medicao_recreio.valores_medicao.exclude(
                categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO
            )
            .values_list("categoria_medicao__nome", flat=True)
            .distinct()
        )
        if medicao_recreio
        else set()
    )

    dietas_ativas = {
        tipo: nome_categoria
        for tipo, nome_categoria in MAPA_TIPO_DIETA.items()
        if nome_categoria in categorias_existentes
    }

    tabela_participantes = {
        "header": ["TIPOS ALIMENTAÇÃO", "ALIMENTAÇÕES PARA ALUNOS PARTICIPANTES"]
        + (
            [CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO]
            if medicao_solicitacoes
            else []
        )
        + list(dietas_ativas.values()),
        "body": _build_body_tabela_participantes(
            medicao_recreio,
            campos_alimentacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
            dietas_ativas,
            medicao_solicitacoes,
        ),
    }
    tabela_colaboradores = {
        "header": ["TIPOS ALIMENTAÇÃO", "TOTAL DE ALIMENTAÇÕES PARA COLABORADORES"],
        "body": _build_body_tabela_colaboradores(
            medicao_colaboradores,
            campos_alimentacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
        ),
    }

    return tabela_participantes, tabela_colaboradores


def adiciona_nomes_header(
    primeira_tabela_somatorio, segunda_tabela_somatorio, categoria, nome
):
    if primeira_tabela_somatorio["header"]:
        primeira_tabela_somatorio["header"].insert(0, nome)
        primeira_tabela_somatorio["header"].append("TOTAL")
    if segunda_tabela_somatorio["header"]:
        segunda_tabela_somatorio["header"].append("TOTAL")

    if categoria == "DIETA" and segunda_tabela_somatorio["header"]:
        segunda_tabela_somatorio["header"].insert(0, nome)

    return primeira_tabela_somatorio, segunda_tabela_somatorio


def get_somatorio_dietas(
    campo, solicitacao, tipo_dieta, periodo=None, grupo=None, tipo_turma=None
):
    # ajustar para filtrar periodo/grupo EJA
    try:
        medicao = solicitacao.medicoes.get(
            periodo_escolar__nome=periodo, grupo__nome=grupo
        )
        eh_recreio = grupo in [GrupoMedicao.RECREIO_NAS_FERIAS, GRUPO_COLABORADORES]
        values = medicao.valores_medicao.filter(
            categoria_medicao__nome__icontains=tipo_dieta,
            nome_campo=campo,
            **(
                {}
                if eh_recreio
                else {
                    "infantil_ou_fundamental": (
                        tipo_turma if tipo_turma is not None else "N/A"
                    )
                }
            ),
        )
        somatorio_dietas = (
            values if type(values) is int else sum([int(v.valor) for v in values])
        )
        if somatorio_dietas == 0:
            somatorio_dietas = 0
    except Exception:
        somatorio_dietas = 0
    return somatorio_dietas


def build_tabela_somatorio_dietas_body(solicitacao, tipo_dieta, tipo_turma=None):
    campos_tipos_alimentacao = []
    primeira_tabela_header = []
    segunda_tabela_header = []

    ordem_periodos = ORDEM_PERIODOS_GRUPOS

    medicoes = sorted(
        [
            medicao
            for medicao in solicitacao.medicoes.all()
            if medicao.nome_periodo_grupo in list(ordem_periodos)
            and medicao.nome_periodo_grupo != GrupoMedicao.ESCOLA_ABERTA
        ],
        key=lambda k: ordem_periodos[k.nome_periodo_grupo],
    )

    for medicao in medicoes:
        primeira_tabela_header, segunda_tabela_header = build_tabela_somatorio_header(
            medicao, primeira_tabela_header, segunda_tabela_header, "DIETA"
        )

        campos = (
            medicao.valores_medicao.exclude(
                nome_campo__in=[
                    "observacoes",
                    "dietas_autorizadas",
                    "frequencia",
                    "matriculados",
                    "numero_de_alunos",
                    "repeticao_refeicao",
                    "repeticao_sobremesa",
                    "2_lanche_4h",
                    "2_lanche_5h",
                    "2_refeicao_1_oferta",
                    "repeticao_2_refeicao",
                    "2_sobremesa_1_oferta",
                    "repeticao_2_sobremesa",
                ]
            )
            .filter(
                categoria_medicao__nome__icontains=tipo_dieta,
                infantil_ou_fundamental=tipo_turma if tipo_turma is not None else "N/A",
            )
            .values_list("nome_campo", flat=True)
            .distinct()
        )
        [
            campos_tipos_alimentacao.append(campo)
            for campo in campos
            if campo not in campos_tipos_alimentacao
        ]
    campos_tipos_alimentacao = [
        campo for campo in ORDEM_CAMPOS if campo in campos_tipos_alimentacao
    ]

    primeira_tabela_somatorio = {"header": primeira_tabela_header, "body": []}
    segunda_tabela_somatorio = {"header": segunda_tabela_header, "body": []}

    for tipo_alimentacao in campos_tipos_alimentacao:
        primeira_tabela_somatorio, segunda_tabela_somatorio = somatorio_periodo_dietas(
            tipo_alimentacao,
            solicitacao,
            primeira_tabela_somatorio,
            segunda_tabela_somatorio,
            tipo_dieta,
            tipo_turma,
        )

    primeira_tabela_somatorio, segunda_tabela_somatorio = adiciona_nomes_header(
        primeira_tabela_somatorio, segunda_tabela_somatorio, "DIETA", tipo_dieta
    )

    return primeira_tabela_somatorio, segunda_tabela_somatorio


def somatorio_periodo_dietas(
    tipo_alimentacao,
    solicitacao,
    primeira_tabela_somatorio,
    segunda_tabela_somatorio,
    tipo_dieta,
    tipo_turma=None,
):
    valores_somatorios_primeira_tabela = []

    for periodo in primeira_tabela_somatorio["header"]:
        if periodo in [
            GrupoMedicao.PROGRAMAS_E_PROJETOS,
            GrupoMedicao.RECREIO_NAS_FERIAS,
            GRUPO_COLABORADORES,
        ]:
            somatorio_dieta = get_somatorio_dietas(
                tipo_alimentacao,
                solicitacao,
                tipo_dieta,
                None,
                periodo,
                tipo_turma=tipo_turma,
            )
        else:
            somatorio_dieta = get_somatorio_dietas(
                tipo_alimentacao,
                solicitacao,
                tipo_dieta,
                periodo,
                tipo_turma=tipo_turma,
            )
        valores_somatorios_primeira_tabela.append(somatorio_dieta)

    somatorio_total_primeira_tabela_dietas = sum(
        somatorio if not isinstance(somatorio, str) else 0
        for somatorio in valores_somatorios_primeira_tabela
    )

    primeira_tabela_somatorio["body"].append(
        [
            get_nome_campo(tipo_alimentacao),
            *valores_somatorios_primeira_tabela,
            somatorio_total_primeira_tabela_dietas,
        ]
    )

    if segunda_tabela_somatorio:
        valores_somatorios_segunda_tabela = []

        for periodo in segunda_tabela_somatorio["header"]:
            somatorio_dieta = get_somatorio_dietas(
                tipo_alimentacao,
                solicitacao,
                tipo_dieta,
                periodo,
                tipo_turma=tipo_turma,
            )
            valores_somatorios_segunda_tabela.append(somatorio_dieta)
        somatorio_total_segunda_tabela_dietas = sum(
            somatorio if not isinstance(somatorio, str) else 0
            for somatorio in valores_somatorios_segunda_tabela
        )

        segunda_tabela_somatorio["body"].append(
            [
                get_nome_campo(tipo_alimentacao),
                *valores_somatorios_segunda_tabela,
                somatorio_total_segunda_tabela_dietas,
            ]
        )

    return primeira_tabela_somatorio, segunda_tabela_somatorio


def get_somatorio_periodos_params(
    periodo,
    tipo_alimentacao,
    solicitacao,
    dict_total_refeicoes,
    dict_total_sobremesas,
    tipo_turma,
):
    if periodo.upper() in ["ETEC", "RECREIO NAS FÉRIAS", "COLABORADORES"]:
        return (
            tipo_alimentacao,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
        )
    elif periodo.upper() == CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO:
        return tipo_alimentacao, solicitacao
    else:
        return (
            tipo_alimentacao,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
            tipo_turma,
        )


def somatorio_periodo(
    tipo_alimentacao,
    dict_total_refeicoes,
    dict_total_sobremesas,
    solicitacao,
    primeira_tabela_somatorio,
    segunda_tabela_somatorio=[],
    tipo_turma=None,
):
    periodo_func = {
        "MANHA": get_somatorio_manha,
        "TARDE": get_somatorio_tarde,
        "INTEGRAL": get_somatorio_integral,
        GrupoMedicao.PROGRAMAS_E_PROJETOS: get_somatorio_programas_e_projetos,
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO: get_somatorio_solicitacoes_de_alimentacao,
        "NOITE": get_somatorio_noite_eja,
        "INTERMEDIARIO": get_somatorio_intermediario_eja,
        "VESPERTINO": get_somatorio_vespertino_eja,
        "ETEC": get_somatorio_etec,
        GrupoMedicao.RECREIO_NAS_FERIAS: get_somatorio_recreio_nas_ferias,
        GRUPO_COLABORADORES: get_somatorio_colaboradores,
        GrupoMedicao.ESCOLA_ABERTA: get_somatorio_escola_aberta,
    }

    valores_somatorios_primeira_tabela = []

    for periodo in primeira_tabela_somatorio["header"]:
        nome_periodo = (
            get_nome_periodo(periodo)
            if solicitacao.escola.eh_cemei_data(solicitacao.data_referencia)
            else periodo
        )

        params = get_somatorio_periodos_params(
            nome_periodo,
            tipo_alimentacao,
            solicitacao,
            dict_total_refeicoes,
            dict_total_sobremesas,
            tipo_turma,
        )
        somatorio = periodo_func[nome_periodo](*params)
        valores_somatorios_primeira_tabela.append(somatorio)

    somatorio_total_primeira_tabela = get_somatorio_total_tabela(
        valores_somatorios_primeira_tabela
    )

    primeira_tabela_somatorio["body"].append(
        [
            get_nome_campo(tipo_alimentacao),
            *valores_somatorios_primeira_tabela,
            somatorio_total_primeira_tabela,
        ]
    )

    if segunda_tabela_somatorio:
        valores_somatorios_segunda_tabela = []
        for nome_periodo in segunda_tabela_somatorio["header"]:
            params = get_somatorio_periodos_params(
                nome_periodo,
                tipo_alimentacao,
                solicitacao,
                dict_total_refeicoes,
                dict_total_sobremesas,
                tipo_turma,
            )
            somatorio = periodo_func[nome_periodo](*params)
            valores_somatorios_segunda_tabela.append(somatorio)

        somatorio_total_primeira_tabela = get_somatorio_total_tabela(
            valores_somatorios_segunda_tabela
        )

        segunda_tabela_somatorio["body"].append(
            [*valores_somatorios_segunda_tabela, somatorio_total_primeira_tabela]
        )

    return primeira_tabela_somatorio, segunda_tabela_somatorio


def total_por_periodos_cemei(
    tabela_somatorio,
):
    periodos = tabela_somatorio["header"][1:]
    valores_somatorios = []

    for indice, _ in enumerate(periodos):
        valores = [valores[indice + 1] for valores in tabela_somatorio["body"]]
        total = sum(int(valor) for valor in valores) or 0
        valores_somatorios.append(total)

    tabela_somatorio["body"].append(
        [
            "Total por Períodos",
            *valores_somatorios,
        ]
    )
    return tabela_somatorio


def build_valores_campos(solicitacao, tabela):  # noqa C901
    medicoes = solicitacao.medicoes.all()

    # Identificar todas as faixas etárias disponíveis
    faixas_etarias_ids = set()
    for medicao in medicoes:
        faixas_etarias_ids.update(
            medicao.valores_medicao.all()
            .values_list("faixa_etaria", flat=True)
            .distinct()
        )

    faixas_etarias = FaixaEtaria.objects.filter(id__in=faixas_etarias_ids, ativo=True)
    faixa_etaria_dict = {fe.id: str(fe) for fe in faixas_etarias}

    valores_campos = []
    categorias = tabela["categorias"]
    totais = ["total"] + [0] * len(categorias)

    for faixa_id, faixa_nome in faixa_etaria_dict.items():
        linha = [faixa_nome]

        for indice_periodo, periodo in enumerate(tabela["periodos"]):
            len_periodo_anterior = (
                tabela["len_periodos"][indice_periodo - 1] if indice_periodo >= 1 else 0
            )
            len_periodo_atual = tabela["len_periodos"][indice_periodo]
            indice_inicial = (
                indice_periodo if indice_periodo == 0 else len_periodo_anterior
            )
            indice_final = (
                len_periodo_atual
                if indice_periodo == 0
                else len_periodo_atual + len_periodo_anterior
            )
            categorias = tabela["categorias"][indice_inicial:indice_final]

            for idx_categoria, categoria in enumerate(categorias):
                if categoria == "total":
                    break
                try:
                    medicao = _get_medicao_por_periodo(medicoes, periodo)
                    valores_frequencia = medicao.valores_medicao.filter(
                        categoria_medicao__nome=categoria,
                        faixa_etaria=faixa_id,
                        nome_campo="frequencia",
                    ).values_list("valor", flat=True)

                    quantidade = sum(
                        int(valor) for valor in valores_frequencia if valor.isdigit()
                    )
                    linha.append(str(quantidade))

                    indice_total = len_periodo_anterior + idx_categoria + 1
                    totais[indice_total] += quantidade

                except ObjectDoesNotExist:
                    linha.append(0)

            total = sum(
                int(val) for val in linha[-(len_periodo_atual - 1) :] if val != 0
            )
            linha.append(str(total))

            totais[len_periodo_atual + len_periodo_anterior] += total

        valores_campos.append(linha)

    totais = [str(total) if isinstance(total, int) else total for total in totais]
    valores_campos.append(totais)

    return valores_campos


def _calcular_pgto_colaboradores(principal, repeticao, participantes):
    return int(principal) + int(repeticao)


def _calcular_pgto_refeicao_sobremesa(medicao_colaboradores, dias):
    def get(dia_str, nome_campo):
        v = (
            medicao_colaboradores.valores_medicao.filter(
                dia=dia_str, nome_campo=nome_campo, faixa_etaria=None
            )
            .values_list("valor", flat=True)
            .first()
            or "0"
        )
        return int(v) if str(v).isdigit() else 0

    total_ref, total_sob = 0, 0
    for d in dias:
        participantes = get(d, "participantes")
        total_ref += _calcular_pgto_colaboradores(
            get(d, "refeicao"), get(d, "repeticao_refeicao"), participantes
        )
        total_sob += _calcular_pgto_colaboradores(
            get(d, "sobremesa"), get(d, "repeticao_sobremesa"), participantes
        )

    return total_ref, total_sob


def _build_linhas_colab_somatorio(medicao_colaboradores):
    campos_colab = list(
        medicao_colaboradores.valores_medicao.filter(faixa_etaria=None)
        .exclude(nome_campo__in=["observacoes", "participantes", "frequencia"])
        .values_list("nome_campo", flat=True)
        .distinct()
    )
    dias = list(
        medicao_colaboradores.valores_medicao.filter(
            faixa_etaria=None, nome_campo="participantes"
        )
        .values_list("dia", flat=True)
        .distinct()
    )

    campos_repeticao = [
        "refeicao",
        "repeticao_refeicao",
        "sobremesa",
        "repeticao_sobremesa",
    ]
    linhas = []

    for campo in [c for c in campos_colab if c not in campos_repeticao]:
        total = sum(
            int(v)
            for v in medicao_colaboradores.valores_medicao.filter(
                nome_campo=campo, faixa_etaria=None
            ).values_list("valor", flat=True)
            if v.isdigit()
        )
        linhas.append([NOMES_CAMPOS.get(campo, campo), str(total)])

    total_ref, total_sob = _calcular_pgto_refeicao_sobremesa(
        medicao_colaboradores, dias
    )

    if any(c in ["refeicao", "repeticao_refeicao"] for c in campos_colab):
        linhas.append(
            [
                NOMES_CAMPOS.get("refeicao", TIPOS_ALIMENTACAO.REFEICAO.value),
                str(total_ref),
            ]
        )

    if any(c in ["sobremesa", "repeticao_sobremesa"] for c in campos_colab):
        linhas.append(
            [
                NOMES_CAMPOS.get("sobremesa", TIPOS_ALIMENTACAO.SOBREMESA.value),
                str(total_sob),
            ]
        )

    return linhas


def _adicionar_solicitacoes_colab(linhas, medicao_solicitacoes):
    for linha in linhas:
        linha.append("0")

    for campo in ("kit_lanche", "lanche_emergencial"):
        values = medicao_solicitacoes.valores_medicao.filter(
            categoria_medicao__nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO,
            nome_campo=campo,
        )
        total = sum(int(v.valor) for v in values)
        if total > 0:
            linhas.append([NOMES_CAMPOS.get(campo, campo), "0", str(total)])

    return linhas


def build_tabela_somatorio_body_cemei_recreio_nas_ferias(solicitacao):
    medicao_0a3 = solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.RECREIO_NAS_FERIAS_0_A_3
    ).first()
    medicao_4a14 = solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.RECREIO_NAS_FERIAS_4_A_14
    ).first()
    medicao_solicitacoes = solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    ).first()
    medicao_colaboradores = solicitacao.medicoes.filter(
        grupo__nome=GRUPO_COLABORADORES
    ).first()

    mes_ano = f"{solicitacao.mes}/{solicitacao.ano}"

    # --- Tabela 1: 0 a 3 anos ---
    tabela_cei = (
        _build_somatorio_tabela_cei(medicao_0a3, mes_ano) if medicao_0a3 else None
    )

    # --- Tabela 2: 4 a 14 anos ---
    tabela_emei = (
        _build_somatorio_tabela_emei(medicao_4a14, mes_ano) if medicao_4a14 else None
    )

    # --- Tabela 3: Colaboradores ---
    tabela_colaboradores = None
    if medicao_colaboradores:
        header_colab = [
            StringsHeadersTabelasSolicitacaoMedicaoPDF.TIPOS_DE_ALIMENTACAO.value,
            "Total de Alimentações para Colaboradores",
        ]
        linhas_colab = _build_linhas_colab_somatorio(medicao_colaboradores)

        if medicao_solicitacoes:
            header_colab += [GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO]
            linhas_colab = _adicionar_solicitacoes_colab(
                linhas_colab, medicao_solicitacoes
            )

        tabela_colaboradores = {
            "header": header_colab,
            "valores_campos": linhas_colab,
            "legenda": f"*A tabela acima representa a soma das alimentações lançadas para os colaboradores em Recreio nas Férias - {mes_ano}",
        }

    return {
        "tabela_cei": tabela_cei,
        "tabela_emei": tabela_emei,
        "tabela_colaboradores": tabela_colaboradores,
        "periodo": mes_ano,
    }


def _build_somatorio_tabela_cei(medicao, mes_ano):
    categorias_dieta = list(
        medicao.valores_medicao.exclude(
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO
        )
        .exclude(categoria_medicao=None)
        .values_list("categoria_medicao__nome", flat=True)
        .distinct()
    )

    faixas = FaixaEtaria.objects.filter(
        id__in=medicao.valores_medicao.exclude(faixa_etaria=None)
        .values_list("faixa_etaria_id", flat=True)
        .distinct(),
        ativo=True,
    ).order_by("fim")

    linhas = []
    totais = {"alimentacao": 0, "total": 0}
    totais_dietas = {cat: 0 for cat in categorias_dieta}

    for fe in faixas:
        soma_alim = sum(
            int(v)
            for v in medicao.valores_medicao.filter(
                faixa_etaria=fe,
                nome_campo="frequencia",
                categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO,
            ).values_list("valor", flat=True)
            if v and v.isdigit()
        )
        soma_dietas = {}
        for cat in categorias_dieta:
            soma = sum(
                int(v)
                for v in medicao.valores_medicao.filter(
                    faixa_etaria=fe,
                    nome_campo="frequencia",
                    categoria_medicao__nome=cat,
                ).values_list("valor", flat=True)
                if v and v.isdigit()
            )
            soma_dietas[cat] = soma
            totais_dietas[cat] += soma

        total_faixa = soma_alim + sum(soma_dietas.values())
        totais["alimentacao"] += soma_alim
        totais["total"] += total_faixa
        linhas.append(
            [str(fe), str(soma_alim)]
            + [str(soma_dietas[cat]) for cat in categorias_dieta]
            + [str(total_faixa)]
        )

    linhas.append(
        ["Total", str(totais["alimentacao"])]
        + [str(totais_dietas[cat]) for cat in categorias_dieta]
        + [str(totais["total"])]
    )

    return {
        "titulo": "Alimentações para alunos - de 0 a 3 anos e 11 meses",
        "header": ["Faixa Etária", "Alimentação"]
        + categorias_dieta
        + ["Total por Faixa Etária"],
        "valores_campos": linhas,
        "legenda": f"*A tabela acima representa a soma das alimentações lançadas para os alunos em Recreio nas Férias - {mes_ano}",
    }


def _build_somatorio_tabela_emei(medicao_4a14, mes_ano):
    CAMPOS_EXCLUIDOS_SOMATORIO_RECREIO = [
        "observacoes",
        "participantes",
        "frequencia",
        "repeticao_refeicao",
        "repeticao_sobremesa",
        "matriculados",
        "numero_de_alunos",
        "dietas_autorizadas",
    ]

    categorias_dieta = list(
        medicao_4a14.valores_medicao.exclude(
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO
        )
        .exclude(categoria_medicao=None)
        .values_list("categoria_medicao__nome", flat=True)
        .distinct()
    )

    campos = list(
        medicao_4a14.valores_medicao.exclude(
            nome_campo__in=CAMPOS_EXCLUIDOS_SOMATORIO_RECREIO
        )
        .filter(categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO)
        .values_list("nome_campo", flat=True)
        .distinct()
    )
    campos = [c for c in ORDEM_CAMPOS if c in campos]

    linhas = []
    totais_dietas = {cat: 0 for cat in categorias_dieta}
    total_alim = 0

    for campo in campos:
        soma_alim = sum(
            int(v)
            for v in medicao_4a14.valores_medicao.filter(
                nome_campo=campo,
                categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO,
                faixa_etaria=None,
            ).values_list("valor", flat=True)
            if v and v.isdigit()
        )
        soma_dietas = {}
        for cat in categorias_dieta:
            soma = sum(
                int(v)
                for v in medicao_4a14.valores_medicao.filter(
                    nome_campo=campo,
                    categoria_medicao__nome=cat,
                    faixa_etaria=None,
                ).values_list("valor", flat=True)
                if v and v.isdigit()
            )
            soma_dietas[cat] = soma
            totais_dietas[cat] += soma

        total_alim += soma_alim

        nome_campo = NOMES_CAMPOS.get(campo, campo)
        linhas.append(
            [nome_campo, str(soma_alim)]
            + [str(soma_dietas[cat]) for cat in categorias_dieta]
        )

    header = [
        StringsHeadersTabelasSolicitacaoMedicaoPDF.TIPOS_DE_ALIMENTACAO.value,
        "Total de Alimentações",
    ] + categorias_dieta
    return {
        "titulo": "Alimentações para alunos - de 4 a 14 anos",
        "header": header,
        "valores_campos": linhas,
        "legenda": f"*A tabela acima representa a soma das alimentações lançadas para os alunos em Recreio nas Férias - {mes_ano}",
    }


def build_tabela_somatorio_body_cei_recreio_nas_ferias(solicitacao):
    medicao_recreio = solicitacao.medicoes.get(
        grupo__nome=GrupoMedicao.RECREIO_NAS_FERIAS
    )
    medicao_colaboradores = solicitacao.medicoes.filter(
        grupo__nome=GRUPO_COLABORADORES
    ).first()

    categorias_dieta = list(
        medicao_recreio.valores_medicao.exclude(
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO
        )
        .values_list("categoria_medicao__nome", flat=True)
        .distinct()
    )

    faixas_etarias_objs = FaixaEtaria.objects.filter(
        id__in=medicao_recreio.valores_medicao.exclude(faixa_etaria=None)
        .values_list("faixa_etaria_id", flat=True)
        .distinct(),
        ativo=True,
    ).order_by("fim")

    linhas_tabela1 = []
    totais_tabela1 = {"alimentacao": 0, "total": 0}
    totais_dietas = {cat: 0 for cat in categorias_dieta}

    for fe in faixas_etarias_objs:
        soma_alimentacao = sum(
            int(v)
            for v in medicao_recreio.valores_medicao.filter(
                faixa_etaria=fe,
                nome_campo="frequencia",
                categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO,
            ).values_list("valor", flat=True)
            if v.isdigit()
        )
        soma_dietas = {}
        for cat in categorias_dieta:
            soma = sum(
                int(v)
                for v in medicao_recreio.valores_medicao.filter(
                    faixa_etaria=fe,
                    nome_campo="frequencia",
                    categoria_medicao__nome=cat,
                ).values_list("valor", flat=True)
                if v.isdigit()
            )
            soma_dietas[cat] = soma
            totais_dietas[cat] += soma

        total_faixa = soma_alimentacao + sum(soma_dietas.values())
        totais_tabela1["alimentacao"] += soma_alimentacao
        totais_tabela1["total"] += total_faixa
        linha = (
            [str(fe), str(soma_alimentacao)]
            + [str(soma_dietas[cat]) for cat in categorias_dieta]
            + [str(total_faixa)]
        )
        linhas_tabela1.append(linha)

    linha_total = (
        ["Total", str(totais_tabela1["alimentacao"])]
        + [str(totais_dietas[cat]) for cat in categorias_dieta]
        + [str(totais_tabela1["total"])]
    )
    linhas_tabela1.append(linha_total)

    tabela1 = {
        "header": ["Faixa Etária", "Alimentação"]
        + categorias_dieta
        + ["Total por Faixa Etária"],
        "valores_campos": linhas_tabela1,
        "legenda": f"*A tabela acima representa a soma das alimentações lançadas para os alunos em Recreio nas Férias - {solicitacao.mes}/{solicitacao.ano}",
    }

    tabela_colaboradores = None
    if medicao_colaboradores:
        tabela_colaboradores = {
            "header": [
                StringsHeadersTabelasSolicitacaoMedicaoPDF.TIPOS_DE_ALIMENTACAO.value,
                "Total de Alimentações para Colaboradores",
            ],
            "valores_campos": _build_linhas_colab_somatorio(medicao_colaboradores),
            "legenda": f"*A tabela acima representa a soma das alimentações lançadas para os colaboradores em Recreio nas Férias - {solicitacao.mes}/{solicitacao.ano}",
        }

    return {
        "tabela_alimentacao": tabela1,
        "tabela_colaboradores": tabela_colaboradores,
    }


def build_tabela_somatorio_body_cei(solicitacao):
    ORDEM_PERIODOS_GRUPOS_CEI = {
        "INTEGRAL": 1,
        "PARCIAL": 2,
        "MANHA": 3,
        "TARDE": 4,
    }

    medicoes = sorted(
        [
            medicao
            for medicao in solicitacao.medicoes.all()
            if medicao.nome_periodo_grupo in list(ORDEM_PERIODOS_GRUPOS_CEI)
        ],
        key=lambda k: ORDEM_PERIODOS_GRUPOS_CEI[k.nome_periodo_grupo],
    )

    tabelas = []

    for medicao in medicoes:
        nome_periodo = _nome_periodo_com_grupo(medicao)

        categorias = list(
            medicao.valores_medicao.values_list(
                "categoria_medicao__nome", flat=True
            ).distinct()
        )
        categorias.append("total")

        if not tabelas or len(tabelas[-1]["periodos"]) > 1:
            tabela = {
                "periodos": [nome_periodo],
                "categorias": categorias,
                "ordem_periodos_grupos": [ORDEM_PERIODOS_GRUPOS_CEI[nome_periodo]],
                "len_periodos": [len(categorias)],
                "valores_campos": [],
            }
            tabelas.append(tabela)
        else:
            tabelas[-1]["periodos"].append(nome_periodo)
            tabelas[-1]["categorias"] += categorias
            tabelas[-1]["ordem_periodos_grupos"].append(
                ORDEM_PERIODOS_GRUPOS_CEI[nome_periodo]
            )
            tabelas[-1]["len_periodos"].append(len(categorias))

    for tabela in tabelas:
        tabela["valores_campos"] = build_valores_campos(solicitacao, tabela)

    return tabelas


def atualizar_anexos_ocorrencia(anexos, solicitacao_medicao_inicial):
    for anexo in anexos:
        if ".pdf" in anexo["nome"]:
            arquivo = convert_base64_to_contentfile(anexo["base64"])
            solicitacao_medicao_inicial.ocorrencia.ultimo_arquivo = arquivo
            solicitacao_medicao_inicial.ocorrencia.nome_ultimo_arquivo = anexo.get(
                "nome"
            )
            solicitacao_medicao_inicial.ocorrencia.save()


def dict_informacoes_iniciais(user, acao):
    return {
        "usuario": {
            "uuid": str(user.uuid),
            "nome": user.nome,
            "username": user.username,
            "email": user.email,
        },
        "criado_em": datetime.datetime.today().strftime("%d/%m/%Y %H:%M:%S"),
        "acao": acao,
        "alteracoes": [],
    }


def get_medicoes_por_acao(solicitacao, acao):
    if acao == "MEDICAO_CORRECAO_SOLICITADA_CODAE":
        return solicitacao.medicoes.filter(status="MEDICAO_CORRECAO_SOLICITADA_CODAE")
    else:
        return solicitacao.medicoes.filter(status="MEDICAO_CORRECAO_SOLICITADA")


def get_tabelas_lancamentos_dos_valores_medicao(valores_medicao):
    tabelas_lancamentos = (
        valores_medicao.order_by("categoria_medicao__nome")
        .values_list("categoria_medicao__nome", flat=True)
        .distinct()
    )
    tabelas = []
    for tabela in tabelas_lancamentos:
        valores_da_tabela = valores_medicao.filter(categoria_medicao__nome=tabela)
        semanas = valores_da_tabela.values_list("semana", flat=True).distinct()
        tabela_dict = {"categoria_medicao": tabela, "semanas": []}

        for semana in semanas:
            dias = valores_da_tabela.filter(semana=semana)
            dias = list(dias.order_by("dia").values_list("dia", flat=True).distinct())
            tabela_dict["semanas"].append({"semana": semana, "dias": dias})
        tabelas.append(tabela_dict)
    return tabelas


def get_tabelas_lancamentos_dos_dias_para_corrigir(medicao):
    ano = int(medicao.solicitacao_medicao_inicial.ano)
    mes = int(medicao.solicitacao_medicao_inicial.mes)
    tabelas = {}
    for dia_para_corrigir in medicao.dias_para_corrigir.select_related(
        "categoria_medicao"
    ):
        nome_categoria = dia_para_corrigir.categoria_medicao.nome
        semana = ValorMedicao.get_week_of_month(ano, mes, int(dia_para_corrigir.dia))
        dia_formatado = str(dia_para_corrigir.dia).zfill(2)
        tabelas.setdefault(nome_categoria, {}).setdefault(semana, set()).add(
            dia_formatado
        )

    return [
        {
            "categoria_medicao": nome_categoria,
            "semanas": [
                {"semana": str(semana), "dias": sorted(dias)}
                for semana, dias in sorted(semanas.items())
            ],
        }
        for nome_categoria, semanas in sorted(tabelas.items())
    ]


def get_tabelas_lancamentos_para_correcao(medicao):
    valores_medicao = medicao.valores_medicao.filter(habilitado_correcao=True).order_by(
        "semana"
    )
    if valores_medicao:
        return get_tabelas_lancamentos_dos_valores_medicao(valores_medicao)
    return get_tabelas_lancamentos_dos_dias_para_corrigir(medicao)


def criar_log_solicitar_correcao_periodos(user, solicitacao, acao):
    log = dict_informacoes_iniciais(user, acao)
    medicoes = get_medicoes_por_acao(solicitacao, acao)
    if not medicoes:
        return
    for medicao in medicoes:
        if medicao.periodo_escolar:
            periodo_nome = medicao.periodo_escolar.nome
        else:
            periodo_nome = medicao.grupo.nome

        log["alteracoes"].append(
            {
                "periodo_escolar": periodo_nome,
                "justificativa": medicao.logs.last().justificativa,
                "tabelas_lancamentos": get_tabelas_lancamentos_para_correcao(medicao),
            }
        )
    return log


def log_anterior_para_busca(acao):
    if acao == "MEDICAO_APROVADA_PELA_DRE":
        return "MEDICAO_CORRECAO_SOLICITADA"
    return "MEDICAO_CORRECAO_SOLICITADA_CODAE"


def criar_log_aprovar_periodos_corrigidos(user, solicitacao, acao):
    if not solicitacao.historico:
        return
    log = dict_informacoes_iniciais(user, acao)
    historico = json.loads(solicitacao.historico)
    lista_logs = list(
        filter(lambda log: log["acao"] == log_anterior_para_busca(acao), historico)
    )
    for log_do_historico in lista_logs:
        for alteracao in log_do_historico["alteracoes"]:
            log["alteracoes"].append({"periodo_escolar": alteracao["periodo_escolar"]})
    return log


def encontrar_ou_criar_log_inicial(user, acao, historico):
    lista_logs = list(
        filter(lambda log: log["acao"] == acao and log == historico[-1], historico)
    )
    if not lista_logs:
        return dict_informacoes_iniciais(user, acao)
    else:
        return lista_logs[0]


def buscar_valores_medicao(
    medicao, dia, nome_campo, categoria_medicao, uuid_faixa_etaria
):
    filtro = {
        "medicao": medicao,
        "dia": dia,
        "nome_campo": nome_campo,
        "categoria_medicao": categoria_medicao,
    }
    if uuid_faixa_etaria:
        filtro["faixa_etaria__uuid"] = (
            uuid_faixa_etaria.uuid
            if isinstance(uuid_faixa_etaria, FaixaEtaria)
            else uuid_faixa_etaria
        )
    return ValorMedicao.objects.filter(**filtro)


def gerar_dicionario_e_buscar_valores_medicao(data, medicao):
    dicionario_alteracoes = {}

    for valor_atualizado in data:
        if not valor_atualizado:
            continue

        valor_medicao = buscar_valores_medicao(
            medicao,
            valor_atualizado.get("dia", ""),
            valor_atualizado.get("nome_campo", ""),
            valor_atualizado.get("categoria_medicao", ""),
            valor_atualizado.get("faixa_etaria", ""),
        )

        if (
            valor_medicao.exists()
            and valor_medicao.first().valor != valor_atualizado.get("valor")
        ):
            dicionario_alteracoes[str(valor_medicao.first().uuid)] = (
                valor_atualizado.get("valor")
            )

    valores_medicao = ValorMedicao.objects.filter(uuid__in=dicionario_alteracoes.keys())
    return dicionario_alteracoes, valores_medicao


def buscar_valores_medicao_por_categoria(valores_medicao, categoria):
    return valores_medicao.filter(categoria_medicao__nome=categoria)


def get_nome_campo_log(valor_medicao):
    """Retorna o nome usado para identificar o campo no histórico de correções."""
    if valor_medicao.faixa_etaria:
        return str(valor_medicao.faixa_etaria)
    return valor_medicao.nome_campo


def criar_dia_dict(
    valores_da_tabela, dia, medicao, dicionario_alteracoes, tabela, semana
):
    dia_dict = {"dia": dia, "campos": []}
    faixas_etarias = [
        faixa
        for faixa in valores_da_tabela.filter(dia=dia)
        .values_list("faixa_etaria", flat=True)
        .distinct()
        if faixa is not None
    ]

    chave = "faixa_etaria" if faixas_etarias else "nome_campo"
    valores_chave = (
        valores_da_tabela.filter(dia=dia).values_list(chave, flat=True).distinct()
    )

    for valor in valores_chave:
        filtro = {
            chave: valor,
            "semana": semana,
            "dia": dia,
            "categoria_medicao__nome": tabela,
            "medicao": medicao,
        }
        vm = valores_da_tabela.get(**filtro)

        campo = {
            "campo_nome": get_nome_campo_log(vm),
            "de": vm.valor,
            "para": dicionario_alteracoes.get(str(vm.uuid), vm.valor),
        }
        dia_dict["campos"].append(campo)

    return dia_dict


def criar_log_escola_corrigiu(
    medicao, valores_medicao, dicionario_alteracoes, log_inicial, historico, solicitacao
):
    periodo_nome = (
        medicao.periodo_escolar.nome if medicao.periodo_escolar else medicao.grupo.nome
    )
    alteracoes_dict = {"periodo_escolar": periodo_nome, "tabelas_lancamentos": []}

    for tabela in valores_medicao.values_list(
        "categoria_medicao__nome", flat=True
    ).distinct():
        valores_da_tabela = buscar_valores_medicao_por_categoria(
            valores_medicao, tabela
        )
        tabelas_dict = {
            "categoria_medicao": tabela,
            "semanas": [
                {
                    "semana": semana,
                    "dias": [
                        criar_dia_dict(
                            valores_da_tabela.filter(semana=semana),
                            dia,
                            medicao,
                            dicionario_alteracoes,
                            tabela,
                            semana,
                        )
                        for dia in valores_da_tabela.filter(semana=semana)
                        .values_list("dia", flat=True)
                        .distinct()
                    ],
                }
                for semana in valores_da_tabela.values_list(
                    "semana", flat=True
                ).distinct()
            ],
        }
        alteracoes_dict["tabelas_lancamentos"].append(tabelas_dict)

    log_inicial["alteracoes"].append(alteracoes_dict)
    historico.append(log_inicial)
    solicitacao.historico = json.dumps(historico)
    solicitacao.save(update_fields=["historico"])


def get_alteracoes_log(lista_alteracoes, log_inicial, periodo_nome):
    if not lista_alteracoes:
        log_inicial["alteracoes"].append(
            {"periodo_escolar": periodo_nome, "tabelas_lancamentos": []}
        )
        cp_alteracao_dict = log_inicial["alteracoes"][-1]
    else:
        cp_alteracao_dict = lista_alteracoes[0]
    alteracao_idx = log_inicial["alteracoes"].index(cp_alteracao_dict)
    return log_inicial, cp_alteracao_dict, alteracao_idx


def atualiza_ou_cria_tabela_lancamentos_log(
    valor_medicao, cp_alteracao_dict, log_inicial, alteracao_idx
):
    categoria_medicao = valor_medicao.categoria_medicao.nome
    lista = cp_alteracao_dict["tabelas_lancamentos"]
    lista_categorias = list(
        filter(lambda tabela: tabela["categoria_medicao"] == categoria_medicao, lista)
    )
    if not lista_categorias:
        log_inicial["alteracoes"][alteracao_idx]["tabelas_lancamentos"].append(
            {"categoria_medicao": categoria_medicao, "semanas": []}
        )
        cp_categorias_dict = log_inicial["alteracoes"][alteracao_idx][
            "tabelas_lancamentos"
        ][-1]
    else:
        cp_categorias_dict = lista_categorias[0]
    categoria_idx = cp_alteracao_dict["tabelas_lancamentos"].index(cp_categorias_dict)
    return log_inicial, cp_categorias_dict, categoria_idx


def atualiza_ou_cria_semanas_log(
    lista_semanas,
    log_inicial,
    alteracao_idx,
    categoria_idx,
    valor_medicao,
    cp_categorias_dict,
):
    if not lista_semanas:
        log_inicial["alteracoes"][alteracao_idx]["tabelas_lancamentos"][categoria_idx][
            "semanas"
        ].append({"semana": valor_medicao.semana, "dias": []})
        cp_semana_dict = log_inicial["alteracoes"][alteracao_idx]
        cp_semana_dict = cp_semana_dict["tabelas_lancamentos"][categoria_idx][
            "semanas"
        ][-1]
    else:
        cp_semana_dict = lista_semanas[0]
    semana_idx = cp_categorias_dict["semanas"].index(cp_semana_dict)
    return log_inicial, semana_idx, cp_semana_dict


def atualiza_ou_cria_dias_log(
    lista_dias,
    log_inicial,
    alteracao_idx,
    categoria_idx,
    semana_idx,
    valor_medicao,
    cp_semana_dict,
):
    if not lista_dias:
        (
            log_inicial["alteracoes"][alteracao_idx]["tabelas_lancamentos"][
                categoria_idx
            ]["semanas"][semana_idx]["dias"]
        ).append({"dia": valor_medicao.dia, "campos": []})
        cp_dias_dict = log_inicial["alteracoes"][alteracao_idx]["tabelas_lancamentos"][
            categoria_idx
        ]
        cp_dias_dict = cp_dias_dict["semanas"][semana_idx]["dias"][-1]
    else:
        cp_dias_dict = lista_dias[0]
    dia_idx = cp_semana_dict["dias"].index(cp_dias_dict)
    return log_inicial, dia_idx, cp_dias_dict


def atualiza_ou_cria_nome_campo_log(
    lista_campos,
    log_inicial,
    alteracao_idx,
    categoria_idx,
    semana_idx,
    dia_idx,
    cp_dias_dict,
    valor_medicao,
    value,
):
    if not lista_campos:
        (
            log_inicial["alteracoes"][alteracao_idx]["tabelas_lancamentos"][
                categoria_idx
            ]["semanas"][semana_idx]["dias"][dia_idx]["campos"]
        ).append(
            {
                "campo_nome": get_nome_campo_log(valor_medicao),
                "de": valor_medicao.valor,
                "para": value,
            }
        )
        cp_campos_dict = log_inicial["alteracoes"][alteracao_idx][
            "tabelas_lancamentos"
        ][categoria_idx]
        cp_campos_dict = cp_campos_dict["semanas"][semana_idx]["dias"][dia_idx][
            "campos"
        ][-1]
    else:
        cp_campos_dict = lista_campos[0]
    campo_idx = cp_dias_dict["campos"].index(cp_campos_dict)
    return log_inicial, campo_idx, cp_campos_dict


def atualizar_log_escola_corrigiu(
    historico, log_inicial, medicao, dicionario_alteracoes, solicitacao
):
    log_idx = historico.index(log_inicial)
    if medicao.periodo_escolar:
        periodo_nome = medicao.periodo_escolar.nome
    else:
        periodo_nome = medicao.grupo.nome

    lista_alteracoes = list(
        filter(
            lambda a: a["periodo_escolar"] == periodo_nome, log_inicial["alteracoes"]
        )
    )

    log_inicial, cp_alteracao_dict, alteracao_idx = get_alteracoes_log(
        lista_alteracoes, log_inicial, periodo_nome
    )
    for key, value in dicionario_alteracoes.items():
        valor_medicao = ValorMedicao.objects.get(uuid=key)
        (
            log_inicial,
            cp_categorias_dict,
            categoria_idx,
        ) = atualiza_ou_cria_tabela_lancamentos_log(
            valor_medicao, cp_alteracao_dict, log_inicial, alteracao_idx
        )

        lista_semanas = [
            s
            for s in cp_categorias_dict["semanas"]
            if s["semana"] == valor_medicao.semana
        ]

        log_inicial, semana_idx, cp_semana_dict = atualiza_ou_cria_semanas_log(
            lista_semanas,
            log_inicial,
            alteracao_idx,
            categoria_idx,
            valor_medicao,
            cp_categorias_dict,
        )

        lista_dias = [
            dia for dia in cp_semana_dict["dias"] if dia["dia"] == valor_medicao.dia
        ]

        log_inicial, dia_idx, cp_dias_dict = atualiza_ou_cria_dias_log(
            lista_dias,
            log_inicial,
            alteracao_idx,
            categoria_idx,
            semana_idx,
            valor_medicao,
            cp_semana_dict,
        )

        lista_campos = list(
            filter(
                lambda c: c["campo_nome"] == get_nome_campo_log(valor_medicao),
                cp_dias_dict["campos"],
            )
        )

        log_inicial, campo_idx, cp_campos_dict = atualiza_ou_cria_nome_campo_log(
            lista_campos,
            log_inicial,
            alteracao_idx,
            categoria_idx,
            semana_idx,
            dia_idx,
            cp_dias_dict,
            valor_medicao,
            value,
        )

        (
            historico[log_idx]["alteracoes"][alteracao_idx]["tabelas_lancamentos"][
                categoria_idx
            ]["semanas"][semana_idx]["dias"][dia_idx]["campos"][campo_idx]["para"]
        ) = value
    solicitacao.historico = json.dumps(historico)
    solicitacao.save(update_fields=["historico"])


def log_alteracoes_escola_corrige_periodo(user, medicao, acao, data):
    solicitacao = medicao.solicitacao_medicao_inicial
    if not solicitacao.historico:
        return
    historico = json.loads(solicitacao.historico)
    log_inicial = encontrar_ou_criar_log_inicial(user, acao, historico)

    dicionario_alteracoes, valores_medicao = gerar_dicionario_e_buscar_valores_medicao(
        data, medicao
    )
    if not valores_medicao:
        return
    if not log_inicial["alteracoes"]:
        criar_log_escola_corrigiu(
            medicao,
            valores_medicao,
            dicionario_alteracoes,
            log_inicial,
            historico,
            solicitacao,
        )
    else:
        atualizar_log_escola_corrigiu(
            historico, log_inicial, medicao, dicionario_alteracoes, solicitacao
        )


def get_valor_total(escola, total_por_nome_campo, medicao):
    valor_total = sum(total_por_nome_campo.values())
    if escola.eh_cei_data(medicao.solicitacao_medicao_inicial.data_referencia) or (
        escola.eh_cemei_data(medicao.solicitacao_medicao_inicial.data_referencia)
        and ("Infantil" not in medicao.nome_periodo_grupo)
        and ("Solicitações" not in medicao.nome_periodo_grupo)
        and ("Programas" not in medicao.nome_periodo_grupo)
    ):
        fator_multiplicativo = 2
        if medicao.nome_periodo_grupo == "INTEGRAL":
            fator_multiplicativo = 5
        elif medicao.nome_periodo_grupo == "PARCIAL":
            fator_multiplicativo = 3
        valor_total *= fator_multiplicativo
    return valor_total


def get_campos_a_desconsiderar(escola, medicao):
    campos_a_desconsiderar = [
        "matriculados",
        "numero_de_alunos",
        "observacoes",
        "participantes",
    ]
    if not (
        escola.eh_cei_data(medicao.solicitacao_medicao_inicial.data_referencia)
        or (
            escola.eh_cemei_data(medicao.solicitacao_medicao_inicial.data_referencia)
            and "Infantil" not in medicao.nome_periodo_grupo
            and "Programas" not in medicao.nome_periodo_grupo
        )
    ):
        campos_a_desconsiderar.append("frequencia")
    return campos_a_desconsiderar


def get_dict_alimentacoes_lancamentos_especiais(
    alimentacoes_lancamentos_especiais_names,
):
    dict_alimentacoes_lancamentos_especiais = []
    for alimentacao in AlimentacaoLancamentoEspecial.objects.all():
        if alimentacao.name in alimentacoes_lancamentos_especiais_names:
            dict_alimentacoes_lancamentos_especiais.append(
                {"nome": alimentacao.nome, "name": alimentacao.name, "uuid": None}
            )
    return dict_alimentacoes_lancamentos_especiais


def build_tabela_relatorio_consolidado(ids_solicitacoes):
    primeira_tabela = []
    segunda_tabela = []

    for id_solicitacao in ids_solicitacoes:
        try:
            solicitacao = SolicitacaoMedicaoInicial.objects.get(uuid=id_solicitacao)
            row_primeira_tabela = build_row_solicitacao(solicitacao, 0)
            row_segunda_tabela = build_row_solicitacao(solicitacao, 1)

            primeira_tabela.append(row_primeira_tabela)
            segunda_tabela.append(row_segunda_tabela)
        except Exception as e:
            logger.error(f"Erro ao gerar tabela somatorio: {e}")
    return primeira_tabela, segunda_tabela


def build_row_solicitacao(solicitacao, id_tabela):
    eh_primeira_tabela = id_tabela == 0

    campos_categorias_primeira_tabela = [
        {
            "categoria": "Solicitação Alimentação",
            "campos": ["lanche_emergencial", "kit_lanche"],
        },
        {"categoria": "MANHA", "campos": ["lanche", "refeicao", "sobremesa"]},
        {"categoria": "TARDE", "campos": ["lanche", "refeicao", "sobremesa"]},
        {
            "categoria": "INTEGRAL",
            "campos": ["lanche_4h", "lanche", "refeicao", "sobremesa"],
        },
        {"categoria": "NOITE", "campos": ["lanche", "refeicao", "sobremesa"]},
    ]

    campos_categorias_segunda_tabela = [
        {
            "categoria": GrupoMedicao.PROGRAMAS_E_PROJETOS,
            "campos": ["lanche_4h", "lanche", "refeicao", "sobremesa"],
        },
        {"categoria": "ETEC", "campos": ["lanche_4h", "refeicao", "sobremesa"]},
        {
            "categoria": "DIETA TIPO A",
            "campos": ["lanche_4h", "lanche_5h", "refeicao"],
            "classificacao": [
                ClassificacaoDieta.TIPO_A_RESTRICAO_AMINOACIDOS,
                ClassificacaoDieta.TIPO_A_ENTERAL,
            ],
        },
        {
            "categoria": "DIETA TIPO B",
            "campos": ["lanche_4h", "lanche_5h"],
            "classificacao": [ClassificacaoDieta.TIPO_B.upper()],
        },
    ]

    if eh_primeira_tabela:
        return build_row_primeira_tabela(solicitacao, campos_categorias_primeira_tabela)
    return build_row_segunda_tabela(solicitacao, campos_categorias_segunda_tabela)


def get_total_solicitacoes_periodo(solicitacao, nome_campo):
    try:
        total = 0
        medicoes = solicitacao.medicoes.filter(
            grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
        for medicao in medicoes:
            total += _somar_valores_campo(medicao, nome_campo)

        if nome_campo == "lanche_emergencial":
            extraordinarias = solicitacao.medicoes.filter(
                grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
            )
            for medicao in extraordinarias:
                total += _somar_valores_campo(medicao, "lanche_emergencial")
    except Exception:
        total = "-"
    return total or "-"


def get_total_campo_periodo(solicitacao, periodo, nome_campo):
    try:
        medicao = solicitacao.medicoes.get(periodo_escolar__nome=periodo, grupo=None)

        if nome_campo == "lanche":
            valores = medicao.valores_medicao.filter(
                categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
                nome_campo__in=["lanche", "2_lanche_5h"],
            )
        elif nome_campo == "lanche_4h":
            valores = medicao.valores_medicao.filter(
                categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
                nome_campo__in=["lanche_4h", "2_lanche_4h"],
            )
        else:
            valores = medicao.valores_medicao.filter(
                categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR, nome_campo=nome_campo
            )
        total = sum(
            int(valor_medicao.valor)
            for valor_medicao in valores
            if valor_medicao.valor != "-"
        )
    except Exception:
        total = "-"
    return total or "-"


def get_total_refeicoes_sobremesas_pagamento_por_periodo(solicitacao, periodo, campo):
    try:
        dias_no_mes = range(
            1, monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1
        )
        medicao = solicitacao.medicoes.get(periodo_escolar__nome=periodo, grupo=None)
        total = 0

        for dia in dias_no_mes:
            if campo == "refeicao":
                valor_sobremesa = get_valor_campo_dia(medicao, "refeicao", dia)
                valor_repeticao_sobremesa = get_valor_campo_dia(
                    medicao, "repeticao_refeicao", dia
                )
                total_alimentacao = valor_sobremesa + valor_repeticao_sobremesa
            else:
                valor_sobremesa = get_valor_campo_dia(medicao, "sobremesa", dia)
                valor_repeticao_sobremesa = get_valor_campo_dia(
                    medicao, "repeticao_sobremesa", dia
                )
                total_alimentacao = valor_sobremesa + valor_repeticao_sobremesa

            valor_matriculados = get_valor_campo_dia(medicao, "matriculados", dia)
            valor_numero_de_alunos = get_valor_campo_dia(
                medicao, "numero_de_alunos", dia
            )
            valor_comparativo = (
                valor_matriculados
                if int(valor_matriculados) > 0
                else valor_numero_de_alunos
            )

            total_alimentacao = min(total_alimentacao, valor_comparativo)
            total += total_alimentacao
    except Exception:
        total = "-"
    return total or "-"


def get_valor_campo_dia(medicao, nome_campo, dia):
    valor_medicao = medicao.valores_medicao.filter(
        categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
        nome_campo=nome_campo,
        dia=f"{dia:02d}",
    ).first()
    valor = int(valor_medicao.valor) if valor_medicao else 0
    return valor


def get_total_campo_grupo(solicitacao, grupo, nome_campo):
    try:
        medicao = solicitacao.medicoes.get(grupo__nome=grupo)

        if nome_campo == "lanche":
            valores = medicao.valores_medicao.filter(
                categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
                nome_campo__in=["lanche", "2_lanche_5h"],
            )
        elif nome_campo == "lanche_4h":
            valores = medicao.valores_medicao.filter(
                categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR,
                nome_campo__in=["lanche_4h", "2_lanche_4h"],
            )
        else:
            valores = medicao.valores_medicao.filter(
                categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR, nome_campo=nome_campo
            )
        total = sum(
            int(valor_medicao.valor)
            for valor_medicao in valores
            if valor_medicao.valor != "-"
        )
    except Exception:
        total = "-"
    return total or "-"


def get_total_refeicoes_sobremesas_pagamento_por_grupo(solicitacao, grupo, campo):
    try:
        dias_no_mes = range(
            1, monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1
        )
        medicao = solicitacao.medicoes.get(grupo__nome=grupo)
        total = 0

        for dia in dias_no_mes:
            if campo == "refeicao":
                valor_sobremesa = get_valor_campo_dia(medicao, "refeicao", dia)
                valor_repeticao_sobremesa = get_valor_campo_dia(
                    medicao, "repeticao_refeicao", dia
                )
                total_alimentacao = valor_sobremesa + valor_repeticao_sobremesa
            else:
                valor_sobremesa = get_valor_campo_dia(medicao, "sobremesa", dia)
                valor_repeticao_sobremesa = get_valor_campo_dia(
                    medicao, "repeticao_sobremesa", dia
                )
                total_alimentacao = valor_sobremesa + valor_repeticao_sobremesa

            valor_matriculados = get_valor_campo_dia(medicao, "matriculados", dia)
            valor_numero_de_alunos = get_valor_campo_dia(
                medicao, "numero_de_alunos", dia
            )
            valor_comparativo = (
                valor_matriculados
                if int(valor_matriculados) > 0
                else valor_numero_de_alunos
            )

            total_alimentacao = min(total_alimentacao, valor_comparativo)
            total += total_alimentacao
    except Exception:
        total = "-"
    return total or "-"


def get_total_dietas(solicitacao, classificacoes):
    try:
        logs_dietas = LogQuantidadeDietasAutorizadas.objects.filter(
            escola=solicitacao.escola,
            data__month=solicitacao.mes,
            data__year=solicitacao.ano,
            classificacao__nome__in=classificacoes,
        )
        quantidade = logs_dietas.aggregate(Sum("quantidade")).get("quantidade__sum")
        total = quantidade or "-"

    except LogQuantidadeDietasAutorizadas.DoesNotExist:
        total = "-"
    return total


def build_row_primeira_tabela(solicitacao, campos_categorias):
    body_tabela = [
        solicitacao.escola.tipo_unidade,
        solicitacao.escola.codigo_eol,
        solicitacao.escola.nome,
    ]

    for campo_categoria in campos_categorias:
        if campo_categoria["categoria"] == "Solicitação Alimentação":
            for campo in campo_categoria["campos"]:
                valor_campo = get_total_solicitacoes_periodo(solicitacao, campo)
                body_tabela.append(valor_campo)
        else:
            for campo in campo_categoria["campos"]:
                if campo in ["refeicao", "sobremesa"]:
                    valor_campo = get_total_refeicoes_sobremesas_pagamento_por_periodo(
                        solicitacao, campo_categoria["categoria"], campo
                    )
                    body_tabela.append(valor_campo)
                else:
                    valor_campo = get_total_campo_periodo(
                        solicitacao, campo_categoria["categoria"], campo
                    )
                    body_tabela.append(valor_campo)
    return body_tabela


def build_row_segunda_tabela(solicitacao, campos_categorias):
    body_tabela = [
        solicitacao.escola.tipo_unidade,
        solicitacao.escola.codigo_eol,
        solicitacao.escola.nome,
    ]

    for campo_categoria in campos_categorias:
        if "DIETA" in campo_categoria["categoria"]:
            for campo in campo_categoria["campos"]:
                valor_campo = get_total_dietas(
                    solicitacao, campo_categoria["classificacao"]
                )
                body_tabela.append(valor_campo)
        else:
            for campo in campo_categoria["campos"]:
                if campo in ["refeicao", "sobremesa"]:
                    valor_campo = get_total_refeicoes_sobremesas_pagamento_por_grupo(
                        solicitacao, campo_categoria["categoria"], campo
                    )
                    body_tabela.append(valor_campo)
                else:
                    valor_campo = get_total_campo_grupo(
                        solicitacao, campo_categoria["categoria"], campo
                    )
                    body_tabela.append(valor_campo)
    return body_tabela


def get_name_campo(campo):
    campos = {
        "Número de Alunos": "numero_de_alunos",
        "Matriculados": "matriculados",
        "Frequência": "frequencia",
        "Solicitado": "solicitado",
        TIPOS_ALIMENTACAO.DESJEJUM.value: "desjejum",
        TIPOS_ALIMENTACAO.LANCHE.value: "lanche",
        TIPOS_ALIMENTACAO.LANCHE_4H.value: "lanche_4h",
        TIPOS_ALIMENTACAO.REFEICAO.value: "refeicao",
        "Repetição de Refeição": "repeticao_refeicao",
        TIPOS_ALIMENTACAO.SOBREMESA.value: "sobremesa",
        "Repetição de Sobremesa": "repeticao_sobremesa",
        TIPOS_ALIMENTACAO.COLACAO.value: "colacao",
        TIPOS_ALIMENTACAO.ALMOCO.value: "almoco",
        "Refeição da tarde": "refeicao_tarde",
        "2º Lanche 4h": "2_lanche_4h",
        "2º Lanche 5h": "2_lanche_5h",
        "Lanche Extra": "lanche_extra",
        "2ª Refeição 1ª oferta": "2_refeicao_1_oferta",
        "Repetição 2ª Refeição": "repeticao_2_refeicao",
        "2ª Sobremesa 1ª oferta": "2_sobremesa_1_oferta",
        "Repetição 2ª Sobremesa": "repeticao_2_sobremesa",
    }
    return campos.get(campo, campo)


def trata_numero_de_alunos(linhas_da_tabela, tem_numero_de_alunos):
    if tem_numero_de_alunos:
        linhas_da_tabela.insert(0, "numero_de_alunos")
    else:
        linhas_da_tabela.insert(0, "matriculados")
    return linhas_da_tabela


def get_linhas_da_tabela(alimentacoes, tem_numero_de_alunos=False):
    linhas_da_tabela = ["frequencia"]
    linhas_da_tabela = trata_numero_de_alunos(linhas_da_tabela, tem_numero_de_alunos)
    for alimentacao in alimentacoes:
        nome_formatado = get_name_campo(alimentacao)
        linhas_da_tabela.append(nome_formatado)
        if nome_formatado == "refeicao":
            linhas_da_tabela.append("repeticao_refeicao")
        if nome_formatado == "sobremesa":
            linhas_da_tabela.append("repeticao_sobremesa")
    return linhas_da_tabela


def get_periodos_escolares_comuns_com_inclusoes_normais(solicitacao):
    ano = solicitacao.ano
    mes = solicitacao.mes
    escola = solicitacao.escola
    uuids_inclusoes_normais = GrupoInclusaoAlimentacaoNormal.objects.filter(
        status="CODAE_AUTORIZADO",
        escola__uuid=escola.uuid,
        inclusoes_normais__cancelado=False,
        inclusoes_normais__data__month=mes,
        inclusoes_normais__data__year=ano,
        inclusoes_normais__data__lt=obter_data_atual(),
    ).values_list("uuid", flat=True)

    periodos_escolares_inclusoes = PeriodoEscolar.objects.filter(
        quantidadeporperiodo__grupo_inclusao_normal__uuid__in=uuids_inclusoes_normais
    ).distinct()
    return periodos_escolares_inclusoes


def get_lista_dias_inclusoes_escola_sem_alunos_regulares(solicitacao):
    escola = solicitacao.escola
    lista_inclusoes = []

    inclusoes_uuids = list(
        set(
            GrupoInclusaoAlimentacaoNormal.objects.filter(
                escola=escola,
                status=GrupoInclusaoAlimentacaoNormal.workflow_class.CODAE_AUTORIZADO,
            ).values_list("inclusoes_normais__uuid", flat=True)
        )
    )
    inclusoes = InclusaoAlimentacaoNormal.objects.filter(
        uuid__in=inclusoes_uuids,
        data__month=int(solicitacao.mes),
        data__year=int(solicitacao.ano),
        cancelado=False,
    ).order_by("data")

    for inclusao in inclusoes:
        grupo = inclusao.grupo_inclusao
        for periodo in grupo.quantidades_periodo.all():
            tipos_alimentacao = periodo.tipos_alimentacao.exclude(
                nome=TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
            )
            alimentacoes = list(set(tipos_alimentacao.values_list("nome", flat=True)))
            linhas_da_tabela = get_linhas_da_tabela(alimentacoes, True)

            dia_da_inclusao = str(inclusao.data.day)
            if len(dia_da_inclusao) == 1:
                dia_da_inclusao = "0" + str(inclusao.data.day)
            lista_inclusoes.append(
                {
                    "periodo_escolar": periodo.periodo_escolar.nome,
                    "dia": dia_da_inclusao,
                    "linhas_da_tabela": linhas_da_tabela,
                }
            )
    return lista_inclusoes


def incluir_lanche(nomes_campos, campo, lista_inclusoes, inclusao):
    [
        nomes_campos.append(campo)
        for inc in lista_inclusoes
        if inclusao["periodo_escolar"] == inc["periodo_escolar"]
        and campo in inc["linhas_da_tabela"]
    ]
    return nomes_campos


def agrupa_permissoes_especiais_por_dia(permissoes_especiais, mes, ano):
    permissoes_especiais_por_dia = {}
    for permissao in permissoes_especiais:
        dia_inicial = 1
        dia_final = calendar.monthrange(int(ano), int(mes))[1]
        if permissao.data_inicial.month == int(mes):
            dia_inicial = permissao.data_inicial.day
        if permissao.data_final and permissao.data_final.month == int(mes):
            dia_final = permissao.data_final.day
        nome_periodo_escolar = permissao.periodo_escolar.nome
        permissao_id_externo = permissao.id_externo
        alimentacoes = [
            alimentacao.name
            for alimentacao in permissao.alimentacoes_lancamento_especial.all()
        ]
        for dia in range(dia_inicial, dia_final + 1):
            permissoes_especiais_por_dia[f"{dia:02d}"] = {
                "periodo": nome_periodo_escolar,
                "alimentacoes": alimentacoes,
                "permissao_id_externo": permissao_id_externo,
            }
    return permissoes_especiais_por_dia


def queryset_alunos_matriculados(escola, data_referencia: datetime.date) -> QuerySet:
    if escola.eh_cei_data(data_referencia) or escola.eh_cemei_data(data_referencia):
        qs = LogAlunosMatriculadosFaixaEtariaDia.objects.all()
    else:
        qs = LogAlunosMatriculadosPeriodoEscola.objects.all()
    return qs


def get_data_relatorio(query_params):
    if query_params.get("data_inicial"):
        ano, mes, dia = query_params.get("data_inicial").split("-")
        data_relatorio = f"{dia}/{mes}/{ano}"
    else:
        data_relatorio = (
            datetime.datetime.now().date().strftime(FORMATO_DATA_BRASILEIRO)
        )
    return data_relatorio


def get_queryset_filtrado(vs_relatorio_controle, queryset, filtros, periodos_uuids):
    if periodos_uuids:
        filtros = vs_relatorio_controle.validar_periodos(filtros, periodos_uuids)
    if filtros:
        queryset = queryset.filter(**filtros)
    return queryset


def get_pdf_merge_cabecalho(
    pdf_relatorio_controle_frequencia,
    pdf_cabecalho_relatorio_controle_frequencia,
    pdf_writer,
):
    for page in pdf_relatorio_controle_frequencia.pages:
        page.merge_page(pdf_cabecalho_relatorio_controle_frequencia.pages[0])
        pdf_writer.add_page(page)
    return pdf_writer


def cria_relatorios_financeiros_por_grupo_unidade_escolar(data):
    for grupo in GrupoUnidadeEscolar.objects.all():
        lotes_uuid = list(
            set(
                Escola.objects.filter(
                    tipo_unidade__in=grupo.tipos_unidades.all(),
                    acesso_modulo_medicao_inicial=True,
                ).values_list("lote__uuid", flat=True)
            )
        )
        for lote_uuid in lotes_uuid:
            (
                todas_solicitacoes_aprovadas_codae,
                solicitacoes,
            ) = grupo.todas_solicitacoes_medicao_do_grupo_aprovadas_codae(
                data, lote_uuid
            )
            if todas_solicitacoes_aprovadas_codae:
                try:
                    relatorio_financeiro, _ = RelatorioFinanceiro.objects.get_or_create(
                        grupo_unidade_escolar=grupo,
                        lote=Lote.objects.get(uuid=lote_uuid),
                        mes=f"{data.month:02d}",
                        ano=f"{data.year}",
                    )
                    solicitacoes.update(relatorio_financeiro=relatorio_financeiro)
                except IntegrityError:
                    continue


def _parse_data_aluno_periodo_parcial(data_referencia):
    if not data_referencia:
        return None
    if isinstance(data_referencia, datetime.date):
        return data_referencia
    dia, mes, ano = data_referencia.split("/")
    return datetime.date(int(ano), int(mes), int(dia))


def _serializa_estado_aluno_periodo_parcial(aluno_uuid, data, data_removido=None):
    return {
        "aluno_uuid": str(aluno_uuid),
        "data": _parse_data_aluno_periodo_parcial(data),
        "data_removido": _parse_data_aluno_periodo_parcial(data_removido),
    }


def _mapa_estado_alunos_periodo_parcial(solicitacao, alunos_periodo_parcial):
    estado = {}

    for aluno_periodo_parcial in alunos_periodo_parcial:
        if hasattr(aluno_periodo_parcial, "aluno_id"):
            estado[str(aluno_periodo_parcial.aluno.uuid)] = (
                _serializa_estado_aluno_periodo_parcial(
                    aluno_periodo_parcial.aluno.uuid,
                    aluno_periodo_parcial.data,
                    aluno_periodo_parcial.data_removido,
                )
            )
            continue

        aluno_uuid = aluno_periodo_parcial.get("aluno")
        if not aluno_uuid:
            continue
        estado[str(aluno_uuid)] = _serializa_estado_aluno_periodo_parcial(
            aluno_uuid,
            aluno_periodo_parcial.get("data"),
            aluno_periodo_parcial.get("data_removido"),
        )

    return estado


def _datas_ativas_periodo_parcial(solicitacao, estado_aluno):
    if not estado_aluno or not estado_aluno.get("data"):
        return set()

    data_inicial = estado_aluno["data"]
    quantidade_dias = monthrange(int(solicitacao.ano), int(solicitacao.mes))[1]
    ultimo_dia_do_mes = datetime.date(
        int(solicitacao.ano), int(solicitacao.mes), quantidade_dias
    )
    data_final = ultimo_dia_do_mes

    if estado_aluno.get("data_removido"):
        data_final = min(
            estado_aluno["data_removido"] - datetime.timedelta(days=1),
            ultimo_dia_do_mes,
        )

    if data_final < data_inicial:
        return set()

    datas = set()
    data_atual = data_inicial
    while data_atual <= data_final:
        datas.add(data_atual)
        data_atual += datetime.timedelta(days=1)

    return datas


def _ajusta_quantidade_log_aluno_periodo_parcial(
    solicitacao, periodo_escolar, faixa_etaria, data, delta
):
    log, _ = LogAlunosMatriculadosFaixaEtariaDia.objects.get_or_create(
        escola=solicitacao.escola,
        periodo_escolar=periodo_escolar,
        faixa_etaria=faixa_etaria,
        data=data,
        defaults={"quantidade": 0},
    )
    log.quantidade = max(log.quantidade + delta, 0)
    log.save()


def _atualiza_logs_diferenca_periodo_parcial(solicitacao, aluno, datas, operacao):
    if not datas:
        return

    periodo_integral = PeriodoEscolar.objects.get(nome="INTEGRAL")
    periodo_parcial = PeriodoEscolar.objects.get(nome="PARCIAL")
    delta_parcial = 1 if operacao == "adicionar" else -1
    delta_integral = -1 if operacao == "adicionar" else 1

    for data in sorted(datas):
        faixa_etaria = aluno.faixa_etaria(data)
        _ajusta_quantidade_log_aluno_periodo_parcial(
            solicitacao, periodo_parcial, faixa_etaria, data, delta_parcial
        )
        _ajusta_quantidade_log_aluno_periodo_parcial(
            solicitacao, periodo_integral, faixa_etaria, data, delta_integral
        )


def _datas_ativas_periodo_parcial_logs_dieta(solicitacao, estado_aluno):
    datas = _datas_ativas_periodo_parcial(solicitacao, estado_aluno)
    if not datas:
        return set()

    ontem = timezone.now().date() - datetime.timedelta(days=1)
    return {data for data in datas if data <= ontem}


def _dietas_autorizadas_ativas_aluno_periodo_parcial(solicitacao, aluno):
    return aluno.dietas_especiais.filter(
        ativo=True,
        status=SolicitacaoDietaEspecial.workflow_class.CODAE_AUTORIZADO,
        escola_destino=solicitacao.escola,
        classificacao__isnull=False,
    ).select_related("classificacao")


def _ajusta_quantidade_log_dieta_periodo_parcial(
    solicitacao, periodo_escolar, faixa_etaria, classificacao, data, delta
):
    log, _ = LogQuantidadeDietasAutorizadasCEI.objects.get_or_create(
        escola=solicitacao.escola,
        periodo_escolar=periodo_escolar,
        faixa_etaria=faixa_etaria,
        classificacao=classificacao,
        data=data,
        defaults={"quantidade": 0},
    )
    log.quantidade = max(log.quantidade + delta, 0)
    log.save()


def _atualiza_logs_dietas_periodo_parcial(solicitacao, aluno, datas, operacao):
    if not datas:
        return

    dietas_autorizadas = _dietas_autorizadas_ativas_aluno_periodo_parcial(
        solicitacao, aluno
    )
    if not dietas_autorizadas.exists():
        return

    periodo_parcial = PeriodoEscolar.objects.get(nome="PARCIAL")
    delta = 1 if operacao == "adicionar" else -1

    for data in sorted(datas):
        faixa_etaria = aluno.faixa_etaria(data)
        for dieta in dietas_autorizadas:
            _ajusta_quantidade_log_dieta_periodo_parcial(
                solicitacao,
                periodo_parcial,
                faixa_etaria,
                dieta.classificacao,
                data,
                delta,
            )


def atualiza_alunos_periodo_parcial(solicitacao, alunos_periodo_parcial):
    estado_atual = _mapa_estado_alunos_periodo_parcial(
        solicitacao, solicitacao.alunos_periodo_parcial.select_related("aluno")
    )
    estado_novo = _mapa_estado_alunos_periodo_parcial(
        solicitacao, alunos_periodo_parcial
    )

    for aluno_uuid in set(estado_atual) | set(estado_novo):
        aluno = Aluno.objects.get(uuid=aluno_uuid)
        datas_atuais = _datas_ativas_periodo_parcial(
            solicitacao, estado_atual.get(aluno_uuid)
        )
        datas_novas = _datas_ativas_periodo_parcial(
            solicitacao, estado_novo.get(aluno_uuid)
        )
        datas_atuais_dieta = _datas_ativas_periodo_parcial_logs_dieta(
            solicitacao, estado_atual.get(aluno_uuid)
        )
        datas_novas_dieta = _datas_ativas_periodo_parcial_logs_dieta(
            solicitacao, estado_novo.get(aluno_uuid)
        )

        _atualiza_logs_diferenca_periodo_parcial(
            solicitacao, aluno, datas_atuais - datas_novas, "remover"
        )
        _atualiza_logs_diferenca_periodo_parcial(
            solicitacao, aluno, datas_novas - datas_atuais, "adicionar"
        )
        _atualiza_logs_dietas_periodo_parcial(
            solicitacao, aluno, datas_atuais_dieta - datas_novas_dieta, "remover"
        )
        _atualiza_logs_dietas_periodo_parcial(
            solicitacao, aluno, datas_novas_dieta - datas_atuais_dieta, "adicionar"
        )

    for medicao in solicitacao.medicoes.all():
        medicao.valores_medicao.filter(
            nome_campo__in=["frequencia", "observacoes"]
        ).delete()


def substitui_criador_system_por_usuario_real(
    instance: SolicitacaoMedicaoInicial, usuario: Usuario
) -> None:
    """
    Substitui o usuário 'system@admin.com' pelo usuário real no log de criação
    da solicitação de medição, quando aplicável.

    Esta função corrige o log de criação de solicitações que foram registradas
    automaticamente pelo sistema. Quando uma solicitação tem apenas um log
    (log de criação) e este está associado ao usuário administrativo padrão
    (system@admin.com), o log é atualizado para refletir o usuário real que
    realizou a ação, ajustando também a data para o momento atual.

    Condições para substituição:
    1. A instância deve ter exatamente um log registrado
    2. O log existente deve estar associado ao usuário 'system@admin.com'

    Args:
        instance (SolicitacaoMedicaoInicial): Instância da solicitação de medição
        usuario (Usuario): Usuário da requisição atual
    """
    usuario_admin = Usuario.objects.filter(email="system@admin.com").first()
    if not usuario_admin:
        return
    log = instance.logs.first()
    if len(instance.logs) == 1 and log and log.usuario == usuario_admin:
        log.usuario = usuario
        log.criado_em = datetime.datetime.now()
        log.save()


def _processa_periodo_regular_faixa(medicao, nome_periodo, resultado, faixas_etarias):
    valores = (
        medicao.valores_medicao.filter(
            nome_campo="frequencia", categoria_medicao__nome=CHAVE_ALIMENTACAO_REGULAR
        )
        .values("faixa_etaria")
        .annotate(total=Sum(Cast("valor", FloatField())))
    )

    for item in valores:
        if item["total"] is None:
            continue

        faixa_nome = faixas_etarias.get(item["faixa_etaria"])
        if not faixa_nome:
            continue

        chave_nome = f"{CHAVE_ALIMENTACAO_REGULAR} - {nome_periodo}"
        resultado.setdefault(chave_nome, {})
        resultado[chave_nome].setdefault(faixa_nome, 0)
        resultado[chave_nome][faixa_nome] += item["total"]


def _processa_dietas_faixa(medicao, resultado, faixas_etarias):
    dietas = get_categorias_dietas(medicao)

    for dieta in dietas:
        valores = (
            medicao.valores_medicao.filter(
                nome_campo="frequencia", categoria_medicao__nome=dieta
            )
            .values("faixa_etaria")
            .annotate(total=Sum(Cast("valor", FloatField())))
        )

        for item in valores:
            if item["total"] is None:
                continue

            faixa_nome = faixas_etarias.get(item["faixa_etaria"])
            if not faixa_nome:
                continue

            dieta_nome = (
                f"{dieta} - {medicao.periodo_escolar.nome}"
                if medicao.periodo_escolar
                else dieta
            )
            resultado.setdefault(dieta_nome, {})
            resultado[dieta_nome].setdefault(faixa_nome, 0)
            resultado[dieta_nome][faixa_nome] += item["total"]


def soma_valores_periodo(chave_campo, valores, resultado, refeicao_eja=False):
    for item in valores:
        if item["total"] is None:
            continue

        chave_nome = (
            "refeicao_eja"
            if refeicao_eja and item["nome_campo"] == "refeicao"
            else item["nome_campo"]
        )

        resultado.setdefault(chave_campo, {})
        resultado[chave_campo].setdefault(chave_nome, 0)
        resultado[chave_campo][chave_nome] += item["total"]


def _processa_periodo_tipo_alimentacao(medicao, resultado):
    tipo_unidade = medicao.solicitacao_medicao_inicial.escola.tipo_unidade.iniciais

    valores = (
        medicao.valores_medicao.exclude(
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
        .values("nome_campo")
        .annotate(total=Sum(Cast("valor", FloatField())))
    )

    if tipo_unidade in ORDEM_UNIDADES_GRUPO_EMEBS:
        resultado.setdefault("INFANTIL", {})
        resultado.setdefault("FUNDAMENTAL", {})

        for turma in TIPOS_TURMAS_EMEBS:
            valores_bloco = valores.filter(infantil_ou_fundamental=turma)

            soma_valores_periodo(
                CHAVE_ALIMENTACAO_REGULAR,
                valores_bloco,
                resultado[turma],
            )
    else:
        soma_valores_periodo(
            CHAVE_ALIMENTACAO_REGULAR,
            valores,
            resultado,
        )


def _processa_dietas_tipo_alimentacao(medicao, nome_periodo, resultado):
    dietas = get_categorias_dietas(medicao)
    tipo_unidade = medicao.solicitacao_medicao_inicial.escola.tipo_unidade.iniciais

    refeicao_eja = (
        nome_periodo.upper() == "NOITE" and tipo_unidade in ORDEM_UNIDADES_GRUPO_EMEF
    )

    for dieta in dietas:
        dieta_base = (
            DIETA_ESPECIAL_TIPO_A
            if ClassificacaoDieta.TIPO_A.upper() in dieta.upper()
            else dieta
        )

        valores = (
            medicao.valores_medicao.filter(categoria_medicao__nome=dieta)
            .exclude(
                nome_campo__in=[
                    "dietas_autorizadas",
                    "observacoes",
                    "frequencia",
                    "matriculados",
                    "numero_de_alunos",
                ]
            )
            .values("nome_campo")
            .annotate(total=Sum(Cast("valor", FloatField())))
        )

        if tipo_unidade in ORDEM_UNIDADES_GRUPO_EMEBS:
            resultado.setdefault("INFANTIL", {})
            resultado.setdefault("FUNDAMENTAL", {})

            for turma in TIPOS_TURMAS_EMEBS:
                valores_bloco = valores.filter(infantil_ou_fundamental=turma)

                soma_valores_periodo(
                    dieta_base,
                    valores_bloco,
                    resultado[turma],
                    refeicao_eja,
                )
        else:
            soma_valores_periodo(
                dieta_base,
                valores,
                resultado,
                refeicao_eja,
            )


def _get_total_pagamento(medicao, nome_campo, tipo_unidade):
    if tipo_unidade in (
        set(ORDEM_UNIDADES_GRUPO_EMEF) | set(ORDEM_UNIDADES_GRUPO_CIEJA_CMCT)
    ):
        return _total_pagamento_emef(medicao, nome_campo) or 0

    if tipo_unidade in (
        set(ORDEM_UNIDADES_GRUPO_EMEI) | set(ORDEM_UNIDADES_GRUPO_CEMEI)
    ):
        return _total_pagamento_emei(medicao, nome_campo) or 0

    return 0


def soma_total_pagamento_alimentacao(
    total_refeicoes, total_sobremesas, nome_periodo, tipo_unidade, resultado
):
    resultado.setdefault(CHAVE_ALIMENTACAO_REGULAR, {})

    chave_refeicao = (
        "total_refeicao_eja"
        if nome_periodo.upper() == "NOITE" and tipo_unidade in ORDEM_UNIDADES_GRUPO_EMEF
        else "total_refeicao"
    )

    resultado[CHAVE_ALIMENTACAO_REGULAR].setdefault(chave_refeicao, 0)
    resultado[CHAVE_ALIMENTACAO_REGULAR].setdefault("total_sobremesa", 0)

    resultado[CHAVE_ALIMENTACAO_REGULAR][chave_refeicao] += total_refeicoes or 0
    resultado[CHAVE_ALIMENTACAO_REGULAR]["total_sobremesa"] += total_sobremesas or 0


def _processa_total_pagamento_tipo_alimentacao(medicao, nome_periodo, resultado):
    tipo_unidade = medicao.solicitacao_medicao_inicial.escola.tipo_unidade.iniciais

    if tipo_unidade in ORDEM_UNIDADES_GRUPO_EMEBS:
        for turma in TIPOS_TURMAS_EMEBS:
            _get_total_pagamento_emebs(medicao, "total_refeicoes_pagamento", turma)
            _get_total_pagamento_emebs(medicao, "total_sobremesas_pagamento", turma)
    else:
        total_refeicoes = _get_total_pagamento(
            medicao, "total_refeicoes_pagamento", tipo_unidade
        )

        total_sobremesas = _get_total_pagamento(
            medicao, "total_sobremesas_pagamento", tipo_unidade
        )

        soma_total_pagamento_alimentacao(
            total_refeicoes, total_sobremesas, nome_periodo, tipo_unidade, resultado
        )


def _acumula_lanche(totais, campo, valor):
    if valor is None:
        return False

    if campo.startswith("kit_lanche"):
        chave_total = "total_kit_lanche"
    elif "lanche_emergencial" in campo:
        chave_total = "total_lanche_emergencial"
    elif "lanche_4h" in campo:
        chave_total = "total_lanche_4h"
    elif "lanche" in campo:
        chave_total = "total_lanche"
    else:
        return False

    totais[chave_total] = totais.get(chave_total, 0) + valor
    return True


def _processar_lanches(dados):
    totais = {}
    campos_remover = []

    for campo, valor in dados.items():
        if valor is None:
            continue

        if _acumula_lanche(totais, campo, valor):
            campos_remover.append(campo)

    return totais, campos_remover


def _consolidar_lanches_alimentacao(resultado):
    if CHAVE_ALIMENTACAO_REGULAR not in resultado:
        return resultado

    resultado_copia = copy.deepcopy(resultado)

    dados = resultado_copia[CHAVE_ALIMENTACAO_REGULAR]

    totais, campos_remover = _processar_lanches(dados)

    for campo in campos_remover:
        dados.pop(campo, None)

    dados.update({k: v for k, v in totais.items() if v})

    return resultado_copia


def _consolidar_campos(resultado):
    CONSOLIDACOES_ALIMENTACAO = {
        "total_refeicao": [
            "refeicao",
            "2_refeicao_1_oferta",
        ],
        "total_sobremesa": [
            "sobremesa",
            "2_sobremesa_1_oferta",
        ],
    }

    if CHAVE_ALIMENTACAO_REGULAR not in resultado:
        return resultado

    resultado_copia = copy.deepcopy(resultado)

    dados = resultado_copia[CHAVE_ALIMENTACAO_REGULAR]
    for campo_total, campos_origem in CONSOLIDACOES_ALIMENTACAO.items():
        if campo_total not in dados:
            continue
        for campo in campos_origem:
            dados.pop(campo, None)

    return resultado_copia


def _executar_faixa_etaria(medicoes):
    resultado = {}
    faixas_etarias = {f.id: str(f) for f in FaixaEtaria.objects.all()}

    for medicao in medicoes:
        nome_periodo = obter_nome_periodo(medicao)

        _processa_periodo_regular_faixa(
            medicao, nome_periodo, resultado, faixas_etarias
        )
        _processa_dietas_faixa(medicao, resultado, faixas_etarias)

    return resultado


def _aplica_consolidacoes(bloco):
    resultado = copy.deepcopy(bloco)
    resultado = _consolidar_campos(resultado)
    resultado = _consolidar_lanches_alimentacao(resultado)

    if CHAVE_ALIMENTACAO_REGULAR in resultado:
        dados = resultado[CHAVE_ALIMENTACAO_REGULAR]
        resultado[CHAVE_ALIMENTACAO_REGULAR] = {
            chave if chave.startswith("total_") else f"total_{chave}": valor
            for chave, valor in dados.items()
        }

    return resultado


def _executar_tipo_alimentacao(medicoes):
    resultado = {}
    for medicao in medicoes:
        nome_periodo = obter_nome_periodo(medicao)

        _processa_periodo_tipo_alimentacao(medicao, resultado)
        _processa_total_pagamento_tipo_alimentacao(medicao, nome_periodo, resultado)
        _processa_dietas_tipo_alimentacao(medicao, nome_periodo, resultado)

    if set(resultado) == {"INFANTIL", "FUNDAMENTAL"}:
        for turma in TURMAS_EMEBS:
            resultado[turma] = _aplica_consolidacoes(resultado[turma])
    else:
        resultado = _aplica_consolidacoes(resultado)

    return resultado


def gerar_totais_consolidado(solicitacoes, tipo):
    medicoes = Medicao.objects.filter(
        solicitacao_medicao_inicial__in=solicitacoes
    ).select_related("periodo_escolar", "grupo")

    executa_faixa = tipo == "faixa_etaria"
    executa_tipo = tipo == "tipo_alimentacao"

    if not executa_faixa and not executa_tipo:
        executa_faixa = True
        executa_tipo = True

    if executa_faixa and executa_tipo:
        return {
            "TIPO": _executar_tipo_alimentacao(medicoes),
            "FAIXA": _executar_faixa_etaria(medicoes),
        }

    if executa_faixa:
        return _executar_faixa_etaria(medicoes)

    if executa_tipo:
        return _executar_tipo_alimentacao(medicoes)


def calcula_totais_consumo_por_grupo(
    lote, grupo_unidade_escolar, mes, ano, tipo_calculo=None
):
    solicitacoes = SolicitacaoMedicaoInicial.objects.filter(
        mes=str(mes),
        ano=str(ano),
        status="MEDICAO_APROVADA_PELA_CODAE",
        escola__lote=lote,
        escola__tipo_unidade__in=grupo_unidade_escolar.tipos_unidades.all(),
    )

    return gerar_totais_consolidado(solicitacoes, tipo_calculo)


def busca_dias_zerados(solicitacao: SolicitacaoMedicaoInicial) -> dict:
    """
    Retorna os dias em que todas as frequências estão zeradas
    para Alimentação e Dietas.

    Regras:
        EMEF:
            Um dia é zerado quando a soma da categoria é 0
            em todos os períodos escolares lançados.

        EMEBS:
            A verificação é feita separadamente para
            INFANTIL e FUNDAMENTAL.

            Uma modalidade é considerada zerada se:
                1. Existir lançamento para ela no dia.
                2. A soma for 0 em todos os períodos lançados.
    Args:
        solicitacao (SolicitacaoMedicaoInicial):  Instância da solicitação de medição inicial.

    Returns:
        dict:
        Estrutura varia conforme o tipo de escola.
        EMEF e outras unidades:
        {
            "alimentacoes": [dias_zerados],
            "dietas": {
                "Dieta A": [dias_zerados],
                "Dieta B": [dias_zerados],
            }
        }
        EMEBS:
        {
            "alimentacoes": {
                "INFANTIL": [dias_zerados],
                "FUNDAMENTAL": [dias_zerados],
            },
            "dietas": {
                "Dieta A": {
                    "INFANTIL": [dias_zerados],
                    "FUNDAMENTAL": [dias_zerados],
                }
            }
        }
    """
    escola_emebs = solicitacao.escola.eh_emebs
    escola_cemei = solicitacao.escola.eh_cemei
    todas_dietas = CategoriaMedicao.objects.filter(nome__icontains="DIETA")
    periodos_escolares = [
        (f"Infantil {periodo.nome}" if escola_cemei else periodo.nome).upper()
        for periodo in solicitacao.escola.periodos_escolares(ano=int(solicitacao.ano))
        if not escola_cemei
        or solicitacao.escola.quantidade_alunos_emei_por_periodo(periodo.nome) > 0
    ]
    alimentacoes = []
    dietas = {dieta.nome: [] for dieta in todas_dietas}
    mapa_dias = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    if escola_emebs:
        alimentacoes = {ValorMedicao.INFANTIL: [], ValorMedicao.FUNDAMENTAL: []}
        dietas = {
            dieta.nome: {ValorMedicao.INFANTIL: [], ValorMedicao.FUNDAMENTAL: []}
            for dieta in todas_dietas
        }
        mapa_dias = defaultdict(
            lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
        )
    resultado = {"alimentacoes": alimentacoes, "dietas": dietas}
    medicoes_regulares = (
        Medicao.objects.filter(
            solicitacao_medicao_inicial=solicitacao,
            periodo_escolar__isnull=False,
            grupo__isnull=True,
        )
        if not escola_cemei
        else Medicao.objects.filter(
            solicitacao_medicao_inicial=solicitacao,
            grupo__nome__icontains="infantil",
        )
    )
    medicoes_regulares = medicoes_regulares.exclude(
        grupo__nome__in=(
            GrupoMedicao.PROGRAMAS_E_PROJETOS,
            GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
        )
    ).prefetch_related("valores_medicao__categoria_medicao")
    periodos_lancados = [
        (
            medicao.periodo_escolar.nome
            if medicao.periodo_escolar
            else medicao.grupo.nome
        ).upper()
        for medicao in medicoes_regulares
    ]
    if len(periodos_lancados) < len(periodos_escolares):
        return resultado
    dietas_especiais_solicitadas = _verifica_dietas_consumidas(
        solicitacao, escola_emebs, escola_cemei
    )
    for medicao in medicoes_regulares:
        periodo = (
            medicao.periodo_escolar.nome
            if medicao.periodo_escolar
            else medicao.grupo.nome
        ).upper()
        if escola_emebs:
            _zerados_emebs(medicao, mapa_dias, periodo)
        else:
            _zerados_outras_escolas(medicao, mapa_dias, periodo)
    for dia, periodos in mapa_dias.items():
        _alimentacao_zerada(
            dia,
            periodos,
            periodos_lancados,
            resultado,
            periodos_escolares,
            eh_emebs=escola_emebs,
        )
        _dieta_zerada(
            dia,
            periodos,
            periodos_lancados,
            resultado,
            todas_dietas,
            dietas_especiais_solicitadas,
            eh_emebs=escola_emebs,
        )
    return resultado


def _zerados_outras_escolas(medicao: Medicao, mapa_dias: dict, periodo: str) -> None:
    """
    Acumula as frequências por dia, período e categoria (EMEF).
    Estrutura gerada:
        mapa_dias[dia][periodo][categoria] = soma

    Args:
        medicao (Medicao): Instância da medição processada.
        mapa_dias (dict): Estrutura acumuladora das somas por dia.
        periodo (str): Nome do período escolar (ex: MANHA, TARDE).
    """
    for valor in medicao.valores_medicao.filter(nome_campo="frequencia"):
        mapa_dias[valor.dia][periodo][valor.categoria_medicao.nome] += int(valor.valor)


def _zerados_emebs(medicao: Medicao, mapa_dias: dict, periodo: str) -> None:
    """
    Acumula as frequências por dia, período, categoria e modalidade (EMEBS).

    Estrutura gerada:
        mapa_dias[dia][periodo][categoria][modalidade] = soma

    Args:
        medicao (Medicao): Instância da medição processada.
        mapa_dias (dict): Estrutura acumuladora das somas por dia.
        periodo (str): Nome do período escolar.
    """
    for valor in medicao.valores_medicao.filter(
        nome_campo="frequencia", infantil_ou_fundamental=ValorMedicao.INFANTIL
    ):
        mapa_dias[valor.dia][periodo][valor.categoria_medicao.nome][
            ValorMedicao.INFANTIL
        ] += int(valor.valor)
    for valor in medicao.valores_medicao.filter(
        nome_campo="frequencia", infantil_ou_fundamental=ValorMedicao.FUNDAMENTAL
    ):
        mapa_dias[valor.dia][periodo][valor.categoria_medicao.nome][
            ValorMedicao.FUNDAMENTAL
        ] += int(valor.valor)


def _alimentacao_zerada(
    dia: str,
    periodos: dict,
    periodos_lancados: list[str],
    resultado: dict,
    periodos_escolares: list[str],
    eh_emebs: bool = False,
) -> None:
    """
    Verifica se a categoria CategoriaMedicao.ALIMENTACAO está zerada no dia.

    Args:
        dia (str):  Dia sendo analisado
        periodos (dict): Estrutura contendo os valores acumulados do dia.
        periodos_lancados (list[str]): Lista de nomes dos períodos escolares lançados na solicitação.
        resultado (dict): Estrutura de retorno a ser preenchida.
        eh_emebs (bool): Indica se a escola é do tipo EMEBS.
    """
    if eh_emebs:
        _alimentacao_zerada_emebs(
            dia, periodos, periodos_lancados, resultado, periodos_escolares
        )
    else:
        todos_periodos_zerados = True
        for periodo_escolar in periodos_escolares:
            periodo_existe = periodo_escolar in periodos_lancados
            esta_zerado = (
                periodos.get(periodo_escolar, {}).get(CategoriaMedicao.ALIMENTACAO, 1)
                == 0
            )
            if not (periodo_existe and esta_zerado):
                todos_periodos_zerados = False
                break
        if todos_periodos_zerados:
            resultado["alimentacoes"].append(dia)


def _dieta_zerada(
    dia: str,
    periodos: dict,
    periodos_lancados: list[str],
    resultado: dict,
    dietas: list[CategoriaMedicao],
    dietas_especiais_solicitadas: list[str],
    eh_emebs: bool = False,
) -> None:
    """
    Verifica se cada categoria de dieta está zerada no dia.

    Args:
         dia (str):  Dia sendo analisado
        periodos (dict): Estrutura contendo os valores acumulados do dia.
        periodos_lancados (list[str]): Lista de nomes dos períodos escolares lançados na solicitação.
        resultado (dict): Estrutura de retorno a ser preenchida.
        dietas (list[CategoriaMedicao]): Lista de objetos CategoriaMedicao cujo nome contém "DIETA"
        eh_emebs (bool): Indica se a escola é do tipo EMEBS.
    """
    if eh_emebs:
        _dieta_zerada_emebs(
            dia,
            periodos,
            periodos_lancados,
            resultado,
            dietas,
            dietas_especiais_solicitadas,
        )
    else:

        for dieta, periodos_escolares in dietas_especiais_solicitadas.items():
            zerado = True
            for periodo in periodos_escolares:
                esta_zerado = periodos.get(periodo, {}).get(dieta, 1) == 0
                if not esta_zerado:
                    zerado = False
                    break
            if zerado:
                resultado["dietas"][dieta].append(dia)


def _alimentacao_zerada_emebs(
    dia: str,
    periodos: dict,
    periodos_lancados: list[str],
    resultado: dict,
    periodos_escolares: list[str],
) -> None:
    """
    Verifica se CategoriaMedicao.ALIMENTACAO está zerada por modalidade no dia.

    Args:
        dia (str):  Dia sendo analisado
        periodos (dict): Estrutura contendo os valores acumulados do dia.
        periodos_lancados (list[str]): Lista de nomes dos períodos escolares lançados na solicitação.
        resultado (dict):  Estrutura de retorno a ser preenchida.
    """
    for tipo in (ValorMedicao.INFANTIL, ValorMedicao.FUNDAMENTAL):
        if _modalidade_zerada(
            CategoriaMedicao.ALIMENTACAO,
            tipo,
            periodos,
            periodos_lancados,
            periodos_escolares,
        ):
            resultado["alimentacoes"][tipo].append(dia)


def _dieta_zerada_emebs(
    dia: str,
    periodos: dict,
    periodos_lancados: list[str],
    resultado: dict,
    dietas: list[CategoriaMedicao],
    dietas_especiais_solicitadas,
) -> None:
    """
    Verifica se cada dieta está zerada por modalidade no dia.

    Args:
       dia (str):  Dia sendo analisado
        periodos (dict): Estrutura contendo os valores acumulados do dia.
        periodos_lancados (list[str]): Lista de nomes dos períodos escolares lançados na solicitação.
        resultado (dict):  Estrutura de retorno a ser preenchida.
        dietas (list[CategoriaMedicao]): Lista de objetos CategoriaMedicao cujo nome contém "DIETA"
    """
    for nome_dieta, periodos_escolares in dietas_especiais_solicitadas.items():
        for tipo in (ValorMedicao.INFANTIL, ValorMedicao.FUNDAMENTAL):
            zerado = True
            for periodo_escolar in periodos_escolares.get(tipo, {}):
                esta_zerado = (
                    periodos.get(periodo_escolar, {}).get(nome_dieta, {}).get(tipo, 1)
                    == 0
                )
                if not esta_zerado:
                    zerado = False
                    break
            if zerado:
                resultado["dietas"][nome_dieta][tipo].append(dia)


def _modalidade_zerada(
    nome_categoria: str,
    tipo: str,
    periodos: dict,
    periodos_lancados: list[str],
    periodos_escolares: list[str],
) -> bool:
    """
    Determina se uma categoria está zerada para uma modalidade.

    Args:
        nome_categoria (str): Nome da categoria (ex: CategoriaMedicao.ALIMENTACAO).
        tipo (str): Modalidade analisada (INFANTIL ou FUNDAMENTAL).
        periodos (dict): estrutura acumulada do dia.
        periodos_lancados (list[str]): Lista de períodos escolares lançados.

    Returns:
        bool: True se a categoria estiver zerada para a modalidade.
    """
    encontrou_modalidade = True
    for periodo_escolar in periodos_escolares:
        if periodo_escolar == "NOITE" and tipo == ValorMedicao.INFANTIL:
            continue
        periodo_existe = periodo_escolar in periodos_lancados
        esta_zerado = (
            periodos.get(periodo_escolar, {}).get(nome_categoria, {}).get(tipo, 1) == 0
        )
        if not (periodo_existe and esta_zerado):
            encontrou_modalidade = False
            break
    return encontrou_modalidade


def _verifica_dietas_consumidas(
    solicitacao: SolicitacaoMedicaoInicial, escola_emebs: bool, escola_cemei: bool
) -> Dict[str, Any]:
    """
    Verifica as dietas especiais consumidas para uma solicitação de medição inicial.

    Agrega dados de logs de dietas autorizadas, filtra por quantidade > 0,
    e organiza os períodos escolares por classificação de dieta.

    Para escolas EMEBS, agrupa adicionalmente por modalidade (INFANTIL/FUNDAMENTAL).

    Args:
        solicitacao: Instância da solicitação de medição inicial.
        escola_emebs: Indica se a escola é do tipo EMEBS.
        escola_cemei: Indica se a escola é do tipo CEMEI.

    Returns:
        Dicionário com as dietas e seus períodos escolares.
    """
    dados_agregados = (
        LogQuantidadeDietasAutorizadas.objects.filter(
            escola=solicitacao.escola,
            data__year=int(solicitacao.ano),
            data__month=int(solicitacao.mes),
            periodo_escolar__isnull=False,
        )
        .exclude(classificacao__nome__icontains=ClassificacaoDieta.TIPO_C)
        .values(
            "classificacao__nome",
            "periodo_escolar__nome",
            "infantil_ou_fundamental",
            "cei_ou_emei",
        )
        .annotate(total_quantidade=Sum("quantidade"))
        .filter(total_quantidade__gt=0)
    )

    resultado_intermediario = (
        defaultdict(lambda: defaultdict(set)) if escola_emebs else defaultdict(set)
    )
    dicionario_dieta = {
        ClassificacaoDieta.TIPO_A_ENTERAL: CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
        ClassificacaoDieta.TIPO_A_RESTRICAO_AMINOACIDOS: CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
        ClassificacaoDieta.TIPO_A: DIETA_ESPECIAL_TIPO_A,
        ClassificacaoDieta.TIPO_B: DIETA_ESPECIAL_TIPO_B,
    }

    for item in dados_agregados:
        classificacao = dicionario_dieta.get(item["classificacao__nome"])
        if (
            escola_cemei
            and item["periodo_escolar__nome"] == "INTEGRAL"
            and item["cei_ou_emei"] == TIPOS_UNIDADE_ESCOLAR.CEI.value
        ):
            continue

        periodo = (
            f"INFANTIL {item['periodo_escolar__nome']}"
            if escola_cemei
            else item["periodo_escolar__nome"]
        )
        infantil_fundamental = item["infantil_ou_fundamental"]

        if escola_emebs:
            resultado_intermediario[classificacao][infantil_fundamental].add(periodo)
        else:
            resultado_intermediario[classificacao].add(periodo)
    if escola_emebs:
        resultado_final = {
            classificacao: {
                tipo_ensino: sorted(list(periodos))
                for tipo_ensino, periodos in tipos_ensino.items()
            }
            for classificacao, tipos_ensino in resultado_intermediario.items()
        }
        return resultado_final
    else:
        return {
            chave: sorted(list(valores))
            for chave, valores in resultado_intermediario.items()
        }


def mapear_dados_existentes(queryset, uuid_field="uuid", chave_composta=None):
    """
    Mapeia instâncias existentes por UUID e por chave composta.

    Args:
        queryset (QuerySet): Query base com os objetos existentes.
        uuid_field (str): Nome do campo UUID no model.
        chave_composta (list[str] | None):
            Lista de campos usados para chave única composta.

    Returns:
        tuple:
            dict: {uuid: instance}
            dict: {(campo1, campo2, ...): instance}
    """

    por_uuid = {
        str(getattr(obj, uuid_field)): obj
        for obj in queryset
        if getattr(obj, uuid_field, None)
    }

    por_chave = {}

    if chave_composta:
        for obj in queryset:
            key = tuple(getattr(obj, campo) for campo in chave_composta)
            por_chave[key] = obj

    return por_uuid, por_chave


def obter_instancia_dados(
    item_data, existentes_por_uuid, existentes_por_chave, chave_composta
):
    """
    Resolve instância existente via UUID ou chave composta.

    Args:
        item_data (dict): Payload recebido.
        existentes_por_uuid (dict): Mapa UUID -> instance.
        existentes_por_chave (dict): Mapa chave composta -> instance.
        chave_composta (list[str]): Campos usados na chave.

    Returns:
        Model instance | None
    """

    uuid = item_data.get("uuid")

    if uuid and str(uuid) in existentes_por_uuid:
        return existentes_por_uuid[str(uuid)]

    key = tuple(item_data.get(campo) for campo in chave_composta)

    return existentes_por_chave.get(key)


def to_decimal_safe(valor):
    """
    Converte um valor para Decimal de forma segura.

    Trata valores nulos, strings vazias e formatação com vírgula,
    retornando Decimal("0") em caso de erro.

    Args:
        valor (Any): Valor a ser convertido (str, int, float, Decimal ou None).

    Returns:
        Decimal: Valor convertido para Decimal ou Decimal("0") em caso de falha.
    """
    try:
        if valor in [None, "", " "]:
            return Decimal("0")

        if isinstance(valor, str):
            valor = valor.strip()

            if "," in valor:
                valor = valor.replace(".", "")
                valor = valor.replace(",", ".")

        return Decimal(str(valor))

    except (InvalidOperation, ValueError):
        return Decimal("0")


def _formata_refeicao_emef(chave, dieta=False):
    """
    Formata o nome do campo de refeição para o padrão utilizado no grupo EMEF.

    Aplica regras específicas de prefixo para refeições e dietas enterais,
    padronizando o nome conforme esperado na tabela de parametrização.

    Args:
        chave (str): Nome original do campo de consumo.
        dieta (bool, optional): Indica se o campo refere-se a dieta especial.
            Default é False.

    Returns:
        str: Nome do campo formatado conforme padrão EMEF.
    """
    prefixo = "refeicao_-_"
    dieta_prefixo = "dieta_enteral_-_" if dieta else ""

    if chave == "refeicao_eja":
        return f"{prefixo}{dieta_prefixo}eja"

    grupo_emef = "ceu_emef,_ceu_gestao,_emef,_emefm"

    return f"{prefixo}{dieta_prefixo}{grupo_emef}"


def normalizar_nome_campo(nome_campo, grupo_nome="", dieta=False):
    """
    Normaliza o nome de um campo para comparação com a tabela de parametrização.

    Realiza:
    - Remoção de acentos
    - Substituição de espaços por underscore
    - Aplicação de regras específicas por grupo (ex: grupo 4 - EMEF)

    Args:
        nome_campo (str): Nome original do campo de consumo.
        grupo_nome (str): Nome do grupo da unidade escolar.
        dieta (bool, optional): Indica se o campo refere-se a dieta especial.
            Default é False.

    Returns:
        str: Nome normalizado e pronto para busca na tabela.
    """
    nome_campo = re.sub(r"\s+", "_", nome_campo)
    nome_campo = unidecode(nome_campo)

    grupo = unidecode(grupo_nome).lower()
    if grupo == "grupo 4" and nome_campo.startswith("refeicao"):
        return _formata_refeicao_emef(nome_campo, dieta)

    return nome_campo


def processa_reabrir_lancamentos(
    relatorio_financeiro, unidades_educacionais, solicitacoes_periodo, usuario
):
    """Reabre os lançamentos de um relatório financeiro.

    Filtra as solicitações do período de acordo com os tipos de unidade
    educacional associados ao relatório financeiro e, quando informado,
    também pelas unidades educacionais selecionadas. Em seguida, altera
    o status das solicitações e de suas medições para
    ``MEDICAO_APROVADA_PELA_DRE``, registrando o log de transição
    correspondente.

    Caso todas as solicitações do relatório tenham sido processadas,
    o relatório financeiro é excluído.

    Args:
        relatorio_financeiro: Relatório financeiro que terá os lançamentos
            reabertos. Deve possuir um grupo de unidade escolar associado,
            contendo os tipos de unidades educacionais considerados no
            processamento.
        unidades_educacionais: Lista de UUIDs das unidades educacionais
            que devem ser consideradas no processamento. Quando vazia ou
            não informada, todas as unidades compatíveis com o relatório
            financeiro são processadas.
        solicitacoes_periodo: Coleção de solicitações de medição pertencentes
            ao período do relatório financeiro. Apenas solicitações cuja
            unidade educacional seja compatível com os tipos de unidade do
            relatório são consideradas.
        usuario: Usuário responsável pela reabertura dos lançamentos. É
            utilizado para registrar os logs de transição de status.

    Raises:
        Exception: Qualquer exceção ocorrida durante a atualização das
            solicitações ou medições faz com que a transação seja revertida.

    """
    tipos_unidades = set(
        relatorio_financeiro.grupo_unidade_escolar.tipos_unidades.values_list(
            "uuid", flat=True
        )
    )

    solicitacoes_grupo = [
        solicitacao
        for solicitacao in solicitacoes_periodo
        if solicitacao.escola.tipo_unidade.uuid in tipos_unidades
    ]

    total_solicitacoes_relatorio = len(solicitacoes_grupo)

    if unidades_educacionais:
        solicitacoes = [
            solicitacao
            for solicitacao in solicitacoes_grupo
            if str(solicitacao.escola.uuid) in unidades_educacionais
        ]
    else:
        solicitacoes = solicitacoes_grupo

    total_solicitacoes = len(solicitacoes)

    with transaction.atomic():
        relatorio_financeiro.status = "RELATORIO_FINANCEIRO_GERADO"
        relatorio_financeiro.save()

        for solicitacao in solicitacoes:
            solicitacao.status = (
                SolicitacaoMedicaoInicial.workflow_class.MEDICAO_APROVADA_PELA_DRE
            )
            solicitacao.salvar_log_transicao(
                status_evento=(LogSolicitacoesUsuario.MEDICAO_CODAE_REABRIU_LANCAMENTO),
                usuario=usuario,
            )
            solicitacao.save()

            for medicao in solicitacao.medicoes.all():
                medicao.status = (
                    SolicitacaoMedicaoInicial.workflow_class.MEDICAO_APROVADA_PELA_DRE
                )
                medicao.salvar_log_transicao(
                    status_evento=(
                        LogSolicitacoesUsuario.MEDICAO_CODAE_REABRIU_LANCAMENTO
                    ),
                    usuario=usuario,
                )
                medicao.save()

        if total_solicitacoes == total_solicitacoes_relatorio:
            relatorio_financeiro.delete()
