import datetime
from calendar import monthrange
from typing import Callable

import environ
from django.contrib.staticfiles.storage import staticfiles_storage
from django.db.models import F, FloatField, Sum
from django.http import HttpResponseNotAllowed
from django.template.loader import get_template, render_to_string

from src.dados_comuns.constants import (
    FORMATO_DATA_BRASILEIRO,
    ORDEM_PERIODOS_GRUPOS_RECREIO_NAS_FERIAS,
    ORDEM_UNIDADES_GRUPO_CEI,
    ORDEM_UNIDADES_GRUPO_CEMEI,
    ORDEM_UNIDADES_GRUPO_CIEJA_CMCT,
    ORDEM_UNIDADES_GRUPO_EMEBS,
    ORDEM_UNIDADES_GRUPO_EMEF,
    ORDEM_UNIDADES_GRUPO_EMEI,
    TIPO_UNIDADE_CEI_DIRET,
    TIPOS_ALIMENTACAO,
    TIPOS_UNIDADE_ESCOLAR,
)
from src.dados_comuns.fluxo_status import ReclamacaoProdutoWorkflow
from src.dados_comuns.utils import convert_image_to_base64
from src.dieta_especial.solicitacao_dieta_especial.models import (
    ClassificacaoDieta,
    SolicitacaoDietaEspecial,
)
from src.inclusao_alimentacao.models import MotivoInclusaoNormal
from src.medicao_inicial.models import (
    CategoriaMedicao,
    GrupoMedicao,
    SolicitacaoMedicaoInicial,
)
from src.medicao_inicial.services.relatorio_ateste_financeiro import (
    montar_relatorio_financeiro,
    parametrizacao_possui_reajuste,
    prepara_relatorio_para_template,
)
from src.medicao_inicial.services.relatorio_folha_medicao_final import (
    montar_contexto_folha_medicao_final,
)
from src.paineis_consolidados.models import SolicitacoesCODAE
from src.pre_recebimento.documento_recebimento.api.serializers.serializers import (
    DocRecebimentoFichaDeRecebimentoSerializer,
)
from src.produto.models import InformacaoNutricional
from src.produto.utils.relatorio_reclamacao_produto import (
    gerar_relatorio_reclamacao_produto_excel,
)

from ..cardapio.base.models import (
    VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar,
)
from ..core.constants import (
    PERIODOS_CEMEI_EVENTO_ESPECIFICO,
    PERIODOS_ESPECIAIS_CEMEI,
)
from ..core.models import Codae, DiretoriaRegional, Escola, Lote
from ..dados_comuns.fluxo_status import (
    DietaEspecialWorkflow,
)
from ..dados_comuns.fluxo_status import GuiaRemessaWorkFlow as GuiaStatus
from ..dados_comuns.fluxo_status import (
    SolicitacaoMedicaoInicialWorkflow,
)
from ..dados_comuns.models import LogSolicitacoesUsuario
from ..imr.models import TipoOcorrencia
from ..kit_lanche.models import EscolaQuantidade
from ..logistica.api.helpers import retorna_status_guia_remessa
from ..medicao_inicial.models import ValorMedicao
from ..medicao_inicial.utils import (
    build_lista_campos_observacoes,
    build_tabela_escola_aberta,
    build_tabela_relatorio_consolidado,
    build_tabela_somatorio_body,
    build_tabela_somatorio_body_cei,
    build_tabela_somatorio_body_cei_recreio_nas_ferias,
    build_tabela_somatorio_body_cemei_recreio_nas_ferias,
    build_tabela_somatorio_dietas_body,
    build_tabela_somatorio_recreio_nas_ferias,
    build_tabelas_relatorio_medicao,
    build_tabelas_relatorio_medicao_cei,
    build_tabelas_relatorio_medicao_cei_recreio_nas_ferias,
    build_tabelas_relatorio_medicao_cemei,
    build_tabelas_relatorio_medicao_emebs,
)
from ..pre_recebimento.ficha_tecnica.api.helpers import (
    formata_cnpj_ficha_tecnica,
    formata_telefone_ficha_tecnica,
    retorna_status_ficha_tecnica,
)
from ..pre_recebimento.ficha_tecnica.models import InformacoesNutricionaisFichaTecnica
from ..relatorios.utils import (
    html_to_pdf_file,
    html_to_pdf_multiple,
    html_to_pdf_response,
    html_to_pdf_watermark,
)
from ..terceirizada.models import Edital
from ..terceirizada.utils import transforma_dados_relatorio_quantitativo
from . import constants
from .utils import (
    conta_filtros,
    deleta_log_temporario_se_necessario,
    formata_justificativas_usuario_dre_codae,
    formata_logs,
    formata_logs_kit_lanche_unificado_cancelado_por_usuario_dre,
    formata_logs_kit_lanche_unificado_cancelado_por_usuario_escola,
    formata_motivos_inclusao,
    get_config_cabecario_relatorio_analise,
    get_diretorias_regionais,
    get_ultima_justificativa_analise_sensorial,
    get_width,
    todas_escolas_sol_kit_lanche_unificado_cancelado,
)

env = environ.Env()


ARQUIVO_MARCA_DAGUA_PRELIMINAR = "preliminar.pdf"


FORMATO_DATA_HORA_PDF = "%d/%m/%Y às %H:%M"
NOME_ARQUIVO_DIETA_ESPECIAL = "relatorio_dieta_especial.pdf"

MESES_POR_EXTENSO = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def valida_request_method_get(request):
    if request and request.method != "GET":
        return HttpResponseNotAllowed()


def _build_contexto_relatorio_inclusao_alimentacao_continua(solicitacao):
    quantidades_periodo = list(
        solicitacao.quantidades_por_periodo.all()
        .select_related("periodo_escolar")
        .prefetch_related("tipos_alimentacao")
    )
    encerrado_dates = [
        quantidade.encerrado_a_partir_de
        for quantidade in quantidades_periodo
        if quantidade.encerrado_a_partir_de
    ]
    todas_encerrada_mesma_data = (
        bool(encerrado_dates)
        and len(encerrado_dates) == len(quantidades_periodo)
        and all(data == encerrado_dates[0] for data in encerrado_dates)
    )
    quantidades_com_encerramento = [
        quantidade
        for quantidade in quantidades_periodo
        if quantidade.encerrado_a_partir_de
    ]
    historico_alteracao = []
    logs_alteracao = solicitacao.logs.filter(
        status_evento=LogSolicitacoesUsuario.ESCOLA_ALTEROU_ENCERRAMENTO_INCLUSAO_CONTINUA
    )

    for log in logs_alteracao:
        historico_alteracao.append(
            {
                "log": log,
                "quantidades": [
                    quantidade
                    for quantidade in quantidades_com_encerramento
                    if quantidade.cancelado_justificativa == log.justificativa
                ],
            }
        )

    return {
        "data_encerramento_geral": (
            encerrado_dates[0] if todas_encerrada_mesma_data else None
        ),
        "historico_alteracao": historico_alteracao,
        "quantidades_periodo": quantidades_periodo,
        "todas_encerrada_mesma_data": todas_encerrada_mesma_data,
    }


def relatorio_kit_lanche_unificado(request, solicitacao):
    """
    Esta é uma função interna (não exposta via URL) chamada para gerar PDF.
    Segura contra métodos HTTP inseguros.
    """

    valida_request_method_get(request)

    qtd_escolas = EscolaQuantidade.objects.filter(
        solicitacao_unificada=solicitacao
    ).count()
    instituicao = request.user.vinculo_atual.instituicao
    usuario_eh_escola = isinstance(instituicao, Escola)
    usuario_eh_dre_ou_codae = isinstance(instituicao, DiretoriaRegional) or isinstance(
        instituicao, Codae
    )
    sol_unificada_escola = None
    justificativas_formatadas = None
    todos_kits_cancelados = None
    log_temporario = False
    uuid_log_temporario = False
    logs = solicitacao.logs

    if usuario_eh_escola:
        sol_unificada_escola = solicitacao.escolas_quantidades.filter(
            escola__uuid=instituicao.uuid
        )[0]
        if sol_unificada_escola.cancelado:
            inst_sol_unificada_escola = (
                sol_unificada_escola.cancelado_por.vinculo_atual.instituicao
            )
            if sol_unificada_escola.cancelado and isinstance(
                inst_sol_unificada_escola, Escola
            ):
                status_ev = LogSolicitacoesUsuario.ESCOLA_CANCELOU
                log_criado = LogSolicitacoesUsuario.objects.create(
                    descricao=str(solicitacao),
                    status_evento=status_ev,
                    solicitacao_tipo=LogSolicitacoesUsuario.SOLICITACAO_KIT_LANCHE_UNIFICADA,
                    usuario=sol_unificada_escola.cancelado_por,
                    uuid_original=solicitacao.uuid,
                    justificativa=sol_unificada_escola.cancelado_justificativa,
                    resposta_sim_nao=False,
                    criado_em=sol_unificada_escola.cancelado_em,
                )
                uuid_log_temporario = log_criado.uuid
                log_criado.criado_em = sol_unificada_escola.cancelado_em
                log_criado.save()
                log_temporario = True
                logs = formata_logs_kit_lanche_unificado_cancelado_por_usuario_escola(
                    solicitacao, uuid_log_temporario, logs
                )
            cancelado_pela_dre = (
                sol_unificada_escola.cancelado_por.tipo_usuario == "diretoriaregional"
            )
            if sol_unificada_escola.cancelado and cancelado_pela_dre:
                status_ev = LogSolicitacoesUsuario.DRE_CANCELOU
                log_criado = LogSolicitacoesUsuario.objects.create(
                    descricao=str(solicitacao),
                    status_evento=status_ev,
                    solicitacao_tipo=LogSolicitacoesUsuario.SOLICITACAO_KIT_LANCHE_UNIFICADA,
                    usuario=sol_unificada_escola.cancelado_por,
                    uuid_original=solicitacao.uuid,
                    justificativa=sol_unificada_escola.cancelado_justificativa,
                    resposta_sim_nao=False,
                    criado_em=sol_unificada_escola.cancelado_em,
                )
                uuid_log_temporario = log_criado.uuid
                log_criado.criado_em = sol_unificada_escola.cancelado_em
                log_criado.save()
                log_temporario = True
                logs = formata_logs_kit_lanche_unificado_cancelado_por_usuario_dre(
                    solicitacao, uuid_log_temporario, logs
                )
    if usuario_eh_dre_ou_codae:
        justificativas_formatadas = formata_justificativas_usuario_dre_codae(
            solicitacao
        )
        todos_kits_cancelados = todas_escolas_sol_kit_lanche_unificado_cancelado(
            solicitacao
        )

    html_string = render_to_string(
        "solicitacao_kit_lanche_unificado.html",
        {
            "solicitacao": solicitacao,
            "qtd_escolas": qtd_escolas,
            "fluxo": constants.FLUXO_PARTINDO_DRE,
            "width": get_width(constants.FLUXO_PARTINDO_DRE, logs),
            "logs": formata_logs(logs),
            "usuario_eh_escola": usuario_eh_escola,
            "usuario_eh_dre_ou_codae": usuario_eh_dre_ou_codae,
            "nome_instituicao": instituicao.nome,
            "justificativas_formatadas": justificativas_formatadas,
            "todos_kits_cancelados": todos_kits_cancelados,
            "sol_unificada_escola": sol_unificada_escola,
        },
    )
    deleta_log_temporario_se_necessario(
        log_temporario, solicitacao, uuid_log_temporario
    )
    return html_to_pdf_response(
        html_string, f"solicitacao_unificada_{solicitacao.id_externo}.pdf"
    )


def _processa_substituicao(subs):
    tipos_alimentacao_de = subs.tipos_alimentacao_de.all()
    tipos_alimentacao_para = subs.tipos_alimentacao_para.all()

    tad_formatado = _formata_tipos_alimentacao(tipos_alimentacao_de)
    tap_formatado = _formata_tipos_alimentacao(tipos_alimentacao_para)

    return {
        "periodo": subs.periodo_escolar.nome,
        "qtd_alunos": subs.qtd_alunos,
        "tipos_alimentacao_de": tad_formatado,
        "tipos_alimentacao_para": tap_formatado,
    }


def _formata_tipos_alimentacao(tipos_alimentacao):
    formatado = ""
    for tipo in tipos_alimentacao:
        if formatado:
            formatado = f"{formatado}, {tipo.nome}"
        else:
            formatado = tipo.nome
    return formatado


def _aplica_nome_historico_escola(escola, data):
    if escola:
        escola.nome = escola.nome_historico(data)
    return escola


def relatorio_alteracao_cardapio(request, solicitacao):
    """
    Esta é uma função interna (não exposta via URL) chamada para gerar PDF.
    Segura contra métodos HTTP inseguros.

    """

    valida_request_method_get(request)

    substituicoes = solicitacao.substituicoes_periodo_escolar
    formata_substituicoes = []

    for subs in substituicoes.all():
        resultado = _processa_substituicao(subs)
        formata_substituicoes.append(resultado)

    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    html_string = render_to_string(
        "solicitacao_alteracao_cardapio.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "substituicoes": formata_substituicoes,
            "fluxo": constants.FLUXO_ALTERACAO_DE_CARDAPIO,
            "width": get_width(constants.FLUXO_ALTERACAO_DE_CARDAPIO, solicitacao.logs),
            "logs": formata_logs(logs),
        },
    )
    return html_to_pdf_response(
        html_string, f"alteracao_cardapio_{solicitacao.id_externo}.pdf"
    )


def relatorio_alteracao_cardapio_cei(solicitacao):
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    substituicoes = solicitacao.substituicoes_cei_periodo_escolar
    logs = solicitacao.logs
    html_string = render_to_string(
        "solicitacao_alteracao_cardapio_cei.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "substituicoes": substituicoes,
            "fluxo": constants.FLUXO_PARTINDO_ESCOLA,
            "width": get_width(constants.FLUXO_PARTINDO_ESCOLA, solicitacao.logs),
            "logs": formata_logs(logs),
        },
    )
    return html_to_pdf_response(
        html_string, f"alteracao_cardapio_{solicitacao.id_externo}.pdf"
    )


def relatorio_alteracao_alimentacao_cemei(request, solicitacao):  # noqa C901
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    periodos_escolares_cei = []
    periodos_cei = []
    periodos_escolares_emei = []
    periodos_emei = []
    for each in solicitacao.substituicoes_cemei_cei_periodo_escolar.all():
        if each.periodo_escolar.nome not in periodos_escolares_cei:
            periodos_escolares_cei.append(each.periodo_escolar.nome)
    for each in solicitacao.substituicoes_cemei_emei_periodo_escolar.all():
        if each.periodo_escolar.nome not in periodos_escolares_emei:
            periodos_escolares_emei.append(each.periodo_escolar.nome)
    vinculos_class = VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar
    vinculos_cei = vinculos_class.objects.filter(
        periodo_escolar__nome__in=PERIODOS_ESPECIAIS_CEMEI,
        tipo_unidade_escolar__iniciais__in=[TIPO_UNIDADE_CEI_DIRET],
    )
    vinculos_cei = vinculos_cei.order_by("periodo_escolar__posicao")
    vinculos_emei = vinculos_class.objects.filter(
        periodo_escolar__nome__in=PERIODOS_ESPECIAIS_CEMEI,
        tipo_unidade_escolar__iniciais__in=[TIPOS_UNIDADE_ESCOLAR.EMEI.value],
    )
    vinculos_emei = vinculos_emei.order_by("periodo_escolar__posicao")

    for vinculo in vinculos_cei:
        if vinculo.periodo_escolar.nome in periodos_escolares_cei:
            periodo = {}
            faixas = []
            periodo["nome"] = vinculo.periodo_escolar.nome
            qtd_solicitacao = (
                solicitacao.substituicoes_cemei_cei_periodo_escolar.filter(
                    periodo_escolar__nome=vinculo.periodo_escolar.nome
                )
            )
            for faixa in qtd_solicitacao:
                periodo["tipos_alimentacao_de"] = ", ".join(
                    faixa.tipos_alimentacao_de.values_list("nome", flat=True)
                )
                periodo["tipos_alimentacao_para"] = ", ".join(
                    faixa.tipos_alimentacao_para.values_list("nome", flat=True)
                )

                for f in faixa.faixas_etarias.all():
                    faixas.append(
                        {
                            "faixa_etaria": f.faixa_etaria.__str__,
                            "quantidade_alunos": f.quantidade,
                            "matriculados_quando_criado": f.matriculados_quando_criado,
                        }
                    )
            periodo["faixas_etarias"] = faixas

            periodo["total_solicitacao"] = sum(
                qtd_solicitacao.exclude(
                    faixas_etarias__quantidade__isnull=True
                ).values_list("faixas_etarias__quantidade", flat=True)
            )
            periodo["total_matriculados"] = sum(
                qtd_solicitacao.exclude(
                    faixas_etarias__matriculados_quando_criado__isnull=True
                ).values_list("faixas_etarias__matriculados_quando_criado", flat=True)
            )
            periodos_cei.append(periodo)

    for vinculo in vinculos_emei:
        if vinculo.periodo_escolar.nome in periodos_escolares_emei:
            periodo = {}
            periodo["nome"] = vinculo.periodo_escolar.nome
            qtd_solicitacao = (
                solicitacao.substituicoes_cemei_emei_periodo_escolar.filter(
                    periodo_escolar__nome=vinculo.periodo_escolar.nome
                )
            )
            periodo["tipos_alimentacao_de"] = ", ".join(
                qtd_solicitacao.exclude(
                    tipos_alimentacao_de__nome__isnull=True
                ).values_list("tipos_alimentacao_de__nome", flat=True)
            )
            periodo["tipos_alimentacao_para"] = ", ".join(
                qtd_solicitacao.exclude(
                    tipos_alimentacao_para__nome__isnull=True
                ).values_list("tipos_alimentacao_para__nome", flat=True)
            )
            periodo["total_solicitacao"] = sum(
                qtd_solicitacao.exclude(qtd_alunos__isnull=True).values_list(
                    "qtd_alunos", flat=True
                )
            )
            periodo["total_matriculados"] = sum(
                qtd_solicitacao.exclude(
                    matriculados_quando_criado__isnull=True
                ).values_list("matriculados_quando_criado", flat=True)
            )
            periodos_emei.append(periodo)
    data_final = None
    if solicitacao.data_final:
        data_final = solicitacao.data_final.strftime(FORMATO_DATA_BRASILEIRO)
    html_string = render_to_string(
        "solicitacao_alteracao_cardapio_cemei.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "fluxo": constants.FLUXO_ALTERACAO_DE_CARDAPIO,
            "width": get_width(constants.FLUXO_ALTERACAO_DE_CARDAPIO, solicitacao.logs),
            "logs": formata_logs(logs),
            "periodos_cei": periodos_cei,
            "periodos_emei": periodos_emei,
            "periodos_escolares_emei": periodos_escolares_emei,
            "motivo": solicitacao.motivo,
            "data_de": solicitacao.data.strftime(FORMATO_DATA_BRASILEIRO),
            "data_ate": data_final,
        },
    )
    return html_to_pdf_response(
        html_string,
        f"alteracao_tipo_alimentacao_cemei_{solicitacao.id_externo}.pdf",
        request,
    )


def _escola_relatorio_dieta(solicitacao):
    if solicitacao.tipo_solicitacao == "COMUM" and not solicitacao.dieta_origem_id:
        return solicitacao.rastro_escola
    return solicitacao.escola_destino


def _nome_escola_dieta_origem(solicitacao):
    if not solicitacao.dieta_origem_id:
        return None
    if not solicitacao.dieta_origem or not solicitacao.dieta_origem.rastro_escola:
        return None
    return solicitacao.dieta_origem.rastro_escola.nome


def relatorio_dieta_especial_conteudo(solicitacao, request=None):
    escola = _escola_relatorio_dieta(solicitacao)
    escola_origem = solicitacao.rastro_escola
    nome_escola_dieta_origem = _nome_escola_dieta_origem(solicitacao)
    logs = solicitacao.logs
    if solicitacao.logs.filter(
        status_evento=LogSolicitacoesUsuario.INICIO_FLUXO_INATIVACAO
    ).exists():
        if solicitacao.logs.filter(
            status_evento=LogSolicitacoesUsuario.TERCEIRIZADA_TOMOU_CIENCIA
        ).exists():
            fluxo = constants.FLUXO_DIETA_ESPECIAL_INATIVACAO
        elif solicitacao.logs.filter(
            status_evento__in=[
                LogSolicitacoesUsuario.ESCOLA_CANCELOU,
                LogSolicitacoesUsuario.CODAE_AUTORIZOU_CANCELAMENTO_DIETA_ESPECIAL,
            ]
        ).exists():
            fluxo = constants.FLUXO_DIETA_ESPECIAL_INATIVACAO_CANCELADO
        else:
            fluxo = constants.FLUXO_DIETA_ESPECIAL_INATIVACAO_INCOMPLETO
    else:
        fluxo = constants.FLUXO_DIETA_ESPECIAL
    eh_importado = solicitacao.eh_importado
    log_cancelamento = [
        log
        for log in logs
        if log.status_evento
        in [
            LogSolicitacoesUsuario.ESCOLA_CANCELOU,
            LogSolicitacoesUsuario.CODAE_AUTORIZOU_CANCELAMENTO_DIETA_ESPECIAL,
        ]
    ]
    usuario = request.user if request else None
    html_string = render_to_string(
        "solicitacao_dieta_especial.html",
        {
            "escola": escola,
            "escola_origem": escola_origem,
            "lote": escola.lote,
            "solicitacao": solicitacao,
            "fluxo": fluxo,
            "width": get_width(fluxo, solicitacao.logs),
            "logs": formata_logs(logs),
            "nome_escola_dieta_origem": nome_escola_dieta_origem,
            "eh_importado": eh_importado,
            "foto_aluno": solicitacao.aluno.foto_aluno_base64,
            "justificativa_cancelamento": (
                log_cancelamento[0].justificativa if log_cancelamento else None
            ),
            "tipo_usuario": usuario.tipo_usuario if usuario else None,
        },
    )
    return html_string


def relatorio_dieta_especial_historico_conteudo(solicitacao):
    aluno = solicitacao.aluno
    escola_origem = solicitacao.escola
    escola_destino = solicitacao.escola_destino

    logs = solicitacao.logs

    data_inicio = (
        solicitacao.data_inicio.strftime(FORMATO_DATA_BRASILEIRO)
        if solicitacao.data_inicio
        else None
    )
    data_termino = (
        solicitacao.data_termino.strftime(FORMATO_DATA_BRASILEIRO)
        if solicitacao.data_termino
        else None
    )
    periodo_vigencia = data_inicio
    if data_termino:
        periodo_vigencia = f"{data_inicio} - {data_termino}"

    justificativa_negacao = (
        solicitacao.justificativa_negacao if solicitacao.justificativa_negacao else None
    )
    html_string = render_to_string(
        "historico_dieta_especial.html",
        {
            "aluno": aluno,
            "periodo_vigencia": periodo_vigencia,
            "logs": formata_logs(logs),
            "solicitacao": solicitacao,
            "subtitulo": "RELATÓRIO DE HISTÓRICO DE DIETA ESPECIAL",
            "escola_origem": escola_origem,
            "escola_destino": escola_destino,
            "justificativa_negacao": justificativa_negacao,
        },
    )
    return html_string


def relatorio_guia_de_remessa(guias, is_async=False):  # noqa C901
    SERVER_NAME = env.str("SERVER_NAME", default=None)
    page = None
    lista_pdfs = []
    for guia in guias:
        lista_imagens_conferencia = []
        lista_imagens_reposicao = []
        conferencias_individuais = []
        reposicoes_individuais = []
        reposicao = None
        insucesso = guia.insucessos.last() if guia.insucessos else None
        todos_alimentos = guia.alimentos.all().annotate(
            peso_total=Sum(
                F("embalagens__capacidade_embalagem") * F("embalagens__qtd_volume"),
                output_field=FloatField(),
            )
        )

        if (
            guia.status == GuiaStatus.PENDENTE_DE_CONFERENCIA
            or guia.status == GuiaStatus.CANCELADA
        ):
            conferencia = None
            reposicao = None
        elif guia.status == GuiaStatus.RECEBIDA:
            conferencia = guia.conferencias.last()

        else:
            conferencia = guia.conferencias.filter(eh_reposicao=False).last()
            reposicao = guia.conferencias.filter(eh_reposicao=True).last()
            if conferencia:
                conferencias_individuais = conferencia.conferencia_dos_alimentos.all()
            if reposicao:
                reposicoes_individuais = reposicao.conferencia_dos_alimentos.all()
            for alimento_guia in todos_alimentos:
                conferencias_alimento = []
                reposicoes_alimento = []
                for alimento_conferencia in conferencias_individuais:
                    if (
                        alimento_guia.nome_alimento
                        == alimento_conferencia.nome_alimento
                    ):
                        for embalagem in alimento_guia.embalagens.all():
                            if (
                                embalagem.tipo_embalagem
                                == alimento_conferencia.tipo_embalagem
                            ):
                                embalagem.qtd_recebido = (
                                    alimento_conferencia.qtd_recebido
                                )
                                embalagem.ocorrencia = alimento_conferencia.ocorrencia
                                embalagem.observacao = alimento_conferencia.observacao
                                embalagem.arquivo = alimento_conferencia.arquivo
                                if alimento_conferencia.arquivo:
                                    imagem = {
                                        "nome_alimento": alimento_guia.nome_alimento,
                                        "arquivo": alimento_conferencia.arquivo,
                                    }
                                    lista_filtrada = [
                                        a
                                        for a in lista_imagens_conferencia
                                        if a["nome_alimento"]
                                        == alimento_guia.nome_alimento
                                    ]
                                    if not lista_filtrada:
                                        lista_imagens_conferencia.append(imagem)
                                conferencias_alimento.append(embalagem)
                        alimento_guia.embalagens_conferidas = conferencias_alimento
                for alimento_reposicao in reposicoes_individuais:
                    if alimento_guia.nome_alimento == alimento_reposicao.nome_alimento:
                        for embalagem in alimento_guia.embalagens.all():
                            if (
                                embalagem.tipo_embalagem
                                == alimento_reposicao.tipo_embalagem
                            ):
                                embalagem.qtd_recebido = alimento_reposicao.qtd_recebido
                                embalagem.ocorrencia = alimento_reposicao.ocorrencia
                                embalagem.observacao = alimento_reposicao.observacao
                                embalagem.arquivo = alimento_reposicao.arquivo
                                if alimento_reposicao.arquivo:
                                    imagem = {
                                        "nome_alimento": alimento_guia.nome_alimento,
                                        "arquivo": alimento_reposicao.arquivo,
                                    }
                                    lista_filtrada = [
                                        a
                                        for a in lista_imagens_reposicao
                                        if a["nome_alimento"]
                                        == alimento_guia.nome_alimento
                                    ]
                                    if not lista_filtrada:
                                        lista_imagens_reposicao.append(imagem)
                                reposicoes_alimento.append(embalagem)
                        alimento_guia.embalagens_repostas = reposicoes_alimento

        if todos_alimentos:
            page = guia.as_dict()
            peso_total_pagina = round(
                sum(alimento.peso_total for alimento in todos_alimentos), 2
            )
            page["alimentos"] = todos_alimentos
            page["peso_total"] = peso_total_pagina
            page["status_guia"] = retorna_status_guia_remessa(page["status"])
            page["insucesso"] = insucesso
            page["conferencia"] = conferencia
            page["reposicao"] = reposicao
            page["lista_imagens_conferencia"] = lista_imagens_conferencia
            page["lista_imagens_reposicao"] = lista_imagens_reposicao

        html_template = get_template("logistica/guia_remessa/relatorio_guia.html")
        html_string = html_template.render(
            {
                "pages": [page],
                "URL": SERVER_NAME,
                "base_static_url": staticfiles_storage.location,
            }
        )

        data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)

        lista_pdfs.append(html_string.replace("dt_file", data_arquivo))

    if len(lista_pdfs) == 1:
        if guia.status == GuiaStatus.CANCELADA:
            return html_to_pdf_watermark(
                lista_pdfs[0], f"guia_{guia.numero_guia}.pdf", "cancel-1.pdf", is_async
            )
        else:
            return html_to_pdf_file(
                lista_pdfs[0], f"guia_{guia.numero_guia}.pdf", is_async
            )
    else:
        return html_to_pdf_multiple(lista_pdfs, "guias_de_remessa.pdf", is_async)


def relatorio_dieta_especial(request, solicitacao):
    """
    Esta é uma função interna (não exposta via URL) chamada para gerar PDF.
    Segura contra métodos HTTP inseguros.

    """

    valida_request_method_get(request)

    html_string = relatorio_dieta_especial_conteudo(solicitacao, request)
    return html_to_pdf_response(
        html_string, f"dieta_especial_{solicitacao.id_externo}.pdf"
    )


def relatorio_dieta_especial_historico(solicitacao):
    html_string = relatorio_dieta_especial_historico_conteudo(solicitacao)
    return html_to_pdf_response(
        html_string, f"dieta_especial_historico_{solicitacao.id_externo}.pdf"
    )


def relatorio_dietas_especiais_terceirizada(dados):
    html_string = render_to_string(
        "relatorio_dietas_especiais_terceirizada.html", dados
    )
    return html_to_pdf_file(
        html_string, "produtos_homologados_por_terceirizada.pdf", True
    )


def _obter_dados_transferencia_automatica_protocolo(solicitacao):
    if not solicitacao.dieta_origem_id:
        return None, solicitacao.data_inicio

    log_transferencia = solicitacao.logs.filter(
        status_evento=LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE
    ).last()
    data_autorizacao = (
        log_transferencia.criado_em if log_transferencia else solicitacao.data_inicio
    )
    nome_unidade_origem = None
    if solicitacao.dieta_origem and solicitacao.dieta_origem.rastro_escola:
        nome_unidade_origem = solicitacao.dieta_origem.rastro_escola.nome
    return nome_unidade_origem, data_autorizacao


def relatorio_dieta_especial_protocolo(request, solicitacao, sem_foto=False):
    """
    Esta é uma função interna (não exposta via URL) chamada para gerar PDF.
    Segura contra métodos HTTP inseguros.

    """

    valida_request_method_get(request)

    if solicitacao.tipo_solicitacao == "COMUM":
        escola = solicitacao.rastro_escola
    else:
        escola = solicitacao.escola_destino
    substituicao_ordenada = solicitacao.substituicoes.order_by("alimento__nome")

    referencia = "unidade" if escola.eh_parceira else "empresa"
    justificativa = obter_justificativa_dieta(solicitacao)
    eh_alteracao_ue = solicitacao.tipo_solicitacao == "ALTERACAO_UE"
    (
        nome_unidade_origem_transferencia,
        data_autorizacao,
    ) = _obter_dados_transferencia_automatica_protocolo(solicitacao)

    autorizada = (
        SolicitacoesCODAE.get_autorizados_dieta_especial()
        .filter(uuid=solicitacao.uuid)
        .exists()
    )
    incluir_autorizacao_imagem = False
    if (justificativa and eh_alteracao_ue is False) or autorizada:
        incluir_autorizacao_imagem = True

    html_string = render_to_string(
        "solicitacao_dieta_especial_protocolo.html",
        {
            "referencia": referencia,
            "escola": escola,
            "solicitacao": solicitacao,
            "substituicoes": substituicao_ordenada,
            "data_autorizacao": data_autorizacao,
            "data_termino": solicitacao.data_termino,
            "data_ultima_atualizacao": solicitacao.data_ultima_atualizacao_protocolo,
            "nome_unidade_origem_transferencia": nome_unidade_origem_transferencia,
            "log_autorizacao": solicitacao.get_log_autorizado,
            "foto_aluno": None if sem_foto else solicitacao.aluno.foto_aluno_base64,
            "eh_dieta_especial": True,
            "eh_protocolo_dieta_especial": eh_alteracao_ue,
            "motivo": (
                solicitacao.motivo_alteracao_ue.nome.split(" - ")[1]
                if solicitacao.motivo_alteracao_ue
                else None
            ),
            "justificativa": justificativa,
            "direito_imagem": incluir_autorizacao_imagem,
        },
    )
    if request:
        return html_to_pdf_response(
            html_string, f"dieta_especial_{solicitacao.id_externo}.pdf"
        )
    else:
        return html_string


def relatorio_inclusao_alimentacao_continua(solicitacao):
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    contexto_inclusao_continua = (
        _build_contexto_relatorio_inclusao_alimentacao_continua(solicitacao)
    )
    html_string = render_to_string(
        "solicitacao_inclusao_alimentacao_continua.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "fluxo": constants.FLUXO_INCLUSAO_ALIMENTACAO,
            "width": get_width(constants.FLUXO_INCLUSAO_ALIMENTACAO, solicitacao.logs),
            "logs": formata_logs(logs),
            "week": {"D": 6, "S": 0, "T": 1, "Q": 2, "Qi": 3, "Sx": 4, "Sb": 5},
            **contexto_inclusao_continua,
        },
    )
    return html_to_pdf_response(
        html_string, f"inclusao_alimentacao_continua_{solicitacao.id_externo}.pdf"
    )


def relatorio_inclusao_alimentacao_normal(request, solicitacao):
    """
    Esta é uma função interna (não exposta via URL) chamada para gerar PDF.
    Segura contra métodos HTTP inseguros.

    """

    valida_request_method_get(request)

    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    html_string = render_to_string(
        "solicitacao_inclusao_alimentacao_normal.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "fluxo": constants.FLUXO_INCLUSAO_ALIMENTACAO,
            "width": get_width(constants.FLUXO_INCLUSAO_ALIMENTACAO, solicitacao.logs),
            "logs": formata_logs(logs),
        },
    )
    return html_to_pdf_response(
        html_string, f"inclusao_alimentacao_{solicitacao.id_externo}.pdf"
    )


def _montar_faixas(qa, periodo_interno, periodo_externo):
    p_faixas = qa.filter(
        periodo__nome=periodo_interno,
        periodo_externo__nome=periodo_externo,
    )
    total_inclusao = sum(p_faixas.values_list("quantidade_alunos", flat=True))
    total_matriculados = sum(
        p_faixas.values_list("matriculados_quando_criado", flat=True)
    )
    faixas = [
        {
            "nome_faixa": x.faixa_etaria.__str__(),
            "quantidade_alunos": x.quantidade_alunos,
            "matriculados_quando_criado": x.matriculados_quando_criado,
        }
        for x in p_faixas
    ]
    return faixas, total_inclusao, total_matriculados


def _montar_inclusoes_cei(solicitacao, escola):
    qa = solicitacao.quantidade_alunos_por_faixas_etarias
    vinculos_class = VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar
    inclusoes = []
    for periodo_externo in solicitacao.periodos_da_solicitacao(
        nivel_interno=False, nome_coluna="periodo_externo"
    ):
        inclusao = {"periodo_externo_nome": periodo_externo}
        vinculo = vinculos_class.objects.filter(
            periodo_escolar__nome=periodo_externo,
            ativo=True,
            tipo_unidade_escolar=escola.tipo_unidade,
        ).first()
        if vinculo:
            inclusao["tipos_alimentacao"] = ", ".join(
                vinculo.tipos_alimentacao.values_list("nome", flat=True)
            )
        else:
            inclusao["tipos_alimentacao"] = ""
        if periodo_externo == "INTEGRAL":
            inclusao["periodos_internos"] = []
            for periodo_interno in solicitacao.periodos_da_solicitacao(
                nivel_interno=True, nome_coluna="periodo"
            ):
                faixas, total_inclusao, total_matriculados = _montar_faixas(
                    qa, periodo_interno, periodo_externo
                )
                inclusao["periodos_internos"].append(
                    {
                        "periodo_interno_nome": periodo_interno,
                        "quantidades_faixas": faixas,
                        "total_inclusao": total_inclusao,
                        "total_matriculados": total_matriculados,
                    }
                )
        else:
            faixas, total_inclusao, total_matriculados = _montar_faixas(
                qa, periodo_externo, periodo_externo
            )
            inclusao["quantidades_faixas"] = faixas
            inclusao["total_inclusao"] = total_inclusao
            inclusao["total_matriculados"] = total_matriculados
        inclusoes.append(inclusao)
    return inclusoes


def relatorio_inclusao_alimentacao_cei(solicitacao):
    """Gera o PDF da solicitação de inclusão de alimentação da CEI.

    Args:
        solicitacao: solicitação de inclusão de alimentação da CEI.
    """
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    if solicitacao.periodo_escolar:
        html_string = render_to_string(
            "solicitacao_inclusao_alimentacao_cei.html",
            {
                "escola": escola,
                "solicitacao": solicitacao,
                "fluxo": constants.FLUXO_PARTINDO_ESCOLA,
                "width": get_width(constants.FLUXO_PARTINDO_ESCOLA, solicitacao.logs),
                "logs": formata_logs(logs),
            },
        )
    else:
        inclusoes = _montar_inclusoes_cei(solicitacao, escola)
        html_string = render_to_string(
            "novo_solicitacao_inclusao_alimentacao_cei.html",
            {
                "escola": escola,
                "solicitacao": solicitacao,
                "fluxo": constants.FLUXO_PARTINDO_ESCOLA,
                "width": get_width(constants.FLUXO_PARTINDO_ESCOLA, solicitacao.logs),
                "logs": formata_logs(logs),
                "inclusoes": inclusoes,
                "dias_motivos_da_inclusao_cei": solicitacao.inclusoes.all(),
            },
        )
    return html_to_pdf_response(
        html_string, f"inclusao_alimentacao_{solicitacao.id_externo}.pdf"
    )


def relatorio_inclusao_alimentacao_cemei(request, solicitacao):  # noqa C901
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    periodos_escolares_cei = []
    periodos_cei = []
    periodos_escolares_emei = []
    periodos_emei = []
    eh_evento_especifico = False

    for each in solicitacao.quantidade_alunos_cei_da_inclusao_cemei.all():
        if each.periodo_escolar.nome not in periodos_escolares_cei:
            periodos_escolares_cei.append(each.periodo_escolar.nome)
    for each in solicitacao.quantidade_alunos_emei_da_inclusao_cemei.all():
        if each.periodo_escolar.nome not in periodos_escolares_emei:
            periodos_escolares_emei.append(each.periodo_escolar.nome)

    vinculos_class = VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar
    vinculos_cei = vinculos_class.objects.filter(
        periodo_escolar__nome__in=PERIODOS_ESPECIAIS_CEMEI,
        tipo_unidade_escolar__iniciais__in=[TIPO_UNIDADE_CEI_DIRET],
    )
    vinculos_cei = vinculos_cei.order_by("periodo_escolar__posicao")
    vinculos_emei = vinculos_class.objects.filter(
        periodo_escolar__nome__in=PERIODOS_ESPECIAIS_CEMEI,
        tipo_unidade_escolar__iniciais__in=[TIPOS_UNIDADE_ESCOLAR.EMEI.value],
    )

    if solicitacao.dias_motivos_da_inclusao_cemei.filter(
        motivo__nome=MotivoInclusaoNormal.EVENTO_ESPECIFICO
    ):
        eh_evento_especifico = True
        vinculos_emei = vinculos_class.objects.filter(
            periodo_escolar__nome__in=PERIODOS_CEMEI_EVENTO_ESPECIFICO,
            tipo_unidade_escolar__iniciais__in=[TIPOS_UNIDADE_ESCOLAR.EMEI.value],
        )
    vinculos_emei = vinculos_emei.order_by("periodo_escolar__posicao")
    for vinculo in vinculos_cei:
        if vinculo.periodo_escolar.nome in periodos_escolares_cei:
            periodo = {}
            faixas = []
            periodo["nome"] = vinculo.periodo_escolar.nome
            periodo["tipos_alimentacao"] = ", ".join(
                vinculo.tipos_alimentacao.values_list("nome", flat=True)
            )
            qtd_solicitacao = (
                solicitacao.quantidade_alunos_cei_da_inclusao_cemei.filter(
                    periodo_escolar__nome=vinculo.periodo_escolar.nome
                )
            )
            for faixa in qtd_solicitacao:
                faixas.append(
                    {
                        "faixa_etaria": faixa.faixa_etaria.__str__,
                        "quantidade_alunos": faixa.quantidade_alunos,
                        "matriculados_quando_criado": faixa.matriculados_quando_criado,
                    }
                )
            periodo["faixas_etarias"] = faixas
            periodo["total_solicitacao"] = sum(
                qtd_solicitacao.values_list("quantidade_alunos", flat=True)
            )
            periodo["total_matriculados"] = sum(
                qtd_solicitacao.values_list("matriculados_quando_criado", flat=True)
            )
            periodos_cei.append(periodo)

    for vinculo in vinculos_emei:
        if vinculo.periodo_escolar.nome in periodos_escolares_emei:
            periodo = {}
            periodo["nome"] = vinculo.periodo_escolar.nome
            tipos_alimentacao = ", ".join(
                vinculo.tipos_alimentacao.exclude(
                    nome__icontains=TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
                ).values_list("nome", flat=True)
            )
            if (
                eh_evento_especifico
                and not solicitacao.escola.periodos_escolares().filter(
                    nome=periodo["nome"]
                )
            ):
                vinculo_integral = vinculos_emei.get(periodo_escolar__nome="INTEGRAL")
                tipos_alimentacao = ", ".join(
                    vinculo_integral.tipos_alimentacao.exclude(
                        nome__icontains=TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
                    ).values_list("nome", flat=True)
                )
            qtd_solicitacao = (
                solicitacao.quantidade_alunos_emei_da_inclusao_cemei.filter(
                    periodo_escolar__nome=vinculo.periodo_escolar.nome
                )
            )
            if qtd_solicitacao and qtd_solicitacao[0].tipos_alimentacao.all():
                tipos_alimentacao = ", ".join(
                    qtd_solicitacao[0]
                    .tipos_alimentacao.all()
                    .values_list("nome", flat=True)
                )
            periodo["tipos_alimentacao"] = tipos_alimentacao
            periodo["total_solicitacao"] = sum(
                qtd_solicitacao.values_list("quantidade_alunos", flat=True)
            )
            periodo["total_matriculados"] = sum(
                qtd_solicitacao.values_list("matriculados_quando_criado", flat=True)
            )
            periodos_emei.append(periodo)

    motivos = formata_motivos_inclusao(solicitacao.dias_motivos_da_inclusao_cemei.all())
    html_string = render_to_string(
        "solicitacao_inclusao_alimentacao_cemei.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "fluxo": constants.FLUXO_INCLUSAO_ALIMENTACAO,
            "width": get_width(constants.FLUXO_INCLUSAO_ALIMENTACAO, solicitacao.logs),
            "logs": formata_logs(logs),
            "motivos": motivos,
            "periodos_cei": periodos_cei,
            "periodos_escolares_cei": periodos_escolares_cei,
            "periodos_emei": periodos_emei,
            "periodos_escolares_emei": periodos_escolares_emei,
            "eh_evento_especifico": eh_evento_especifico,
        },
    )
    return html_to_pdf_response(
        html_string, f"inclusao_alimentacao_cemei_{solicitacao.id_externo}.pdf"
    )


def relatorio_kit_lanche_passeio(solicitacao):
    TEMPO_PASSEIO = {"0": "até 4 horas", "1": "de 5 a 7 horas", "2": "8 horas ou mais"}
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    tempo_passeio_num = str(solicitacao.solicitacao_kit_lanche.tempo_passeio)
    tempo_passeio = TEMPO_PASSEIO.get(tempo_passeio_num)
    html_string = render_to_string(
        "solicitacao_kit_lanche_passeio.html",
        {
            "tempo_passeio": tempo_passeio,
            "escola": escola,
            "solicitacao": solicitacao,
            "quantidade_kits": solicitacao.solicitacao_kit_lanche.kits.all().count()
            * solicitacao.quantidade_alunos,
            "fluxo": constants.FLUXO_KIT_LANCHE_PASSEIO,
            "width": get_width(constants.FLUXO_KIT_LANCHE_PASSEIO, solicitacao.logs),
            "logs": formata_logs(logs),
        },
    )
    return html_to_pdf_response(
        html_string, f"solicitacao_avulsa_{solicitacao.id_externo}.pdf"
    )


def relatorio_kit_lanche_passeio_cei(solicitacao):
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    html_string = render_to_string(
        "solicitacao_kit_lanche_passeio_cei.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "quantidade_kits": solicitacao.solicitacao_kit_lanche.kits.all().count()
            * solicitacao.quantidade_alunos,
            "fluxo": constants.FLUXO_PARTINDO_ESCOLA,
            "width": get_width(constants.FLUXO_PARTINDO_ESCOLA, solicitacao.logs),
            "logs": formata_logs(logs),
        },
    )
    return html_to_pdf_response(
        html_string, f"solicitacao_avulsa_{solicitacao.id_externo}.pdf"
    )


def relatorio_kit_lanche_passeio_cemei(request, solicitacao):
    TEMPO_PASSEIO = {0: "até 4 horas", 1: "de 5 a 7 horas", 2: "8 horas ou mais"}
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    tempo_passeio_cei = None
    tempo_passeio_emei = None
    if solicitacao.tem_solicitacao_cei:
        tempo_passeio_cei = TEMPO_PASSEIO.get(solicitacao.solicitacao_cei.tempo_passeio)
    if solicitacao.tem_solicitacao_emei:
        tempo_passeio_emei = TEMPO_PASSEIO.get(
            solicitacao.solicitacao_emei.tempo_passeio
        )
    html_string = render_to_string(
        "solicitacao_kit_lanche_cemei.html",
        {
            "tempo_passeio_cei": tempo_passeio_cei,
            "tempo_passeio_emei": tempo_passeio_emei,
            "escola": escola,
            "solicitacao": solicitacao,
            "fluxo": constants.FLUXO_KIT_LANCHE_PASSEIO,
            "width": get_width(constants.FLUXO_KIT_LANCHE_PASSEIO, solicitacao.logs),
            "logs": formata_logs(logs),
        },
    )
    return html_to_pdf_response(
        html_string, f"solicitacao_kit_lanche_cemei_{solicitacao.id_externo}.pdf"
    )


def relatorio_inversao_dia_de_cardapio(solicitacao):
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    data_de = solicitacao.data_de
    data_para = solicitacao.data_para
    html_string = render_to_string(
        "solicitacao_inversao_de_cardapio.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "data_de": data_de,
            "data_para": data_para,
            "fluxo": constants.FLUXO_INVERSAO_DIA_CARDAPIO,
            "width": get_width(constants.FLUXO_INVERSAO_DIA_CARDAPIO, solicitacao.logs),
            "logs": formata_logs(logs),
        },
    )
    return html_to_pdf_response(
        html_string, f"solicitacao_inversao_{solicitacao.id_externo}.pdf"
    )


def relatorio_suspensao_de_alimentacao(solicitacao):
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    # TODO: GrupoSuspensaoAlimentacaoSerializerViewSet não tem motivo, quem
    # tem é cada suspensão do relacionamento
    suspensoes = solicitacao.suspensoes_alimentacao.all()
    quantidades_por_periodo = solicitacao.quantidades_por_periodo.all()
    existe_cancelamento = suspensoes.filter(cancelado=True).exists()
    html_string = render_to_string(
        "solicitacao_suspensao_de_alimentacao.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "suspensoes": suspensoes,
            "existe_cancelamento": existe_cancelamento,
            "quantidades_por_periodo": quantidades_por_periodo,
            "fluxo": constants.FLUXO_SUSPENSAO_ALIMENTACAO,
            "width": get_width(constants.FLUXO_SUSPENSAO_ALIMENTACAO, solicitacao.logs),
            "logs": formata_logs(logs),
        },
    )
    return html_to_pdf_response(
        html_string, f"solicitacao_suspensao_{solicitacao.id_externo}.pdf"
    )


def relatorio_suspensao_de_alimentacao_cei(solicitacao):
    escola = solicitacao.rastro_escola
    escola = _aplica_nome_historico_escola(escola, solicitacao.data)
    logs = solicitacao.logs
    periodos_escolares = solicitacao.periodos_escolares.all()
    html_string = render_to_string(
        "solicitacao_suspensao_de_alimentacao_cei.html",
        {
            "escola": escola,
            "solicitacao": solicitacao,
            "periodos_escolares": periodos_escolares,
            "fluxo": constants.FLUXO_SUSPENSAO_ALIMENTACAO,
            "width": get_width(constants.FLUXO_SUSPENSAO_ALIMENTACAO, solicitacao.logs),
            "logs": formata_logs(logs),
        },
    )
    return html_to_pdf_response(
        html_string, f"solicitacao_suspensao_cei_{solicitacao.id_externo}.pdf"
    )


def relatorio_produto_homologacao(request, produto):
    """
    Esta é uma função interna (não exposta via URL) chamada para gerar PDF.
    Segura contra métodos HTTP inseguros.
    """

    valida_request_method_get(request)

    homologacao = produto.homologacao
    terceirizada = homologacao.rastro_terceirizada
    reclamacao = homologacao.reclamacoes.filter(
        status=ReclamacaoProdutoWorkflow.CODAE_ACEITOU
    ).first()
    logs = homologacao.logs
    lotes = terceirizada.lotes.all()
    justificativa_analise_sensorial = get_ultima_justificativa_analise_sensorial(
        produto
    )

    template_name = (
        "homologacao_produto_antigo.html"
        if env("DJANGO_ENV") == "production"
        else "homologacao_produto.html"
    )

    html_string = render_to_string(
        template_name,
        {
            "terceirizada": terceirizada,
            "reclamacao": reclamacao,
            "homologacao": homologacao,
            "fluxo": constants.FLUXO_HOMOLOGACAO_PRODUTO,
            "width": get_width(constants.FLUXO_HOMOLOGACAO_PRODUTO, logs),
            "produto": produto,
            "diretorias_regionais": get_diretorias_regionais(lotes),
            "logs": formata_logs(logs),
            "justificativa_analise_sensorial": justificativa_analise_sensorial,
        },
    )
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    html_string = html_string.replace("dt_file", data_arquivo)
    return html_to_pdf_response(
        html_string, f"produto_homologacao_{produto.id_externo}.pdf"
    )


def relatorio_historico_produto(produto):
    homologacao = produto.homologacao
    terceirizada = homologacao.rastro_terceirizada
    logs = homologacao.logs.order_by("criado_em")

    html_string = render_to_string(
        "relatorio_historico_produto.html",
        {
            "terceirizada": terceirizada,
            "homologacao": homologacao,
            "produto": produto,
            "logs": formata_logs(logs),
        },
    )

    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    html_string = html_string.replace("dt_file", data_arquivo)

    response = html_to_pdf_response(
        html_string,
        f"relatorio_historico_produto_{produto.id_externo}.pdf",
    )

    return response.content


def relatorio_marcas_por_produto_homologacao(produtos, dados, filtros):
    html_string = render_to_string(
        "homologacao_marcas_por_produto.html",
        {
            "produtos": produtos,
            "hoje": datetime.date.today(),
            "dados": dados,
            "filtros": filtros,
        },
    )
    return html_to_pdf_file(
        html_string, "relatorio_marcas_por_produto_homologacao.pdf", True
    )


def produtos_suspensos_por_edital(produtos, data_final, nome_edital, filtros):
    html_string = render_to_string(
        "produtos_suspensos_por_edital.html",
        {
            "produtos": produtos,
            "total": len(produtos),
            "hoje": datetime.date.today().strftime(FORMATO_DATA_BRASILEIRO),
            "data_final": (
                data_final
                if data_final
                else datetime.date.today().strftime(FORMATO_DATA_BRASILEIRO)
            ),
            "nome_edital": nome_edital,
            "filtros": filtros,
        },
    )
    return html_to_pdf_file(
        html_string, "relatorio_produto_suspenso_no_edital.pdf", True
    )


def relatorio_produtos_suspensos(produtos, filtros):
    if (
        filtros["cabecario_tipo"] == "CABECARIO_POR_DATA"
        and "data_suspensao_inicial" not in filtros
    ):
        data_suspensao_inicial = datetime.datetime.today()
        for produto in produtos:
            ultimo_log = produto.ultima_homologacao.ultimo_log
            if ultimo_log.criado_em < data_suspensao_inicial:
                data_suspensao_inicial = ultimo_log.criado_em
        filtros["data_suspensao_inicial"] = data_suspensao_inicial.strftime(
            FORMATO_DATA_BRASILEIRO
        )

    html_string = render_to_string(
        "relatorio_suspensoes_produto.html", {"produtos": produtos, "config": filtros}
    )
    return html_to_pdf_response(html_string, "relatorio_suspensoes_produto.pdf")


def relatorio_produtos_em_analise_sensorial(produtos, filtros):
    data_incial_analise_padrao = produtos[0]["ultima_homologacao"][
        "log_solicitacao_analise"
    ]["criado_em"]
    contatos_terceirizada = produtos[0]["ultima_homologacao"]["rastro_terceirizada"][
        "contatos"
    ]
    config = get_config_cabecario_relatorio_analise(
        filtros, data_incial_analise_padrao, contatos_terceirizada
    )
    html_string = render_to_string(
        "relatorio_produto_em_analise_sensorial.html",
        {"produtos": produtos, "config": config},
    )
    return html_to_pdf_response(
        html_string, "relatorio_produtos_em_analise_sensorial.pdf"
    )


def relatorio_reclamacao_produtos(
    produtos: list[dict], quantidade_reclamacoes: int, filtros: dict
) -> bytes:
    """
    Gera um relatório em PDF com as reclamações de produtos processadas.

    Args:
        produtos (list[dict]): Lista de objetos/dicionários contendo informações dos produtos com reclamações
        quantidade_reclamacoes (int): Número total de reclamações consideradas no relatório
        filtros (dict): Dicionário contendo os parâmetros de filtragem aplicados:
            - data_inicial_reclamacao (str, optional): Data inicial do período
            - data_final_reclamacao (str, optional): Data final do período
            - lotes (list, optional): Lista de UUIDs dos lotes filtrados
            - editais (list): Lista de editais considerados

    Returns:
        bytes: Arquivo PDF gerado contendo o relatório de reclamações de produtos
    """
    cabecalho = cabecalho_reclamacao_produto(filtros)
    cabecalho["numero_reclamacoes"] = quantidade_reclamacoes
    html_string = render_to_string(
        "relatorio_reclamacao.html", {"produtos": produtos, "cabecalho": cabecalho}
    )
    return html_to_pdf_file(html_string, "relatorio_reclamacao_produtos.pdf", True)


def relatorio_quantitativo_por_terceirizada(request, filtros, dados_relatorio):
    dados_relatorio_transformados = transforma_dados_relatorio_quantitativo(
        dados_relatorio
    )
    html_string = render_to_string(
        "relatorio_quantitativo_por_terceirizada.html",
        {
            "filtros": filtros,
            "dados_relatorio": dados_relatorio_transformados,
            "qtde_filtros": conta_filtros(filtros),
        },
    )
    return html_to_pdf_response(
        html_string, "relatorio_quantitativo_por_terceirizada.pdf"
    )


def relatorio_produto_analise_sensorial(produto):
    homologacao = produto.homologacao
    terceirizada = homologacao.rastro_terceirizada
    logs = homologacao.logs
    lotes = terceirizada.lotes.all()
    html_string = render_to_string(
        "homologacao_analise_sensorial.html",
        {
            "terceirizada": terceirizada,
            "homologacao": homologacao,
            "fluxo": constants.FLUXO_HOMOLOGACAO_PRODUTO,
            "width": get_width(constants.FLUXO_HOMOLOGACAO_PRODUTO, logs),
            "produto": produto,
            "diretorias_regionais": get_diretorias_regionais(lotes),
            "logs": formata_logs(logs),
            "ultimo_log": homologacao.logs.last(),
        },
    )
    return html_to_pdf_response(
        html_string, f"produto_homologacao_relatorio_{produto.id_externo}.pdf"
    )


def relatorio_produtos_agrupado_terceirizada(
    tipo_usuario, dados_agrupados, dados, filtros
):
    html_string = render_to_string(
        "relatorio_produtos_por_terceirizada.html",
        {
            "dados_agrupados": dados_agrupados,
            "dados": dados,
            "filtros": filtros,
            "qtde_filtros": conta_filtros(filtros),
            "exibe_coluna_terceirizada": tipo_usuario not in ["escola", "terceirizada"],
        },
    )
    return html_to_pdf_file(
        html_string, "produtos_homologados_por_terceirizada.pdf", True
    )


def relatorio_produto_analise_sensorial_recebimento(produto):
    homologacao = produto.homologacao
    terceirizada = homologacao.rastro_terceirizada
    logs = homologacao.logs
    lotes = terceirizada.lotes.all()
    html_string = render_to_string(
        "homologacao_analise_sensorial_recebimento.html",
        {
            "terceirizada": terceirizada,
            "homologacao": homologacao,
            "fluxo": constants.FLUXO_HOMOLOGACAO_PRODUTO,
            "width": get_width(constants.FLUXO_HOMOLOGACAO_PRODUTO, logs),
            "produto": produto,
            "diretorias_regionais": get_diretorias_regionais(lotes),
            "logs": formata_logs(logs),
            "ultimo_log": homologacao.logs.last(),
        },
    )
    return html_to_pdf_response(
        html_string, f"produto_homologacao_{produto.id_externo}.pdf"
    )


def get_relatorio_dieta_especial(campos, form, queryset, user, nome_relatorio):
    status = None
    if "status" in form.cleaned_data:
        status = dict(form.fields["status"].choices).get(
            form.cleaned_data["status"], ""
        )
    html_string = render_to_string(
        f"{nome_relatorio}.html",
        {
            "campos": campos,
            "status": status,
            "filtros": form.cleaned_data,
            "queryset": queryset,
            "user": user,
        },
    )
    return html_to_pdf_response(html_string, f"{nome_relatorio}.pdf")


def relatorio_quantitativo_solic_dieta_especial(campos, form, queryset, user):
    return get_relatorio_dieta_especial(
        campos,
        form,
        queryset,
        user,
        "relatorio_quantitativo_solicitacoes_dieta_especial",
    )


def relatorio_quantitativo_classificacao_dieta_especial(campos, form, queryset, user):
    return get_relatorio_dieta_especial(
        campos,
        form,
        queryset,
        user,
        "relatorio_quantitativo_classificacao_dieta_especial",
    )


def relatorio_quantitativo_diag_dieta_especial(campos, form, queryset, user):
    return get_relatorio_dieta_especial(
        campos,
        form,
        queryset,
        user,
        "relatorio_quantitativo_diagnostico_dieta_especial",
    )


def relatorio_quantitativo_diag_dieta_especial_somente_dietas_ativas(
    campos, form, queryset, user
):
    return get_relatorio_dieta_especial(
        campos,
        form,
        queryset,
        user,
        "relatorio_quantitativo_diagnostico_dieta_especial_somente_dietas_ativas",
    )


def relatorio_geral_dieta_especial(form, queryset, user):
    return get_relatorio_dieta_especial(
        None, form, queryset, user, "relatorio_dieta_especial"
    )


def relatorio_geral_dieta_especial_pdf(form, queryset, user):
    status = None
    if "status" in form.cleaned_data:
        status = dict(form.fields["status"].choices).get(
            form.cleaned_data["status"], ""
        )
    html_string = render_to_string(
        "relatorio_dieta_especial.html",
        {
            "status": status,
            "filtros": form.cleaned_data,
            "queryset": queryset,
            "user": user,
        },
    )
    return html_to_pdf_file(html_string, NOME_ARQUIVO_DIETA_ESPECIAL, is_async=True)


def get_total_por_periodo(tabelas, campo, eh_cemei=False):
    dict_periodos_total_campo = {}
    for tabela in tabelas:
        periodos = tabela["periodos"]
        nomes_campos = tabela["nomes_campos"]
        if campo in nomes_campos:
            indices_campos = get_indices_campo(nomes_campos, campo)
            for indice_campo in indices_campos:
                periodo = get_periodo(periodos, indice_campo, tabela["len_periodos"])
                posicao_periodo = periodos.index(periodo)
                indice_valor = _calcular_indice_valor(
                    tabela, posicao_periodo, indice_campo, nomes_campos, campo, eh_cemei
                )
                valor = _obter_valor(tabela, indice_valor, indice_campo)
                dict_periodos_total_campo[periodo] = valor
    return dict_periodos_total_campo


def _calcular_indice_valor(
    tabela, posicao_periodo, indice_campo, nomes_campos, campo, eh_cemei
):
    if posicao_periodo == 0 or (nomes_campos.count(campo) == 1 and not eh_cemei):
        return indice_campo
    return sum(tabela["len_periodos"][:posicao_periodo]) + indice_campo


def _obter_valor(tabela, indice_valor, indice_principal):
    try:
        return tabela["valores_campos"][-1][indice_valor + 1]
    except IndexError:
        return tabela["valores_campos"][-1][indice_principal + 1]


def get_indices_campo(nomes_campos, campo):
    return [i for i, nome_campo in enumerate(nomes_campos) if nome_campo == campo]


def get_periodo(periodos, indice_campo, len_periodos):
    if len(periodos) > 1:
        for idx, _ in enumerate(len_periodos):
            if indice_campo < sum([v for v in len_periodos[: (idx + 1)]]):
                return periodos[idx]
    return periodos[0]


def _get_body_len(tabela):
    if not tabela:
        return 0
    body = tabela.get("body") or []
    return len(body)


def calcular_flags_dietas(
    alimentacao_rows,
    dietas_a_rows,
    dietas_b_rows,
    limite_tudo_junto=7,
    limite_alim_mais_a=10,
):
    tem_dietas = (dietas_a_rows + dietas_b_rows) > 0

    flags = {
        "tem_dietas": tem_dietas,
        "render_dieta_a_bloco_1": False,
        "render_dieta_b_bloco_1": False,
        "render_dieta_a_bloco_2": False,
        "render_dieta_b_bloco_2": False,
        "tem_dietas_bloco_1": False,
        "tem_dietas_bloco_2": False,
    }

    if not tem_dietas:
        return flags

    total_tudo = alimentacao_rows + dietas_a_rows + dietas_b_rows
    total_alim_a = alimentacao_rows + dietas_a_rows

    # 1) Tenta colocar Alimentação + A + B juntos
    if total_tudo <= limite_tudo_junto:
        flags["render_dieta_a_bloco_1"] = dietas_a_rows > 0
        flags["render_dieta_b_bloco_1"] = dietas_b_rows > 0

    # 2) Senão, tenta colocar Alimentação + A na mesma página
    elif total_alim_a <= limite_alim_mais_a:
        flags["render_dieta_a_bloco_1"] = dietas_a_rows > 0
        flags["render_dieta_b_bloco_2"] = dietas_b_rows > 0

    # 3) Senão, Alimentação sozinha; Dietas vão para a página seguinte
    else:
        flags["render_dieta_a_bloco_2"] = dietas_a_rows > 0
        flags["render_dieta_b_bloco_2"] = dietas_b_rows > 0

    flags["tem_dietas_bloco_1"] = (
        flags["render_dieta_a_bloco_1"] or flags["render_dieta_b_bloco_1"]
    )
    flags["tem_dietas_bloco_2"] = (
        flags["render_dieta_a_bloco_2"] or flags["render_dieta_b_bloco_2"]
    )

    return flags


def relatorio_historico_ocorrencias_medicao_inicial(
    solicitacao: SolicitacaoMedicaoInicial,
    logs,
    nome_arquivo,
) -> bytes:
    logo_sme = convert_image_to_base64(
        "src/relatorios/static/images/LOGO_FUNDO_CLARO.png", "png"
    )

    html_string = render_to_string(
        "relatorio_historico_ocorrencias_medicao_inicial.html",
        {
            "solicitacao": solicitacao,
            "logs": logs,
            "data_referencia": solicitacao.data_referencia,
            "logo_sme": logo_sme,
        },
    )
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    html_string = html_string.replace("dt_file", data_arquivo)

    return html_to_pdf_file(html_string, nome_arquivo, is_async=True)


def relatorio_solicitacao_medicao_por_escola(solicitacao):
    tabelas = build_tabelas_relatorio_medicao(solicitacao)
    dict_total_refeicoes = get_total_por_periodo(tabelas, "total_refeicoes_pagamento")
    dict_total_sobremesas = get_total_por_periodo(tabelas, "total_sobremesas_pagamento")

    tabela_escola_aberta = build_tabela_escola_aberta(solicitacao)
    if tabela_escola_aberta:
        tabelas.append(tabela_escola_aberta)

    tipos_contagem_alimentacao = list(
        solicitacao.tipos_contagem_alimentacao.values_list("nome", flat=True)
    )
    tipos_contagem_alimentacao = list(set(tipos_contagem_alimentacao))
    if solicitacao.descricao_metodo:
        tipos_contagem_alimentacao.append(f"Outros: {solicitacao.descricao_metodo}")
    tabela_observacoes = build_lista_campos_observacoes(solicitacao)

    primeira_tabela_somatorio, segunda_tabela_somatorio = build_tabela_somatorio_body(
        solicitacao, dict_total_refeicoes, dict_total_sobremesas
    )

    (
        primeira_tabela_somatorio_dietas_tipo_a,
        segunda_tabela_somatorio_dietas_tipo_a,
    ) = build_tabela_somatorio_dietas_body(
        solicitacao, ClassificacaoDieta.TIPO_A.upper()
    )

    (
        primeira_tabela_somatorio_dietas_tipo_b,
        segunda_tabela_somatorio_dietas_tipo_b,
    ) = build_tabela_somatorio_dietas_body(
        solicitacao, ClassificacaoDieta.TIPO_B.upper()
    )

    alimentacao_rows = _get_body_len(primeira_tabela_somatorio)
    dietas_a_rows = _get_body_len(primeira_tabela_somatorio_dietas_tipo_a)
    dietas_b_rows = _get_body_len(primeira_tabela_somatorio_dietas_tipo_b)

    flags_dietas = calcular_flags_dietas(
        alimentacao_rows=alimentacao_rows,
        dietas_a_rows=dietas_a_rows,
        dietas_b_rows=dietas_b_rows,
        limite_tudo_junto=7,
        limite_alim_mais_a=10,
    )

    html_string = render_to_string(
        "relatorio_solicitacao_medicao_por_escola.html",
        {
            "solicitacao": solicitacao,
            "tipos_contagem_alimentacao": tipos_contagem_alimentacao,
            "responsaveis": solicitacao.responsaveis.all(),
            "assinatura_escola": solicitacao.assinatura_ue,
            "assinatura_dre": solicitacao.assinatura_dre,
            "quantidade_dias_mes": range(
                1, monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1
            ),
            "tabelas": tabelas,
            "tabela_observacoes": tabela_observacoes,
            "primeira_tabela_somatorio": primeira_tabela_somatorio,
            "segunda_tabela_somatorio": segunda_tabela_somatorio,
            "primeira_tabela_somatorio_dietas_tipo_a": primeira_tabela_somatorio_dietas_tipo_a,
            "segunda_tabela_somatorio_dietas_tipo_a": segunda_tabela_somatorio_dietas_tipo_a,
            "primeira_tabela_somatorio_dietas_tipo_b": primeira_tabela_somatorio_dietas_tipo_b,
            "segunda_tabela_somatorio_dietas_tipo_b": segunda_tabela_somatorio_dietas_tipo_b,
            "alimentacao_rows": alimentacao_rows,
            "dietas_a_rows": dietas_a_rows,
            "dietas_b_rows": dietas_b_rows,
            **flags_dietas,
        },
    )

    if (
        solicitacao.status
        == SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE
    ):
        return html_to_pdf_file(html_string, NOME_ARQUIVO_DIETA_ESPECIAL, is_async=True)
    return html_to_pdf_watermark(
        html_string,
        NOME_ARQUIVO_DIETA_ESPECIAL,
        ARQUIVO_MARCA_DAGUA_PRELIMINAR,
        is_async=True,
    )


def relatorio_solicitacao_medicao_por_escola_recreio_nas_ferias(solicitacao):
    tabelas = build_tabelas_relatorio_medicao(
        solicitacao, ordem_periodos=ORDEM_PERIODOS_GRUPOS_RECREIO_NAS_FERIAS
    )
    dict_total_refeicoes = get_total_por_periodo(tabelas, "total_refeicoes_pagamento")
    dict_total_sobremesas = get_total_por_periodo(tabelas, "total_sobremesas_pagamento")

    tipos_contagem_alimentacao = list(
        solicitacao.tipos_contagem_alimentacao.values_list("nome", flat=True)
    )
    tipos_contagem_alimentacao = list(set(tipos_contagem_alimentacao))
    if solicitacao.descricao_metodo:
        tipos_contagem_alimentacao.append(f"Outros: {solicitacao.descricao_metodo}")
    tabela_observacoes = build_lista_campos_observacoes(solicitacao)

    tabela_somatorio_participantes, tabela_somatorio_colaboradores = (
        build_tabela_somatorio_recreio_nas_ferias(
            solicitacao, dict_total_refeicoes, dict_total_sobremesas
        )
    )

    _ajustar_labels_recreio_nas_ferias(tabelas, solicitacao.recreio_nas_ferias.titulo)

    html_string = render_to_string(
        "medicao/relatorio_solicitacao_medicao_por_escola_recreio_nas_ferias.html",
        {
            "solicitacao": solicitacao,
            "tipos_contagem_alimentacao": tipos_contagem_alimentacao,
            "responsaveis": solicitacao.responsaveis.all(),
            "assinatura_escola": solicitacao.assinatura_ue,
            "assinatura_dre": solicitacao.assinatura_dre,
            "quantidade_dias_mes": range(
                1, monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1
            ),
            "tabelas": tabelas,
            "tabela_observacoes": tabela_observacoes,
            "tabela_somatorio_participantes": tabela_somatorio_participantes,
            "tabela_somatorio_colaboradores": tabela_somatorio_colaboradores,
        },
    )

    if (
        solicitacao.status
        == SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE
    ):
        return html_to_pdf_file(html_string, NOME_ARQUIVO_DIETA_ESPECIAL, is_async=True)
    return html_to_pdf_watermark(
        html_string,
        NOME_ARQUIVO_DIETA_ESPECIAL,
        ARQUIVO_MARCA_DAGUA_PRELIMINAR,
        is_async=True,
    )


def _ajustar_labels_recreio_nas_ferias(tabelas: list, titulo_recreio: str) -> None:
    """
    Ajusta in-place os labels de períodos e categorias das tabelas
    conforme o título do recreio nas férias.
    """
    PERIODO_PARTICIPANTES = GrupoMedicao.RECREIO_NAS_FERIAS
    PERIODO_COLABORADORES = "Colaboradores"
    CATEGORIA_ALIMENTACAO = CategoriaMedicao.ALIMENTACAO

    MAP_CATEGORIA = {
        True: "ALIMENTAÇÕES para COLABORADORES",
        False: "ALIMENTAÇÕES PARA ALUNOS PARTICIPANTES",
    }

    for tabela in tabelas:
        era_colaboradores = PERIODO_COLABORADORES in tabela["periodos"]

        tabela["periodos"] = [
            titulo_recreio if p in (PERIODO_PARTICIPANTES, PERIODO_COLABORADORES) else p
            for p in tabela["periodos"]
        ]

        tabela["categorias"] = [
            MAP_CATEGORIA[era_colaboradores] if cat == CATEGORIA_ALIMENTACAO else cat
            for cat in tabela["categorias"]
        ]


def relatorio_solicitacao_medicao_por_escola_cei_recreio_nas_ferias(solicitacao):
    tabela_recreio, tabela_colaboradores, dias_letivos = (
        build_tabelas_relatorio_medicao_cei_recreio_nas_ferias(solicitacao)
    )
    tabelas_somatorios = build_tabela_somatorio_body_cei_recreio_nas_ferias(solicitacao)
    tabela_observacoes = build_lista_campos_observacoes(solicitacao)

    html_string = render_to_string(
        "medicao/relatorio_solicitacao_medicao_por_escola_cei_recreio_nas_ferias.html",
        {
            "solicitacao": solicitacao,
            "responsaveis": solicitacao.responsaveis.all(),
            "assinatura_escola": solicitacao.assinatura_ue,
            "assinatura_dre": solicitacao.assinatura_dre,
            "quantidade_dias_mes": range(
                solicitacao.recreio_nas_ferias.data_inicio.day,
                solicitacao.recreio_nas_ferias.data_fim.day + 1,
            ),
            "tabela_recreio": tabela_recreio,
            "tabela_colaboradores": tabela_colaboradores,
            "dias_letivos": dias_letivos,
            "tabelas_somatorios": tabelas_somatorios,
            "tabela_observacoes": tabela_observacoes,
        },
    )
    if (
        solicitacao.status
        == SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE
    ):
        return html_to_pdf_file(html_string, NOME_ARQUIVO_DIETA_ESPECIAL, is_async=True)
    else:
        return html_to_pdf_watermark(
            html_string,
            NOME_ARQUIVO_DIETA_ESPECIAL,
            ARQUIVO_MARCA_DAGUA_PRELIMINAR,
            is_async=True,
        )


def relatorio_solicitacao_medicao_por_escola_cei(solicitacao):
    tabelas = build_tabelas_relatorio_medicao_cei(solicitacao)
    tabelas_somatorios = build_tabela_somatorio_body_cei(solicitacao)
    tipos_contagem_alimentacao = solicitacao.tipos_contagem_alimentacao.values_list(
        "nome", flat=True
    )
    tipos_contagem_alimentacao = ", ".join(list(set(tipos_contagem_alimentacao)))
    tabela_observacoes = build_lista_campos_observacoes(solicitacao)
    html_string = render_to_string(
        "relatorio_solicitacao_medicao_por_escola_cei.html",
        {
            "solicitacao": solicitacao,
            "tipos_contagem_alimentacao": tipos_contagem_alimentacao,
            "responsaveis": solicitacao.responsaveis.all(),
            "assinatura_escola": solicitacao.assinatura_ue,
            "assinatura_dre": solicitacao.assinatura_dre,
            "quantidade_dias_mes": range(
                1, monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1
            ),
            "tabelas": tabelas,
            "tabela_observacoes": tabela_observacoes,
            "tabelas_somatorios": tabelas_somatorios,
        },
    )
    if (
        solicitacao.status
        == SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE
    ):
        return html_to_pdf_file(html_string, NOME_ARQUIVO_DIETA_ESPECIAL, is_async=True)
    else:
        return html_to_pdf_watermark(
            html_string,
            NOME_ARQUIVO_DIETA_ESPECIAL,
            ARQUIVO_MARCA_DAGUA_PRELIMINAR,
            is_async=True,
        )


def relatorio_solicitacao_medicao_por_escola_cemei(solicitacao):
    tabelas = build_tabelas_relatorio_medicao_cemei(solicitacao)
    dict_total_refeicoes = get_total_por_periodo(
        tabelas, "total_refeicoes_pagamento", True
    )
    dict_total_sobremesas = get_total_por_periodo(
        tabelas, "total_sobremesas_pagamento", True
    )
    tipos_contagem_alimentacao = list(
        solicitacao.tipos_contagem_alimentacao.values_list("nome", flat=True)
    )
    tipos_contagem_alimentacao = list(set(tipos_contagem_alimentacao))
    if solicitacao.descricao_metodo:
        tipos_contagem_alimentacao.append(f"Outros: {solicitacao.descricao_metodo}")
    tabelas_somatorios_cei = build_tabela_somatorio_body_cei(solicitacao)
    tabelas_somatorios_infantil = build_tabela_somatorio_body(
        solicitacao, dict_total_refeicoes, dict_total_sobremesas
    )

    observacoes = build_lista_campos_observacoes(solicitacao)

    tabela_observacoes_cei = []
    tabela_observacoes_infantil = []

    for observacao in observacoes:
        if observacao[1] in ["INTEGRAL", "PARCIAL"]:
            tabela_observacoes_cei.append(observacao)
        else:
            tabela_observacoes_infantil.append(observacao)

    html_string = render_to_string(
        "relatorio_solicitacao_medicao_por_escola_cemei.html",
        {
            "solicitacao": solicitacao,
            "tipos_contagem_alimentacao": tipos_contagem_alimentacao,
            "responsaveis": solicitacao.responsaveis.all(),
            "assinatura_escola": solicitacao.assinatura_ue,
            "assinatura_dre": solicitacao.assinatura_dre,
            "tabelas": tabelas,
            "tabela_observacoes_cei": tabela_observacoes_cei,
            "tabela_observacoes_infantil": tabela_observacoes_infantil,
            "tabelas_somatorios_cei": tabelas_somatorios_cei,
            "tabelas_somatorios_infantil": tabelas_somatorios_infantil,
        },
    )
    if (
        solicitacao.status
        == SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE
    ):
        return html_to_pdf_file(html_string, NOME_ARQUIVO_DIETA_ESPECIAL, is_async=True)
    else:
        return html_to_pdf_watermark(
            html_string,
            NOME_ARQUIVO_DIETA_ESPECIAL,
            ARQUIVO_MARCA_DAGUA_PRELIMINAR,
            is_async=True,
        )


def relatorio_solicitacao_medicao_por_escola_cemei_recreio_nas_ferias(solicitacao):
    tabelas = build_tabelas_relatorio_medicao_cemei(solicitacao)

    tipos_contagem_alimentacao = list(
        solicitacao.tipos_contagem_alimentacao.values_list("nome", flat=True)
    )
    tipos_contagem_alimentacao = list(set(tipos_contagem_alimentacao))
    if solicitacao.descricao_metodo:
        tipos_contagem_alimentacao.append(f"Outros: {solicitacao.descricao_metodo}")
    tabelas_somatorios = build_tabela_somatorio_body_cemei_recreio_nas_ferias(
        solicitacao
    )

    observacoes = build_lista_campos_observacoes(solicitacao)

    tabela_observacoes_cei = []
    tabela_observacoes_infantil = []

    for observacao in observacoes:
        if "0 a 3 anos" in observacao[4]:
            tabela_observacoes_cei.append(observacao)
        else:
            tabela_observacoes_infantil.append(observacao)

    html_string = render_to_string(
        "medicao/relatorio_solicitacao_medicao_por_escola_cemei_recreio_nas_ferias.html",
        {
            "solicitacao": solicitacao,
            "tipos_contagem_alimentacao": tipos_contagem_alimentacao,
            "responsaveis": solicitacao.responsaveis.all(),
            "assinatura_escola": solicitacao.assinatura_ue,
            "assinatura_dre": solicitacao.assinatura_dre,
            "tabelas": tabelas,
            "tabela_observacoes_cei": tabela_observacoes_cei,
            "tabela_observacoes_infantil": tabela_observacoes_infantil,
            "tabelas_somatorios": tabelas_somatorios,
        },
    )
    if (
        solicitacao.status
        == SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE
    ):
        return html_to_pdf_file(html_string, NOME_ARQUIVO_DIETA_ESPECIAL, is_async=True)
    else:
        return html_to_pdf_watermark(
            html_string,
            NOME_ARQUIVO_DIETA_ESPECIAL,
            ARQUIVO_MARCA_DAGUA_PRELIMINAR,
            is_async=True,
        )


def calcula_mostrar_header_fundamental_emebs(
    alimentacao_infantil_rows,
    dietas_infantil_rows,
    alimentacao_fundamental_rows,
    tem_dietas_infantil,
    tem_dietas_fundamental,
):
    if alimentacao_infantil_rows == 0 and dietas_infantil_rows == 0:
        return True

    if not tem_dietas_infantil and not tem_dietas_fundamental:
        return (alimentacao_infantil_rows + alimentacao_fundamental_rows) > 10

    if tem_dietas_infantil and not tem_dietas_fundamental:
        total_infantil = alimentacao_infantil_rows + dietas_infantil_rows
        return total_infantil >= 4 and alimentacao_fundamental_rows >= 2

    if not tem_dietas_infantil:
        return False

    total_infantil = alimentacao_infantil_rows + dietas_infantil_rows
    return total_infantil > 6 or alimentacao_fundamental_rows > 4


def calcula_flags_dietas_fundamental_emebs(
    dietas_a_fund_rows,
    dietas_b_fund_rows,
    alimentacao_fundamental_rows,
    tem_dietas_infantil,
    mostrar_header_fundamental,
):
    tem_dietas_fundamental = (dietas_a_fund_rows + dietas_b_fund_rows) > 0

    LIM_FUND_ALIM_MAIS_A_COM_INFANTIL = 8
    LIM_FUND_TUDO_JUNTO = 8
    LIM_FUND_ALIM_MAIS_A = 10

    render_dieta_a_fund_bloco_1 = False
    render_dieta_b_fund_bloco_1 = False
    render_dieta_a_fund_bloco_2 = False
    render_dieta_b_fund_bloco_2 = False

    if tem_dietas_fundamental:
        flags = _calcular_flags_por_cenario(
            alimentacao_fundamental_rows,
            dietas_a_fund_rows,
            dietas_b_fund_rows,
            mostrar_header_fundamental,
            tem_dietas_infantil,
            LIM_FUND_ALIM_MAIS_A_COM_INFANTIL,
            LIM_FUND_TUDO_JUNTO,
            LIM_FUND_ALIM_MAIS_A,
        )
        (
            render_dieta_a_fund_bloco_1,
            render_dieta_b_fund_bloco_1,
            render_dieta_a_fund_bloco_2,
            render_dieta_b_fund_bloco_2,
        ) = flags

    tem_dietas_fund_bloco_1 = render_dieta_a_fund_bloco_1 or render_dieta_b_fund_bloco_1
    tem_dietas_fund_bloco_2 = render_dieta_a_fund_bloco_2 or render_dieta_b_fund_bloco_2

    return (
        render_dieta_a_fund_bloco_1,
        render_dieta_b_fund_bloco_1,
        render_dieta_a_fund_bloco_2,
        render_dieta_b_fund_bloco_2,
        tem_dietas_fund_bloco_1,
        tem_dietas_fund_bloco_2,
    )


def _calcular_flags_por_cenario(
    alimentacao_fundamental_rows,
    dietas_a_fund_rows,
    dietas_b_fund_rows,
    mostrar_header_fundamental,
    tem_dietas_infantil,
    lim_alim_mais_a_com_infantil,
    lim_tudo_junto,
    lim_alim_mais_a,
):
    if not mostrar_header_fundamental:
        return _calcular_flags_sem_header(
            alimentacao_fundamental_rows, dietas_a_fund_rows, dietas_b_fund_rows
        )
    elif tem_dietas_infantil:
        return _calcular_flags_com_infantil(
            alimentacao_fundamental_rows,
            dietas_a_fund_rows,
            dietas_b_fund_rows,
            lim_alim_mais_a_com_infantil,
        )
    else:
        return _calcular_flags_sem_infantil(
            alimentacao_fundamental_rows,
            dietas_a_fund_rows,
            dietas_b_fund_rows,
            lim_tudo_junto,
            lim_alim_mais_a,
        )


def _calcular_flags_sem_header(
    alimentacao_fundamental_rows, dietas_a_fund_rows, dietas_b_fund_rows
):
    if (alimentacao_fundamental_rows + dietas_a_fund_rows) <= 5:
        return (dietas_a_fund_rows > 0, False, False, dietas_b_fund_rows > 0)
    else:
        return (False, False, dietas_a_fund_rows > 0, dietas_b_fund_rows > 0)


def _calcular_flags_com_infantil(
    alimentacao_fundamental_rows, dietas_a_fund_rows, dietas_b_fund_rows, limite
):
    if (alimentacao_fundamental_rows + dietas_a_fund_rows) <= limite:
        return (dietas_a_fund_rows > 0, False, False, dietas_b_fund_rows > 0)
    else:
        return (False, False, dietas_a_fund_rows > 0, dietas_b_fund_rows > 0)


def _calcular_flags_sem_infantil(
    alimentacao_fundamental_rows,
    dietas_a_fund_rows,
    dietas_b_fund_rows,
    lim_tudo_junto,
    lim_alim_mais_a,
):
    total_tudo = alimentacao_fundamental_rows + dietas_a_fund_rows + dietas_b_fund_rows
    total_alim_mais_a = alimentacao_fundamental_rows + dietas_a_fund_rows

    if total_tudo <= lim_tudo_junto:
        return (dietas_a_fund_rows > 0, dietas_b_fund_rows > 0, False, False)
    elif total_alim_mais_a <= lim_alim_mais_a:
        return (dietas_a_fund_rows > 0, False, False, dietas_b_fund_rows > 0)
    else:
        return (False, False, dietas_a_fund_rows > 0, dietas_b_fund_rows > 0)


def relatorio_solicitacao_medicao_por_escola_emebs(solicitacao):
    tabelas = build_tabelas_relatorio_medicao_emebs(solicitacao)

    tipos_contagem_alimentacao = list(
        solicitacao.tipos_contagem_alimentacao.values_list("nome", flat=True)
    )
    tipos_contagem_alimentacao = list(set(tipos_contagem_alimentacao))
    if solicitacao.descricao_metodo:
        tipos_contagem_alimentacao.append(f"Outros: {solicitacao.descricao_metodo}")

    tabela_observacoes_infantil = build_lista_campos_observacoes(
        solicitacao, ValorMedicao.INFANTIL
    )
    tabela_observacoes_fundamental = build_lista_campos_observacoes(
        solicitacao, ValorMedicao.FUNDAMENTAL
    )

    dict_total_refeicoes = get_total_por_periodo(tabelas, "total_refeicoes_pagamento")
    dict_total_sobremesas = get_total_por_periodo(tabelas, "total_sobremesas_pagamento")

    (
        primeira_tabela_somatorio_infantil,
        segunda_tabela_somatorio_infantil,
    ) = build_tabela_somatorio_body(
        solicitacao,
        dict_total_refeicoes,
        dict_total_sobremesas,
        ValorMedicao.INFANTIL,
    )

    (
        primeira_tabela_somatorio_dietas_tipo_a_infantil,
        segunda_tabela_somatorio_dietas_tipo_a_infantil,
    ) = build_tabela_somatorio_dietas_body(
        solicitacao,
        ClassificacaoDieta.TIPO_A.upper(),
        ValorMedicao.INFANTIL,
    )

    (
        primeira_tabela_somatorio_dietas_tipo_b_infantil,
        segunda_tabela_somatorio_dietas_tipo_b_infantil,
    ) = build_tabela_somatorio_dietas_body(
        solicitacao,
        ClassificacaoDieta.TIPO_B.upper(),
        ValorMedicao.INFANTIL,
    )

    (
        primeira_tabela_somatorio_fundamental,
        segunda_tabela_somatorio_fundamental,
    ) = build_tabela_somatorio_body(
        solicitacao,
        dict_total_refeicoes,
        dict_total_sobremesas,
        ValorMedicao.FUNDAMENTAL,
    )

    (
        primeira_tabela_somatorio_dietas_tipo_a_fundamental,
        segunda_tabela_somatorio_dietas_tipo_a_fundamental,
    ) = build_tabela_somatorio_dietas_body(
        solicitacao,
        ClassificacaoDieta.TIPO_A.upper(),
        ValorMedicao.FUNDAMENTAL,
    )

    (
        primeira_tabela_somatorio_dietas_tipo_b_fundamental,
        segunda_tabela_somatorio_dietas_tipo_b_fundamental,
    ) = build_tabela_somatorio_dietas_body(
        solicitacao,
        ClassificacaoDieta.TIPO_B.upper(),
        ValorMedicao.FUNDAMENTAL,
    )

    alimentacao_infantil_rows = _get_body_len(primeira_tabela_somatorio_infantil)

    dietas_infantil_rows = _get_body_len(
        primeira_tabela_somatorio_dietas_tipo_a_infantil
    ) + _get_body_len(primeira_tabela_somatorio_dietas_tipo_b_infantil)

    alimentacao_fundamental_rows = _get_body_len(primeira_tabela_somatorio_fundamental)

    tem_dietas_infantil = dietas_infantil_rows > 0

    dietas_a_fund_rows = _get_body_len(
        primeira_tabela_somatorio_dietas_tipo_a_fundamental
    )
    dietas_b_fund_rows = _get_body_len(
        primeira_tabela_somatorio_dietas_tipo_b_fundamental
    )
    tem_dietas_fundamental = (dietas_a_fund_rows + dietas_b_fund_rows) > 0

    mostrar_header_fundamental = calcula_mostrar_header_fundamental_emebs(
        alimentacao_infantil_rows,
        dietas_infantil_rows,
        alimentacao_fundamental_rows,
        tem_dietas_infantil,
        tem_dietas_fundamental,
    )

    (
        render_dieta_a_fund_bloco_1,
        render_dieta_b_fund_bloco_1,
        render_dieta_a_fund_bloco_2,
        render_dieta_b_fund_bloco_2,
        tem_dietas_fund_bloco_1,
        tem_dietas_fund_bloco_2,
    ) = calcula_flags_dietas_fundamental_emebs(
        dietas_a_fund_rows,
        dietas_b_fund_rows,
        alimentacao_fundamental_rows,
        tem_dietas_infantil,
        mostrar_header_fundamental,
    )

    html_string = render_to_string(
        "relatorio_solicitacao_medicao_por_escola_emebs.html",
        {
            "solicitacao": solicitacao,
            "tipos_contagem_alimentacao": tipos_contagem_alimentacao,
            "responsaveis": solicitacao.responsaveis.all(),
            "assinatura_escola": solicitacao.assinatura_ue,
            "assinatura_dre": solicitacao.assinatura_dre,
            "quantidade_dias_mes": range(
                1, monthrange(int(solicitacao.ano), int(solicitacao.mes))[1] + 1
            ),
            "tabelas": tabelas,
            "tabela_observacoes_infantil": tabela_observacoes_infantil,
            "tabela_observacoes_fundamental": tabela_observacoes_fundamental,
            "primeira_tabela_somatorio_infantil": primeira_tabela_somatorio_infantil,
            "segunda_tabela_somatorio_infantil": segunda_tabela_somatorio_infantil,
            "primeira_tabela_somatorio_dietas_tipo_a_infantil": primeira_tabela_somatorio_dietas_tipo_a_infantil,
            "segunda_tabela_somatorio_dietas_tipo_a_infantil": segunda_tabela_somatorio_dietas_tipo_a_infantil,
            "primeira_tabela_somatorio_dietas_tipo_b_infantil": primeira_tabela_somatorio_dietas_tipo_b_infantil,
            "segunda_tabela_somatorio_dietas_tipo_b_infantil": segunda_tabela_somatorio_dietas_tipo_b_infantil,
            "primeira_tabela_somatorio_fundamental": primeira_tabela_somatorio_fundamental,
            "segunda_tabela_somatorio_fundamental": segunda_tabela_somatorio_fundamental,
            "primeira_tabela_somatorio_dietas_tipo_a_fundamental": primeira_tabela_somatorio_dietas_tipo_a_fundamental,
            "segunda_tabela_somatorio_dietas_tipo_a_fundamental": segunda_tabela_somatorio_dietas_tipo_a_fundamental,
            "primeira_tabela_somatorio_dietas_tipo_b_fundamental": primeira_tabela_somatorio_dietas_tipo_b_fundamental,
            "segunda_tabela_somatorio_dietas_tipo_b_fundamental": segunda_tabela_somatorio_dietas_tipo_b_fundamental,
            "mostrar_header_fundamental": mostrar_header_fundamental,
            "tem_dietas_infantil": tem_dietas_infantil,
            "alimentacao_infantil_rows": alimentacao_infantil_rows,
            "dietas_infantil_rows": dietas_infantil_rows,
            "alimentacao_fundamental_rows": alimentacao_fundamental_rows,
            "render_dieta_a_fund_bloco_1": render_dieta_a_fund_bloco_1,
            "render_dieta_b_fund_bloco_1": render_dieta_b_fund_bloco_1,
            "render_dieta_a_fund_bloco_2": render_dieta_a_fund_bloco_2,
            "render_dieta_b_fund_bloco_2": render_dieta_b_fund_bloco_2,
            "tem_dietas_fund_bloco_1": tem_dietas_fund_bloco_1,
            "tem_dietas_fund_bloco_2": tem_dietas_fund_bloco_2,
        },
    )
    if (
        solicitacao.status
        == SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE
    ):
        return html_to_pdf_file(html_string, NOME_ARQUIVO_DIETA_ESPECIAL, is_async=True)
    else:
        return html_to_pdf_watermark(
            html_string,
            NOME_ARQUIVO_DIETA_ESPECIAL,
            ARQUIVO_MARCA_DAGUA_PRELIMINAR,
            is_async=True,
        )


def relatorio_consolidado_medicoes_iniciais_emef(
    ids_solicitacoes, solicitacao, tipos_de_unidade
):
    primeira_tabela, segunda_tabela = build_tabela_relatorio_consolidado(
        ids_solicitacoes
    )

    html_string = render_to_string(
        "relatorio_consolidado_medicao_inicial.html",
        {
            "solicitacao": solicitacao,
            "primeira_tabela": primeira_tabela,
            "segunda_tabela": segunda_tabela,
            "assinatura": solicitacao.assinatura_dre,
            "grupo_unidade_escolar": tipos_de_unidade,
            "data_atual": datetime.datetime.now().strftime("%d/%m/%Y %H:%M"),
        },
    )

    return html_to_pdf_file(
        html_string, "pagina_inicial_relatorio_consolidado.pdf", is_async=True
    )


def get_pdf_guia_distribuidor(data=None, many=False):
    pages = []
    inicio = 0
    num_alimentos_pagina = 4
    for guia in data:
        todos_alimentos = guia.alimentos.all().annotate(
            peso_total=Sum(
                F("embalagens__capacidade_embalagem") * F("embalagens__qtd_volume"),
                output_field=FloatField(),
            )
        )
        while True:
            alimentos = todos_alimentos[inicio : inicio + num_alimentos_pagina]
            if alimentos:
                page = guia.as_dict()
                peso_total_pagina = round(
                    sum(alimento.peso_total for alimento in alimentos), 2
                )
                page["alimentos"] = alimentos
                page["peso_total"] = peso_total_pagina
                pages.append(page)
                inicio = inicio + num_alimentos_pagina
            else:
                break
        inicio = 0
    html_string = render_to_string(
        "logistica/guia_distribuidor/guia_distribuidor_v2.html", {"pages": pages}
    )
    data_arquivo = datetime.date.today().strftime(FORMATO_DATA_BRASILEIRO)

    return html_to_pdf_response(
        html_string.replace("dt_file", data_arquivo), "guia_de_remessa.pdf"
    )


def get_pdf_cronograma(request, cronograma):
    logs = cronograma.logs
    html_string = render_to_string(
        "pre_recebimento/cronogramas/cronograma.html",
        {
            "empresa": cronograma.empresa,
            "contrato": cronograma.contrato,
            "cronograma": cronograma,
            "etapas": cronograma.etapas.all(),
            "programacoes": cronograma.programacoes_de_recebimento.all(),
            "logs": logs,
        },
    )
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    return html_to_pdf_response(
        html_string.replace("dt_file", data_arquivo),
        f"cronogram_{cronograma.numero}.pdf",
    )


def get_pdf_cronograma_ponto_a_ponto_flv(cronograma):
    logs = cronograma.logs
    html_string = render_to_string(
        "pre_recebimento/cronogramas/cronograma_flv.html",
        {
            "empresa": cronograma.empresa,
            "contrato": cronograma.contrato,
            "cronograma": cronograma,
            "etapas": cronograma.etapas.all(),
            "programacoes": cronograma.programacoes_de_recebimento.all(),
            "logs": logs,
        },
    )
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    return html_to_pdf_response(
        html_string.replace("dt_file", data_arquivo),
        f"cronograma_flv_{cronograma.numero}.pdf",
    )


def get_pdf_cronograma_semanal(cronograma):
    logs = cronograma.logs
    html_string = render_to_string(
        "pre_recebimento/cronogramas/cronograma_semanal.html",
        {
            "empresa": cronograma.cronograma_mensal.empresa,
            "contrato": cronograma.cronograma_mensal.contrato,
            "cronograma": cronograma,
            "cronograma_mensal": cronograma.cronograma_mensal,
            "programacoes": cronograma.programacoes.all(),
            "logs": logs,
        },
    )
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    return html_to_pdf_response(
        html_string.replace("dt_file", data_arquivo),
        f"cronograma_semanal_{cronograma.numero}.pdf",
    )


def _busca_log_justificativa_cronograma(logs, autor_justificativa):
    dict_logs = {
        "cronograma": ["Cronograma Ciente"],
        "abastecimento": ["Aprovado Abastecimento", "Reprovado Abastecimento"],
        "dilog": ["Aprovado DILOG", "Reprovado DILOG"],
    }
    log_correto = next(
        (
            log
            for log in logs
            if log.status_evento_explicacao in dict_logs[autor_justificativa]
        ),
        None,
    )
    return {
        "justificativa": log_correto.justificativa if log_correto else "",
        "titulo": (
            log_correto.status_evento_explicacao
            if log_correto
            else dict_logs[autor_justificativa][0]
        ),
    }


def _pinta_tabela(campo, etapa_nova, etapa_antiga):
    valor_novo = getattr(etapa_nova, campo, None)
    valor_antigo = getattr(etapa_antiga, campo, None) if etapa_antiga else None
    return valor_novo != valor_antigo


def _monta_etapas_com_diff(etapas_novas, etapas_antigas):
    campos = [
        "numero_empenho",
        "qtd_total_empenho",
        "etapa",
        "parte",
        "data_programada",
        "quantidade",
        "total_embalagens",
    ]

    etapas_antigas_list = list(etapas_antigas.all())
    resultado = []

    for etapa in etapas_novas.all():
        etapa_antiga = next(
            (
                e
                for e in etapas_antigas_list
                if e.etapa == etapa.etapa and e.parte == etapa.parte
            ),
            None,
        )
        linha_diferente = etapa_antiga is None

        classes = {
            campo: (
                "fundo-laranja"
                if not linha_diferente and _pinta_tabela(campo, etapa, etapa_antiga)
                else ""
            )
            for campo in campos
        }

        resultado.append(
            {
                "etapa": etapa,
                "linha_diferente": linha_diferente,
                "classes": classes,
            }
        )

    return resultado


def get_pdf_relatorio_solicitacao_alteracao_cronograma(solicitacao_cronograma):
    logs = solicitacao_cronograma.logs
    etapas_com_diff = _monta_etapas_com_diff(
        solicitacao_cronograma.etapas_novas,
        solicitacao_cronograma.etapas_antigas,
    )

    log_cronograma = _busca_log_justificativa_cronograma(logs, "cronograma")
    log_abastecimento = _busca_log_justificativa_cronograma(logs, "abastecimento")

    eh_fornecedor_ciente = (
        solicitacao_cronograma.get_status_display() == "Fornecedor Ciente"
    )

    html_string = render_to_string(
        "pre_recebimento/cronogramas/relatorio_solicitacao_alteracao_cronograma.html",
        {
            "solicitacao_cronograma": solicitacao_cronograma,
            "cronograma": solicitacao_cronograma.cronograma,
            "empresa": solicitacao_cronograma.cronograma.empresa,
            "etapas_com_diff": etapas_com_diff,
            "justificativa_cronograma": log_cronograma["justificativa"],
            "justificativa_abastecimento": log_abastecimento["justificativa"],
            "titulo_abastecimento": log_abastecimento["titulo"],
            "eh_fornecedor_ciente": eh_fornecedor_ciente,
        },
    )
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    html_string = html_string.replace("dt_file", data_arquivo)
    return html_to_pdf_response(html_string, "alteracao_cronograma.pdf")


def get_pdf_ficha_tecnica(request, ficha):
    informacoes_nutricionais = InformacoesNutricionaisFichaTecnica.objects.filter(
        ficha_tecnica=ficha
    ).select_related("informacao_nutricional")

    def get_ordem_nutricional(info_nutricional):
        nome = info_nutricional.informacao_nutricional.nome.upper()
        try:
            return InformacaoNutricional.ORDEM_TABELA.index(nome)
        except ValueError:
            return len(InformacaoNutricional.ORDEM_TABELA)

    info_nutricionais_ordenadas = sorted(
        informacoes_nutricionais, key=get_ordem_nutricional
    )

    empresa = ficha.empresa
    cnpj_empresa, telefone_empresa = formata_informacoes_ficha_tecnica(empresa)

    fabricante = ficha.fabricante
    cnpj_fabricante, telefone_fabricante = formata_informacoes_ficha_tecnica(fabricante)

    envasador_distribuidor = ficha.envasador_distribuidor
    cnpj_distribuidor, telefone_distribuidor = formata_informacoes_ficha_tecnica(
        envasador_distribuidor
    )

    html_string = render_to_string(
        "pre_recebimento/ficha_tecnica/ficha_tecnica.html",
        {
            "ficha": ficha,
            "empresa": empresa,
            "cnpj_empresa": cnpj_empresa,
            "telefone_empresa": telefone_empresa,
            "status_ficha": retorna_status_ficha_tecnica(ficha.status),
            "tabela": info_nutricionais_ordenadas,
            "logs": ficha.logs,
            "fabricante": fabricante,
            "cnpj_fabricante": cnpj_fabricante,
            "telefone_fabricante": telefone_fabricante,
            "envasador_distribuidor": envasador_distribuidor,
            "cnpj_distribuidor": cnpj_distribuidor,
            "telefone_distribuidor": telefone_distribuidor,
            "tipo_entrega": ficha.get_tipo_entrega_display(),
            "exibir_bloco_fabricante": ficha.exibir_bloco_fabricante,
            "exibir_numero_registro": ficha.exibir_numero_registro,
        },
    )
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    return html_to_pdf_response(
        html_string.replace("dt_file", data_arquivo),
        f"ficha_tecnica_{ficha.numero}.pdf",
    )


def relatorio_formulario_supervisao(formulario_supervisao):
    from ..imr.api.viewsets import FormularioSupervisaoModelViewSet

    edital = Edital.objects.get(uuid=formulario_supervisao.escola.editais[0])

    formulario_modelviewset = FormularioSupervisaoModelViewSet()
    tipo_unidade = formulario_supervisao.escola.tipo_unidade.iniciais

    tipos_ocorrencia = TipoOcorrencia.para_nutrisupervisores.filter(
        edital=edital
    ).exclude(
        categoria__nome__in=formulario_modelviewset._get_categorias_nao_permitidas(
            tipo_unidade
        )
    )

    html_string = render_to_string(
        "imr/relatorio_formulario_supervisao/index.html",
        {
            "formulario_supervisao": formulario_supervisao,
            "edital": edital.numero,
            "tipos_ocorrencia": tipos_ocorrencia,
            "log_envio_formulario": formulario_supervisao.logs.get(
                status_evento=LogSolicitacoesUsuario.RELATORIO_ENVIADO_PARA_CODAE
            ),
        },
    )
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    return html_to_pdf_file(
        html_string.replace("dt_file", data_arquivo),
        "relatorio_formulario_supervisao.pdf",
        is_async=True,
    )


def exportar_relatorio_notificacao(data, template_name, filename):
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    html_template = get_template(template_name)
    rendered_html = html_template.render({"dados": data})
    return html_to_pdf_file(
        rendered_html.replace("dt_file", data_arquivo), filename, is_async=True
    )


def formata_justificativa(solicitacao, status_evento_explicacao):
    justificativa = None
    status_solicitacao = solicitacao.status.state.name
    if status_solicitacao == DietaEspecialWorkflow.TERMINADA_AUTOMATICAMENTE_SISTEMA:
        justificativa = "Cancelamento automático por atingir data de término."
    elif status_solicitacao == DietaEspecialWorkflow.CANCELADO_ALUNO_NAO_PERTENCE_REDE:
        justificativa = (
            "Cancelamento automático para aluno não matriculado na rede municipal."
        )
    elif status_solicitacao == DietaEspecialWorkflow.CANCELADO_ALUNO_MUDOU_ESCOLA:
        justificativa = (
            "Cancelamento automático para aluno não matriculado na Unidade Educacional."
        )
    else:
        justificativa = status_evento_explicacao

    return justificativa


def obter_justificativa_dieta(solicitacao):
    status_dieta = solicitacao.status.state.name
    ativo = solicitacao.ativo
    status_cancelamentos = [
        DietaEspecialWorkflow.CANCELADO_ALUNO_MUDOU_ESCOLA,
        DietaEspecialWorkflow.CANCELADO_ALUNO_NAO_PERTENCE_REDE,
        DietaEspecialWorkflow.TERMINADA_AUTOMATICAMENTE_SISTEMA,
    ]
    cancelamento_padrao = status_dieta in status_cancelamentos and ativo
    cancelado_pela_escola = (
        status_dieta == DietaEspecialWorkflow.ESCOLA_CANCELOU and not ativo
    )

    justificativa = None
    if (
        SolicitacoesCODAE.get_inativas_dieta_especial()
        .filter(uuid=solicitacao.uuid)
        .exists()
    ):
        data = obtem_data_inativacao(solicitacao)
        mensagem = "Autorização de novo protocolo de dieta especial"
        justificativa = f"Dieta Inativada em: {data} | Justificativa: {mensagem}"

    elif cancelamento_padrao or cancelado_pela_escola:
        log_recente = solicitacao.logs.last()
        data = (
            log_recente.criado_em.strftime(FORMATO_DATA_BRASILEIRO)
            if log_recente
            else ""
        )
        mensagem = formata_justificativa(
            solicitacao, log_recente.status_evento_explicacao
        )
        justificativa = f"Dieta cancelada em: {data} | Justificativa: {mensagem}"

    return justificativa


def formata_informacoes_ficha_tecnica(entidade):
    if not entidade:
        return None, None
    cnpj = formata_cnpj_ficha_tecnica(entidade.cnpj)
    telefone = formata_telefone_ficha_tecnica(
        getattr(entidade, "telefone", getattr(entidade, "responsavel_telefone", None))
    )
    return cnpj, telefone


def get_pdf_ficha_recebimento(request, ficha):
    """
    Gera o PDF da Ficha de Recebimento.

    Parametros:
        request: Objeto de requisição HTTP
        ficha: Instância de FichaDeRecebimento

    Retorno:
        HttpResponse: Resposta HTTP com o PDF da Ficha de Recebimento
    """

    documentos_serializer = DocRecebimentoFichaDeRecebimentoSerializer(
        ficha.documentos_recebimento.all(),
        many=True,
        context={"ficha_recebimento": ficha},
    )

    html_string = render_to_string(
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
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    return html_to_pdf_response(
        html_string.replace("dt_file", data_arquivo),
        f"ficha_recebimento_{ficha.etapa.cronograma.numero}.pdf",
    )


def get_pdf_termo_recebimento_provisorio(request, termo):
    """
    Gera o PDF do Termo de Recebimento Provisório.

    Parametros:
        request: Objeto de requisição HTTP
        termo: Instância de TermoRecebimentoProvisorio

    Retorno:
        HttpResponse: Resposta HTTP com o PDF do Termo de Recebimento Provisório
    """
    cronogramas_termo = list(
        termo.cronogramas_termo.select_related(
            "cronograma__ficha_tecnica__produto",
            "cronograma__unidade_medida",
        ).order_by("cronograma__numero")
    )
    cronogramas = [
        item
        for item in cronogramas_termo
        if item.cronograma.ficha_tecnica and item.cronograma.ficha_tecnica.produto
    ]

    assinaturas_por_usuario = {
        assinatura.usuario_id: assinatura
        for assinatura in termo.assinaturas.select_related("usuario")
    }
    blocos_assinatura = [
        {
            "fiscal": fiscal,
            "assinatura": assinaturas_por_usuario.get(fiscal.id),
        }
        for fiscal in (termo.fiscal_1, termo.fiscal_2, termo.fiscal_3)
    ]

    html_string = render_to_string(
        "pos_recebimento/termo_recebimento_provisorio/termo.html",
        {
            "termo": termo,
            "cronogramas": cronogramas,
            "numeros_cronogramas": " | ".join(
                item.cronograma.numero for item in cronogramas_termo
            ),
            "data_termo": (
                f"{termo.criado_em.day:02d} de "
                f"{MESES_POR_EXTENSO[termo.criado_em.month - 1]} de "
                f"{termo.criado_em.year}"
            ),
            "blocos_assinatura": blocos_assinatura,
        },
    )
    data_arquivo = datetime.datetime.today().strftime(FORMATO_DATA_HORA_PDF)
    return html_to_pdf_response(
        html_string.replace("dt_file", data_arquivo),
        f"termo_recebimento_provisorio_{termo.uuid}.pdf",
    )


def cabecalho_reclamacao_produto(filtros: dict) -> dict:
    """
    Monta o cabeçalho formatado para o relatório de reclamações de produtos.

    Args:
        filtros (dict): Dicionário contendo os parâmetros de filtragem:
            - data_inicial_reclamacao (str, optional): Data inicial no formato string
            - data_final_reclamacao (str, optional): Data final no formato string
            - lotes (list, optional): Lista de UUIDs dos lotes
            - editais (list): Lista obrigatória de nomes de editais

    Returns:
        dict: Dicionário contendo as informações formatadas para o cabeçalho:
            - data_extracao (str): Data da extração no formato "dd/mm/aaaa"
            - editais (str): String concatenada com os nomes dos editais
            - lotes (str, optional): String com informações formatadas dos lotes
            - periodo (str, optional): Período temporal formatado conforme filtros aplicados
    """
    cabecalho = {}
    data_inicial = filtros.get("data_inicial_reclamacao")
    data_final = filtros.get("data_final_reclamacao")
    lotes = filtros.get("lotes")
    cabecalho["data_extracao"] = (
        datetime.datetime.now().date().strftime(FORMATO_DATA_BRASILEIRO)
    )
    cabecalho["editais"] = ", ".join(sorted(filtros["editais"]))
    if lotes:
        lotes = Lote.objects.filter(uuid__in=lotes).order_by(
            "diretoria_regional__iniciais"
        )
        cabecalho["lotes"] = ", ".join(
            f"{lote.diretoria_regional.iniciais} - {lote.nome}" for lote in lotes
        )
    if data_inicial and data_final:
        cabecalho["periodo"] = f"{data_inicial} até {data_final}"
    elif data_inicial and not data_final:
        cabecalho["periodo"] = f"A partir de {data_inicial}"
    elif not data_inicial and data_final:
        cabecalho["periodo"] = f"Até {data_final}"
    return cabecalho


def relatorio_reclamacao_produtos_excel(
    reclamacoes: list[dict], quantidade_reclamacoes: int, filtros: dict
) -> bytes:
    output = gerar_relatorio_reclamacao_produto_excel(
        reclamacoes, quantidade_reclamacoes, filtros
    )
    return output.read()


def obter_relatorio_da_unidade(tipos_de_unidade: list[str]) -> Callable:
    """
    Identifica o módulo de relatório unificado apropriado para os tipos de unidade.

    Determina qual módulo de geração de relatório unificado deve ser utilizado baseado nos tipos de unidade fornecidos,
    seguindo uma estratégia de prioridade definida por grupos pré-estabelecidos

    Args:
        tipos_de_unidade (list[str]): Lista de tipos de unidade (siglas) para as quais identificar o módulo apropriado.

    Raises:
        ValueError: Se nenhum módulo for encontrado para os tipos de unidade fornecidos, indicando que os tipos não estão mapeados
        em nenhum grupo conhecido.

    Returns:
        Callable: Módulo de relatório unificado a ser utilizado
    """
    estrategias = [
        {
            "unidades": ORDEM_UNIDADES_GRUPO_EMEF
            | ORDEM_UNIDADES_GRUPO_EMEI
            | ORDEM_UNIDADES_GRUPO_CIEJA_CMCT,
            "modulo": relatorio_solicitacao_medicao_por_escola,
        },
        {
            "unidades": ORDEM_UNIDADES_GRUPO_CEI,
            "modulo": relatorio_solicitacao_medicao_por_escola_cei,
        },
        {
            "unidades": ORDEM_UNIDADES_GRUPO_CEMEI,
            "modulo": relatorio_solicitacao_medicao_por_escola_cemei,
        },
        {
            "unidades": ORDEM_UNIDADES_GRUPO_EMEBS,
            "modulo": relatorio_solicitacao_medicao_por_escola_emebs,
        },
    ]
    for estrategia in estrategias:
        if set(tipos_de_unidade).issubset(estrategia["unidades"]):
            return estrategia["modulo"]
    raise ValueError(f"Unidades inválidas: {tipos_de_unidade}")


def obtem_data_inativacao(solicitacao: SolicitacaoDietaEspecial) -> str:
    """
    Determina a data de inativação de uma solicitação de dieta especial.

    A inativação é definida pela data em que a solicitação foi explicitamente inativada pela CODAE
    ou pela data em que uma solicitação subsequente (autorizada, cancelada ou inativa)
    recebeu o status de autorização da CODAE.

    A função segue a seguinte ordem de precedência:
    1. Busca por registro explícito de inativação (CODAE_INATIVOU)
    2. Caso não encontrado, busca pela próxima solicitação subsequente do mesmo aluno
       que tenha sido autorizada pela CODAE

    Args:
        solicitacao (SolicitacaoDietaEspecial):  Objeto da solicitação de dieta especial para a qual se deseja encontrar
        a data de inativação/substituição.

    Returns:
        str: Data de inativação no formato "DD/MM/AAAA" se encontrada.
        Retorna "Data não encontrada" se não for possível determinar a data.
    """

    log_inativado = solicitacao.logs.filter(
        status_evento=LogSolicitacoesUsuario.CODAE_INATIVOU
    ).last()
    if log_inativado:
        return log_inativado.criado_em.strftime(FORMATO_DATA_BRASILEIRO)

    data = "Data não encontrada"
    solicitacoes_canceladas_e_autorizadas = (
        (
            SolicitacoesCODAE.get_autorizados_dieta_especial()
            | SolicitacoesCODAE.get_cancelados_dieta_especial()
            | SolicitacoesCODAE.get_inativas_dieta_especial()
        )
        .filter(
            codigo_eol_aluno=solicitacao.aluno.codigo_eol,
            criado_em__gt=solicitacao.criado_em,
        )
        .order_by("criado_em")
    )
    proxima_solicitacao = solicitacoes_canceladas_e_autorizadas.first()
    if proxima_solicitacao:
        solicitacao_ativa = SolicitacaoDietaEspecial.objects.filter(
            id=proxima_solicitacao.id
        ).last()
        if solicitacao_ativa:
            log_autorizado = solicitacao_ativa.logs.filter(
                status_evento=LogSolicitacoesUsuario.CODAE_AUTORIZOU
            ).last()
            if log_autorizado:
                data = log_autorizado.criado_em.strftime(FORMATO_DATA_BRASILEIRO)

    return data


def gerar_relatorio_ateste_financeiro(
    relatorio_financeiro,
    parametrizacao,
    builder,
    template,
    tipo_calculo=None,
):
    """Gera o PDF do Ateste Financeiro do relatório financeiro.

    Args:
        relatorio_financeiro (Model): Instância do relatório financeiro.
        parametrizacao (Model): Parametrização financeira vigente.
        builder (Callable): Builder do grupo de unidade escolar.
        template (str): Template do Ateste Financeiro do grupo.
        tipo_calculo (str | None): Tipo de cálculo dos totais de consumo.

    Returns:
        File: Arquivo PDF a ser registrado na Central de Downloads.
    """
    relatorio = montar_relatorio_financeiro(
        relatorio_financeiro, parametrizacao, builder, tipo_calculo
    )

    html_string = render_to_string(
        template,
        {
            **prepara_relatorio_para_template(relatorio),
            "possui_reajuste": parametrizacao_possui_reajuste(parametrizacao),
            "relatorio": relatorio_financeiro,
        },
    )

    cabecalho = relatorio["cabecalho"]
    grupo_nome = relatorio_financeiro.grupo_unidade_escolar.nome.lower()

    return html_to_pdf_file(
        html_string.replace(
            "dt_file",
            f'{cabecalho["data_geracao"]} às {cabecalho["hora_geracao"]}',
        ),
        (
            f"relatorio_ateste_financeiro_{grupo_nome}_{relatorio_financeiro.mes}_{relatorio_financeiro.ano}.pdf"
        ),
        is_async=True,
    )


def gerar_relatorio_folha_medicao_final(relatorio_financeiro, parametrizacao):
    """Gera o PDF da Folha de Medição Final do relatório financeiro.

    As tabelas e os consolidados usam os mesmos cálculos do Ateste Financeiro,
    acrescidos dos dados contratuais e da página de responsáveis.

    Args:
        relatorio_financeiro (Model): Relatório com Medição Final gerada.
        parametrizacao (Model): Parametrização financeira vigente.

    Returns:
        File: Arquivo PDF a ser registrado na Central de Downloads.
    """
    contexto = montar_contexto_folha_medicao_final(relatorio_financeiro, parametrizacao)
    html_string = render_to_string(
        "relatorio_financeiro/relatorio_folha_medicao_final.html", contexto
    )

    cabecalho = contexto["cabecalho"]
    grupo_nome = relatorio_financeiro.grupo_unidade_escolar.nome.lower()

    return html_to_pdf_file(
        html_string.replace(
            "dt_file",
            f'{cabecalho["data_geracao"]} às {cabecalho["hora_geracao"]}',
        ),
        (
            f"folha_medicao_final_{grupo_nome}_{relatorio_financeiro.mes}_{relatorio_financeiro.ano}.pdf"
        ),
        is_async=True,
    )
