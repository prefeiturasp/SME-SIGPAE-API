import uuid
from copy import deepcopy

from django.core.management import BaseCommand
from django.db.models import F

from src.dados_comuns.fluxo_status import DietaEspecialWorkflow
from src.dados_comuns.models import (
    AnexoLogSolicitacoesUsuario,
    LogSolicitacoesUsuario,
)
from src.dieta_especial.constants import (
    TRANSFERENCIAS_PERMITIDAS,
    normalizar_tipo_unidade,
)
from src.dieta_especial.protocolo_padrao.models import SubstituicaoAlimento
from src.dieta_especial.solicitacao_dieta_especial.models import (
    Anexo,
    SolicitacaoDietaEspecial,
)
from src.perfil.models import Usuario


def transferencia_permitida(tipo_unidade_origem, tipo_unidade_destino):
    origem = normalizar_tipo_unidade(tipo_unidade_origem)
    destino = normalizar_tipo_unidade(tipo_unidade_destino)
    return destino in TRANSFERENCIAS_PERMITIDAS.get(origem, set())


def _tipo_unidade_escola(escola):
    if not escola or not escola.tipo_unidade:
        return None
    return escola.tipo_unidade.iniciais


def _escola_eh_parceira(escola):
    return bool(escola.tipo_gestao and escola.tipo_gestao.nome == "PARCEIRA")


def _atualizar_rastro_para_nova_escola(dieta, escola):
    dieta.rastro_escola = escola
    dieta.escola_destino = escola
    dieta.rastro_dre = escola.diretoria_regional
    if _escola_eh_parceira(escola):
        dieta.rastro_lote = None
        dieta.rastro_terceirizada = None
        return
    dieta.rastro_lote = escola.lote
    dieta.rastro_terceirizada = escola.lote.terceirizada if escola.lote else None


def _dieta_ja_duplicada(aluno, escola):
    return SolicitacaoDietaEspecial.objects.filter(
        aluno=aluno,
        rastro_escola=escola,
        escola_destino=escola,
        status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
        tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
    ).exists()


def _copiar_alergias_intolerancias(dieta_original, nova_dieta):
    nova_dieta.alergias_intolerancias.add(*dieta_original.alergias_intolerancias.all())


def _copiar_anexos(dieta_original, nova_dieta):
    for anexo in Anexo.objects.filter(solicitacao_dieta_especial=dieta_original):
        novo_anexo = deepcopy(anexo)
        novo_anexo.id = None
        novo_anexo._state.adding = True
        novo_anexo.solicitacao_dieta_especial = nova_dieta
        novo_anexo.save()


def _copiar_substituicoes(dieta_original, nova_dieta):
    substituicoes = SubstituicaoAlimento.objects.filter(
        solicitacao_dieta_especial=dieta_original
    ).order_by("id")
    through_substitutos = SubstituicaoAlimento._meta.get_field(
        "substitutos"
    ).remote_field.through
    for substituicao in substituicoes:
        substitutos_ids = list(
            through_substitutos.objects.filter(
                substituicaoalimento=substituicao
            ).values_list("produto_id", flat=True)
        )
        alimentos_substitutos = list(substituicao.alimentos_substitutos.all())
        nova_substituicao = deepcopy(substituicao)
        nova_substituicao.id = None
        nova_substituicao._state.adding = True
        nova_substituicao.solicitacao_dieta_especial = nova_dieta
        nova_substituicao.save()
        if substitutos_ids:
            nova_substituicao.substitutos.add(*substitutos_ids)
        nova_substituicao.alimentos_substitutos.add(*alimentos_substitutos)


def _copiar_anexos_log(log_original, novo_log):
    anexos = AnexoLogSolicitacoesUsuario.objects.filter(log=log_original)
    for anexo in anexos:
        novo_anexo = deepcopy(anexo)
        novo_anexo.id = None
        novo_anexo.uuid = uuid.uuid4()
        novo_anexo._state.adding = True
        novo_anexo.log = novo_log
        novo_anexo.save()


def _copiar_logs(dieta_original, nova_dieta):
    logs = LogSolicitacoesUsuario.objects.filter(
        uuid_original=dieta_original.uuid,
        status_evento__in=[
            LogSolicitacoesUsuario.INICIO_FLUXO,
            LogSolicitacoesUsuario.CODAE_AUTORIZOU,
        ],
    ).order_by("criado_em", "id")
    for log in logs:
        novo_log = LogSolicitacoesUsuario.objects.create(
            descricao=log.descricao,
            justificativa=log.justificativa,
            resposta_sim_nao=log.resposta_sim_nao,
            status_evento=log.status_evento,
            solicitacao_tipo=log.solicitacao_tipo,
            uuid_original=nova_dieta.uuid,
            usuario_id=log.usuario_id,
        )
        LogSolicitacoesUsuario.objects.filter(pk=novo_log.pk).update(
            criado_em=log.criado_em
        )
        _copiar_anexos_log(log, novo_log)


def _registrar_log_transferencia_automatica(nova_dieta):
    usuario_sistema = Usuario.objects.get(pk=1)
    nova_dieta.salvar_log_transicao(
        status_evento=LogSolicitacoesUsuario.TRANSFERIDA_AUTOMATICAMENTE,
        usuario=usuario_sistema,
    )


def duplicar_dieta_especial(dieta_original, escola):
    nova_dieta = deepcopy(dieta_original)
    nova_dieta.id = None
    nova_dieta.uuid = uuid.uuid4()
    nova_dieta.status = str(dieta_original.status)
    nova_dieta._state.adding = True
    _atualizar_rastro_para_nova_escola(nova_dieta, escola)
    nova_dieta.save()

    _copiar_alergias_intolerancias(dieta_original, nova_dieta)
    _copiar_anexos(dieta_original, nova_dieta)
    _copiar_substituicoes(dieta_original, nova_dieta)
    _copiar_logs(dieta_original, nova_dieta)
    _registrar_log_transferencia_automatica(nova_dieta)
    return nova_dieta


class Command(BaseCommand):
    help = (
        "Duplica dietas especiais autorizadas e comuns de alunos que mudaram "
        "para uma unidade educacional compatível."
    )

    def _dietas_candidatas(self):
        return (
            SolicitacaoDietaEspecial.objects.filter(
                status=DietaEspecialWorkflow.CODAE_AUTORIZADO,
                tipo_solicitacao=SolicitacaoDietaEspecial.COMUM,
                aluno__escola__isnull=False,
                rastro_escola__isnull=False,
            )
            .exclude(rastro_escola_id=F("aluno__escola_id"))
            .select_related(
                "aluno__escola__tipo_unidade",
                "rastro_escola__tipo_unidade",
                "rastro_escola__diretoria_regional",
                "rastro_escola__lote__terceirizada",
                "aluno__escola__diretoria_regional",
                "aluno__escola__lote__terceirizada",
                "aluno__escola__tipo_gestao",
            )
            .order_by("pk")
        )

    def _deve_duplicar(self, dieta):
        aluno = dieta.aluno
        escola_destino = aluno.escola
        tipo_origem = _tipo_unidade_escola(dieta.escola)
        tipo_destino = _tipo_unidade_escola(escola_destino)
        if not transferencia_permitida(tipo_origem, tipo_destino):
            return False
        return not _dieta_ja_duplicada(aluno, escola_destino)

    def handle(self, *args, **options):
        total_duplicadas = 0
        for dieta in self._dietas_candidatas():
            if not self._deve_duplicar(dieta):
                continue
            duplicar_dieta_especial(dieta, dieta.aluno.escola)
            total_duplicadas += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"Total de dietas especiais duplicadas: {total_duplicadas}"
            )
        )
