import calendar
import datetime
import unicodedata
from typing import Dict, List, Optional, Set, Tuple

from django.db.models import Q, QuerySet
from workalendar.america import BrazilSaoPauloCity

from src.dados_comuns.constants import (
    TIPOS_ALIMENTACAO,
    TIPOS_UNIDADE_ESCOLAR,
    StringsValidationErrors,
)
from src.dados_comuns.data_simulada import obter_data_atual
from src.dados_comuns.utils import filtrar_dias_letivos, get_ultimo_dia_mes
from src.dieta_especial.logs_models.models import (
    LogQuantidadeDietasAutorizadas,
    LogQuantidadeDietasAutorizadasCEI,
)
from src.escola_aberta.services import obter_unidade_escola_aberta_por_mes_ano
from src.medicao_inicial.models import GrupoMedicao

from ..cardapio.base.models import (
    VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar,
)
from ..core.models import (
    DiaCalendario,
    DiaSuspensaoAtividades,
    Escola,
    FaixaEtaria,
    LogAlunosMatriculadosFaixaEtariaDia,
    LogAlunosMatriculadosPeriodoEscola,
    PeriodoEscolar,
)
from ..dieta_especial.solicitacao_dieta_especial.models import ClassificacaoDieta
from ..inclusao_alimentacao.models import (
    GrupoInclusaoAlimentacaoNormal,
    InclusaoAlimentacaoNormal,
    InclusaoDeAlimentacaoCEMEI,
    MotivoInclusaoNormal,
    QuantidadeDeAlunosEMEIInclusaoDeAlimentacaoCEMEI,
)
from ..kit_lanche.models import (
    SolicitacaoKitLancheCEIAvulsa,
    SolicitacaoKitLancheCEMEI,
    SolicitacaoKitLancheUnificada,
)
from ..paineis_consolidados.models import SolicitacoesEscola
from .api.constants import ALIMENTACOES_LANCAMENTOS_ESPECIAIS
from .models import (
    CategoriaMedicao,
    Medicao,
    PermissaoLancamentoEspecial,
    SolicitacaoMedicaoInicial,
    ValorMedicao,
)
from .recreio_nas_ferias.models import RecreioNasFeriasUnidadeParticipante
from .services.periodo_medicao import (
    data_no_periodo,
    filtrar_dias_no_periodo,
    filtro_data_no_periodo,
)
from .utils import (
    agrupa_permissoes_especiais_por_dia,
    get_linhas_da_tabela,
    get_lista_dias_inclusoes_escola_sem_alunos_regulares,
    get_periodos_escolares_comuns_com_inclusoes_normais,
    incluir_lanche,
)

calendario = BrazilSaoPauloCity()


def get_lista_dias_letivos(solicitacao, escola, periodo_escolar=None):
    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)
    dias_letivos = DiaCalendario.objects.filter(
        data__month=mes,
        data__year=ano,
        escola=escola,
        dia_letivo=True,
        periodo_escolar=(
            periodo_escolar
            if periodo_escolar and periodo_escolar.nome == "NOITE"
            else None
        ),
    )
    dias_letivos = list(set(dias_letivos.values_list("data__day", flat=True)))
    dias_letivos_uteis = filtrar_dias_letivos(dias_letivos, mes, ano)
    dias_com_log = set(
        LogAlunosMatriculadosPeriodoEscola.objects.filter(
            escola=escola,
            criado_em__year=ano,
            criado_em__month=mes,
            tipo_turma="REGULAR",
            quantidade_alunos__gt=0,
            periodo_escolar=periodo_escolar,
        ).values_list("criado_em__day", flat=True)
    )
    dias_letivos_uteis = [dia for dia in dias_letivos_uteis if dia in dias_com_log]
    dias_suspensos = get_dias_com_suspensao(solicitacao)
    dias_letivos_uteis = [
        dia for dia in dias_letivos_uteis if f"{dia:02d}" not in dias_suspensos
    ]
    dias_letivos_uteis = filtrar_dias_anteriores_dezembro(
        solicitacao, dias_letivos_uteis
    )
    dias_letivos_uteis = filtrar_dias_no_periodo(solicitacao, dias_letivos_uteis)
    return [
        str(dia) if not len(str(dia)) == 1 else ("0" + str(dia))
        for dia in dias_letivos_uteis
    ]


def get_dias_com_suspensao(solicitacao: SolicitacaoMedicaoInicial) -> list[str]:
    """Retorna os dias (formato ``DD``) do mês/ano da solicitação com suspensão
    de atividades para a escola (mesmo ``tipo_unidade`` e ``edital``).

    Esses dias devem ser desconsiderados dos dias letivos na finalização da
    medição inicial, pois o frontend os bloqueia para lançamento.
    """
    if not solicitacao:
        return []
    escola = solicitacao.escola
    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)
    dias = list(
        DiaSuspensaoAtividades.objects.filter(
            data__month=mes,
            data__year=ano,
            tipo_unidade=escola.tipo_unidade,
            edital__uuid__in=escola.editais,
        ).values_list("data__day", flat=True)
    )
    return [f"{dia:02d}" for dia in dias]


def erros_unicos(lista_erros):
    return list(map(dict, set(tuple(sorted(erro.items())) for erro in lista_erros)))


def finalizando_em_dezembro(solicitacao):
    return int(solicitacao.mes) == 12


def filtrar_dias_anteriores_dezembro(solicitacao, dias):
    """Em dezembro, considera somente os dias anteriores a hoje."""
    if not finalizando_em_dezembro(solicitacao):
        return dias

    hoje = obter_data_atual()
    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)

    return [dia for dia in dias if datetime.date(ano, mes, int(dia)) < hoje]


def filtrar_inclusoes_anteriores_dezembro(solicitacao, inclusoes):
    if not finalizando_em_dezembro(solicitacao):
        return inclusoes

    hoje = obter_data_atual()
    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)

    return [
        inclusao
        for inclusao in inclusoes
        if datetime.date(ano, mes, int(inclusao["dia"])) < hoje
    ]


def filtrar_queryset_anteriores_dezembro(solicitacao, queryset, campo="data"):
    if not finalizando_em_dezembro(solicitacao):
        return queryset

    return queryset.filter(**{f"{campo}__lt": obter_data_atual()})


def get_quantidade_dias_para_validacao(solicitacao):
    """Quantidade de dias do mês considerada na validação da finalização."""
    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)
    quantidade = calendar.monthrange(ano, mes)[1]

    if not finalizando_em_dezembro(solicitacao):
        return quantidade

    hoje = obter_data_atual()
    if (ano, mes) == (hoje.year, hoje.month):
        return max(hoje.day - 1, 0)
    if (ano, mes) > (hoje.year, hoje.month):
        return 0
    return quantidade


def get_ultimo_dia_para_validacao(solicitacao):
    """Último dia considerado na validação (d-1 em dezembro)."""
    primeiro_dia = datetime.date(int(solicitacao.ano), int(solicitacao.mes), 1)
    ultimo_dia = get_ultimo_dia_mes(primeiro_dia)

    if finalizando_em_dezembro(solicitacao):
        ultimo_dia = min(ultimo_dia, obter_data_atual() - datetime.timedelta(days=1))

    return ultimo_dia


CATEGORIA_ALIMENTACOES = "alimentações"

EXCLUIR_MEDICOES = [
    "ETEC",
    GrupoMedicao.PROGRAMAS_E_PROJETOS,
    GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
]


def _dias_letivos_uteis_da_medicao(escola, medicao, mes, ano):
    if medicao.periodo_escolar and medicao.periodo_escolar.nome == "NOITE":
        filtro_periodo = {"periodo_escolar": medicao.periodo_escolar}
    else:
        filtro_periodo = {"periodo_escolar__isnull": True}
    dias = DiaCalendario.objects.filter(
        escola=escola,
        data__month=mes,
        data__year=ano,
        dia_letivo=True,
        **filtro_periodo,
    ).values_list("data__day", flat=True)
    return filtrar_dias_letivos(list(set(dias)), mes, ano)


def validate_ultimo_dia_mes_letivo(
    instance: SolicitacaoMedicaoInicial, lista_erros: list
) -> list:
    if finalizando_em_dezembro(instance) or not instance.escola.possui_alunos_regulares:
        return lista_erros

    mes = int(instance.mes)
    ano = int(instance.ano)

    medicoes = instance.medicoes.exclude(grupo__nome__in=EXCLUIR_MEDICOES)
    if instance.escola.eh_emef_emei_cieja:
        periodos_regulares = instance.escola.periodos_escolares(
            ano=ano,
            mes=mes,
        )
        medicoes = medicoes.filter(periodo_escolar__in=periodos_regulares)

    for medicao in medicoes:
        dias_letivos_uteis = filtrar_dias_no_periodo(
            instance,
            _dias_letivos_uteis_da_medicao(instance.escola, medicao, mes, ano),
        )
        if not dias_letivos_uteis:
            continue
        ultimo_dia_letivo = max(dias_letivos_uteis)
        dia_str = f"{ultimo_dia_letivo:02d}"
        tem_valor = (
            medicao.valores_medicao.filter(dia=dia_str, nome_campo="matriculados")
            .exclude(valor=None)
            .exists()
        )
        if not tem_valor:
            lista_erros.append(
                {
                    "periodo_escolar": medicao.nome_periodo_grupo,
                    "erro": f"O último dia letivo da unidade ({dia_str}/{mes:02d}) não foi preenchido.",
                }
            )

    return erros_unicos(lista_erros)


def buscar_valores_lancamento_alimentacoes(
    linhas_da_tabela,
    solicitacao,
    periodo_escolar,
    dias_letivos,
    categoria_medicao,
    lista_erros,
):
    periodo_com_erro = False
    for nome_campo in linhas_da_tabela:
        valores_da_medicao = (
            ValorMedicao.objects.filter(
                medicao__solicitacao_medicao_inicial=solicitacao,
                nome_campo=nome_campo,
                medicao__periodo_escolar=periodo_escolar,
                dia__in=dias_letivos,
                categoria_medicao=categoria_medicao,
            )
            .exclude(valor=None)
            .values_list("dia", flat=True)
        )

        permissoes_especiais = get_permissoes_especiais_da_solicitacao(
            solicitacao, solicitacao.escola, periodo_escolar
        )
        permissoes_especiais_agrupadas_por_dia = agrupa_permissoes_especiais_por_dia(
            permissoes_especiais, solicitacao.mes, solicitacao.ano
        )
        valores_da_medicao = list(set(valores_da_medicao))
        if len(valores_da_medicao) != len(dias_letivos):
            diferenca = list(set(dias_letivos) - set(valores_da_medicao))
            for dia_sem_preenchimento in diferenca:
                if (
                    nome_campo in ALIMENTACOES_LANCAMENTOS_ESPECIAIS
                    and not permissoes_especiais_agrupadas_por_dia.get(
                        dia_sem_preenchimento
                    )
                ):
                    continue
                valor_observacao = ValorMedicao.objects.filter(
                    medicao__solicitacao_medicao_inicial=solicitacao,
                    nome_campo="observacao",
                    medicao__periodo_escolar=periodo_escolar,
                    dia=dia_sem_preenchimento,
                    categoria_medicao=categoria_medicao,
                ).exclude(valor=None)
                periodo_com_erro = checa_valor_observacao(
                    valor_observacao, periodo_com_erro
                )
    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": periodo_escolar.nome,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def buscar_valores_lancamento_alimentacoes_emei_cemei(
    lista_erros,
    dias_letivos,
    categoria_medicao,
    medicao,
    alimentacoes_vinculadas,
    permissoes_especiais,
    mes,
    ano,
):
    periodo_com_erro = False
    dias_letivos = [str(x).rjust(2, "0") for x in dias_letivos]
    permissoes_especiais_agrupadas_por_dia = agrupa_permissoes_especiais_por_dia(
        permissoes_especiais, mes, ano
    )
    for dia in dias_letivos:
        permissao_do_dia = permissoes_especiais_agrupadas_por_dia.get(dia)
        alimentacoes_permitidas_no_dia = (
            permissao_do_dia["alimentacoes"] if permissao_do_dia else []
        )
        alimentacoes = alimentacoes_vinculadas + alimentacoes_permitidas_no_dia
        linhas_da_tabela = get_linhas_da_tabela(alimentacoes)
        for nome_campo in linhas_da_tabela:
            valor_da_medicao = ValorMedicao.objects.filter(
                medicao=medicao,
                nome_campo=nome_campo,
                dia=dia,
                categoria_medicao=categoria_medicao,
            ).exclude(valor=None)
            if not valor_da_medicao.exists():
                valor_observacao = ValorMedicao.objects.filter(
                    medicao=medicao,
                    nome_campo="observacao",
                    dia=dia,
                    categoria_medicao=categoria_medicao,
                ).exclude(valor=None)
                if not valor_observacao.exists():
                    periodo_com_erro = True
    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": medicao.nome_periodo_grupo,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def validate_lancamento_alimentacoes_medicao(solicitacao, lista_erros):
    escola = solicitacao.escola
    tipo_unidade = escola.tipo_unidade
    categoria_medicao = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    for periodo_escolar in escola.periodos_escolares(
        ano=solicitacao.ano, mes=solicitacao.mes
    ):
        dias_letivos_geral = obter_periodos_corretos(
            solicitacao, escola, periodo_escolar
        )
        dias_letivos = (
            dias_letivos_geral["noite"]
            if periodo_escolar.nome == "NOITE"
            else dias_letivos_geral["default"]
        )
        alimentacoes_permitidas = get_alimentacoes_permitidas(
            solicitacao, escola, periodo_escolar
        )
        vinculo = (
            VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.get(
                tipo_unidade_escolar=tipo_unidade, periodo_escolar=periodo_escolar
            )
        )
        alimentacoes_vinculadas = vinculo.tipos_alimentacao.exclude(
            nome=TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
        )
        alimentacoes_vinculadas = list(
            set(alimentacoes_vinculadas.values_list("nome", flat=True))
        )
        alimentacoes = alimentacoes_vinculadas + alimentacoes_permitidas
        linhas_da_tabela = get_linhas_da_tabela(alimentacoes)
        lista_erros = buscar_valores_lancamento_alimentacoes(
            linhas_da_tabela,
            solicitacao,
            periodo_escolar,
            dias_letivos,
            categoria_medicao,
            lista_erros,
        )
    return erros_unicos(lista_erros)


def validate_lancamento_alimentacoes_medicao_emei_cemei(
    solicitacao, lista_erros, escola, categoria_medicao, dias_letivos, medicao
):
    for periodo_escolar in escola.periodos_escolares(
        ano=solicitacao.ano, mes=solicitacao.mes
    ):
        if periodo_escolar.nome.upper() in medicao.nome_periodo_grupo.upper():
            permissoes_especiais = get_permissoes_especiais_da_solicitacao(
                solicitacao, escola, periodo_escolar
            )
            vinculo = (
                VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.get(
                    tipo_unidade_escolar__iniciais=TIPOS_UNIDADE_ESCOLAR.EMEI.value,
                    periodo_escolar=periodo_escolar,
                )
            )
            alimentacoes_vinculadas = vinculo.tipos_alimentacao.exclude(
                nome=TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
            )
            alimentacoes_vinculadas = list(
                set(alimentacoes_vinculadas.values_list("nome", flat=True))
            )
            lista_erros = buscar_valores_lancamento_alimentacoes_emei_cemei(
                lista_erros,
                dias_letivos,
                categoria_medicao,
                medicao,
                alimentacoes_vinculadas,
                permissoes_especiais,
                solicitacao.mes,
                solicitacao.ano,
            )
    return erros_unicos(lista_erros)


def lista_erros_com_periodo(lista_erros, medicao, tipo_erro):
    periodo = (
        medicao.periodo_escolar.nome if medicao.periodo_escolar else medicao.grupo.nome
    )
    return next(
        (
            erro
            for erro in lista_erros
            if erro["periodo_escolar"] == periodo and tipo_erro in erro["erro"]
        ),
        None,
    )


def get_quantidade_dietas_autorizadas(medicao, ano, mes, dia, faixa_etaria):
    escola = medicao.solicitacao_medicao_inicial.escola
    periodo = medicao.periodo_escolar
    quantidade_dietas_autorizadas = sum(
        LogQuantidadeDietasAutorizadasCEI.objects.filter(
            escola=escola,
            data__month=mes,
            data__year=ano,
            data__day=dia,
            periodo_escolar=periodo,
            faixa_etaria=faixa_etaria,
        )
        .exclude(classificacao__nome__icontains=ClassificacaoDieta.TIPO_C)
        .values_list("quantidade", flat=True)
    )
    return quantidade_dietas_autorizadas


def validate_lancamento_alimentacoes_medicao_cei_faixas_etarias(
    faixas_etarias,
    lista_erros,
    medicao,
    logs_,
    ano,
    mes,
    dia,
    categoria,
    periodo_com_erro,
    valores_medicao_,
):
    DATA_INDEX = 0
    PERIODO_ESCOLAR_ID_INDEX = 1
    FAIXA_ETARIA_ID_INDEX = 2
    QUANTIDADE_INDEX = 3

    NOME_CAMPO_INDEX = 0
    CATEGORIA_MEDICAO_ID_INDEX = 1
    DIA_ID = 3

    for faixa_etaria in faixas_etarias:
        if lista_erros_com_periodo(lista_erros, medicao, CATEGORIA_ALIMENTACOES):
            continue
        log = next(
            (
                log_
                for log_ in logs_
                if (
                    log_[DATA_INDEX] == datetime.date(int(ano), int(mes), int(dia))
                    and log_[PERIODO_ESCOLAR_ID_INDEX] == medicao.periodo_escolar.id
                    and log_[FAIXA_ETARIA_ID_INDEX] == faixa_etaria.id
                )
            ),
            None,
        )
        quantidade = log[QUANTIDADE_INDEX] if log else 0
        quantidade_dietas_autorizadas = get_quantidade_dietas_autorizadas(
            medicao, ano, mes, dia, faixa_etaria
        )
        if quantidade == 0 or (quantidade - quantidade_dietas_autorizadas <= 0):
            continue
        valor_medicao = next(
            (
                valor_medicao_
                for valor_medicao_ in valores_medicao_
                if (
                    valor_medicao_[NOME_CAMPO_INDEX] == "frequencia"
                    and valor_medicao_[CATEGORIA_MEDICAO_ID_INDEX] == categoria.id
                    and valor_medicao_[FAIXA_ETARIA_ID_INDEX] == faixa_etaria.id
                    and valor_medicao_[DIA_ID] == f"{dia:02d}"
                )
            ),
            None,
        )
        if not valor_medicao:
            periodo_com_erro = True
    return periodo_com_erro


def validate_lancamento_alimentacoes_medicao_cei_cemei_faixas_etarias(
    faixas_etarias,
    lista_erros,
    medicao,
    logs_,
    ano,
    mes,
    dia,
    categoria,
    periodo_com_erro,
    valores_medicao_,
    inclusoes_,
):
    DATA_INDEX = 0
    PERIODO_ESCOLAR_ID_INDEX = 1
    FAIXA_ETARIA_ID_INDEX = 2
    QUANTIDADE_INDEX = 3

    NOME_CAMPO_INDEX = 0
    CATEGORIA_MEDICAO_ID_INDEX = 1
    DIA_ID = 3

    for faixa_etaria in faixas_etarias:
        if lista_erros_com_periodo(lista_erros, medicao, CATEGORIA_ALIMENTACOES):
            continue
        log = next(
            (
                log_
                for log_ in logs_
                if (
                    log_[DATA_INDEX] == datetime.date(int(ano), int(mes), int(dia))
                    and log_[PERIODO_ESCOLAR_ID_INDEX] == medicao.periodo_escolar.id
                    and log_[FAIXA_ETARIA_ID_INDEX] == faixa_etaria.id
                )
            ),
            None,
        )
        quantidade = log[QUANTIDADE_INDEX] if log else 0
        quantidade_dietas_autorizadas = get_quantidade_dietas_autorizadas(
            medicao, ano, mes, dia, faixa_etaria
        )
        if quantidade == 0 or (quantidade - quantidade_dietas_autorizadas <= 0):
            continue
        valor_medicao = next(
            (
                valor_medicao_
                for valor_medicao_ in valores_medicao_
                if (
                    valor_medicao_[NOME_CAMPO_INDEX] == "frequencia"
                    and valor_medicao_[CATEGORIA_MEDICAO_ID_INDEX] == categoria.id
                    and valor_medicao_[FAIXA_ETARIA_ID_INDEX] == faixa_etaria.id
                    and valor_medicao_[DIA_ID] == f"{dia:02d}"
                )
            ),
            None,
        )
        tem_inclusao_para_a_faixa_etaria = inclusoes_.filter(
            quantidade_alunos_cei_da_inclusao_cemei__faixa_etaria=faixa_etaria
        ).exists()
        if tem_inclusao_para_a_faixa_etaria and not valor_medicao:
            periodo_com_erro = True
    return periodo_com_erro


def build_nomes_campos_dietas_emef(escola, categoria, medicao):
    tipos_alimentacao = list(
        VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.filter(
            tipo_unidade_escolar=escola.tipo_unidade,
            periodo_escolar=medicao.periodo_escolar,
        )
        .values_list("tipos_alimentacao__nome", flat=True)
        .distinct()
    )

    nomes_campos = ["frequencia"]
    if TIPOS_ALIMENTACAO.LANCHE.value in tipos_alimentacao:
        nomes_campos.append("lanche")
    if TIPOS_ALIMENTACAO.LANCHE_4H.value in tipos_alimentacao:
        nomes_campos.append("lanche_4h")
    if (
        TIPOS_ALIMENTACAO.REFEICAO.value in tipos_alimentacao
        and "ENTERAL" in categoria.nome
    ):
        nomes_campos.append("refeicao")
    return nomes_campos


def build_nomes_campos_inclusoes_dietas_emef(escola, categoria, inclusoes, medicao):
    tipos_alimentacao = list(
        VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.filter(
            tipo_unidade_escolar=escola.tipo_unidade,
            periodo_escolar__in=escola.periodos_escolares(
                ano=medicao.solicitacao_medicao_inicial.ano,
                mes=medicao.solicitacao_medicao_inicial.mes,
            ),
        )
        .values_list("tipos_alimentacao__nome", flat=True)
        .distinct()
    )

    nomes_campos = ["frequencia"]
    if (
        TIPOS_ALIMENTACAO.LANCHE.value in tipos_alimentacao
        and inclusoes.filter(
            quantidades_por_periodo__periodo_escolar=medicao.periodo_escolar,
            quantidades_por_periodo__tipos_alimentacao__nome=TIPOS_ALIMENTACAO.LANCHE.value,
        ).exists()
    ):
        nomes_campos.append("lanche")
    if (
        TIPOS_ALIMENTACAO.LANCHE_4H.value in tipos_alimentacao
        and inclusoes.filter(
            quantidades_por_periodo__periodo_escolar=medicao.periodo_escolar,
            quantidades_por_periodo__tipos_alimentacao__nome=TIPOS_ALIMENTACAO.LANCHE_4H.value,
        ).exists()
    ):
        nomes_campos.append("lanche_4h")
    if (
        TIPOS_ALIMENTACAO.REFEICAO.value in tipos_alimentacao
        and "ENTERAL" in categoria.nome
        and inclusoes.filter(
            quantidades_por_periodo__periodo_escolar=medicao.periodo_escolar,
            quantidades_por_periodo__tipos_alimentacao__nome=TIPOS_ALIMENTACAO.REFEICAO.value,
        ).exists()
    ):
        nomes_campos.append("refeicao")
    return nomes_campos


def build_nomes_campos_dietas_emei_cemei(medicao, categoria, inclusoes=None):
    tipos_alimentacao = (
        VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.filter(
            tipo_unidade_escolar__iniciais=TIPOS_UNIDADE_ESCOLAR.EMEI.value,
            periodo_escolar__nome__in=medicao.nome_periodo_grupo.upper().split(),
        ).values_list("tipos_alimentacao__nome", flat=True)
    )
    if inclusoes is not None:
        alimentacoes_inclusao = (
            QuantidadeDeAlunosEMEIInclusaoDeAlimentacaoCEMEI.objects.filter(
                inclusao_alimentacao_cemei__in=inclusoes,
                periodo_escolar__nome__in=medicao.nome_periodo_grupo.upper().split(),
            ).values_list("tipos_alimentacao__nome", flat=True)
        )
        tipos_alimentacao = set(tipos_alimentacao).intersection(alimentacoes_inclusao)
    nomes_campos = ["frequencia"]
    if TIPOS_ALIMENTACAO.LANCHE.value in tipos_alimentacao:
        nomes_campos.append("lanche")
    if TIPOS_ALIMENTACAO.LANCHE_4H.value in tipos_alimentacao:
        nomes_campos.append("lanche_4h")
    if (
        TIPOS_ALIMENTACAO.REFEICAO.value in tipos_alimentacao
        and "ENTERAL" in categoria.nome
    ):
        nomes_campos.append("refeicao")
    return nomes_campos


def get_nomes_campos_emef_emebs_dietas(inclusoes, escola, categoria, medicao):
    if inclusoes:
        return build_nomes_campos_inclusoes_dietas_emef(
            escola, categoria, inclusoes, medicao
        )
    else:
        return build_nomes_campos_dietas_emef(escola, categoria, medicao)


def _log_dieta_corresponde(
    log_, data, periodo_escolar_id, classificacao_id, tipo_aluno, idx
):
    if periodo_escolar_id is None:
        return False
    if log_[idx["data"]] != data:
        return False
    if log_[idx["periodo"]] != periodo_escolar_id:
        return False
    if log_[idx["classificacao"]] != classificacao_id:
        return False
    return log_[idx["infantil"]] == tipo_aluno


def _valor_medicao_corresponde(
    valor_medicao_, nome_campo, categoria_id, dia_str, tipo_aluno, idx
):
    return (
        valor_medicao_[idx["nome_campo"]] == nome_campo
        and valor_medicao_[idx["categoria"]] == categoria_id
        and valor_medicao_[idx["dia"]] == dia_str
        and valor_medicao_[idx["infantil"]] == tipo_aluno
    )


def _soma_quantidade_dietas(
    logs_, data, periodo_escolar_id, classificacoes, tipo_aluno, idx
):
    quantidade = 0
    for classificacao in classificacoes:
        log = next(
            (
                log_
                for log_ in logs_
                if _log_dieta_corresponde(
                    log_, data, periodo_escolar_id, classificacao.id, tipo_aluno, idx
                )
            ),
            None,
        )
        if log:
            quantidade += log[idx["quantidade"]]
    return quantidade


def _busca_valor_medicao(
    valores_medicao_, nome_campo, categoria_id, dia_str, tipo_aluno, idx
):
    return next(
        (
            valor_medicao_
            for valor_medicao_ in valores_medicao_
            if _valor_medicao_corresponde(
                valor_medicao_, nome_campo, categoria_id, dia_str, tipo_aluno, idx
            )
        ),
        None,
    )


def _buscar_tipos_alunos_dietas(escola, ano, mes, medicao):
    tipos_alunos = (
        LogQuantidadeDietasAutorizadas.objects.filter(
            escola=escola,
            data__year=ano,
            data__month=mes,
            periodo_escolar=medicao.periodo_escolar,
        )
        .exclude(Q(quantidade=0) | Q(infantil_ou_fundamental="N/A"))
        .values_list("infantil_ou_fundamental", flat=True)
    )
    return list(set(tipos_alunos))


def _valida_campos_tipo_aluno(
    tipo_aluno,
    nomes_campos,
    lista_erros,
    medicao,
    logs_,
    data,
    periodo_escolar_id,
    classificacoes,
    valores_medicao_,
    categoria,
    dia,
    idx_log,
    idx_valor,
    periodo_com_erro,
):
    for nome_campo in nomes_campos:
        if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
            continue
        quantidade = _soma_quantidade_dietas(
            logs_, data, periodo_escolar_id, classificacoes, tipo_aluno, idx_log
        )
        if quantidade == 0:
            continue
        valor_medicao = _busca_valor_medicao(
            valores_medicao_,
            nome_campo,
            categoria.id,
            f"{dia:02d}",
            tipo_aluno,
            idx_valor,
        )
        periodo_com_erro = checa_valor_medicao(valor_medicao, periodo_com_erro)
    return periodo_com_erro


def validate_lancamento_alimentacoes_inclusoes_emebs_dietas(
    nomes_campos,
    lista_erros,
    medicao,
    logs_,
    ano,
    mes,
    dia,
    categoria,
    classificacoes,
    valores_medicao_,
    escola,
    periodo_com_erro,
):
    idx_log = {
        "data": 0,
        "periodo": 1,
        "quantidade": 2,
        "classificacao": 3,
        "infantil": 4,
    }
    idx_valor = {"nome_campo": 0, "categoria": 1, "dia": 2, "infantil": 3}
    data = datetime.date(int(ano), int(mes), int(dia))
    periodo_escolar_id = medicao.periodo_escolar.id if medicao.periodo_escolar else None

    tipos_alunos = _buscar_tipos_alunos_dietas(escola, ano, mes, medicao)

    for tipo_aluno in tipos_alunos:
        periodo_com_erro = _valida_campos_tipo_aluno(
            tipo_aluno,
            nomes_campos,
            lista_erros,
            medicao,
            logs_,
            data,
            periodo_escolar_id,
            classificacoes,
            valores_medicao_,
            categoria,
            dia,
            idx_log,
            idx_valor,
            periodo_com_erro,
        )
    return periodo_com_erro


def _log_dieta_corresponde_sem_tipo(
    log_, data, periodo_escolar_id, classificacao_id, idx
):
    if periodo_escolar_id is None:
        return False
    if log_[idx["data"]] != data:
        return False
    if log_[idx["periodo"]] != periodo_escolar_id:
        return False
    return log_[idx["classificacao"]] == classificacao_id


def _valor_medicao_corresponde_sem_tipo(
    valor_medicao_, nome_campo, categoria_id, dia_str, idx
):
    return (
        valor_medicao_[idx["nome_campo"]] == nome_campo
        and valor_medicao_[idx["categoria"]] == categoria_id
        and valor_medicao_[idx["dia"]] == dia_str
    )


def _soma_quantidade_dietas_sem_tipo(
    logs_, data, periodo_escolar_id, classificacoes, idx
):
    quantidade = 0
    for classificacao in classificacoes:
        log = next(
            (
                log_
                for log_ in logs_
                if _log_dieta_corresponde_sem_tipo(
                    log_, data, periodo_escolar_id, classificacao.id, idx
                )
            ),
            None,
        )
        if log:
            quantidade += log[idx["quantidade"]]
    return quantidade


def _busca_valor_medicao_sem_tipo(
    valores_medicao_, nome_campo, categoria_id, dia_str, idx
):
    return next(
        (
            valor_medicao_
            for valor_medicao_ in valores_medicao_
            if _valor_medicao_corresponde_sem_tipo(
                valor_medicao_, nome_campo, categoria_id, dia_str, idx
            )
        ),
        None,
    )


def _valida_campos_dietas_emef_emebs(
    lista_erros,
    medicao,
    logs_,
    data,
    periodo_escolar_id,
    classificacoes,
    nomes_campos,
    valores_medicao_,
    categoria,
    dia,
    idx_log,
    idx_valor,
    periodo_com_erro,
):
    for nome_campo in nomes_campos:
        if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
            continue
        quantidade = _soma_quantidade_dietas_sem_tipo(
            logs_, data, periodo_escolar_id, classificacoes, idx_log
        )
        if quantidade == 0:
            continue
        valor_medicao = _busca_valor_medicao_sem_tipo(
            valores_medicao_, nome_campo, categoria.id, f"{dia:02d}", idx_valor
        )
        periodo_com_erro = checa_valor_medicao(valor_medicao, periodo_com_erro)
    return periodo_com_erro


def validate_lancamento_alimentacoes_medicao_emef_emebs_dietas(
    lista_erros,
    medicao,
    logs_,
    ano,
    mes,
    dia,
    categoria,
    classificacoes,
    periodo_com_erro,
    valores_medicao_,
    escola,
    inclusoes=None,
    eh_emebs=False,
):
    nomes_campos = get_nomes_campos_emef_emebs_dietas(
        inclusoes, escola, categoria, medicao
    )
    if eh_emebs:
        return validate_lancamento_alimentacoes_inclusoes_emebs_dietas(
            nomes_campos,
            lista_erros,
            medicao,
            logs_,
            ano,
            mes,
            dia,
            categoria,
            classificacoes,
            valores_medicao_,
            escola,
            periodo_com_erro,
        )
    idx_log = {"data": 0, "periodo": 1, "quantidade": 2, "classificacao": 3}
    idx_valor = {"nome_campo": 0, "categoria": 1, "dia": 2}
    return _valida_campos_dietas_emef_emebs(
        lista_erros,
        medicao,
        logs_,
        datetime.date(int(ano), int(mes), int(dia)),
        medicao.periodo_escolar.id if medicao.periodo_escolar else None,
        classificacoes,
        nomes_campos,
        valores_medicao_,
        categoria,
        dia,
        idx_log,
        idx_valor,
        periodo_com_erro,
    )


def get_periodo_escolar_id(medicao):
    periodo_escolar_id = None
    if "Infantil" in medicao.grupo.nome:
        nome_periodo_escolar = medicao.grupo.nome.split(" ")[1]
        periodo_escolar_id = PeriodoEscolar.objects.get(nome=nome_periodo_escolar).id
    return periodo_escolar_id


def _filtro_cei_ou_emei_dietas_emei_cemei(medicao):
    """Define o log de dietas usado pelo grupo infantil da CEMEI.

    ``Infantil INTEGRAL`` usa os logs ``EMEI``; MANHA/TARDE usam o total
    (``N/A``), conforme a mesma regra aplicada no preenchimento dos valores.
    """
    nome_periodo = medicao.nome_periodo_grupo.upper()
    if "INFANTIL" not in nome_periodo or "INTEGRAL" in nome_periodo:
        return {"cei_ou_emei": TIPOS_UNIDADE_ESCOLAR.EMEI.value}
    return {"cei_ou_emei": "N/A"}


def validate_lancamento_alimentacoes_medicao_emei_cemei_dietas(
    lista_erros,
    medicao,
    logs_,
    ano,
    mes,
    dia,
    categoria,
    classificacoes,
    periodo_com_erro,
    valores_medicao_,
    inclusoes=None,
):
    DATA_INDEX = 0
    PERIODO_ESCOLAR_ID_INDEX = 1
    QUANTIDADE_INDEX = 2
    CLASSIFICACAO_ID_INDEX = 3
    NOME_CAMPO_INDEX = 0
    CATEGORIA_MEDICAO_ID_INDEX = 1
    DIA_ID = 2
    nomes_campos = build_nomes_campos_dietas_emei_cemei(medicao, categoria, inclusoes)

    for nome_campo in nomes_campos:
        if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
            continue
        quantidade = 0
        for classificacao in classificacoes:
            log = next(
                (
                    log_
                    for log_ in logs_
                    if (
                        log_[DATA_INDEX] == datetime.date(int(ano), int(mes), int(dia))
                        and log_[PERIODO_ESCOLAR_ID_INDEX]
                        == get_periodo_escolar_id(medicao)
                        and log_[CLASSIFICACAO_ID_INDEX] == classificacao.id
                    )
                ),
                None,
            )
            quantidade += log[QUANTIDADE_INDEX] if log else 0
        if quantidade == 0:
            continue
        valor_medicao = next(
            (
                valor_medicao_
                for valor_medicao_ in valores_medicao_
                if (
                    valor_medicao_[NOME_CAMPO_INDEX] == nome_campo
                    and valor_medicao_[CATEGORIA_MEDICAO_ID_INDEX] == categoria.id
                    and valor_medicao_[DIA_ID] == f"{dia:02d}"
                )
            ),
            None,
        )
        if not valor_medicao:
            periodo_com_erro = True
    return periodo_com_erro


def validate_lancamento_alimentacoes_medicao_cei_dietas_faixas_etarias(
    faixas_etarias,
    lista_erros,
    medicao,
    logs_,
    ano,
    mes,
    dia,
    categoria,
    classificacoes,
    periodo_com_erro,
    valores_medicao_,
):
    DATA_INDEX = 0
    PERIODO_ESCOLAR_ID_INDEX = 1
    FAIXA_ETARIA_ID_INDEX = 2
    QUANTIDADE_INDEX = 3
    CLASSIFICACAO_ID_INDEX = 4

    NOME_CAMPO_INDEX = 0
    CATEGORIA_MEDICAO_ID_INDEX = 1
    DIA_ID = 3

    for faixa_etaria in faixas_etarias:
        if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
            continue
        quantidade = 0
        for classificacao in classificacoes:
            log = next(
                (
                    log_
                    for log_ in logs_
                    if (
                        log_[DATA_INDEX] == datetime.date(int(ano), int(mes), int(dia))
                        and log_[PERIODO_ESCOLAR_ID_INDEX] == medicao.periodo_escolar.id
                        and log_[FAIXA_ETARIA_ID_INDEX] == faixa_etaria.id
                        and log_[CLASSIFICACAO_ID_INDEX] == classificacao.id
                    )
                ),
                None,
            )
            quantidade += log[QUANTIDADE_INDEX] if log else 0
        if quantidade == 0:
            continue
        valor_medicao = next(
            (
                valor_medicao_
                for valor_medicao_ in valores_medicao_
                if (
                    valor_medicao_[NOME_CAMPO_INDEX] == "frequencia"
                    and valor_medicao_[CATEGORIA_MEDICAO_ID_INDEX] == categoria.id
                    and valor_medicao_[FAIXA_ETARIA_ID_INDEX] == faixa_etaria.id
                    and valor_medicao_[DIA_ID] == f"{dia:02d}"
                )
            ),
            None,
        )
        if not valor_medicao:
            periodo_com_erro = True
    return periodo_com_erro


def valida_medicoes_inexistentes_cei(solicitacao, lista_erros):
    for periodo_escolar in solicitacao.escola.periodos_escolares(
        ano=solicitacao.ano, mes=solicitacao.mes
    ):
        if not solicitacao.medicoes.filter(periodo_escolar=periodo_escolar).exists():
            lista_erros.append(
                {
                    "periodo_escolar": periodo_escolar.nome,
                    "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
                }
            )
    if (
        solicitacao.ue_possui_alunos_periodo_parcial
        and not solicitacao.medicoes.filter(periodo_escolar__nome="PARCIAL").exists()
    ):
        lista_erros.append(
            {
                "periodo_escolar": "PARCIAL",
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def _obter_periodos_cei_com_logs_cemei(solicitacao):
    escola = solicitacao.escola

    periodos_regular = set(
        LogAlunosMatriculadosPeriodoEscola.objects.filter(
            escola=escola,
            criado_em__month=solicitacao.mes,
            criado_em__year=solicitacao.ano,
            tipo_turma="REGULAR",
            cei_ou_emei=TIPOS_UNIDADE_ESCOLAR.CEI.value,
            quantidade_alunos__gt=0,
        ).values_list("periodo_escolar__nome", flat=True)
    )

    # No CEMEI o CEI é lançado no período INTEGRAL; MANHA/TARDE pertencem ao EMEI.
    return {periodo for periodo in periodos_regular if periodo == "INTEGRAL"}


def _obter_periodos_emei_com_logs_cemei(solicitacao):
    escola = solicitacao.escola
    mes = solicitacao.mes
    ano = solicitacao.ano

    logs = LogAlunosMatriculadosPeriodoEscola.objects.filter(
        escola=escola,
        criado_em__month=mes,
        criado_em__year=ano,
        tipo_turma="REGULAR",
        quantidade_alunos__gt=0,
    )

    periodos_integral = set(
        logs.filter(
            cei_ou_emei=TIPOS_UNIDADE_ESCOLAR.EMEI.value,
            periodo_escolar__nome="INTEGRAL",
        ).values_list("periodo_escolar__nome", flat=True)
    )
    periodos_outros = set(
        logs.exclude(periodo_escolar__nome="INTEGRAL").values_list(
            "periodo_escolar__nome", flat=True
        )
    )

    return periodos_integral | periodos_outros


def _adiciona_erros_periodos_sem_medicao(
    solicitacao, lista_erros, periodos, filtro_medicao, prefixo=""
):
    for periodo in periodos:
        nome_periodo = f"{prefixo}{periodo}"
        if not solicitacao.medicoes.filter(
            **{f"{filtro_medicao}__nome": nome_periodo}
        ).exists():
            lista_erros.append(
                {
                    "periodo_escolar": nome_periodo,
                    "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
                }
            )
    return lista_erros


def _adiciona_erro_periodo_sem_medicao(solicitacao, lista_erros, nome_periodo):
    if not solicitacao.medicoes.filter(
        Q(periodo_escolar__nome=nome_periodo) | Q(grupo__nome=nome_periodo)
    ).exists():
        lista_erros.append(
            {
                "periodo_escolar": nome_periodo,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def _adiciona_erro_grupo_autorizado_sem_medicao(
    solicitacao, lista_erros, inclusoes, nome_grupo
):
    if inclusoes.exists():
        lista_erros = _adiciona_erro_periodo_sem_medicao(
            solicitacao, lista_erros, nome_grupo
        )
    return lista_erros


def valida_medicoes_inexistentes_cemei(solicitacao, lista_erros):
    lista_erros = _adiciona_erros_periodos_sem_medicao(
        solicitacao,
        lista_erros,
        _obter_periodos_cei_com_logs_cemei(solicitacao),
        "periodo_escolar",
    )
    lista_erros = _adiciona_erros_periodos_sem_medicao(
        solicitacao,
        lista_erros,
        _obter_periodos_emei_com_logs_cemei(solicitacao),
        "grupo",
        "Infantil ",
    )

    if (
        solicitacao.ue_possui_alunos_periodo_parcial
        or solicitacao.escola_cei_com_inclusao_parcial_autorizada
    ):
        lista_erros = _adiciona_erro_periodo_sem_medicao(
            solicitacao, lista_erros, "PARCIAL"
        )

    lista_erros = _adiciona_erro_grupo_autorizado_sem_medicao(
        solicitacao,
        lista_erros,
        get_inclusoes_programas_projetos(solicitacao),
        GrupoMedicao.PROGRAMAS_E_PROJETOS,
    )
    return _adiciona_erro_grupo_autorizado_sem_medicao(
        solicitacao, lista_erros, get_inclusoes_etec(solicitacao), "ETEC"
    )


def _get_dias_inclusao_alimentacao_cei(solicitacao):
    escola = solicitacao.escola
    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)

    if escola.eh_cei:
        inclusoes = (
            escola.inclusao_alimentacao_inclusaoalimentacaodacei_rastro_escola.filter(
                dias_motivos_da_inclusao_cei__data__month=mes,
                dias_motivos_da_inclusao_cei__data__year=ano,
                dias_motivos_da_inclusao_cei__cancelado=False,
                status="CODAE_AUTORIZADO",
            )
        )
        return set(
            inclusoes.values_list("dias_motivos_da_inclusao_cei__data", flat=True)
        )

    if escola.eh_cemei:
        inclusoes = InclusaoDeAlimentacaoCEMEI.objects.filter(
            escola=escola,
            status="CODAE_AUTORIZADO",
            dias_motivos_da_inclusao_cemei__data__month=mes,
            dias_motivos_da_inclusao_cemei__data__year=ano,
            dias_motivos_da_inclusao_cemei__cancelado=False,
            quantidade_alunos_cei_da_inclusao_cemei__isnull=False,
        )
        return set(
            inclusoes.values_list("dias_motivos_da_inclusao_cemei__data", flat=True)
        )

    return set()


def _dia_sem_atendimento_regular(escola, data):
    return (
        data.weekday() >= 5
        or calendario.is_holiday(data)
        or DiaSuspensaoAtividades.eh_dia_de_suspensao(escola, data)
    )


def _adiciona_dia_kit_lanche_passeio(
    dias_kit_lanche,
    escola,
    data,
    faixas_etarias,
    dias_inclusao,
):
    if not faixas_etarias or data in dias_inclusao:
        return
    if data >= obter_data_atual():
        return
    if not _dia_sem_atendimento_regular(escola, data):
        return

    dias_kit_lanche.setdefault(data, set()).update(faixas_etarias)


def _faixas_kit_lanche_cei_avulsa(kit):
    return set(
        kit.faixas_etarias.filter(
            faixa_etaria__ativo=True,
            faixa_etaria__fim__gt=12,
        ).values_list("faixa_etaria_id", flat=True)
    )


def _faixas_kit_lanche_cemei_cei(kit):
    if not kit.tem_solicitacao_cei:
        return set()

    return set(
        kit.solicitacao_cei.faixas_quantidades.filter(
            faixa_etaria__ativo=True,
            faixa_etaria__fim__gt=12,
        ).values_list("faixa_etaria_id", flat=True)
    )


def _adiciona_kits_lanche_cei(
    dias_kit_lanche,
    escola,
    mes,
    ano,
    dias_inclusao,
):
    kits_cei = SolicitacaoKitLancheCEIAvulsa.objects.filter(
        escola=escola,
        status__in=[
            SolicitacaoKitLancheCEIAvulsa.workflow_class.CODAE_AUTORIZADO,
            SolicitacaoKitLancheCEIAvulsa.workflow_class.TERCEIRIZADA_TOMOU_CIENCIA,
        ],
        solicitacao_kit_lanche__data__month=mes,
        solicitacao_kit_lanche__data__year=ano,
    )
    for kit in kits_cei:
        _adiciona_dia_kit_lanche_passeio(
            dias_kit_lanche,
            escola,
            kit.solicitacao_kit_lanche.data,
            _faixas_kit_lanche_cei_avulsa(kit),
            dias_inclusao,
        )


def _adiciona_kits_lanche_cemei(
    dias_kit_lanche,
    escola,
    mes,
    ano,
    dias_inclusao,
):
    kits_cemei = SolicitacaoKitLancheCEMEI.objects.filter(
        escola=escola,
        status__in=[
            SolicitacaoKitLancheCEMEI.workflow_class.CODAE_AUTORIZADO,
            SolicitacaoKitLancheCEMEI.workflow_class.TERCEIRIZADA_TOMOU_CIENCIA,
        ],
        data__month=mes,
        data__year=ano,
        alunos_cei_e_ou_emei__in=[
            SolicitacaoKitLancheCEMEI.CEI,
            SolicitacaoKitLancheCEMEI.TODOS,
        ],
    )
    for kit in kits_cemei:
        _adiciona_dia_kit_lanche_passeio(
            dias_kit_lanche,
            escola,
            kit.data,
            _faixas_kit_lanche_cemei_cei(kit),
            dias_inclusao,
        )


def _adiciona_kits_lanche_unificados(
    dias_kit_lanche,
    escola,
    mes,
    ano,
    dias_inclusao,
):
    faixas_etarias_unificada = set(
        FaixaEtaria.objects.filter(ativo=True, fim__gt=12).values_list("id", flat=True)
    )
    kits_unificados = SolicitacaoKitLancheUnificada.objects.filter(
        escolas_quantidades__escola=escola,
        escolas_quantidades__cancelado=False,
        status__in=[
            SolicitacaoKitLancheUnificada.workflow_class.CODAE_AUTORIZADO,
            SolicitacaoKitLancheUnificada.workflow_class.TERCEIRIZADA_TOMOU_CIENCIA,
        ],
        solicitacao_kit_lanche__data__month=mes,
        solicitacao_kit_lanche__data__year=ano,
    ).distinct()
    for kit in kits_unificados:
        _adiciona_dia_kit_lanche_passeio(
            dias_kit_lanche,
            escola,
            kit.solicitacao_kit_lanche.data,
            faixas_etarias_unificada,
            dias_inclusao,
        )


def _get_dias_kit_lanche_passeio_cei(solicitacao):
    escola = solicitacao.escola
    if not (escola.eh_cei or escola.eh_cemei):
        return {}

    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)
    dias_inclusao = _get_dias_inclusao_alimentacao_cei(solicitacao)
    dias_kit_lanche = {}

    if escola.eh_cei:
        _adiciona_kits_lanche_cei(dias_kit_lanche, escola, mes, ano, dias_inclusao)
    if escola.eh_cemei:
        _adiciona_kits_lanche_cemei(dias_kit_lanche, escola, mes, ano, dias_inclusao)
    _adiciona_kits_lanche_unificados(dias_kit_lanche, escola, mes, ano, dias_inclusao)

    if finalizando_em_dezembro(solicitacao):
        hoje = obter_data_atual()
        dias_kit_lanche = {
            data: faixas_etarias
            for data, faixas_etarias in dias_kit_lanche.items()
            if data < hoje
        }

    return {
        data: faixas_etarias
        for data, faixas_etarias in dias_kit_lanche.items()
        if data_no_periodo(solicitacao, data)
    }


def _possui_dia_kit_lanche_sem_frequencia(medicao, categoria, dias_kit_lanche):
    for data, faixas_etarias in dias_kit_lanche.items():
        for faixa_etaria_id in faixas_etarias:
            possui_frequencia = (
                medicao.valores_medicao.filter(
                    nome_campo="frequencia",
                    categoria_medicao=categoria,
                    faixa_etaria_id=faixa_etaria_id,
                    dia=f"{data.day:02d}",
                )
                .exclude(Q(valor__isnull=True) | Q(valor=""))
                .exists()
            )
            if not possui_frequencia:
                return True
    return False


def validate_lancamento_kit_lanche_passeio_cei(
    medicao,
    dias_kit_lanche,
    lista_erros,
):
    if not dias_kit_lanche:
        return lista_erros
    if lista_erros_com_periodo(lista_erros, medicao, CATEGORIA_ALIMENTACOES):
        return lista_erros

    categoria = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    if _possui_dia_kit_lanche_sem_frequencia(medicao, categoria, dias_kit_lanche):
        lista_erros.append(
            {
                "periodo_escolar": (
                    medicao.periodo_escolar.nome
                    if medicao.periodo_escolar
                    else medicao.nome_periodo_grupo
                ),
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def _valida_dietas_kit_lanche_da_medicao_cei(
    medicao,
    dias_kit_lanche,
    lista_erros,
    categorias_dieta,
    logs_,
):
    if medicao.nome_periodo_grupo.upper() != "INTEGRAL":
        return lista_erros
    return validate_lancamento_dietas_kit_lanche_passeio_cei(
        medicao,
        dias_kit_lanche,
        lista_erros,
        categorias_dieta,
        logs_,
    )


def _get_quantidade_dieta_autorizada_no_dia(
    logs_,
    data,
    periodo_escolar_id,
    faixa_etaria_id,
    classificacoes,
):
    quantidade = 0
    for classificacao in classificacoes:
        for log in logs_:
            if (
                log[0] == data
                and log[1] == periodo_escolar_id
                and log[2] == faixa_etaria_id
                and log[4] == classificacao.id
            ):
                quantidade += log[3]
    return quantidade


def _possui_frequencia_dieta_no_dia(
    medicao,
    categoria,
    faixa_etaria_id,
    dia,
):
    return (
        medicao.valores_medicao.filter(
            nome_campo="frequencia",
            categoria_medicao=categoria,
            faixa_etaria_id=faixa_etaria_id,
            dia=f"{dia:02d}",
        )
        .exclude(Q(valor__isnull=True) | Q(valor=""))
        .exists()
    )


def _possui_dia_kit_lanche_sem_frequencia_dieta(
    medicao,
    dias_kit_lanche,
    categoria,
    classificacoes,
    logs_,
):
    for data, faixas_etarias in dias_kit_lanche.items():
        for faixa_etaria_id in faixas_etarias:
            quantidade_dieta = _get_quantidade_dieta_autorizada_no_dia(
                logs_,
                data,
                medicao.periodo_escolar_id,
                faixa_etaria_id,
                classificacoes,
            )
            if quantidade_dieta == 0:
                continue
            if not _possui_frequencia_dieta_no_dia(
                medicao,
                categoria,
                faixa_etaria_id,
                data.day,
            ):
                return True
    return False


def validate_lancamento_dietas_kit_lanche_passeio_cei(
    medicao,
    dias_kit_lanche,
    lista_erros,
    categorias_dieta,
    logs_,
):
    if not dias_kit_lanche:
        return lista_erros
    if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
        return lista_erros

    for categoria in categorias_dieta:
        classificacoes = get_classificacoes_dietas_cei(categoria)
        if _possui_dia_kit_lanche_sem_frequencia_dieta(
            medicao,
            dias_kit_lanche,
            categoria,
            classificacoes,
            logs_,
        ):
            lista_erros.append(
                {
                    "periodo_escolar": (
                        medicao.periodo_escolar.nome
                        if medicao.periodo_escolar
                        else medicao.nome_periodo_grupo
                    ),
                    "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
                }
            )
            return lista_erros
    return lista_erros


def _valida_kit_lanche_da_medicao_cei(
    medicao,
    dias_kit_lanche,
    lista_erros,
):
    if medicao.nome_periodo_grupo.upper() != "INTEGRAL":
        return lista_erros
    return validate_lancamento_kit_lanche_passeio_cei(
        medicao,
        dias_kit_lanche,
        lista_erros,
    )


def validate_lancamento_alimentacoes_medicao_cei(solicitacao, lista_erros):
    ano = solicitacao.ano
    mes = solicitacao.mes
    escola = solicitacao.escola
    categoria = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    faixas_etarias = FaixaEtaria.objects.filter(ativo=True)
    dias_kit_lanche = _get_dias_kit_lanche_passeio_cei(solicitacao)
    logs = LogAlunosMatriculadosFaixaEtariaDia.objects.filter(
        escola=escola, data__month=mes, data__year=ano
    )
    logs_ = list(
        set(
            logs.values_list(
                "data", "periodo_escolar_id", "faixa_etaria_id", "quantidade"
            ).distinct()
        )
    )

    for medicao in solicitacao.medicoes.all():
        dias_letivos_geral = obter_periodos_corretos(
            solicitacao, escola, medicao.periodo_escolar
        )
        dias_letivos = dias_letivos_geral["default"]
        if medicao.periodo_escolar:
            dias_letivos = (
                dias_letivos_geral["noite"]
                if medicao.periodo_escolar.nome == "NOITE"
                else dias_letivos_geral["default"]
            )
        dias_letivos_uteis = [int(dia) for dia in dias_letivos]

        for dia in dias_letivos_uteis:
            valores_medicao_ = list(
                set(
                    medicao.valores_medicao.values_list(
                        "nome_campo",
                        "categoria_medicao_id",
                        "faixa_etaria_id",
                        "dia",
                    )
                )
            )
            periodo_com_erro = False
            if lista_erros_com_periodo(lista_erros, medicao, CATEGORIA_ALIMENTACOES):
                continue
            periodo_com_erro = (
                validate_lancamento_alimentacoes_medicao_cei_faixas_etarias(
                    faixas_etarias,
                    lista_erros,
                    medicao,
                    logs_,
                    ano,
                    mes,
                    dia,
                    categoria,
                    periodo_com_erro,
                    valores_medicao_,
                )
            )
            if periodo_com_erro:
                lista_erros.append(
                    {
                        "periodo_escolar": medicao.periodo_escolar.nome,
                        "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
                    }
                )

        lista_erros = _valida_kit_lanche_da_medicao_cei(
            medicao,
            dias_kit_lanche,
            lista_erros,
        )
    return lista_erros


def validate_lancamento_alimentacoes_medicao_cei_cemei(
    lista_erros, dias_letivos, medicao, faixas_etarias, logs, ano, mes, categoria
):
    for dia in dias_letivos:
        valores_medicao_ = list(
            set(
                medicao.valores_medicao.values_list(
                    "nome_campo",
                    "categoria_medicao_id",
                    "faixa_etaria_id",
                    "dia",
                )
            )
        )
        periodo_com_erro = False
        if lista_erros_com_periodo(lista_erros, medicao, CATEGORIA_ALIMENTACOES):
            continue
        periodo_com_erro = validate_lancamento_alimentacoes_medicao_cei_faixas_etarias(
            faixas_etarias,
            lista_erros,
            medicao,
            logs,
            ano,
            mes,
            dia,
            categoria,
            periodo_com_erro,
            valores_medicao_,
        )
        if periodo_com_erro:
            lista_erros.append(
                {
                    "periodo_escolar": medicao.periodo_escolar.nome,
                    "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
                }
            )
    return lista_erros


def buscar_valores_lancamento_inclusoes_emebs(
    inclusao, solicitacao, categoria_medicao, periodo_com_erro
):
    tipos_alunos = (
        LogAlunosMatriculadosPeriodoEscola.objects.filter(
            escola=solicitacao.escola,
            criado_em__year=solicitacao.ano,
            criado_em__month=solicitacao.mes,
            periodo_escolar__nome=inclusao["periodo_escolar"],
        )
        .exclude(Q(quantidade_alunos=0) | Q(infantil_ou_fundamental="N/A"))
        .values_list("infantil_ou_fundamental", flat=True)
    )
    tipos_alunos = list(set(tipos_alunos))
    for tipo_aluno in tipos_alunos:
        for nome_campo in inclusao["linhas_da_tabela"]:
            valores_da_medicao = ValorMedicao.objects.filter(
                medicao__solicitacao_medicao_inicial=solicitacao,
                nome_campo=nome_campo,
                medicao__periodo_escolar__nome=inclusao["periodo_escolar"],
                dia=inclusao["dia"],
                categoria_medicao=categoria_medicao,
                infantil_ou_fundamental=tipo_aluno,
            ).exclude(valor=None)
            if not valores_da_medicao:
                valor_observacao = ValorMedicao.objects.filter(
                    medicao__solicitacao_medicao_inicial=solicitacao,
                    nome_campo="observacao",
                    medicao__periodo_escolar__nome=inclusao["periodo_escolar"],
                    dia=inclusao["dia"],
                    categoria_medicao=categoria_medicao,
                    infantil_ou_fundamental=tipo_aluno,
                ).exclude(valor=None)
                if not valor_observacao:
                    periodo_com_erro = True
    return periodo_com_erro


def buscar_valores_lancamento_inclusoes(
    inclusao, solicitacao, categoria_medicao, lista_erros, eh_emebs=False
):
    periodo_com_erro = False
    if eh_emebs:
        periodo_com_erro = buscar_valores_lancamento_inclusoes_emebs(
            inclusao, solicitacao, categoria_medicao, periodo_com_erro
        )
    else:
        for nome_campo in inclusao["linhas_da_tabela"]:
            valores_da_medicao = ValorMedicao.objects.filter(
                medicao__solicitacao_medicao_inicial=solicitacao,
                nome_campo=nome_campo,
                medicao__periodo_escolar__nome=inclusao["periodo_escolar"],
                dia=inclusao["dia"],
                categoria_medicao=categoria_medicao,
            ).exclude(valor=None)
            if not valores_da_medicao:
                valor_observacao = ValorMedicao.objects.filter(
                    medicao__solicitacao_medicao_inicial=solicitacao,
                    nome_campo="observacao",
                    medicao__periodo_escolar__nome=inclusao["periodo_escolar"],
                    dia=inclusao["dia"],
                    categoria_medicao=categoria_medicao,
                ).exclude(valor=None)
                if not valor_observacao:
                    periodo_com_erro = True
    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": inclusao["periodo_escolar"],
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def buscar_valores_lancamento_inclusoes_emei_cemei(
    inclusao, categoria_medicao, lista_erros
):
    periodo_com_erro = False
    for nome_campo in inclusao["linhas_da_tabela"]:
        valores_da_medicao = ValorMedicao.objects.filter(
            medicao=inclusao["medicao"],
            nome_campo=nome_campo,
            dia=inclusao["dia"],
            categoria_medicao=categoria_medicao,
        ).exclude(valor=None)
        if not valores_da_medicao.exists():
            valor_observacao = ValorMedicao.objects.filter(
                medicao=inclusao["medicao"],
                nome_campo="observacao",
                dia=inclusao["dia"],
                categoria_medicao=categoria_medicao,
            ).exclude(valor=None)
            if not valor_observacao.exists():
                periodo_com_erro = True
    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": inclusao["medicao"].nome_periodo_grupo,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def buscar_valores_lancamento_dietas_inclusoes(
    inclusao, solicitacao, categoria_medicao, lista_erros, nomes_campos
):
    periodo_com_erro = False
    valor_dietas_autorizadas = ValorMedicao.objects.filter(
        medicao__solicitacao_medicao_inicial=solicitacao,
        nome_campo="dietas_autorizadas",
        medicao__periodo_escolar__nome=inclusao["periodo_escolar"],
        dia=inclusao["dia"],
        categoria_medicao=categoria_medicao,
    ).exclude(valor=0)
    for nome_campo in nomes_campos:
        valores_da_medicao = ValorMedicao.objects.filter(
            medicao__solicitacao_medicao_inicial=solicitacao,
            nome_campo=nome_campo,
            medicao__periodo_escolar__nome=inclusao["periodo_escolar"],
            dia=inclusao["dia"],
            categoria_medicao=categoria_medicao,
        ).exclude(valor=None)
        if not valores_da_medicao and valor_dietas_autorizadas:
            valor_observacao = ValorMedicao.objects.filter(
                medicao__solicitacao_medicao_inicial=solicitacao,
                nome_campo="observacao",
                medicao__periodo_escolar__nome=inclusao["periodo_escolar"],
                dia=inclusao["dia"],
                categoria_medicao=categoria_medicao,
            ).exclude(valor=None)
            if not valor_observacao:
                periodo_com_erro = True
    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": inclusao["periodo_escolar"],
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
            }
        )
    return lista_erros


def get_alimentacoes_permitidas(solicitacao, escola, periodo_escolar):
    permissoes_especiais = get_permissoes_especiais_da_solicitacao(
        solicitacao, escola, periodo_escolar
    )
    alimentacoes_permitidas = list(
        set(
            [
                nome
                for nome, ativo in permissoes_especiais.values_list(
                    "alimentacoes_lancamento_especial__nome",
                    "alimentacoes_lancamento_especial__ativo",
                )
                if ativo
            ]
        )
    )
    return alimentacoes_permitidas


def get_permissoes_especiais_da_solicitacao(solicitacao, escola, periodo_escolar):
    ano = int(solicitacao.ano)
    mes = int(solicitacao.mes)

    inicio_mes = datetime.date(ano, mes, 1)
    fim_mes = datetime.date(ano, mes, calendar.monthrange(ano, mes)[1])

    permissoes_especiais = (
        PermissaoLancamentoEspecial.objects.filter(
            escola=escola,
            periodo_escolar=periodo_escolar,
        )
        .filter(
            data_inicial__lte=fim_mes,
        )
        .filter(Q(data_final__isnull=True) | Q(data_final__gte=inicio_mes))
    )
    return permissoes_especiais


def get_alimentacoes_permitidas_emei_cemei(permissoes_especiais):
    alimentacoes_permitidas = list(
        set(
            [
                nome
                for nome, ativo in permissoes_especiais.values_list(
                    "alimentacoes_lancamento_especial__nome",
                    "alimentacoes_lancamento_especial__ativo",
                )
                if ativo
            ]
        )
    )

    return alimentacoes_permitidas


def validate_lancamento_inclusoes(solicitacao, lista_erros, eh_emebs=False):
    escola = solicitacao.escola
    categoria_medicao = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    dias_suspensos = get_dias_com_suspensao(solicitacao)
    list_inclusoes = []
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
        **filtro_data_no_periodo(solicitacao),
    ).order_by("data")
    inclusoes = filtrar_queryset_anteriores_dezembro(solicitacao, inclusoes)
    for inclusao in inclusoes:
        grupo = inclusao.grupo_inclusao
        for periodo in grupo.quantidades_periodo.all():
            alimentacoes_permitidas = get_alimentacoes_permitidas(
                solicitacao, escola, periodo.periodo_escolar
            )
            tipos_alimentacao = periodo.tipos_alimentacao.exclude(
                nome=TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
            )
            tipos_alimentacao = list(
                set(tipos_alimentacao.values_list("nome", flat=True))
            )
            alimentacoes_permitidas = filtrar_alimentacoes_permitidas_pela_inclusao(
                tipos_alimentacao, alimentacoes_permitidas
            )
            alimentacoes = tipos_alimentacao + alimentacoes_permitidas
            eh_numero_alunos = periodo.periodo_escolar not in escola.periodos_escolares(
                ano=solicitacao.ano,
                mes=solicitacao.mes,
            )
            linhas_da_tabela = get_linhas_da_tabela(alimentacoes, eh_numero_alunos)
            dia_da_inclusao = str(inclusao.data.day)
            if len(dia_da_inclusao) == 1:
                dia_da_inclusao = "0" + str(inclusao.data.day)
            if dia_da_inclusao in dias_suspensos:
                continue
            list_inclusoes.append(
                {
                    "periodo_escolar": periodo.periodo_escolar.nome,
                    "dia": dia_da_inclusao,
                    "linhas_da_tabela": linhas_da_tabela,
                }
            )
    for inclusao in list_inclusoes:
        lista_erros = buscar_valores_lancamento_inclusoes(
            inclusao, solicitacao, categoria_medicao, lista_erros, eh_emebs
        )
    return erros_unicos(lista_erros)


def _get_linhas_da_tabela_inclusao_emei_cemei(solicitacao, escola, qt, medicao):
    periodo = qt.periodo_escolar
    if periodo.nome.upper() not in medicao.nome_periodo_grupo.upper():
        return None

    alimentacoes_permitidas = get_alimentacoes_permitidas(solicitacao, escola, periodo)
    tipos_alimentacao = qt.tipos_alimentacao.exclude(
        nome=TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
    )
    tipos_alimentacao = list(set(tipos_alimentacao.values_list("nome", flat=True)))
    alimentacoes_permitidas = filtrar_alimentacoes_permitidas_pela_inclusao(
        tipos_alimentacao, alimentacoes_permitidas
    )
    alimentacoes = tipos_alimentacao + alimentacoes_permitidas
    eh_numero_alunos = periodo not in escola.periodos_escolares(
        ano=solicitacao.ano, mes=solicitacao.mes
    )
    return get_linhas_da_tabela(alimentacoes, eh_numero_alunos)


def _get_dias_da_inclusao_emei_cemei(
    inclusao, solicitacao, linhas_da_tabela, inclusoes_adicionadas
):
    dias = []
    dias_motivos = inclusao.dias_motivos_da_inclusao_cemei.filter(
        cancelado=False,
        data__month=solicitacao.mes,
        data__year=solicitacao.ano,
    )
    dias_motivos = filtrar_queryset_anteriores_dezembro(solicitacao, dias_motivos)
    for dia_motivo in dias_motivos:
        chave = (str(dia_motivo.data.day).rjust(2, "0"), tuple(linhas_da_tabela))
        if chave in inclusoes_adicionadas:
            continue
        inclusoes_adicionadas.add(chave)
        dias.append(chave[0])
    return dias


def validate_lancamento_inclusoes_emei_cemei(
    solicitacao, lista_erros, inclusoes, escola, categoria, medicao
):
    list_inclusoes = []
    inclusoes_adicionadas = set()
    for inclusao in inclusoes:
        for qt in inclusao.quantidade_alunos_emei_da_inclusao_cemei.all():
            linhas_da_tabela = _get_linhas_da_tabela_inclusao_emei_cemei(
                solicitacao, escola, qt, medicao
            )
            if not linhas_da_tabela:
                continue
            for dia in _get_dias_da_inclusao_emei_cemei(
                inclusao, solicitacao, linhas_da_tabela, inclusoes_adicionadas
            ):
                list_inclusoes.append(
                    {
                        "medicao": medicao,
                        "dia": dia,
                        "linhas_da_tabela": linhas_da_tabela,
                    }
                )
    for inclusao in list_inclusoes:
        lista_erros = buscar_valores_lancamento_inclusoes_emei_cemei(
            inclusao, categoria, lista_erros
        )
    return erros_unicos(lista_erros)


def validate_lancamento_inclusoes_cei_cemei(
    lista_erros,
    ano,
    mes,
    inclusoes,
    faixas_etarias,
    categoria,
    dias_nao_letivos,
    logs,
    medicao,
):
    if not inclusoes.exists():
        return lista_erros

    lista_erros = get_lista_erros_inclusoes_cei_cemei(
        dias_nao_letivos,
        lista_erros,
        inclusoes,
        mes,
        ano,
        faixas_etarias,
        categoria,
        logs,
        medicao,
    )

    return lista_erros


def get_inclusoes_filtradas_cei(inclusoes, dia, mes, ano, medicao):
    inclusoes_ = inclusoes.filter(
        dias_motivos_da_inclusao_cei__data=datetime.date(int(ano), int(mes), int(dia)),
        dias_motivos_da_inclusao_cei__cancelado=False,
    )
    if medicao.periodo_escolar.nome == "PARCIAL":
        inclusoes_ = inclusoes_.filter(
            quantidade_alunos_da_inclusao__periodo_externo__nome="INTEGRAL"
        ).exclude(quantidade_alunos_da_inclusao__periodo__nome="INTEGRAL")
    else:
        inclusoes_ = inclusoes_.filter(
            quantidade_alunos_da_inclusao__periodo=medicao.periodo_escolar,
            quantidade_alunos_da_inclusao__periodo_externo=medicao.periodo_escolar,
        )
    return inclusoes_


def get_inclusoes_filtradas_emei_cemei(inclusoes, dia, mes, ano, medicao):
    inclusoes_ = inclusoes.filter(
        dias_motivos_da_inclusao_cemei__data=datetime.date(
            int(ano), int(mes), int(dia)
        ),
        dias_motivos_da_inclusao_cemei__cancelado=False,
    )

    nome_periodo = medicao.nome_periodo_grupo.upper().split()

    return inclusoes_.filter(
        Q(
            quantidade_alunos_emei_da_inclusao_cemei__periodo_escolar__nome__in=nome_periodo
        )
        | Q(
            quantidade_alunos_cei_da_inclusao_cemei__periodo_escolar__nome__in=nome_periodo
        )
    )


def get_inclusoes_filtradas_cei_cemei(inclusoes, dia, mes, ano, medicao):
    inclusoes_ = inclusoes.filter(
        dias_motivos_da_inclusao_cemei__data=datetime.date(
            int(ano), int(mes), int(dia)
        ),
        dias_motivos_da_inclusao_cemei__cancelado=False,
    )
    if medicao.periodo_escolar.nome == "PARCIAL":
        inclusoes_ = inclusoes_.exclude(
            quantidade_alunos_cei_da_inclusao_cemei__periodo_escolar__nome="INTEGRAL"
        )
    else:
        inclusoes_ = inclusoes_.filter(
            quantidade_alunos_cei_da_inclusao_cemei__periodo_escolar=medicao.periodo_escolar
        )
    return inclusoes_.distinct()


def get_inclusoes_filtradas_emef_emebs(inclusoes, dia, mes, ano, medicao):
    inclusoes_ = inclusoes.filter(
        inclusoes_normais__data=datetime.date(int(ano), int(mes), int(dia)),
        inclusoes_normais__cancelado=False,
        quantidades_por_periodo__periodo_escolar=medicao.periodo_escolar,
    )
    return inclusoes_


def get_lista_erros_inclusoes_cei(
    dias_nao_letivos,
    solicitacao,
    lista_erros,
    inclusoes,
    mes,
    ano,
    categoria,
    logs,
):
    logs_ = list(
        set(
            logs.values_list(
                "data", "periodo_escolar_id", "faixa_etaria_id", "quantidade"
            ).distinct()
        )
    )
    for dia in dias_nao_letivos:
        for medicao in solicitacao.medicoes.all():
            valores_medicao_ = list(
                set(
                    medicao.valores_medicao.values_list(
                        "nome_campo",
                        "categoria_medicao_id",
                        "faixa_etaria_id",
                        "dia",
                    )
                )
            )
            periodo_com_erro = False
            if lista_erros_com_periodo(lista_erros, medicao, CATEGORIA_ALIMENTACOES):
                continue
            inclusoes_ = get_inclusoes_filtradas_cei(inclusoes, dia, mes, ano, medicao)
            if not inclusoes_.exists():
                continue
            faixas_etarias = FaixaEtaria.objects.filter(
                id__in=inclusoes_.values_list(
                    "quantidade_alunos_da_inclusao__faixa_etaria__id", flat=True
                )
            )
            periodo_com_erro = (
                validate_lancamento_alimentacoes_medicao_cei_faixas_etarias(
                    faixas_etarias,
                    lista_erros,
                    medicao,
                    logs_,
                    ano,
                    mes,
                    dia,
                    categoria,
                    periodo_com_erro,
                    valores_medicao_,
                )
            )
            if periodo_com_erro:
                lista_erros.append(
                    {
                        "periodo_escolar": medicao.periodo_escolar.nome,
                        "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
                    }
                )
    return lista_erros


def get_lista_erros_inclusoes_cei_cemei(
    dias_nao_letivos,
    lista_erros,
    inclusoes,
    mes,
    ano,
    faixas_etarias,
    categoria,
    logs,
    medicao,
):
    logs_ = list(
        set(
            logs.values_list(
                "data", "periodo_escolar_id", "faixa_etaria_id", "quantidade"
            ).distinct()
        )
    )
    for dia in dias_nao_letivos:
        valores_medicao_ = list(
            set(
                medicao.valores_medicao.values_list(
                    "nome_campo",
                    "categoria_medicao_id",
                    "faixa_etaria_id",
                    "dia",
                )
            )
        )
        periodo_com_erro = False
        if lista_erros_com_periodo(lista_erros, medicao, CATEGORIA_ALIMENTACOES):
            continue
        inclusoes_ = get_inclusoes_filtradas_cei_cemei(
            inclusoes, dia, mes, ano, medicao
        )
        if not inclusoes_.exists():
            continue
        periodo_com_erro = (
            validate_lancamento_alimentacoes_medicao_cei_cemei_faixas_etarias(
                faixas_etarias,
                lista_erros,
                medicao,
                logs_,
                ano,
                mes,
                dia,
                categoria,
                periodo_com_erro,
                valores_medicao_,
                inclusoes_,
            )
        )
        if periodo_com_erro:
            lista_erros.append(
                {
                    "periodo_escolar": medicao.periodo_escolar.nome,
                    "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
                }
            )
    return lista_erros


def get_lista_erros_inclusoes_dietas_emef_emebs(
    dias_nao_letivos,
    solicitacao,
    lista_erros,
    inclusoes,
    mes,
    ano,
    categoria,
    logs,
    eh_emebs=False,
):
    logs_ = list(
        set(
            logs.values_list(
                "data",
                "periodo_escolar_id",
                "quantidade",
                "classificacao_id",
                "infantil_ou_fundamental",
            ).distinct()
        )
    )
    classificacoes = get_classificacoes_dietas(categoria)
    for dia in dias_nao_letivos:
        for medicao in solicitacao.medicoes.filter(periodo_escolar__isnull=False):
            valores_medicao_ = list(
                set(
                    medicao.valores_medicao.values_list(
                        "nome_campo",
                        "categoria_medicao_id",
                        "dia",
                        "infantil_ou_fundamental",
                    )
                )
            )
            periodo_com_erro = False
            if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
                continue
            inclusoes_ = get_inclusoes_filtradas_emef_emebs(
                inclusoes, dia, mes, ano, medicao
            )
            if not inclusoes_.exists():
                continue
            periodo_com_erro = (
                validate_lancamento_alimentacoes_medicao_emef_emebs_dietas(
                    lista_erros,
                    medicao,
                    logs_,
                    ano,
                    mes,
                    dia,
                    categoria,
                    classificacoes,
                    periodo_com_erro,
                    valores_medicao_,
                    solicitacao.escola,
                    inclusoes_,
                    eh_emebs,
                )
            )
            if periodo_com_erro:
                lista_erros.append(
                    {
                        "periodo_escolar": medicao.periodo_escolar.nome,
                        "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
                    }
                )
    return lista_erros


def get_lista_erros_inclusoes_dietas_emei_cemei(
    dias_nao_letivos,
    lista_erros,
    inclusoes,
    mes,
    ano,
    categoria,
    logs,
    medicao,
):
    classificacoes = get_classificacoes_dietas(categoria)
    for dia in dias_nao_letivos:
        valores_medicao_ = list(
            set(
                medicao.valores_medicao.values_list(
                    "nome_campo",
                    "categoria_medicao_id",
                    "dia",
                )
            )
        )
        periodo_com_erro = False
        if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
            continue
        inclusoes_ = get_inclusoes_filtradas_emei_cemei(
            inclusoes, dia, mes, ano, medicao
        )
        if not inclusoes_.exists():
            continue
        periodo_com_erro = validate_lancamento_alimentacoes_medicao_emei_cemei_dietas(
            lista_erros,
            medicao,
            logs,
            ano,
            mes,
            dia,
            categoria,
            classificacoes,
            periodo_com_erro,
            valores_medicao_,
            inclusoes=inclusoes_,
        )
        if periodo_com_erro:
            lista_erros.append(
                {
                    "periodo_escolar": medicao.nome_periodo_grupo,
                    "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
                }
            )
    return lista_erros


def get_lista_erros_inclusoes_dietas_cei(
    dias_nao_letivos,
    solicitacao,
    lista_erros,
    inclusoes,
    mes,
    ano,
    faixas_etarias,
    categoria,
    classificacao,
    logs,
):
    logs_ = list(
        set(
            logs.values_list(
                "data",
                "periodo_escolar_id",
                "faixa_etaria_id",
                "quantidade",
                "classificacao_id",
            ).distinct()
        )
    )
    for dia in dias_nao_letivos:
        for medicao in solicitacao.medicoes.all():
            valores_medicao_ = list(
                set(
                    medicao.valores_medicao.values_list(
                        "nome_campo",
                        "categoria_medicao_id",
                        "faixa_etaria_id",
                        "dia",
                    )
                )
            )
            periodo_com_erro = False
            if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
                continue
            inclusoes_ = get_inclusoes_filtradas_cei(inclusoes, dia, mes, ano, medicao)
            if not inclusoes_.exists():
                continue
            periodo_com_erro = (
                validate_lancamento_alimentacoes_medicao_cei_dietas_faixas_etarias(
                    faixas_etarias,
                    lista_erros,
                    medicao,
                    logs_,
                    ano,
                    mes,
                    dia,
                    categoria,
                    classificacao,
                    periodo_com_erro,
                    valores_medicao_,
                )
            )
            if periodo_com_erro:
                lista_erros.append(
                    {
                        "periodo_escolar": medicao.periodo_escolar.nome,
                        "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
                    }
                )
    return lista_erros


def get_lista_erros_inclusoes_dietas_cei_cemei(
    dias_nao_letivos,
    lista_erros,
    inclusoes,
    mes,
    ano,
    faixas_etarias,
    categoria,
    classificacao,
    logs,
    medicao,
):
    logs_ = list(
        set(
            logs.values_list(
                "data",
                "periodo_escolar_id",
                "faixa_etaria_id",
                "quantidade",
                "classificacao_id",
            ).distinct()
        )
    )
    for dia in dias_nao_letivos:
        valores_medicao_ = list(
            set(
                medicao.valores_medicao.values_list(
                    "nome_campo",
                    "categoria_medicao_id",
                    "faixa_etaria_id",
                    "dia",
                )
            )
        )
        periodo_com_erro = False
        if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
            continue
        inclusoes_ = get_inclusoes_filtradas_cei_cemei(
            inclusoes, dia, mes, ano, medicao
        )
        if not inclusoes_.exists():
            continue
        periodo_com_erro = (
            validate_lancamento_alimentacoes_medicao_cei_dietas_faixas_etarias(
                faixas_etarias,
                lista_erros,
                medicao,
                logs_,
                ano,
                mes,
                dia,
                categoria,
                classificacao,
                periodo_com_erro,
                valores_medicao_,
            )
        )
        if periodo_com_erro:
            lista_erros.append(
                {
                    "periodo_escolar": medicao.periodo_escolar.nome,
                    "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
                }
            )
    return lista_erros


def validate_lancamento_inclusoes_cei(solicitacao, lista_erros):
    escola = solicitacao.escola
    mes = solicitacao.mes
    ano = solicitacao.ano

    inclusoes = (
        escola.inclusao_alimentacao_inclusaoalimentacaodacei_rastro_escola.filter(
            dias_motivos_da_inclusao_cei__data__month=mes,
            dias_motivos_da_inclusao_cei__data__year=ano,
            dias_motivos_da_inclusao_cei__cancelado=False,
            status="CODAE_AUTORIZADO",
        )
    )
    inclusoes = filtrar_queryset_anteriores_dezembro(
        solicitacao, inclusoes, "dias_motivos_da_inclusao_cei__data"
    )
    if not inclusoes.exists():
        return lista_erros

    categoria = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    logs = LogAlunosMatriculadosFaixaEtariaDia.objects.filter(
        escola=escola, data__month=mes, data__year=ano
    )
    dias_nao_letivos = list(
        DiaCalendario.objects.filter(
            escola=escola,
            data__month=mes,
            data__year=ano,
            dia_letivo=False,
            periodo_escolar__isnull=True,
        ).values_list("data__day", flat=True)
    )
    dias_nao_letivos = filtrar_dias_no_periodo(solicitacao, dias_nao_letivos)

    lista_erros = get_lista_erros_inclusoes_cei(
        dias_nao_letivos,
        solicitacao,
        lista_erros,
        inclusoes,
        mes,
        ano,
        categoria,
        logs,
    )

    return lista_erros


def validate_lancamento_inclusoes_dietas_emef_emebs(
    solicitacao, lista_erros, eh_emebs=False
):
    escola = solicitacao.escola
    mes = solicitacao.mes
    ano = solicitacao.ano

    inclusoes = escola.grupos_inclusoes_normais.filter(
        inclusoes_normais__data__month=mes,
        inclusoes_normais__data__year=ano,
        inclusoes_normais__cancelado=False,
        status="CODAE_AUTORIZADO",
    )
    inclusoes = filtrar_queryset_anteriores_dezembro(
        solicitacao, inclusoes, "inclusoes_normais__data"
    )
    if not inclusoes.exists():
        return lista_erros

    logs = escola.logs_dietas_autorizadas.filter(data__month=mes, data__year=ano)
    dias_nao_letivos = list(
        DiaCalendario.objects.filter(
            escola=escola, data__month=mes, data__year=ano, dia_letivo=False
        ).values_list("data__day", flat=True)
    )
    dias_nao_letivos = filtrar_dias_no_periodo(solicitacao, dias_nao_letivos)
    categorias = CategoriaMedicao.objects.exclude(
        nome__icontains=CategoriaMedicao.ALIMENTACAO
    )
    for categoria in categorias:
        lista_erros = get_lista_erros_inclusoes_dietas_emef_emebs(
            dias_nao_letivos,
            solicitacao,
            lista_erros,
            inclusoes,
            mes,
            ano,
            categoria,
            logs,
            eh_emebs,
        )
    return lista_erros


def validate_lancamento_inclusoes_dietas_emei_cemei(
    lista_erros,
    inclusoes,
    categorias,
    dias_nao_letivos,
    mes,
    ano,
    logs,
    medicao,
):
    if not inclusoes.exists():
        return lista_erros

    for categoria in categorias:
        lista_erros = get_lista_erros_inclusoes_dietas_emei_cemei(
            dias_nao_letivos,
            lista_erros,
            inclusoes,
            mes,
            ano,
            categoria,
            logs,
            medicao,
        )
    return lista_erros


def validate_lancamento_inclusoes_dietas_cei(solicitacao, lista_erros):
    escola = solicitacao.escola
    mes = solicitacao.mes
    ano = solicitacao.ano

    inclusoes = (
        escola.inclusao_alimentacao_inclusaoalimentacaodacei_rastro_escola.filter(
            dias_motivos_da_inclusao_cei__data__month=mes,
            dias_motivos_da_inclusao_cei__data__year=ano,
            dias_motivos_da_inclusao_cei__cancelado=False,
            status="CODAE_AUTORIZADO",
        )
    )
    inclusoes = filtrar_queryset_anteriores_dezembro(
        solicitacao, inclusoes, "dias_motivos_da_inclusao_cei__data"
    )
    if not inclusoes.exists():
        return lista_erros

    faixas_etarias = FaixaEtaria.objects.filter(ativo=True)
    logs = LogQuantidadeDietasAutorizadasCEI.objects.filter(
        escola=escola, data__month=mes, data__year=ano
    )
    dias_nao_letivos = list(
        DiaCalendario.objects.filter(
            escola=escola,
            data__month=mes,
            data__year=ano,
            dia_letivo=False,
            periodo_escolar__isnull=True,
        ).values_list("data__day", flat=True)
    )
    dias_nao_letivos = filtrar_dias_no_periodo(solicitacao, dias_nao_letivos)
    categorias = CategoriaMedicao.objects.exclude(
        nome__icontains=CategoriaMedicao.ALIMENTACAO
    ).exclude(nome__icontains="ENTERAL")
    for categoria in categorias:
        classificacao = get_classificacoes_dietas_cei(categoria)
        lista_erros = get_lista_erros_inclusoes_dietas_cei(
            dias_nao_letivos,
            solicitacao,
            lista_erros,
            inclusoes,
            mes,
            ano,
            faixas_etarias,
            categoria,
            classificacao,
            logs,
        )
    return lista_erros


def validate_lancamento_inclusoes_dietas_cei_cemei(
    lista_erros,
    mes,
    ano,
    inclusoes,
    categorias,
    dias_nao_letivos,
    faixas_etarias,
    logs,
    medicao,
):
    if not inclusoes.exists():
        return lista_erros

    for categoria in categorias:
        classificacao = get_classificacoes_dietas_cei(categoria)
        lista_erros = get_lista_erros_inclusoes_dietas_cei_cemei(
            dias_nao_letivos,
            lista_erros,
            inclusoes,
            mes,
            ano,
            faixas_etarias,
            categoria,
            classificacao,
            logs,
            medicao,
        )
    return lista_erros


def get_classificacoes_dietas_cei(categoria):
    classificacoes = ClassificacaoDieta.objects.filter(
        nome__icontains=categoria.nome.split(" - ")[1]
    )
    return classificacoes


def get_classificacoes_dietas(categoria):
    if "AMINOÁCIDOS" in categoria.nome:
        classificacoes = ClassificacaoDieta.objects.filter(
            nome__icontains=ClassificacaoDieta.TIPO_A
        ).exclude(nome=ClassificacaoDieta.TIPO_A)
    else:
        classificacoes = (
            ClassificacaoDieta.objects.filter(
                nome__icontains=categoria.nome.split(" - ")[1]
            )
            .exclude(nome__icontains="amino")
            .exclude(nome__icontains=ClassificacaoDieta.CLASSIFICACAO_CONTEM_ENTERAL)
        )
    return classificacoes


def _validar_lancamento_dietas_dia(
    lista_erros,
    medicao,
    logs_,
    ano,
    mes,
    dia,
    categoria,
    classificacoes,
    escola,
):
    valores_medicao_ = list(
        set(
            medicao.valores_medicao.values_list(
                "nome_campo",
                "categoria_medicao_id",
                "dia",
            )
        )
    )

    if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
        return

    periodo_com_erro = validate_lancamento_alimentacoes_medicao_emef_emebs_dietas(
        lista_erros,
        medicao,
        logs_,
        ano,
        mes,
        dia,
        categoria,
        classificacoes,
        False,
        valores_medicao_,
        escola,
    )

    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": medicao.periodo_escolar.nome,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
            }
        )


def validate_lancamento_dietas_emef(solicitacao, lista_erros):
    ano = solicitacao.ano
    mes = solicitacao.mes
    escola = solicitacao.escola
    categorias = CategoriaMedicao.objects.exclude(
        nome__icontains=CategoriaMedicao.ALIMENTACAO
    )
    logs = escola.logs_dietas_autorizadas.filter(data__month=mes, data__year=ano)
    logs_ = list(
        set(
            logs.values_list(
                "data",
                "periodo_escolar_id",
                "quantidade",
                "classificacao_id",
            ).distinct()
        )
    )

    for categoria in categorias:
        classificacoes = get_classificacoes_dietas(categoria)
        for medicao in solicitacao.medicoes.all():
            dias_letivos_geral = obter_periodos_corretos(
                solicitacao, escola, medicao.periodo_escolar
            )
            eh_noite = (
                medicao.periodo_escolar and medicao.periodo_escolar.nome == "NOITE"
            )
            dias_letivos = (
                dias_letivos_geral["noite"]
                if eh_noite
                else dias_letivos_geral["default"]
            )
            dias_letivos_uteis = [int(dia) for dia in dias_letivos]

            for dia in dias_letivos_uteis:
                _validar_lancamento_dietas_dia(
                    lista_erros,
                    medicao,
                    logs_,
                    ano,
                    mes,
                    dia,
                    categoria,
                    classificacoes,
                    escola,
                )

    return lista_erros


def validate_lancamento_dietas_emei_cemei(
    lista_erros, mes, ano, categorias, dias_letivos, logs, medicao
):
    for categoria in categorias:
        classificacoes = get_classificacoes_dietas(categoria)
        for dia in dias_letivos:
            valores_medicao_ = list(
                set(
                    medicao.valores_medicao.values_list(
                        "nome_campo",
                        "categoria_medicao_id",
                        "dia",
                    )
                )
            )
            periodo_com_erro = False
            if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
                continue
            periodo_com_erro = (
                validate_lancamento_alimentacoes_medicao_emei_cemei_dietas(
                    lista_erros,
                    medicao,
                    logs,
                    ano,
                    mes,
                    dia,
                    categoria,
                    classificacoes,
                    periodo_com_erro,
                    valores_medicao_,
                )
            )
            if periodo_com_erro:
                lista_erros.append(
                    {
                        "periodo_escolar": medicao.nome_periodo_grupo,
                        "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
                    }
                )
    return lista_erros


def _valida_dietas_kit_lanche_todas_medicoes_cei(
    solicitacao,
    lista_erros,
    categorias_dieta,
    logs_,
):
    dias_kit_lanche = _get_dias_kit_lanche_passeio_cei(solicitacao)
    for medicao in solicitacao.medicoes.all():
        lista_erros = _valida_dietas_kit_lanche_da_medicao_cei(
            medicao,
            dias_kit_lanche,
            lista_erros,
            categorias_dieta,
            logs_,
        )
    return lista_erros


def validate_lancamento_dietas_cei(solicitacao, lista_erros):
    ano = solicitacao.ano
    mes = solicitacao.mes
    escola = solicitacao.escola
    categorias = CategoriaMedicao.objects.exclude(
        nome__icontains=CategoriaMedicao.ALIMENTACAO
    ).exclude(nome__icontains="ENTERAL")
    faixas_etarias = FaixaEtaria.objects.filter(ativo=True)
    logs = LogQuantidadeDietasAutorizadasCEI.objects.filter(
        escola=escola, data__month=mes, data__year=ano
    )
    logs_ = list(
        set(
            logs.values_list(
                "data",
                "periodo_escolar_id",
                "faixa_etaria_id",
                "quantidade",
                "classificacao_id",
            ).distinct()
        )
    )
    dias_letivos = list(
        DiaCalendario.objects.filter(
            escola=escola,
            data__month=mes,
            data__year=ano,
            dia_letivo=True,
            periodo_escolar__isnull=True,
        ).values_list("data__day", flat=True)
    )
    dias_letivos_uteis = filtrar_dias_letivos(
        dias_letivos, int(solicitacao.mes), int(solicitacao.ano)
    )
    dias_suspensos = get_dias_com_suspensao(solicitacao)
    dias_letivos_uteis = [
        dia for dia in dias_letivos_uteis if f"{dia:02d}" not in dias_suspensos
    ]
    dias_letivos_uteis = filtrar_dias_anteriores_dezembro(
        solicitacao, dias_letivos_uteis
    )
    dias_letivos_uteis = filtrar_dias_no_periodo(solicitacao, dias_letivos_uteis)
    for categoria in categorias:
        classificacoes = get_classificacoes_dietas_cei(categoria)
        for dia in dias_letivos_uteis:
            for medicao in solicitacao.medicoes.all():
                valores_medicao_ = list(
                    set(
                        medicao.valores_medicao.values_list(
                            "nome_campo",
                            "categoria_medicao_id",
                            "faixa_etaria_id",
                            "dia",
                        )
                    )
                )
                periodo_com_erro = False
                if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
                    continue
                periodo_com_erro = (
                    validate_lancamento_alimentacoes_medicao_cei_dietas_faixas_etarias(
                        faixas_etarias,
                        lista_erros,
                        medicao,
                        logs_,
                        ano,
                        mes,
                        dia,
                        categoria,
                        classificacoes,
                        periodo_com_erro,
                        valores_medicao_,
                    )
                )
                if periodo_com_erro:
                    lista_erros.append(
                        {
                            "periodo_escolar": medicao.periodo_escolar.nome,
                            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
                        }
                    )
    return _valida_dietas_kit_lanche_todas_medicoes_cei(
        solicitacao,
        lista_erros,
        categorias,
        logs_,
    )


def validate_lancamento_dietas_cei_cemei(
    lista_erros, mes, ano, categorias, faixas_etarias, logs, dias_letivos, medicao
):
    for categoria in categorias:
        classificacoes = get_classificacoes_dietas_cei(categoria)
        for dia in dias_letivos:
            valores_medicao_ = list(
                set(
                    medicao.valores_medicao.values_list(
                        "nome_campo",
                        "categoria_medicao_id",
                        "faixa_etaria_id",
                        "dia",
                    )
                )
            )
            periodo_com_erro = False
            if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
                continue
            periodo_com_erro = (
                validate_lancamento_alimentacoes_medicao_cei_dietas_faixas_etarias(
                    faixas_etarias,
                    lista_erros,
                    medicao,
                    logs,
                    ano,
                    mes,
                    dia,
                    categoria,
                    classificacoes,
                    periodo_com_erro,
                    valores_medicao_,
                )
            )
            if periodo_com_erro:
                lista_erros.append(
                    {
                        "periodo_escolar": medicao.periodo_escolar.nome,
                        "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
                    }
                )
    return lista_erros


def remover_duplicados(query_set):
    """Remove itens duplicados de um queryset com base no UUID.

    Args:
        query_set (Iterable): Colecao de objetos que possuem o atributo ``uuid``.

    Returns:
        list: Lista com os objetos sem repeticao de UUID.
    """
    aux = []
    sem_uuid_repetido = []
    for resultado in query_set:
        if resultado.uuid not in aux:
            aux.append(resultado.uuid)
            sem_uuid_repetido.append(resultado)
    return sem_uuid_repetido


def _eh_fim_de_semana(data):
    return data.weekday() >= 5


def _formatar_dia(data):
    """Formata o dia da data com dois digitos.

    Args:
        data (datetime.date): Data a ser formatada.

    Returns:
        str: Dia no formato ``DD``.
    """
    return str(data.day).rjust(2, "0")


def _dia_esta_no_recreio(data_dia, periodos_recreio):
    """Verifica se uma data pertence a algum intervalo de recreio.

    Args:
        data_dia (datetime.date): Dia a ser avaliado.
        periodos_recreio (list[tuple[datetime.date, datetime.date]]):
            Intervalos ``(inicio, fim)`` do recreio nas ferias.

    Returns:
        bool: ``True`` quando o dia esta em pelo menos um intervalo.
    """
    return any(inicio <= data_dia <= fim for inicio, fim in periodos_recreio)


def _filtra_dias_kit_lanche_por_recreio(solicitacao, dias_kit_lanche):
    """Filtra os dias de kit lanche conforme contexto de recreio nas ferias.

    Regras:
        - Quando a solicitacao e de recreio, considera apenas dias dentro
          do intervalo do recreio da solicitacao.
        - Quando nao e recreio, mas a escola participa de recreio no mes com
          ``liberar_medicao=True``, considera apenas dias fora desses periodos.

    Args:
        solicitacao (SolicitacaoMedicaoInicial): Solicitacao em validacao.
        dias_kit_lanche (list[str]): Dias autorizados para kit lanche no formato ``DD``.

    Returns:
        list[str]: Dias filtrados que devem ser validados no lancamento.
    """
    if not dias_kit_lanche:
        return dias_kit_lanche

    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)
    inicio_mes = datetime.date(ano, mes, 1)
    fim_mes = datetime.date(ano, mes, calendar.monthrange(ano, mes)[1])

    recreio = getattr(solicitacao, "recreio_nas_ferias", None)

    if recreio:
        periodos_recreio = [(recreio.data_inicio, recreio.data_fim)]
    else:
        participacoes = RecreioNasFeriasUnidadeParticipante.objects.filter(
            unidade_educacional=solicitacao.escola,
            liberar_medicao=True,
            recreio_nas_ferias__data_inicio__lte=fim_mes,
            recreio_nas_ferias__data_fim__gte=inicio_mes,
        ).values_list(
            "recreio_nas_ferias__data_inicio",
            "recreio_nas_ferias__data_fim",
        )
        periodos_recreio = list(set(participacoes))

    if not periodos_recreio:
        return dias_kit_lanche

    dias_filtrados = []

    for dia in dias_kit_lanche:
        data_dia = datetime.date(ano, mes, int(dia))
        dia_no_recreio = _dia_esta_no_recreio(data_dia, periodos_recreio)

        deve_incluir = dia_no_recreio if recreio else not dia_no_recreio

        if deve_incluir:
            dias_filtrados.append(dia)

    return dias_filtrados


def _filtra_dias_lanche_emergencial_por_recreio(solicitacao, dias_lanche_emergencial):
    """Filtra os dias de lanche emergencial conforme contexto de recreio nas ferias.

    Regras:
        - Quando a solicitacao e de recreio, considera apenas dias dentro
          do intervalo do recreio da solicitacao.
        - Quando nao e recreio, mas a escola participa de recreio no mes com
          ``liberar_medicao=True``, considera apenas dias fora desses periodos.

    Args:
        solicitacao (SolicitacaoMedicaoInicial): Solicitacao em validacao.
        dias_lanche_emergencial (list[str]): Dias autorizados para lanche
            emergencial no formato ``DD``.

    Returns:
        list[str]: Dias filtrados que devem ser validados no lancamento.
    """
    if not dias_lanche_emergencial:
        return dias_lanche_emergencial

    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)
    inicio_mes = datetime.date(ano, mes, 1)
    fim_mes = datetime.date(ano, mes, calendar.monthrange(ano, mes)[1])

    recreio = getattr(solicitacao, "recreio_nas_ferias", None)

    if recreio:
        periodos_recreio = [(recreio.data_inicio, recreio.data_fim)]
    else:
        participacoes = RecreioNasFeriasUnidadeParticipante.objects.filter(
            unidade_educacional=solicitacao.escola,
            liberar_medicao=True,
            recreio_nas_ferias__data_inicio__lte=fim_mes,
            recreio_nas_ferias__data_fim__gte=inicio_mes,
        ).values_list(
            "recreio_nas_ferias__data_inicio",
            "recreio_nas_ferias__data_fim",
        )
        periodos_recreio = list(set(participacoes))

    if not periodos_recreio:
        return dias_lanche_emergencial

    dias_filtrados = []

    for dia in dias_lanche_emergencial:
        data_dia = datetime.date(ano, mes, int(dia))
        dia_no_recreio = _dia_esta_no_recreio(data_dia, periodos_recreio)

        deve_incluir = dia_no_recreio if recreio else not dia_no_recreio

        if deve_incluir:
            dias_filtrados.append(dia)

    return dias_filtrados


def formatar_query_set_alteracao(query_set, mes, ano):
    datas = []
    for alteracao_alimentacao in query_set:
        alteracao = alteracao_alimentacao.get_raw_model.objects.get(
            uuid=alteracao_alimentacao.uuid
        )
        datas_intervalos = alteracao.datas_intervalo.filter(
            data__month=mes, data__year=ano, cancelado=False
        )
        for obj in datas_intervalos:
            if _eh_fim_de_semana(obj.data):
                continue
            datas.append(_formatar_dia(obj.data))
    return list(set(datas))


def get_lista_dias_solicitacoes(params, escola, uuids_solicitacoes_excluidas=None):
    """Retorna dias de solicitações autorizadas no mês/ano informado.

    Args:
        params (dict): Parâmetros de filtro usados em ``SolicitacoesEscola.busca_filtro``.
        escola (Escola): Escola para busca das solicitações autorizadas.

    Returns:
        list[str]: Dias no formato ``DD`` para kit lanche ou lanche emergencial.
    """
    query_set = SolicitacoesEscola.get_autorizados(escola_uuid=escola.uuid)
    query_set = SolicitacoesEscola.busca_filtro(query_set, params)
    query_set = query_set.filter(
        data_evento__month=params["mes"], data_evento__year=params["ano"]
    )
    query_set = query_set.filter(data_evento__lt=obter_data_atual())
    if uuids_solicitacoes_excluidas:
        query_set = query_set.exclude(uuid__in=uuids_solicitacoes_excluidas)  # NOVO
    if params.get("eh_lanche_emergencial", False):
        query_set = query_set.filter(motivo__icontains="Emergencial")
        query_set = remover_duplicados(query_set)
        return formatar_query_set_alteracao(query_set, params["mes"], params["ano"])
    else:
        query_set = remover_duplicados(query_set)
        datas_kits = []
        for obj in query_set:
            datas_kits.append(_formatar_dia(obj.data_evento))
        return datas_kits


def validate_lancamento_kit_lanche(solicitacao, lista_erros):
    """Valida se os kits lanches autorizados possuem lançamento em ``ValorMedicao``.

    A validação considera regras de recreio nas férias para decidir quais dias
    devem ser conferidos (dentro ou fora do período de recreio).

    Args:
        solicitacao (SolicitacaoMedicaoInicial): Solicitação em processo de finalização.
        lista_erros (list[dict]): Lista acumulada de erros de validação.

    Returns:
        list[dict]: Lista de erros sem duplicidades.
    """
    escola = solicitacao.escola
    mes = solicitacao.mes
    ano = solicitacao.ano
    tipo_solicitacao = "Kit Lanche"
    params = {
        "mes": mes,
        "ano": ano,
        "escola_uuid": escola.uuid,
        "tipo_solicitacao": tipo_solicitacao,
    }
    uuids_somente_cei = _uuids_kit_lanche_cemei_somente_cei(escola, mes, ano)
    dias_kit_lanche = get_lista_dias_solicitacoes(
        params, escola, uuids_solicitacoes_excluidas=uuids_somente_cei
    )
    dias_kit_lanche = list(set(dias_kit_lanche))
    dias_kit_lanche = filtrar_dias_anteriores_dezembro(solicitacao, dias_kit_lanche)
    dias_kit_lanche = _filtra_dias_kit_lanche_por_recreio(solicitacao, dias_kit_lanche)
    dias_kit_lanche = filtrar_dias_no_periodo(solicitacao, dias_kit_lanche)

    valores_da_medicao = (
        ValorMedicao.objects.filter(
            medicao__solicitacao_medicao_inicial=solicitacao,
            nome_campo="kit_lanche",
            medicao__grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
            dia__in=dias_kit_lanche,
        )
        .order_by("dia")
        .exclude(valor=None)
        .values_list("dia", flat=True)
    )
    valores_da_medicao = list(set(valores_da_medicao))
    if len(valores_da_medicao) != len(dias_kit_lanche):
        lista_erros.append(
            {
                "periodo_escolar": GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
                "erro": "Restam dias a serem lançados nos Kit Lanches.",
            }
        )
    return erros_unicos(lista_erros)


def _uuids_kit_lanche_cemei_somente_cei(escola, mes, ano):
    """UUIDs de Kit Lanche CEMEI destinados apenas ao público CEI."""
    if not escola.eh_cemei:
        return []
    return list(
        SolicitacaoKitLancheCEMEI.objects.filter(
            escola=escola,
            data__month=mes,
            data__year=ano,
            alunos_cei_e_ou_emei="CEI",
        ).values_list("uuid", flat=True)
    )


def validate_lanche_emergencial(solicitacao, lista_erros):
    """Valida se os lanches emergenciais autorizados possuem lancamento em ``ValorMedicao``.

    A validacao considera regras de recreio nas ferias para decidir quais dias
    devem ser conferidos (dentro ou fora do periodo de recreio).

    Args:
        solicitacao (SolicitacaoMedicaoInicial): Solicitacao em processo de finalizacao.
        lista_erros (list[dict]): Lista acumulada de erros de validacao.

    Returns:
        list[dict]: Lista de erros sem duplicidades.
    """
    escola = solicitacao.escola
    mes = solicitacao.mes
    ano = solicitacao.ano
    tipo_solicitacao = "Alteração"
    eh_lanche_emergencial = True

    params = {
        "mes": mes,
        "ano": ano,
        "escola_uuid": escola.uuid,
        "tipo_solicitacao": tipo_solicitacao,
        "eh_lanche_emergencial": eh_lanche_emergencial,
    }
    dias_lanche_emergencial = get_lista_dias_solicitacoes(params, escola)
    dias_lanche_emergencial = list(set(dias_lanche_emergencial))
    dias_lanche_emergencial = filtrar_dias_anteriores_dezembro(
        solicitacao, dias_lanche_emergencial
    )
    dias_lanche_emergencial = _filtra_dias_lanche_emergencial_por_recreio(
        solicitacao, dias_lanche_emergencial
    )
    dias_lanche_emergencial = filtrar_dias_no_periodo(
        solicitacao, dias_lanche_emergencial
    )

    valores_da_medicao = (
        ValorMedicao.objects.filter(
            medicao__solicitacao_medicao_inicial=solicitacao,
            nome_campo="lanche_emergencial",
            medicao__grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
            dia__in=dias_lanche_emergencial,
        )
        .order_by("dia")
        .exclude(valor=None)
        .values_list("dia", flat=True)
    )
    valores_da_medicao = list(set(valores_da_medicao))
    if len(valores_da_medicao) != len(dias_lanche_emergencial):
        lista_erros.append(
            {
                "periodo_escolar": GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NOS_LANCHES_EMERGENCIAIS.value,
            }
        )
    return erros_unicos(lista_erros)


def get_inclusoes_programas_projetos(solicitacao):
    primeiro_dia_mes = datetime.date(int(solicitacao.ano), int(solicitacao.mes), 1)
    ultimo_dia_mes = get_ultimo_dia_para_validacao(solicitacao)
    inclusoes = (
        solicitacao.escola.inclusoes_alimentacao_continua.filter(
            status="CODAE_AUTORIZADO",
            data_inicial__lte=ultimo_dia_mes,
            data_final__gte=primeiro_dia_mes,
        )
        .exclude(motivo__nome="ETEC")
        .distinct()
    )
    return inclusoes


def get_inclusoes_etec(solicitacao):
    primeiro_dia_mes = datetime.date(int(solicitacao.ano), int(solicitacao.mes), 1)
    ultimo_dia_mes = get_ultimo_dia_para_validacao(solicitacao)
    inclusoes = solicitacao.escola.inclusoes_alimentacao_continua.filter(
        status="CODAE_AUTORIZADO",
        data_inicial__lte=ultimo_dia_mes,
        data_final__gte=primeiro_dia_mes,
        motivo__nome="ETEC",
    ).distinct()
    return inclusoes


def get_filtro_quantidade_periodo_ativa(data):
    return Q(
        encerrado_a_partir_de__isnull=True,
        inclusao_alimentacao_continua__data_final__gte=data,
    ) | Q(encerrado_a_partir_de__gte=data)


def get_filtro_inclusao_continua_ativa(data):
    return Q(
        quantidades_por_periodo__encerrado_a_partir_de__isnull=True,
        data_final__gte=data,
    ) | Q(quantidades_por_periodo__encerrado_a_partir_de__gte=data)


def get_inclusoes_continuas_filtradas(
    inclusoes, data, dia_semana, considerar_dia_semana
):
    filtros = {
        "data_inicial__lte": data,
        "quantidades_por_periodo__cancelado": False,
    }
    if considerar_dia_semana:
        filtros["quantidades_por_periodo__dias_semana__icontains"] = dia_semana
    return inclusoes.filter(
        get_filtro_inclusao_continua_ativa(data), **filtros
    ).distinct()


def append_lanches_nomes_campos(nomes_campos, tipos_alimentacao):
    if TIPOS_ALIMENTACAO.LANCHE.value in tipos_alimentacao:
        nomes_campos.append("lanche")
    if TIPOS_ALIMENTACAO.LANCHE_4H.value in tipos_alimentacao:
        nomes_campos.append("lanche_4h")
    return nomes_campos


def get_tipos_alimentacao(inclusoes, dia_semana, data):
    nomes_campos = ["frequencia"]
    tipos_alimentacao = []
    for inclusao in inclusoes:
        for qp in inclusao.quantidades_periodo.filter(
            get_filtro_quantidade_periodo_ativa(data),
            dias_semana__icontains=dia_semana,
            cancelado=False,
            inclusao_alimentacao_continua__data_inicial__lte=data,
        ):
            tipos_alimentacao += qp.tipos_alimentacao.all().values_list(
                "nome", flat=True
            )
    tipos_alimentacao = list(set(tipos_alimentacao))
    nomes_campos = append_lanches_nomes_campos(nomes_campos, tipos_alimentacao)
    return tipos_alimentacao, nomes_campos


def build_nomes_campos_alimentacoes_programas_e_projetos(inclusoes, dia_semana, data):
    tipos_alimentacao, nomes_campos = get_tipos_alimentacao(inclusoes, dia_semana, data)
    if TIPOS_ALIMENTACAO.REFEICAO.value in tipos_alimentacao:
        nomes_campos.append("refeicao")
        nomes_campos.append("repeticao_refeicao")
    if TIPOS_ALIMENTACAO.SOBREMESA.value in tipos_alimentacao:
        nomes_campos.append("sobremesa")
        nomes_campos.append("repeticao_sobremesa")
    return nomes_campos


def valida_campo_a_campo_alimentacao_continua(
    periodo_com_erro, nomes_campos, medicao_programas_projetos, categoria, dia, eh_emebs
):
    campos_infantil_ou_fundamental = [ValorMedicao.NA]
    if eh_emebs:
        campos_infantil_ou_fundamental = [ValorMedicao.FUNDAMENTAL]
        escola = medicao_programas_projetos.solicitacao_medicao_inicial.escola
        if escola.quantidade_alunos_emebs_infantil > 0:
            campos_infantil_ou_fundamental.append(ValorMedicao.INFANTIL)
    for nome_campo in nomes_campos:
        for campo_infantil_ou_fundamental in campos_infantil_ou_fundamental:
            if not medicao_programas_projetos.valores_medicao.filter(
                categoria_medicao=categoria,
                nome_campo=nome_campo,
                dia=f"{dia:02d}",
                infantil_ou_fundamental=campo_infantil_ou_fundamental,
            ).exists():
                periodo_com_erro = True
                continue
    return periodo_com_erro


def _dias_no_periodo_da_medicao(medicao, quantidade_dias_mes) -> list[int]:
    """Dias do mês (int) dentro do período de apontamento da solicitação da
    medição; todos os dias quando não há medição."""
    dias = list(range(1, quantidade_dias_mes + 1))
    if not medicao:
        return dias
    return filtrar_dias_no_periodo(medicao.solicitacao_medicao_inicial, dias)


def valida_alimentacoes_solicitacoes_continuas(
    ano,
    mes,
    inclusoes,
    escola,
    quantidade_dias_mes,
    medicao_programas_projetos,
    escola_sem_alunos_regulares=False,
    eh_emebs=False,
):
    periodo_com_erro = False
    categoria = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    dias_suspensos = (
        get_dias_com_suspensao(medicao_programas_projetos.solicitacao_medicao_inicial)
        if medicao_programas_projetos
        else []
    )
    dias_no_periodo = _dias_no_periodo_da_medicao(
        medicao_programas_projetos, quantidade_dias_mes
    )
    for dia in dias_no_periodo:
        feriados = calendario.holidays(int(ano))
        if dia in [
            feriado[0].day for feriado in feriados if feriado[0].month == int(mes)
        ]:
            continue
        if f"{dia:02d}" in dias_suspensos:
            continue
        data = datetime.date(year=int(ano), month=int(mes), day=dia)
        dia_semana = data.weekday()
        considerar_dia_semana = not (
            escola_sem_alunos_regulares
            and medicao_programas_projetos.nome_periodo_grupo == "ETEC"
        )
        inclusoes_filtradas = get_inclusoes_continuas_filtradas(
            inclusoes, data, dia_semana, considerar_dia_semana
        )
        nomes_campos = build_nomes_campos_alimentacoes_programas_e_projetos(
            inclusoes_filtradas, dia_semana, data
        )
        if (
            periodo_com_erro
            or not inclusoes_filtradas.exists()
            or not escola.calendario.filter(
                data=data, periodo_escolar__isnull=True
            ).exists()
            or not escola.calendario.get(
                data=data, periodo_escolar__isnull=True
            ).dia_letivo
        ):
            continue
        periodo_com_erro = valida_campo_a_campo_alimentacao_continua(
            periodo_com_erro,
            nomes_campos,
            medicao_programas_projetos,
            categoria,
            dia,
            eh_emebs,
        )
    return periodo_com_erro


def get_inclusoes_continuas_filtradas_emei_cemei(
    escola_sem_alunos_regulares, medicao_programas_projetos, inclusoes, data, dia_semana
):
    considerar_dia_semana = not (
        escola_sem_alunos_regulares
        and medicao_programas_projetos.nome_periodo_grupo == "ETEC"
    )
    return get_inclusoes_continuas_filtradas(
        inclusoes, data, dia_semana, considerar_dia_semana
    )


def valida_alimentacoes_solicitacoes_continuas_emei_cemei(
    ano,
    mes,
    inclusoes,
    escola,
    quantidade_dias_mes,
    medicao_programas_projetos,
    escola_sem_alunos_regulares=False,
):
    periodo_com_erro = False
    categoria = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)

    for dia in range(1, quantidade_dias_mes + 1):
        feriados = calendario.holidays(int(ano))
        if dia in [
            feriado[0].day for feriado in feriados if feriado[0].month == int(mes)
        ]:
            continue
        data = datetime.date(year=int(ano), month=int(mes), day=dia)
        dia_semana = data.weekday()
        inclusoes_filtradas = get_inclusoes_continuas_filtradas_emei_cemei(
            escola_sem_alunos_regulares,
            medicao_programas_projetos,
            inclusoes,
            data,
            dia_semana,
        )
        if (
            periodo_com_erro
            or not inclusoes_filtradas.exists()
            or (
                not escola.calendario.filter(data=data).first().dia_letivo
                and not inclusoes_filtradas.exists()
            )
        ):
            continue
        nomes_campos = build_nomes_campos_alimentacoes_programas_e_projetos(
            inclusoes_filtradas, dia_semana, data
        )
        for nome_campo in nomes_campos:
            if not medicao_programas_projetos.valores_medicao.filter(
                categoria_medicao=categoria,
                nome_campo=nome_campo,
                dia=f"{dia:02d}",
            ).exists():
                periodo_com_erro = True
                continue
    return periodo_com_erro


def get_nomes_campos_categoria(nomes_campos, classificacao, categorias, inclusao=None):
    if "ENTERAL" in classificacao.nome or "AMINOÁCIDOS" in classificacao.nome:
        categoria = categorias.get(
            nome__icontains=ClassificacaoDieta.CLASSIFICACAO_CONTEM_ENTERAL
        )
        if "refeicao" not in nomes_campos and (
            not inclusao or "refeicao" in inclusao["linhas_da_tabela"]
        ):
            nomes_campos.append("refeicao")
    else:
        categoria = categorias.exclude(
            nome__icontains=ClassificacaoDieta.CLASSIFICACAO_CONTEM_ENTERAL
        ).get(nome__icontains=classificacao.nome)
        if "refeicao" in nomes_campos:
            nomes_campos.remove("refeicao")
    return nomes_campos, categoria


def inclusoes_tem_lanche_4h(inclusoes_filtradas, dia_semana, data):
    tipos_alimentacao = []
    for inclusao in inclusoes_filtradas:
        for qp in inclusao.quantidades_por_periodo.filter(
            get_filtro_quantidade_periodo_ativa(data),
            dias_semana__icontains=dia_semana,
            cancelado=False,
            inclusao_alimentacao_continua__data_inicial__lte=data,
        ):
            [
                tipos_alimentacao.append(tipo_alimentacao.nome)
                for tipo_alimentacao in qp.tipos_alimentacao.all()
            ]
    return TIPOS_ALIMENTACAO.LANCHE_4H.value in tipos_alimentacao


def tratar_nomes_campos_periodo_com_erro(
    nomes_campos,
    medicao_programas_projetos,
    categoria,
    dia,
    data,
    escola_sem_alunos_regulares,
    periodo_com_erro_dieta,
    inclusoes_filtradas,
    dia_semana,
    infantil_ou_fundamental=ValorMedicao.NA,
):
    tipos_alimentacao_inclusoes, _ = get_tipos_alimentacao(
        inclusoes_filtradas, dia_semana, data
    )
    tipos_alimentacao_inclusoes_normalizados = [
        unicodedata.normalize("NFD", nome.replace(" ", "_").lower())
        .encode("ascii", "ignore")
        .decode("utf-8")
        for nome in tipos_alimentacao_inclusoes
    ]
    if not any(
        item in tipos_alimentacao_inclusoes_normalizados for item in nomes_campos
    ):
        return periodo_com_erro_dieta
    nomes_campos_ = ["frequencia"] + [
        item
        for item in tipos_alimentacao_inclusoes_normalizados
        if item in nomes_campos
    ]
    for nome_campo in nomes_campos_:
        if (
            not inclusoes_tem_lanche_4h(inclusoes_filtradas, dia_semana, data)
            and nome_campo == "lanche_4h"
        ):
            continue
        if not medicao_programas_projetos.valores_medicao.filter(
            categoria_medicao=categoria,
            nome_campo=nome_campo,
            dia=f"{dia:02d}",
            infantil_ou_fundamental=infantil_ou_fundamental,
        ).exists():
            if (
                escola_sem_alunos_regulares
                and not medicao_programas_projetos.valores_medicao.filter(
                    categoria_medicao=categoria,
                    nome_campo="dietas_autorizadas",
                    dia=f"{dia:02d}",
                    valor__gt=0,
                    infantil_ou_fundamental=infantil_ou_fundamental,
                )
            ):
                continue
            periodo_com_erro_dieta = True
            continue
    return periodo_com_erro_dieta


def incluir_lanche_e_ou_lanche_4h_sol_continuas(nomes_campos, escola, medicao):
    tipos_alimentacao = list(
        VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.filter(
            tipo_unidade_escolar=escola.tipo_unidade,
            periodo_escolar__in=escola.periodos_escolares(
                ano=medicao.solicitacao_medicao_inicial.ano,
                mes=medicao.solicitacao_medicao_inicial.mes,
            ),
        )
        .values_list("tipos_alimentacao__nome", flat=True)
        .distinct()
    )
    if (
        TIPOS_ALIMENTACAO.LANCHE_4H.value in tipos_alimentacao
        and "lanche_4h" not in nomes_campos
    ):
        nomes_campos.append("lanche_4h")
    if (
        TIPOS_ALIMENTACAO.LANCHE.value in tipos_alimentacao
        and "lanche_4h" not in nomes_campos
    ):
        nomes_campos.append("lanche")

    return nomes_campos


def valida_dietas_solicitacoes_continuas(
    escola,
    mes,
    ano,
    quantidade_dias_mes,
    inclusoes,
    medicao_programas_projetos,
    escola_sem_alunos_regulares=False,
    infantil_ou_fundamental=ValorMedicao.NA,
):
    periodo_com_erro_dieta = False
    categorias = CategoriaMedicao.objects.filter(nome__icontains="dieta")
    nomes_campos = ["frequencia"]
    logs_dietas_autorizadas_no_mes = escola.logs_dietas_autorizadas.filter(
        data__month=mes,
        data__year=ano,
        quantidade__gt=0,
        periodo_escolar__nome=None,
        infantil_ou_fundamental=infantil_ou_fundamental,
    ).exclude(classificacao__nome=ClassificacaoDieta.TIPO_C)
    ids_categorias_existentes_no_mes = list(
        set(
            logs_dietas_autorizadas_no_mes.values_list(
                "classificacao", flat=True
            ).distinct()
        )
    )
    classificacoes = ClassificacaoDieta.objects.filter(
        id__in=ids_categorias_existentes_no_mes
    )
    dias_suspensos = (
        get_dias_com_suspensao(medicao_programas_projetos.solicitacao_medicao_inicial)
        if medicao_programas_projetos
        else []
    )
    for classificacao in classificacoes:
        nomes_campos, categoria = get_nomes_campos_categoria(
            nomes_campos, classificacao, categorias
        )
        nomes_campos = incluir_lanche_e_ou_lanche_4h_sol_continuas(
            nomes_campos, escola, medicao_programas_projetos
        )
        for dia in _dias_no_periodo_da_medicao(
            medicao_programas_projetos, quantidade_dias_mes
        ):
            feriados = calendario.holidays(int(ano))
            numero_alunos_log_dieta_do_dia = _get_numero_alunos(
                logs_dietas_autorizadas_no_mes, dia, classificacao
            )
            if (
                dia
                in [
                    feriado[0].day
                    for feriado in feriados
                    if feriado[0].month == int(mes)
                ]
                or numero_alunos_log_dieta_do_dia == 0
                or f"{dia:02d}" in dias_suspensos
            ):
                continue
            data = datetime.date(year=int(ano), month=int(mes), day=dia)
            dia_semana = data.weekday()
            inclusoes_filtradas = get_inclusoes_continuas_filtradas(
                inclusoes,
                data,
                dia_semana,
                True,
            )
            if (
                periodo_com_erro_dieta
                or not inclusoes_filtradas.exists()
                or (
                    not inclusoes_filtradas.exists()
                    and not escola.calendario.filter(data=data).first().dia_letivo
                )
            ):
                continue
            periodo_com_erro_dieta = tratar_nomes_campos_periodo_com_erro(
                nomes_campos,
                medicao_programas_projetos,
                categoria,
                dia,
                data,
                escola_sem_alunos_regulares,
                periodo_com_erro_dieta,
                inclusoes_filtradas,
                dia_semana,
                infantil_ou_fundamental,
            )
    return periodo_com_erro_dieta


def valida_dietas_solicitacoes_continuas_emei_cemei(
    escola,
    mes,
    ano,
    quantidade_dias_mes,
    inclusoes,
    medicao_programas_projetos,
    escola_sem_alunos_regulares=False,
):
    periodo_com_erro_dieta = False

    categorias = CategoriaMedicao.objects.filter(nome__icontains="dieta")
    nomes_campos = ["frequencia"]
    ids_categorias_existentes_no_mes = list(
        set(
            escola.logs_dietas_autorizadas.filter(
                data__month=mes, data__year=ano, quantidade__gt=0
            )
            .exclude(classificacao__nome=ClassificacaoDieta.TIPO_C)
            .values_list("classificacao", flat=True)
            .distinct()
        )
    )
    classificacoes = ClassificacaoDieta.objects.filter(
        id__in=ids_categorias_existentes_no_mes
    )
    for classificacao in classificacoes:
        nomes_campos, categoria = get_nomes_campos_categoria(
            nomes_campos, classificacao, categorias
        )
        for dia in range(1, quantidade_dias_mes + 1):
            feriados = calendario.holidays(int(ano))
            if dia in [
                feriado[0].day for feriado in feriados if feriado[0].month == int(mes)
            ]:
                continue
            data = datetime.date(year=int(ano), month=int(mes), day=dia)
            dia_semana = data.weekday()
            inclusoes_filtradas = get_inclusoes_continuas_filtradas(
                inclusoes,
                data,
                dia_semana,
                True,
            )
            log_do_dia_maior_que_zero = LogQuantidadeDietasAutorizadas.objects.filter(
                escola=escola,
                data=datetime.datetime(int(ano), int(mes), dia).date(),
                classificacao=classificacao,
                periodo_escolar__isnull=True,
                quantidade__gt=0,
                cei_ou_emei="N/A",
            )
            if (
                periodo_com_erro_dieta
                or not inclusoes_filtradas.exists()
                or (
                    not escola.calendario.filter(data=data).first().dia_letivo
                    and not inclusoes_filtradas.exists()
                )
                or not log_do_dia_maior_que_zero.exists()
            ):
                continue
            periodo_com_erro_dieta = tratar_nomes_campos_periodo_com_erro(
                nomes_campos,
                medicao_programas_projetos,
                categoria,
                dia,
                data,
                escola_sem_alunos_regulares,
                periodo_com_erro_dieta,
                inclusoes_filtradas,
                dia_semana,
            )
    return periodo_com_erro_dieta


def validate_solicitacoes_continuas(
    solicitacao,
    lista_erros,
    inclusoes,
    medicao,
    nome_secao,
    valida_dietas,
    escola_sem_alunos_regulares=False,
    eh_emebs=False,
):
    periodo_com_erro_dieta = False
    quantidade_dias_mes = get_quantidade_dias_para_validacao(solicitacao)
    periodo_com_erro = valida_alimentacoes_solicitacoes_continuas(
        solicitacao.ano,
        solicitacao.mes,
        inclusoes,
        solicitacao.escola,
        quantidade_dias_mes,
        medicao,
        escola_sem_alunos_regulares,
        eh_emebs,
    )
    if valida_dietas:
        if not eh_emebs:
            periodo_com_erro_dieta = valida_dietas_solicitacoes_continuas(
                solicitacao.escola,
                solicitacao.mes,
                solicitacao.ano,
                quantidade_dias_mes,
                inclusoes,
                medicao,
                escola_sem_alunos_regulares,
                ValorMedicao.NA,
            )

        else:
            periodo_com_erro_dieta = valida_dietas_solicitacoes_continuas(
                solicitacao.escola,
                solicitacao.mes,
                solicitacao.ano,
                quantidade_dias_mes,
                inclusoes,
                medicao,
                escola_sem_alunos_regulares,
                ValorMedicao.INFANTIL,
            ) or valida_dietas_solicitacoes_continuas(
                solicitacao.escola,
                solicitacao.mes,
                solicitacao.ano,
                quantidade_dias_mes,
                inclusoes,
                medicao,
                escola_sem_alunos_regulares,
                ValorMedicao.FUNDAMENTAL,
            )

    if periodo_com_erro_dieta:
        lista_erros.append(
            {
                "periodo_escolar": nome_secao,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
            }
        )

    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": nome_secao,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return erros_unicos(lista_erros)


def validate_solicitacoes_continuas_emei_cemei(
    solicitacao,
    lista_erros,
    inclusoes,
    medicao,
    nome_secao,
    valida_dietas,
    escola_sem_alunos_regulares=False,
):
    periodo_com_erro_dieta = False
    quantidade_dias_mes = get_quantidade_dias_para_validacao(solicitacao)

    periodo_com_erro = valida_alimentacoes_solicitacoes_continuas_emei_cemei(
        solicitacao.ano,
        solicitacao.mes,
        inclusoes,
        solicitacao.escola,
        quantidade_dias_mes,
        medicao,
        escola_sem_alunos_regulares,
    )
    if valida_dietas:
        periodo_com_erro_dieta = valida_dietas_solicitacoes_continuas_emei_cemei(
            solicitacao.escola,
            solicitacao.mes,
            solicitacao.ano,
            quantidade_dias_mes,
            inclusoes,
            medicao,
            escola_sem_alunos_regulares,
        )

    if periodo_com_erro_dieta:
        lista_erros.append(
            {
                "periodo_escolar": nome_secao,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
            }
        )

    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": nome_secao,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return erros_unicos(lista_erros)


def validate_solicitacoes_programas_e_projetos(solicitacao, lista_erros):
    inclusoes = get_inclusoes_programas_projetos(solicitacao)

    if not inclusoes:
        return lista_erros

    medicao_programas_projetos = solicitacao.get_medicao_programas_e_projetos

    if not medicao_programas_projetos:
        return lista_erros

    lista_erros = validate_solicitacoes_continuas(
        solicitacao,
        lista_erros,
        inclusoes,
        medicao_programas_projetos,
        GrupoMedicao.PROGRAMAS_E_PROJETOS,
        True,
    )

    lista_erros = valida_programas_e_projetos_periodos_zero(
        solicitacao, medicao_programas_projetos, lista_erros
    )

    return erros_unicos(lista_erros)


# TODO: adicionar testes unitarios
def _validate_solicitacoes_programas_e_projetos_emei_cemei(
    solicitacao, lista_erros, medicao
):
    inclusoes = get_inclusoes_programas_projetos(solicitacao)

    if inclusoes:
        lista_erros = validate_solicitacoes_continuas_emei_cemei(
            solicitacao,
            lista_erros,
            inclusoes,
            medicao,
            GrupoMedicao.PROGRAMAS_E_PROJETOS,
            True,
        )

    lista_erros = validate_cemei_evento_especifico_programas(
        solicitacao, medicao, lista_erros
    )

    lista_erros = valida_programas_e_projetos_periodos_zero(
        solicitacao, medicao, lista_erros
    )

    return erros_unicos(lista_erros)


def validate_cemei_evento_especifico_programas(solicitacao, medicao, lista_erros):
    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)
    primeiro_dia_mes = datetime.date(ano, mes, 1)
    ultimo_dia_mes = get_ultimo_dia_para_validacao(solicitacao)

    cemei_evento_qs = InclusaoDeAlimentacaoCEMEI.objects.filter(
        escola=solicitacao.escola,
        status="CODAE_AUTORIZADO",
        dias_motivos_da_inclusao_cemei__motivo__nome=MotivoInclusaoNormal.EVENTO_ESPECIFICO,
        dias_motivos_da_inclusao_cemei__data__gte=primeiro_dia_mes,
        dias_motivos_da_inclusao_cemei__data__lte=ultimo_dia_mes,
        dias_motivos_da_inclusao_cemei__cancelado=False,
        quantidade_alunos_emei_da_inclusao_cemei__isnull=False,
    ).distinct()

    if not cemei_evento_qs.exists():
        return lista_erros

    categoria = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    periodo_com_erro = any(
        _valida_uma_inclusao_cemei_evento_especifico(
            inc, primeiro_dia_mes, ultimo_dia_mes, medicao, categoria
        )
        for inc in cemei_evento_qs
    )

    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": GrupoMedicao.PROGRAMAS_E_PROJETOS,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )

    return erros_unicos(lista_erros)


def _valida_uma_inclusao_cemei_evento_especifico(
    inc, primeiro_dia_mes, ultimo_dia_mes, medicao, categoria
):
    dias_evento = inc.dias_motivos_da_inclusao_cemei.filter(
        motivo__nome=MotivoInclusaoNormal.EVENTO_ESPECIFICO,
        cancelado=False,
        data__gte=primeiro_dia_mes,
        data__lte=ultimo_dia_mes,
    ).values_list("data", flat=True)

    tipos_alimentacao = set()
    for qe in inc.quantidade_alunos_emei_da_inclusao_cemei.all():
        tipos_alimentacao.update(
            qe.tipos_alimentacao.all().values_list("nome", flat=True)
        )
    tipos_alimentacao = list(tipos_alimentacao)
    if not tipos_alimentacao:
        return False

    nomes_campos = _build_nomes_campos_cemei_evento(tipos_alimentacao)

    for data_evento in dias_evento:
        dia_str = f"{data_evento.day:02d}"
        for nome_campo in nomes_campos:
            if not medicao.valores_medicao.filter(
                categoria_medicao=categoria,
                nome_campo=nome_campo,
                dia=dia_str,
            ).exists():
                return True

    return False


def _build_nomes_campos_cemei_evento(tipos_alimentacao):
    nomes_campos = ["frequencia"]
    nomes_campos = append_lanches_nomes_campos(nomes_campos, tipos_alimentacao)
    if TIPOS_ALIMENTACAO.REFEICAO.value in tipos_alimentacao:
        nomes_campos.append("refeicao")
        nomes_campos.append("repeticao_refeicao")
    if TIPOS_ALIMENTACAO.SOBREMESA.value in tipos_alimentacao:
        nomes_campos.append("sobremesa")
        nomes_campos.append("repeticao_sobremesa")
    return nomes_campos


def validate_solicitacoes_etec(solicitacao, lista_erros):
    inclusoes = get_inclusoes_etec(solicitacao)

    if not inclusoes:
        return lista_erros

    medicao_etec = solicitacao.get_medicao_etec

    if not medicao_etec:
        return lista_erros

    return validate_solicitacoes_continuas(
        solicitacao, lista_erros, inclusoes, medicao_etec, "ETEC", False
    )


def valida_medicoes_inexistentes_escola_sem_alunos_regulares(solicitacao, lista_erros):
    periodos_escolares_comuns_com_inclusoes_normais = (
        get_periodos_escolares_comuns_com_inclusoes_normais(solicitacao)
    )
    for periodo_escolar in periodos_escolares_comuns_com_inclusoes_normais:
        if not solicitacao.medicoes.filter(
            periodo_escolar__nome=periodo_escolar.nome
        ).exists():
            lista_erros.append(
                {
                    "periodo_escolar": periodo_escolar.nome,
                    "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
                }
            )
    lista_erros = (
        valida_medicao_programas_e_projetos_inexistente_escola_sem_alunos_regulares(
            solicitacao, lista_erros
        )
    )
    lista_erros = valida_medicao_etec_inexistente_escola_sem_alunos_regulares(
        solicitacao, lista_erros
    )
    return lista_erros


def _normalizar_nome_campo_escola_aberta(nome):
    nome_sem_acentos = "".join(
        caractere
        for caractere in unicodedata.normalize("NFD", nome)
        if not unicodedata.combining(caractere)
    )
    return nome_sem_acentos.lower().replace(" ", "_")


def _obter_linhas_escola_aberta(unidade):
    linhas = []
    for nome in unidade.tipos_alimentacao.values_list("nome", flat=True):
        nome_campo = _normalizar_nome_campo_escola_aberta(nome)
        linhas.append(nome_campo)
        if nome_campo == "refeicao":
            linhas.append("repeticao_refeicao")
        if nome_campo == "sobremesa":
            linhas.append("repeticao_sobremesa")
    return list(dict.fromkeys(linhas))


def _obter_dias_liberados_escola_aberta(unidade, mes, ano):
    cadastro = unidade.escola_aberta
    primeiro_dia_mes = datetime.date(ano, mes, 1)
    ultimo_dia_mes = get_ultimo_dia_mes(primeiro_dia_mes)
    data_inicial = max(cadastro.data_inicial, primeiro_dia_mes)
    data_final = min(cadastro.data_final, ultimo_dia_mes)
    dias_semana = {int(dia) for dia in cadastro.dias_semana}
    hoje = obter_data_atual()
    dias = []

    dia = data_inicial
    while dia <= data_final:
        if dia.weekday() in dias_semana and dia < hoje:
            dias.append(f"{dia.day:02d}")
        dia += datetime.timedelta(days=1)

    return dias


def validate_lancamento_alimentacoes_escola_aberta(solicitacao, lista_erros):
    escola = solicitacao.escola
    if not (escola.eh_emef or escola.eh_ceu_gestao):
        return lista_erros

    mes = int(solicitacao.mes)
    ano = int(solicitacao.ano)
    unidade = obter_unidade_escola_aberta_por_mes_ano(escola.uuid, mes, ano)
    if not unidade:
        return lista_erros

    dias_liberados = _obter_dias_liberados_escola_aberta(unidade, mes, ano)
    dias_liberados = filtrar_dias_no_periodo(solicitacao, dias_liberados)
    linhas = _obter_linhas_escola_aberta(unidade)
    if not dias_liberados or not linhas:
        return lista_erros

    medicao = solicitacao.medicoes.filter(
        grupo__nome=GrupoMedicao.ESCOLA_ABERTA
    ).first()
    if not medicao:
        lista_erros.append(
            {
                "periodo_escolar": GrupoMedicao.ESCOLA_ABERTA,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
        return lista_erros

    categoria_medicao = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    valores_preenchidos = set(
        medicao.valores_medicao.filter(categoria_medicao=categoria_medicao)
        .exclude(valor__in=["", None])
        .values_list("nome_campo", "dia")
    )

    if any(
        (linha, dia) not in valores_preenchidos
        for linha in linhas
        for dia in dias_liberados
    ):
        lista_erros.append(
            {
                "periodo_escolar": GrupoMedicao.ESCOLA_ABERTA,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )

    return lista_erros


def validate_finalizacao_sem_lancamentos_escola_aberta(solicitacao, lista_erros):
    escola = solicitacao.escola
    if not (escola.eh_emef or escola.eh_ceu_gestao):
        return lista_erros

    unidade = obter_unidade_escola_aberta_por_mes_ano(
        escola.uuid, int(solicitacao.mes), int(solicitacao.ano)
    )
    if unidade:
        lista_erros.append(
            {
                "periodo_escolar": GrupoMedicao.ESCOLA_ABERTA,
                "erro": "Existem atendimentos de Escola Aberta cadastrados no período. "
                "Não é possível finalizar a medição sem lançamentos.",
            }
        )

    return lista_erros


def validate_lancamento_alimentacoes_inclusoes_escola_sem_alunos_regulares(
    solicitacao, lista_erros
):
    categoria_medicao = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    lista_inclusoes = filtrar_inclusoes_anteriores_dezembro(
        solicitacao,
        get_lista_dias_inclusoes_escola_sem_alunos_regulares(solicitacao),
    )
    for inclusao in lista_inclusoes:
        lista_erros = buscar_valores_lancamento_inclusoes(
            inclusao, solicitacao, categoria_medicao, lista_erros
        )
    return erros_unicos(lista_erros)


def validate_lancamento_dietas_inclusoes_escola_sem_alunos_regulares(
    solicitacao, lista_erros
):
    ano = solicitacao.ano
    mes = solicitacao.mes
    escola = solicitacao.escola
    lista_inclusoes = filtrar_inclusoes_anteriores_dezembro(
        solicitacao,
        get_lista_dias_inclusoes_escola_sem_alunos_regulares(solicitacao),
    )
    categorias_dietas = CategoriaMedicao.objects.filter(nome__icontains="dieta")
    ids_categorias_existentes_no_mes = list(
        set(
            escola.logs_dietas_autorizadas.filter(
                data__month=mes, data__year=ano, quantidade__gt=0
            )
            .exclude(classificacao__nome=ClassificacaoDieta.TIPO_C)
            .values_list("classificacao", flat=True)
            .distinct()
        )
    )
    classificacoes = ClassificacaoDieta.objects.filter(
        id__in=ids_categorias_existentes_no_mes
    )
    for classificacao in classificacoes:
        for inclusao in lista_inclusoes:
            nomes_campos = ["frequencia"]
            nomes_campos, categoria = get_nomes_campos_categoria(
                nomes_campos, classificacao, categorias_dietas, inclusao
            )
            nomes_campos = incluir_lanche(
                nomes_campos, "lanche", lista_inclusoes, inclusao
            )
            nomes_campos = incluir_lanche(
                nomes_campos, "lanche_4h", lista_inclusoes, inclusao
            )
            if nomes_campos == ["frequencia"]:
                continue
            lista_erros = buscar_valores_lancamento_dietas_inclusoes(
                inclusao, solicitacao, categoria, lista_erros, list(set(nomes_campos))
            )
    return erros_unicos(lista_erros)


def valida_medicao_programas_e_projetos_inexistente_escola_sem_alunos_regulares(
    solicitacao, lista_erros
):
    inclusoes = get_inclusoes_programas_projetos(solicitacao)
    if not inclusoes:
        return lista_erros

    medicao_programas_projetos = solicitacao.get_medicao_programas_e_projetos
    if not medicao_programas_projetos:
        lista_erros.append(
            {
                "periodo_escolar": GrupoMedicao.PROGRAMAS_E_PROJETOS,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def validate_solicitacoes_programas_e_projetos_escola_sem_alunos_regulares(
    solicitacao, lista_erros
):
    inclusoes = get_inclusoes_programas_projetos(solicitacao)
    medicao_programas_projetos = solicitacao.get_medicao_programas_e_projetos
    if not inclusoes or not medicao_programas_projetos:
        return lista_erros

    return validate_solicitacoes_continuas(
        solicitacao,
        lista_erros,
        inclusoes,
        medicao_programas_projetos,
        GrupoMedicao.PROGRAMAS_E_PROJETOS,
        valida_dietas=True,
        escola_sem_alunos_regulares=True,
        eh_emebs=False,
    )


def validate_solicitacoes_programas_e_projetos_emebs(solicitacao, lista_erros):
    inclusoes = get_inclusoes_programas_projetos(solicitacao)
    medicao_programas_projetos = solicitacao.get_medicao_programas_e_projetos
    if not inclusoes or not medicao_programas_projetos:
        return lista_erros

    lista_erros = validate_solicitacoes_continuas(
        solicitacao,
        lista_erros,
        inclusoes,
        medicao_programas_projetos,
        GrupoMedicao.PROGRAMAS_E_PROJETOS,
        True,
        False,
        True,
    )

    lista_erros = valida_programas_e_projetos_periodos_zero_emebs(
        solicitacao, medicao_programas_projetos, lista_erros
    )

    return erros_unicos(lista_erros)


def valida_medicao_etec_inexistente_escola_sem_alunos_regulares(
    solicitacao, lista_erros
):
    inclusoes = get_inclusoes_etec(solicitacao)
    if not inclusoes:
        return lista_erros

    medicao_etec = solicitacao.get_medicao_etec
    if not medicao_etec:
        lista_erros.append(
            {
                "periodo_escolar": "ETEC",
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def validate_solicitacoes_etec_escola_sem_alunos_regulares(solicitacao, lista_erros):
    inclusoes = get_inclusoes_etec(solicitacao)
    medicao_etec = solicitacao.get_medicao_etec
    if not inclusoes or not medicao_etec:
        return lista_erros

    return validate_solicitacoes_continuas(
        solicitacao, lista_erros, inclusoes, medicao_etec, "ETEC", False, True
    )


# TODO: adicionar testes unitarios
def _validate_medicao_cei_cemei(
    lista_erros,
    medicao,
    escola,
    mes,
    ano,
    dias_letivos,
    categoria_alimentacao,
    dias_nao_letivos,
    inclusoes,
):
    categorias_dieta = CategoriaMedicao.objects.exclude(
        nome__icontains=CategoriaMedicao.ALIMENTACAO
    ).exclude(nome__icontains="ENTERAL")
    faixas_etarias = FaixaEtaria.objects.filter(ativo=True)
    logs_faixas_etarias = LogAlunosMatriculadosFaixaEtariaDia.objects.filter(
        escola=escola, data__month=mes, data__year=ano
    )
    logs_faixas_etarias_dict = list(
        set(
            logs_faixas_etarias.values_list(
                "data", "periodo_escolar_id", "faixa_etaria_id", "quantidade"
            ).distinct()
        )
    )
    logs_dietas_autorizadas = LogQuantidadeDietasAutorizadasCEI.objects.filter(
        escola=escola, data__month=mes, data__year=ano
    )
    logs_dietas_autorizadas_dict = list(
        set(
            logs_dietas_autorizadas.values_list(
                "data",
                "periodo_escolar_id",
                "faixa_etaria_id",
                "quantidade",
                "classificacao_id",
            ).distinct()
        )
    )
    lista_erros = validate_lancamento_alimentacoes_medicao_cei_cemei(
        lista_erros,
        dias_letivos,
        medicao,
        faixas_etarias,
        logs_faixas_etarias_dict,
        ano,
        mes,
        categoria_alimentacao,
    )
    if medicao.nome_periodo_grupo.upper() == "INTEGRAL":
        dias_kit_lanche = _get_dias_kit_lanche_passeio_cei(
            medicao.solicitacao_medicao_inicial
        )
        lista_erros = validate_lancamento_kit_lanche_passeio_cei(
            medicao,
            dias_kit_lanche,
            lista_erros,
        )
    else:
        dias_kit_lanche = {}
    lista_erros = validate_lancamento_inclusoes_cei_cemei(
        lista_erros,
        ano,
        mes,
        inclusoes,
        faixas_etarias,
        categoria_alimentacao,
        dias_nao_letivos,
        logs_faixas_etarias,
        medicao,
    )
    lista_erros = validate_lancamento_dietas_cei_cemei(
        lista_erros,
        mes,
        ano,
        categorias_dieta,
        faixas_etarias,
        logs_dietas_autorizadas_dict,
        dias_letivos,
        medicao,
    )
    if dias_kit_lanche:
        lista_erros = validate_lancamento_dietas_kit_lanche_passeio_cei(
            medicao,
            dias_kit_lanche,
            lista_erros,
            categorias_dieta,
            logs_dietas_autorizadas_dict,
        )
    lista_erros = validate_lancamento_inclusoes_dietas_cei_cemei(
        lista_erros,
        mes,
        ano,
        inclusoes,
        categorias_dieta,
        dias_nao_letivos,
        faixas_etarias,
        logs_dietas_autorizadas,
        medicao,
    )
    return lista_erros


# TODO: adicionar testes unitarios
def _validate_medicao_emei_cemei(
    lista_erros,
    solicitacao,
    escola,
    categoria_alimentacao,
    dias_letivos,
    inclusoes,
    medicao,
    mes,
    ano,
    dias_nao_letivos,
):
    categorias_dieta = CategoriaMedicao.objects.exclude(
        nome__icontains=CategoriaMedicao.ALIMENTACAO
    )
    logs_dietas_autorizadas = LogQuantidadeDietasAutorizadas.objects.filter(
        escola=escola,
        data__month=mes,
        data__year=ano,
        **_filtro_cei_ou_emei_dietas_emei_cemei(medicao),
    )
    logs_dietas_autorizadas_dict = list(
        set(
            logs_dietas_autorizadas.values_list(
                "data",
                "periodo_escolar_id",
                "quantidade",
                "classificacao_id",
            ).distinct()
        )
    )
    lista_erros = validate_lancamento_alimentacoes_medicao_emei_cemei(
        solicitacao, lista_erros, escola, categoria_alimentacao, dias_letivos, medicao
    )
    lista_erros = validate_lancamento_inclusoes_emei_cemei(
        solicitacao, lista_erros, inclusoes, escola, categoria_alimentacao, medicao
    )
    lista_erros = validate_lancamento_dietas_emei_cemei(
        lista_erros,
        mes,
        ano,
        categorias_dieta,
        dias_letivos,
        logs_dietas_autorizadas_dict,
        medicao,
    )
    lista_erros = validate_lancamento_inclusoes_dietas_emei_cemei(
        lista_erros,
        inclusoes,
        categorias_dieta,
        dias_nao_letivos,
        mes,
        ano,
        logs_dietas_autorizadas_dict,
        medicao,
    )
    return lista_erros


def _get_contexto_validacao_cemei(solicitacao):
    escola = solicitacao.escola
    mes = solicitacao.mes
    ano = solicitacao.ano
    categoria_alimentacao = CategoriaMedicao.objects.get(
        nome=CategoriaMedicao.ALIMENTACAO
    )
    dias_letivos = list(
        DiaCalendario.objects.filter(
            escola=escola,
            data__month=mes,
            data__year=ano,
            dia_letivo=True,
            periodo_escolar__isnull=True,
        ).values_list("data__day", flat=True)
    )
    dias_letivos_uteis = filtrar_dias_letivos(dias_letivos, int(mes), int(ano))
    dias_suspensos = get_dias_com_suspensao(solicitacao)
    dias_letivos_uteis = [
        dia for dia in dias_letivos_uteis if f"{dia:02d}" not in dias_suspensos
    ]
    dias_letivos_uteis = filtrar_dias_anteriores_dezembro(
        solicitacao, dias_letivos_uteis
    )
    dias_nao_letivos = list(
        DiaCalendario.objects.filter(
            escola=escola,
            data__month=mes,
            data__year=ano,
            dia_letivo=False,
            periodo_escolar__isnull=True,
        ).values_list("data__day", flat=True)
    )
    dias_nao_letivos = filtrar_dias_anteriores_dezembro(solicitacao, dias_nao_letivos)
    inclusoes = InclusaoDeAlimentacaoCEMEI.objects.filter(
        escola=escola,
        status=InclusaoDeAlimentacaoCEMEI.workflow_class.CODAE_AUTORIZADO,
        dias_motivos_da_inclusao_cemei__data__month=mes,
        dias_motivos_da_inclusao_cemei__data__year=ano,
        dias_motivos_da_inclusao_cemei__cancelado=False,
    ).order_by("dias_motivos_da_inclusao_cemei__data")
    inclusoes = filtrar_queryset_anteriores_dezembro(
        solicitacao,
        inclusoes,
        "dias_motivos_da_inclusao_cemei__data",
    )
    return {
        "escola": escola,
        "mes": mes,
        "ano": ano,
        "categoria_alimentacao": categoria_alimentacao,
        "dias_letivos_uteis": dias_letivos_uteis,
        "dias_nao_letivos": dias_nao_letivos,
        "inclusoes": inclusoes,
    }


def _inclusoes_cemei_cei(inclusoes):
    return inclusoes.filter(
        quantidade_alunos_cei_da_inclusao_cemei__isnull=False
    ).exclude(
        dias_motivos_da_inclusao_cemei__motivo__nome=MotivoInclusaoNormal.EVENTO_ESPECIFICO
    )


def _inclusoes_cemei_emei(inclusoes):
    return inclusoes.filter(
        quantidade_alunos_emei_da_inclusao_cemei__isnull=False
    ).exclude(
        dias_motivos_da_inclusao_cemei__motivo__nome=MotivoInclusaoNormal.EVENTO_ESPECIFICO
    )


def validate_medicao_cemei_cei(solicitacao, lista_erros):
    contexto = _get_contexto_validacao_cemei(solicitacao)
    inclusoes_cei = _inclusoes_cemei_cei(contexto["inclusoes"])
    for medicao in solicitacao.medicoes.all():
        if medicao.nome_periodo_grupo.upper() not in ["INTEGRAL", "PARCIAL"]:
            continue
        lista_erros = _validate_medicao_cei_cemei(
            lista_erros,
            medicao,
            contexto["escola"],
            contexto["mes"],
            contexto["ano"],
            contexto["dias_letivos_uteis"],
            contexto["categoria_alimentacao"],
            contexto["dias_nao_letivos"],
            inclusoes_cei,
        )
    return lista_erros


def validate_medicao_cemei_programas_e_projetos(solicitacao, lista_erros):
    for medicao in solicitacao.medicoes.all():
        if medicao.nome_periodo_grupo.upper() != "PROGRAMAS E PROJETOS":
            continue
        lista_erros = _validate_solicitacoes_programas_e_projetos_emei_cemei(
            solicitacao, lista_erros, medicao
        )
    return lista_erros


def validate_medicao_cemei_emei(solicitacao, lista_erros):
    contexto = _get_contexto_validacao_cemei(solicitacao)
    inclusoes_emei = _inclusoes_cemei_emei(contexto["inclusoes"])
    tipos_ignorados = [
        "INTEGRAL",
        "PARCIAL",
        "PROGRAMAS E PROJETOS",
        CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO,
    ]
    for medicao in solicitacao.medicoes.all():
        if medicao.nome_periodo_grupo.upper() in tipos_ignorados:
            continue
        lista_erros = _validate_medicao_emei_cemei(
            lista_erros,
            solicitacao,
            contexto["escola"],
            contexto["categoria_alimentacao"],
            contexto["dias_letivos_uteis"],
            inclusoes_emei,
            medicao,
            contexto["mes"],
            contexto["ano"],
            contexto["dias_nao_letivos"],
        )
    return lista_erros


def valida_medicoes_inexistentes_emebs(solicitacao, lista_erros):
    for periodo_escolar in solicitacao.escola.periodos_escolares(
        ano=solicitacao.ano, mes=solicitacao.mes
    ):
        if not solicitacao.medicoes.filter(periodo_escolar=periodo_escolar).exists():
            lista_erros.append(
                {
                    "periodo_escolar": periodo_escolar.nome,
                    "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
                }
            )
    return lista_erros


def validate_lancamento_alimentacoes_medicao_emebs(solicitacao, lista_erros):
    escola = solicitacao.escola
    tipo_unidade = escola.tipo_unidade
    categoria_medicao = CategoriaMedicao.objects.get(nome=CategoriaMedicao.ALIMENTACAO)
    for periodo_escolar in escola.periodos_escolares(
        ano=solicitacao.ano, mes=solicitacao.mes
    ):
        dias_letivos_geral = obter_periodos_corretos(
            solicitacao, escola, periodo_escolar
        )
        dias_letivos = (
            dias_letivos_geral["noite"]
            if periodo_escolar.nome == "NOITE"
            else dias_letivos_geral["default"]
        )

        alimentacoes_permitidas = get_alimentacoes_permitidas(
            solicitacao, escola, periodo_escolar
        )
        vinculo = (
            VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.get(
                tipo_unidade_escolar=tipo_unidade, periodo_escolar=periodo_escolar
            )
        )
        alimentacoes_vinculadas = vinculo.tipos_alimentacao.exclude(
            nome=TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
        )
        alimentacoes_vinculadas = list(
            set(alimentacoes_vinculadas.values_list("nome", flat=True))
        )
        alimentacoes = alimentacoes_vinculadas + alimentacoes_permitidas
        linhas_da_tabela = get_linhas_da_tabela(alimentacoes)
        lista_erros = buscar_valores_lancamento_alimentacoes_emebs(
            linhas_da_tabela,
            solicitacao,
            periodo_escolar,
            dias_letivos,
            categoria_medicao,
            lista_erros,
        )
    return erros_unicos(lista_erros)


def _buscar_tipos_alunos_matriculados(solicitacao, periodo_escolar):
    tipos_alunos = (
        LogAlunosMatriculadosPeriodoEscola.objects.filter(
            escola=solicitacao.escola,
            criado_em__year=solicitacao.ano,
            criado_em__month=solicitacao.mes,
            periodo_escolar=periodo_escolar,
        )
        .exclude(Q(quantidade_alunos=0) | Q(infantil_ou_fundamental="N/A"))
        .values_list("infantil_ou_fundamental", flat=True)
    )
    return list(set(tipos_alunos))


def _busca_valor_matriculados(
    tipo_aluno, dia, solicitacao, periodo_escolar, categoria_medicao
):
    return ValorMedicao.objects.filter(
        medicao__solicitacao_medicao_inicial=solicitacao,
        nome_campo="matriculados",
        medicao__periodo_escolar=periodo_escolar,
        dia=dia,
        categoria_medicao=categoria_medicao,
        infantil_ou_fundamental=tipo_aluno,
    ).first()


def _busca_valor_observacao(
    tipo_aluno, dia, solicitacao, periodo_escolar, categoria_medicao
):
    return ValorMedicao.objects.filter(
        medicao__solicitacao_medicao_inicial=solicitacao,
        nome_campo="observacao",
        medicao__periodo_escolar=periodo_escolar,
        dia=dia,
        categoria_medicao=categoria_medicao,
        infantil_ou_fundamental=tipo_aluno,
    ).exclude(valor=None)


def _dia_deve_ser_ignorado(nome_campo, valor_matriculados, permissoes_por_dia, dia):
    if nome_campo not in ALIMENTACOES_LANCAMENTOS_ESPECIAIS:
        return False
    if not permissoes_por_dia.get(dia):
        return True
    return bool(valor_matriculados and valor_matriculados.valor == "0")


def _dias_sem_preenchimento(
    tipo_aluno,
    nome_campo,
    solicitacao,
    periodo_escolar,
    dias_letivos,
    categoria_medicao,
):
    dias_preenchidos = set(
        ValorMedicao.objects.filter(
            medicao__solicitacao_medicao_inicial=solicitacao,
            nome_campo=nome_campo,
            medicao__periodo_escolar=periodo_escolar,
            dia__in=dias_letivos,
            categoria_medicao=categoria_medicao,
            infantil_ou_fundamental=tipo_aluno,
        )
        .exclude(valor=None)
        .values_list("dia", flat=True)
    )
    dias_matriculados_zero = ValorMedicao.objects.filter(
        medicao__solicitacao_medicao_inicial=solicitacao,
        nome_campo="matriculados",
        medicao__periodo_escolar=periodo_escolar,
        dia__in=dias_letivos,
        categoria_medicao=categoria_medicao,
        infantil_ou_fundamental=tipo_aluno,
        valor=0,
    )
    dias_esperados = len(dias_letivos) - (
        0 if nome_campo == "matriculados" else len(dias_matriculados_zero)
    )
    if len(dias_preenchidos) == dias_esperados:
        return []
    return list(set(dias_letivos) - dias_preenchidos)


def _aplica_pendencias_dias_faltantes(
    tipo_aluno,
    nome_campo,
    dias_faltantes,
    solicitacao,
    periodo_escolar,
    categoria_medicao,
    permissoes_por_dia,
    periodo_com_erro,
):
    for dia in dias_faltantes:
        valor_matriculados = _busca_valor_matriculados(
            tipo_aluno, dia, solicitacao, periodo_escolar, categoria_medicao
        )
        if _dia_deve_ser_ignorado(
            nome_campo, valor_matriculados, permissoes_por_dia, dia
        ):
            continue
        valor_observacao = _busca_valor_observacao(
            tipo_aluno, dia, solicitacao, periodo_escolar, categoria_medicao
        )
        periodo_com_erro = checa_valor_observacao(valor_observacao, periodo_com_erro)
    return periodo_com_erro


def _verifica_campo_tipo_aluno(
    tipo_aluno,
    nome_campo,
    solicitacao,
    periodo_escolar,
    dias_letivos,
    categoria_medicao,
    permissoes_por_dia,
    periodo_com_erro,
):
    dias_faltantes = _dias_sem_preenchimento(
        tipo_aluno,
        nome_campo,
        solicitacao,
        periodo_escolar,
        dias_letivos,
        categoria_medicao,
    )
    if not dias_faltantes:
        return periodo_com_erro
    return _aplica_pendencias_dias_faltantes(
        tipo_aluno,
        nome_campo,
        dias_faltantes,
        solicitacao,
        periodo_escolar,
        categoria_medicao,
        permissoes_por_dia,
        periodo_com_erro,
    )


def buscar_valores_lancamento_alimentacoes_emebs(
    linhas_da_tabela,
    solicitacao,
    periodo_escolar,
    dias_letivos,
    categoria_medicao,
    lista_erros,
):
    periodo_com_erro = False
    tipos_alunos = _buscar_tipos_alunos_matriculados(solicitacao, periodo_escolar)
    permissoes_especiais = get_permissoes_especiais_da_solicitacao(
        solicitacao, solicitacao.escola, periodo_escolar
    )
    permissoes_por_dia = agrupa_permissoes_especiais_por_dia(
        permissoes_especiais, solicitacao.mes, solicitacao.ano
    )
    for tipo_aluno in tipos_alunos:
        for nome_campo in linhas_da_tabela:
            periodo_com_erro = _verifica_campo_tipo_aluno(
                tipo_aluno,
                nome_campo,
                solicitacao,
                periodo_escolar,
                dias_letivos,
                categoria_medicao,
                permissoes_por_dia,
                periodo_com_erro,
            )
    return checa_periodo_com_erro(periodo_com_erro, lista_erros, periodo_escolar)


def checa_periodo_com_erro(periodo_com_erro, lista_erros, periodo_escolar):
    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": periodo_escolar.nome,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            }
        )
    return lista_erros


def checa_valor_observacao(valor_observacao, periodo_com_erro):
    if not valor_observacao:
        periodo_com_erro = True
    return periodo_com_erro


def _validar_lancamento_dietas_emebs_dia(
    lista_erros,
    medicao,
    logs_,
    ano,
    mes,
    dia,
    categoria,
    classificacoes,
    escola,
):
    valores_medicao_ = list(
        set(
            medicao.valores_medicao.values_list(
                "nome_campo",
                "categoria_medicao_id",
                "dia",
                "infantil_ou_fundamental",
            )
        )
    )

    if lista_erros_com_periodo(lista_erros, medicao, "dietas"):
        return

    periodo_com_erro = validate_lancamento_alimentacoes_medicao_emebs_dietas(
        lista_erros,
        medicao,
        logs_,
        ano,
        mes,
        dia,
        categoria,
        classificacoes,
        False,
        valores_medicao_,
        escola,
    )

    if periodo_com_erro:
        lista_erros.append(
            {
                "periodo_escolar": medicao.periodo_escolar.nome,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
            }
        )


def validate_lancamento_dietas_emebs(solicitacao, lista_erros):
    ano = solicitacao.ano
    mes = solicitacao.mes
    escola = solicitacao.escola
    categorias = CategoriaMedicao.objects.exclude(
        nome__icontains=CategoriaMedicao.ALIMENTACAO
    )
    logs = escola.logs_dietas_autorizadas.filter(data__month=mes, data__year=ano)
    logs_ = list(
        set(
            logs.values_list(
                "data",
                "periodo_escolar_id",
                "quantidade",
                "classificacao_id",
                "infantil_ou_fundamental",
            ).distinct()
        )
    )

    for categoria in categorias:
        classificacoes = get_classificacoes_dietas(categoria)
        for medicao in solicitacao.medicoes.all():
            dias_letivos_geral = obter_periodos_corretos(
                solicitacao, escola, medicao.periodo_escolar
            )
            eh_noite = (
                medicao.periodo_escolar and medicao.periodo_escolar.nome == "NOITE"
            )
            dias_letivos = (
                dias_letivos_geral["noite"]
                if eh_noite
                else dias_letivos_geral["default"]
            )
            dias_letivos_uteis = [int(dia) for dia in dias_letivos]

            for dia in dias_letivos_uteis:
                _validar_lancamento_dietas_emebs_dia(
                    lista_erros,
                    medicao,
                    logs_,
                    ano,
                    mes,
                    dia,
                    categoria,
                    classificacoes,
                    escola,
                )

    return lista_erros


def validate_lancamento_alimentacoes_medicao_emebs_dietas(
    lista_erros,
    medicao,
    logs_,
    ano,
    mes,
    dia,
    categoria,
    classificacoes,
    periodo_com_erro,
    valores_medicao_,
    escola,
    inclusoes=None,
):
    nomes_campos = get_nomes_campos_emef_emebs_dietas(
        inclusoes, escola, categoria, medicao
    )
    idx_log = {
        "data": 0,
        "periodo": 1,
        "quantidade": 2,
        "classificacao": 3,
        "infantil": 4,
    }
    idx_valor = {"nome_campo": 0, "categoria": 1, "dia": 2, "infantil": 3}
    data = datetime.date(int(ano), int(mes), int(dia))
    periodo_escolar_id = medicao.periodo_escolar.id if medicao.periodo_escolar else None
    tipos_alunos = _buscar_tipos_alunos_dietas(escola, ano, mes, medicao)

    for tipo_aluno in tipos_alunos:
        periodo_com_erro = _valida_campos_tipo_aluno(
            tipo_aluno,
            nomes_campos,
            lista_erros,
            medicao,
            logs_,
            data,
            periodo_escolar_id,
            classificacoes,
            valores_medicao_,
            categoria,
            dia,
            idx_log,
            idx_valor,
            periodo_com_erro,
        )
    return periodo_com_erro


def validate_lanches_emergenciais_diarios(
    solicitacao: SolicitacaoMedicaoInicial, lista_erros: list[dict]
) -> list[dict]:
    if not solicitacao.tem_lanche_emergencial_diario:
        return lista_erros

    try:
        medicao_solicitacoes_alimentacao = solicitacao.medicoes.get(
            grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
    except Medicao.DoesNotExist:
        lista_erros.append(
            {
                "periodo_escolar": GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NOS_LANCHES_EMERGENCIAIS.value,
            }
        )
        return lista_erros

    dias_lanche_emergencial_lancados = (
        medicao_solicitacoes_alimentacao.valores_medicao.filter(
            nome_campo="lanche_emergencial"
        ).values_list("dia", flat=True)
    )
    dias_esperados = filtrar_dias_anteriores_dezembro(
        solicitacao,
        filtrar_dias_no_periodo(
            solicitacao, solicitacao.dias_lanche_emergencial_diario
        ),
    )
    todos_lanches_emergencias_lancados = set(dias_esperados).issubset(
        dias_lanche_emergencial_lancados
    )
    if not todos_lanches_emergencias_lancados:
        lista_erros.append(
            {
                "periodo_escolar": GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
                "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NOS_LANCHES_EMERGENCIAIS.value,
            }
        )
    return lista_erros


def checa_valor_medicao(valor_medicao, periodo_com_erro):
    if not valor_medicao:
        periodo_com_erro = True
    return periodo_com_erro


def obter_periodos_corretos(
    solicitacao: SolicitacaoMedicaoInicial,
    escola: Escola,
    periodo_escolar: PeriodoEscolar = None,
) -> dict:
    """
    Obtém os dias letivos organizados por período escolar para uma solicitação de medição inicial.

    Esta função calcula e retorna os dias letivos considerando diferentes períodos escolares,
    com tratamento especial para o período noturno quando existente. Para o período noturno,
    são calculados dias letivos específicos, enquanto para outros períodos são usados os dias padrão.

    Args:
        solicitacao (SolicitacaoMedicaoInicial): Objeto contendo os dados da solicitação de medição,
            incluindo o ano de referência para o cálculo dos períodos.
        escola (Escola):  Objeto da escola para a qual os dias letivos serão calculados,
            contendo informações sobre os períodos escolares disponíveis.

    Returns:
        dict:  Dicionário contendo os dias letivos organizados por categoria:
            - "default": Lista de dias letivos padrão para períodos diurnos (manhã/tarde/integral/vespertino/intermediario)
            - "noite": Lista de dias letivos específicos para o período noturno, se existir;
                     caso contrário, retorna os dias letivos padrão.
    """
    dias_letivos_padrao = get_lista_dias_letivos(solicitacao, escola, periodo_escolar)
    periodo_noite = escola.periodos_escolares(
        ano=solicitacao.ano, mes=solicitacao.mes
    ).filter(nome="NOITE")
    dias_letivos_geral = {
        "default": dias_letivos_padrao,
        "noite": (
            get_lista_dias_letivos(solicitacao, escola, periodo_noite.first())
            if periodo_noite.exists()
            else dias_letivos_padrao
        ),
    }
    return dias_letivos_geral


def _get_numero_alunos(logs_dietas_autorizadas_no_mes, dia, classificacao):
    try:
        numero_alunos_log_dieta_do_dia = logs_dietas_autorizadas_no_mes.get(
            data__day=dia, classificacao=classificacao
        )
        return numero_alunos_log_dieta_do_dia
    except (
        LogQuantidadeDietasAutorizadas.DoesNotExist,
        LogQuantidadeDietasAutorizadas.MultipleObjectsReturned,
    ):
        return 0


def valida_programas_e_projetos_periodos_zero(
    solicitacao: SolicitacaoMedicaoInicial,
    medicao_programas_e_projetos: Medicao,
    lista_erros: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Valida Programas e Projetos quando todos os períodos estão com zero.

    Para cada dia em que Programas e Projetos possui registro de frequência,
    verifica se todos os períodos escolares também estão com frequência zero.

    Se algum dia tiver todos os períodos em zero e o valor de Programas e Projetos
    for diferente de "0" sem observação, adiciona erro.

    Faz isso para Alimentação e para todas as categorias de Dietas.

    Args:
        solicitacao: Instância de `SolicitacaoMedicaoInicial`.
        medicao_programas_e_projetos: Instância de `Medicao` de Programas e Projetos.
        lista_erros: Lista de dicionários de erros acumulados.

    Returns:
        list[dict[str, str]]: Lista de erros atualizada, com erros únicos.
    """
    categorias_a_validar = CategoriaMedicao.objects.exclude(
        nome__icontains=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO
    )
    if solicitacao.escola.eh_cemei:
        medicoes_periodos = solicitacao.medicoes.filter(
            grupo__nome__icontains="infantil"
        )
    else:
        medicoes_periodos = solicitacao.medicoes.filter(periodo_escolar__isnull=False)

    valores_programas = _get_valores_programas(
        medicao_programas_e_projetos, categorias_a_validar
    )
    valores_periodos = _get_valores_periodos(medicoes_periodos, categorias_a_validar)
    observacoes_programas = _get_observacoes_programas(medicao_programas_e_projetos)

    for categoria in categorias_a_validar:
        dias_programas = _get_dias_programas(valores_programas, categoria)
        for dia in dias_programas:
            if not _all_periodos_zero(
                valores_periodos, medicoes_periodos, dia, categoria
            ):
                continue
            valor_programas = _get_valor_programas(valores_programas, dia, categoria)
            if _deve_adicionar_erro(valor_programas, observacoes_programas, dia):
                lista_erros.append(
                    {
                        "periodo_escolar": GrupoMedicao.PROGRAMAS_E_PROJETOS,
                        "erro": "Avaliar lançamentos de dias sem frequencia nos demais períodos.",
                    }
                )

    return erros_unicos(lista_erros)


def _get_valores_programas(
    medicao_programas_e_projetos: Medicao,
    categorias: QuerySet[CategoriaMedicao],
) -> dict[tuple[str, int], str | None]:
    """Prefetch valores de frequência de Programas e Projetos para as categorias especificadas.

    Args:
        medicao_programas_e_projetos: Instância de `Medicao` de Programas e Projetos.
        categorias: QuerySet de `CategoriaMedicao` a serem consideradas.

    Returns:
        dict: Dicionário com chave (dia, categoria_id) e valor como string ou None.
    """
    return {
        (vm.dia, vm.categoria_medicao_id): vm.valor
        for vm in medicao_programas_e_projetos.valores_medicao.filter(
            nome_campo="frequencia",
            categoria_medicao__in=categorias,
        )
    }


def _get_valores_periodos(
    medicoes_periodos: QuerySet[Medicao],
    categorias: QuerySet[CategoriaMedicao],
) -> Dict[Tuple[int, str, int], Optional[str]]:
    """Prefetch valores de frequência dos períodos escolares para as categorias especificadas.

    Args:
        medicoes_periodos: QuerySet de `Medicao` dos períodos escolares.
        categorias: QuerySet de `CategoriaMedicao` a serem consideradas.

    Returns:
        dict: Dicionário com chave (medicao_id, dia, categoria_id) e valor como string ou None.
    """
    valores = {}
    for medicao in medicoes_periodos:
        for vm in medicao.valores_medicao.filter(
            nome_campo="frequencia",
            categoria_medicao__in=categorias,
        ):
            key = (medicao.id, vm.dia, vm.categoria_medicao_id)
            valores[key] = vm.valor
    return valores


def _get_observacoes_programas(medicao_programas_e_projetos: Medicao) -> Set[str]:
    """Obtém o conjunto de dias com observações em Programas e Projetos.

    Args:
        medicao_programas_e_projetos: Instância de `Medicao` de Programas e Projetos.

    Returns:
        set: Conjunto de dias (strings) com observações.
    """
    return set(
        medicao_programas_e_projetos.valores_medicao.filter(
            nome_campo="observacoes"
        ).values_list("dia", flat=True)
    )


def _get_dias_programas(
    valores_programas: Dict[Tuple[str, int], Optional[str]],
    categoria: CategoriaMedicao,
) -> Set[str]:
    """Obtém os dias com registros de frequência para uma categoria específica.

    Args:
        valores_programas: Dicionário de valores de Programas e Projetos.
        categoria: Instância de `CategoriaMedicao`.

    Returns:
        set: Conjunto de dias (strings) com registros.
    """
    return {
        dia for (dia, cat_id), _ in valores_programas.items() if cat_id == categoria.id
    }


def _all_periodos_zero(
    valores_periodos: Dict[Tuple[int, str, int], Optional[str]],
    medicoes_periodos: QuerySet[Medicao],
    dia: str,
    categoria: CategoriaMedicao,
) -> bool:
    """Verifica se todos os períodos escolares estão com frequência zero no dia e categoria especificados.

    Args:
        valores_periodos: Dicionário de valores dos períodos.
        medicoes_periodos: QuerySet de `Medicao` dos períodos.
        dia: Dia do mês como string.
        categoria: Instância de `CategoriaMedicao`.

    Returns:
        bool: True se todos os períodos estão preenchidos com zero, False caso contrário.
    """
    for medicao in medicoes_periodos:
        key = (medicao.id, dia, categoria.id)
        valor = valores_periodos.get(key)
        if valor is None or valor != "0":
            return False
    return True


def _get_valor_programas(
    valores_programas: Dict[Tuple[str, int], Optional[str]],
    dia: str,
    categoria: CategoriaMedicao,
) -> Optional[str]:
    """Obtém o valor de frequência de Programas e Projetos para o dia e categoria especificados.

    Args:
        valores_programas: Dicionário de valores de Programas e Projetos.
        dia: Dia do mês como string.
        categoria: Instância de `CategoriaMedicao`.

    Returns:
        str | None: Valor de frequência ou None se não existir.
    """
    return valores_programas.get((dia, categoria.id))


def _deve_adicionar_erro(
    valor_programas: Optional[str],
    observacoes_programas: Set[str],
    dia: str,
) -> bool:
    """Determina se deve adicionar um erro baseado no valor de Programas e Projetos e observações.

    Args:
        valor_programas: Valor de frequência de Programas e Projetos.
        observacoes_programas: Conjunto de dias com observações.
        dia: Dia do mês como string.

    Returns:
        bool: True se deve adicionar erro, False caso contrário.
    """
    return (
        valor_programas is not None
        and valor_programas != "0"
        and dia not in observacoes_programas
    )


def valida_programas_e_projetos_periodos_zero_emebs(
    solicitacao: SolicitacaoMedicaoInicial,
    medicao_programas_e_projetos: Medicao,
    lista_erros: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Valida Programas e Projetos quando todos os períodos estão com zero para escolas do tipo EMEBS.

    Para cada dia em que Programas e Projetos possui registro de frequência,
    verifica se todos os períodos escolares também estão com frequência zero.

    Se algum dia tiver todos os períodos em zero e o valor de Programas e Projetos
    for diferente de "0" sem observação, adiciona erro.

    Faz isso para Alimentação e para todas as categorias de Dietas.

    Args:
        solicitacao: Instância de `SolicitacaoMedicaoInicial`.
        medicao_programas_e_projetos: Instância de `Medicao` de Programas e Projetos.
        lista_erros: Lista de dicionários de erros acumulados.

    Returns:
        list[dict[str, str]]: Lista de erros atualizada, com erros únicos.
    """
    categorias_a_validar = CategoriaMedicao.objects.exclude(
        nome__icontains=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO
    )
    medicoes_periodos = solicitacao.medicoes.filter(periodo_escolar__isnull=False)

    campos_infantil_ou_fundamental = [
        ValorMedicao.INFANTIL,
        ValorMedicao.FUNDAMENTAL,
    ]

    valores_programas = _get_valores_programas_emebs(
        medicao_programas_e_projetos,
        categorias_a_validar,
        campos_infantil_ou_fundamental,
    )
    valores_periodos = _get_valores_periodos_emebs(
        medicoes_periodos, categorias_a_validar, campos_infantil_ou_fundamental
    )
    observacoes_programas = _get_observacoes_programas_emebs(
        medicao_programas_e_projetos, campos_infantil_ou_fundamental
    )

    for infantil_ou_fundamental in campos_infantil_ou_fundamental:
        for categoria in categorias_a_validar:
            dias_programas = _get_dias_programas_emebs(
                valores_programas, categoria, infantil_ou_fundamental
            )
            for dia in dias_programas:
                if _programas_e_projetos_periodo_zero_emebs_necessita_erro_otimizado(
                    valores_programas,
                    valores_periodos,
                    observacoes_programas,
                    categoria,
                    dia,
                    infantil_ou_fundamental,
                    medicoes_periodos,
                ):
                    lista_erros.append(
                        {
                            "periodo_escolar": GrupoMedicao.PROGRAMAS_E_PROJETOS,
                            "erro": "Avaliar lançamentos de dias sem frequencia nos demais períodos.",
                        }
                    )

    return erros_unicos(lista_erros)


def _get_valores_programas_emebs(
    medicao_programas_e_projetos: Medicao,
    categorias: QuerySet[CategoriaMedicao],
    campos_infantil_ou_fundamental: List[str],
) -> Dict[Tuple[str, int, str], Optional[str]]:
    """Prefetch valores de frequência de Programas e Projetos para EMEBS, incluindo infantil/fundamental.

    Args:
        medicao_programas_e_projetos: Instância de `Medicao` de Programas e Projetos.
        categorias: QuerySet de `CategoriaMedicao`.
        campos_infantil_ou_fundamental: Lista de tipos (INFANTIL, FUNDAMENTAL).

    Returns:
        dict: Dicionário com chave (dia, categoria_id, infantil_ou_fundamental) e valor.
    """
    return {
        (vm.dia, vm.categoria_medicao_id, vm.infantil_ou_fundamental): vm.valor
        for vm in medicao_programas_e_projetos.valores_medicao.filter(
            nome_campo="frequencia",
            categoria_medicao__in=categorias,
            infantil_ou_fundamental__in=campos_infantil_ou_fundamental,
        )
    }


def _get_valores_periodos_emebs(
    medicoes_periodos: QuerySet[Medicao],
    categorias: QuerySet[CategoriaMedicao],
    campos_infantil_ou_fundamental: List[str],
) -> Dict[Tuple[int, str, int, str], Optional[str]]:
    """Prefetch valores de frequência dos períodos escolares para EMEBS.

    Args:
        medicoes_periodos: QuerySet de `Medicao` dos períodos.
        categorias: QuerySet de `CategoriaMedicao`.
        campos_infantil_ou_fundamental: Lista de tipos (INFANTIL, FUNDAMENTAL).

    Returns:
        dict: Dicionário com chave (medicao_id, dia, categoria_id, infantil_ou_fundamental) e valor.
    """
    valores = {}
    for medicao in medicoes_periodos:
        for vm in medicao.valores_medicao.filter(
            nome_campo="frequencia",
            categoria_medicao__in=categorias,
            infantil_ou_fundamental__in=campos_infantil_ou_fundamental,
        ):
            key = (
                medicao.id,
                vm.dia,
                vm.categoria_medicao_id,
                vm.infantil_ou_fundamental,
            )
            valores[key] = vm.valor
    return valores


def _get_observacoes_programas_emebs(
    medicao_programas_e_projetos: Medicao,
    campos_infantil_ou_fundamental: List[str],
) -> Set[Tuple[str, str]]:
    """Obtém o conjunto de dias e tipos com observações em Programas e Projetos para EMEBS.

    Args:
        medicao_programas_e_projetos: Instância de `Medicao` de Programas e Projetos.
        campos_infantil_ou_fundamental: Lista de tipos (INFANTIL, FUNDAMENTAL).

    Returns:
        set: Conjunto de tuplas (dia, infantil_ou_fundamental) com observações.
    """
    return set(
        medicao_programas_e_projetos.valores_medicao.filter(
            nome_campo="observacoes",
            infantil_ou_fundamental__in=campos_infantil_ou_fundamental,
        ).values_list("dia", "infantil_ou_fundamental")
    )


def _get_dias_programas_emebs(
    valores_programas: Dict[Tuple[str, int, str], Optional[str]],
    categoria: CategoriaMedicao,
    infantil_ou_fundamental: str,
) -> Set[str]:
    """Obtém os dias com registros de frequência para uma categoria e tipo específicos em EMEBS.

    Args:
        valores_programas: Dicionário de valores de Programas e Projetos.
        categoria: Instância de `CategoriaMedicao`.
        infantil_ou_fundamental: Tipo (INFANTIL ou FUNDAMENTAL).

    Returns:
        set: Conjunto de dias (strings) com registros.
    """
    return {
        dia
        for (dia, cat_id, inf_fund), _ in valores_programas.items()
        if cat_id == categoria.id and inf_fund == infantil_ou_fundamental
    }


def _programas_e_projetos_periodo_zero_emebs_necessita_erro_otimizado(
    valores_programas: Dict[Tuple[str, int, str], Optional[str]],
    valores_periodos: Dict[Tuple[int, str, int, str], Optional[str]],
    observacoes_programas: Set[Tuple[str, str]],
    categoria: CategoriaMedicao,
    dia: str,
    infantil_ou_fundamental: str,
    medicoes_periodos: QuerySet[Medicao],
) -> bool:
    """Verifica se é necessário adicionar erro para Programas e Projetos em EMEBS (versão otimizada).

    Args:
        valores_programas: Dicionário de valores de Programas e Projetos.
        valores_periodos: Dicionário de valores dos períodos.
        observacoes_programas: Conjunto de (dia, tipo) com observações.
        categoria: Instância de `CategoriaMedicao`.
        dia: Dia do mês como string.
        infantil_ou_fundamental: Tipo (INFANTIL ou FUNDAMENTAL).
        medicoes_periodos: QuerySet de `Medicao` dos períodos.

    Returns:
        bool: True se deve adicionar erro, False caso contrário.
    """
    for medicao in medicoes_periodos:
        key = (medicao.id, dia, categoria.id, infantil_ou_fundamental)
        valor = valores_periodos.get(key)
        if valor is None or valor != "0":
            return False

    valor_programas = valores_programas.get(
        (dia, categoria.id, infantil_ou_fundamental)
    )

    if valor_programas is None or valor_programas == "0":
        return False

    if (dia, infantil_ou_fundamental) in observacoes_programas:
        return False

    return True


def filtrar_alimentacoes_permitidas_pela_inclusao(
    tipos_alimentacao, alimentacoes_permitidas
):
    tipos_alimentacao = [nome.lower() for nome in tipos_alimentacao]
    tipos_permitidos = {
        "refeição": "refeição" in tipos_alimentacao,
        "sobremesa": "sobremesa" in tipos_alimentacao,
        "lanche": any("lanche" in tipo for tipo in tipos_alimentacao),
    }
    alimentacoes_filtradas = []
    for alimentacao in alimentacoes_permitidas:
        nome = alimentacao.lower()
        tipo = next(
            (tipo for tipo in tipos_permitidos if tipo in nome),
            None,
        )
        if tipos_permitidos.get(tipo, True):
            alimentacoes_filtradas.append(alimentacao)
    return alimentacoes_filtradas
