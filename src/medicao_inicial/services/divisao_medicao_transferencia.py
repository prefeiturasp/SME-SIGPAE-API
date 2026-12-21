import datetime
import logging

from django.db.models import Q

from src.medicao_inicial.models import SolicitacaoMedicaoInicial
from src.medicao_inicial.services.copia_dados_solicitacao import (
    copiar_alunos_periodo_parcial,
    copiar_responsaveis,
)
from src.perfil.models.usuario import Usuario

logger = logging.getLogger(__name__)


"""Divisão da Medição Inicial na transferência de lote entre empresas.

Quando um lote muda de empresa no meio do mês, a medição do mês de cada
escola do lote é dividida em duas:

- a existente fica com a empresa anterior, com apontamentos até a véspera
  da virada (``data_final``);
- uma nova é criada para a empresa que assume o lote, com apontamentos a
  partir do dia da virada (``data_inicial``).

Quando a virada é no dia 1, não há o que dividir: a medição do mês, se já
existir, passa inteira para a empresa que assume o lote.

Nesta etapa apenas escolas EMEF/EMEI/CIEJA e CEI são tratadas.
"""


EMAIL_USUARIO_SISTEMA = "system@admin.com"


def dividir_medicoes_por_transferencia_de_lote(
    lote, terceirizada_anterior, terceirizada_nova, data_virada: datetime.date
) -> list[SolicitacaoMedicaoInicial]:
    """Divide as medições do mês da virada das escolas do lote.

    Na virada no dia 1 nada é dividido; a medição do mês troca de empresa.

    Deve ser chamada dentro da transação da transferência, antes de
    ``lote.terceirizada`` ser atualizado para a empresa nova.

    Returns:
        Medições novas criadas para ``terceirizada_nova``.
    """
    if terceirizada_anterior is None or terceirizada_anterior == terceirizada_nova:
        return []

    novas = []
    for escola in lote.escolas.all():
        if not (escola.eh_emef_emei_cieja or escola.eh_cei):
            continue
        if data_virada.day == 1:
            _passar_medicao_para_empresa_nova(
                escola, terceirizada_anterior, terceirizada_nova, data_virada
            )
            continue
        nova = _dividir_medicao_da_escola(
            escola, terceirizada_anterior, terceirizada_nova, data_virada
        )
        if nova:
            novas.append(nova)
    return novas


def _buscar_medicao_da_empresa_anterior(
    escola, terceirizada_anterior, terceirizada_nova, data_virada
):
    """Medição do mês a tratar, ou ``None`` se a empresa nova já tiver a dela."""
    filtros_mes = {
        "escola": escola,
        "mes": f"{data_virada.month:02d}",
        "ano": data_virada.year,
        "recreio_nas_ferias__isnull": True,
    }

    if SolicitacaoMedicaoInicial.objects.filter(
        **filtros_mes, rastro_terceirizada=terceirizada_nova
    ).exists():
        return None

    return (
        SolicitacaoMedicaoInicial.objects.select_for_update()
        .filter(**filtros_mes, data_final__isnull=True)
        .filter(
            Q(rastro_terceirizada__isnull=True)
            | Q(rastro_terceirizada=terceirizada_anterior)
        )
        .first()
    )


def _passar_medicao_para_empresa_nova(
    escola, terceirizada_anterior, terceirizada_nova, data_virada
):
    medicao = _buscar_medicao_da_empresa_anterior(
        escola, terceirizada_anterior, terceirizada_nova, data_virada
    )
    if medicao is None:
        return

    medicao.rastro_terceirizada = terceirizada_nova
    medicao.save(update_fields=["rastro_terceirizada"])

    logger.info(
        f"Medição Inicial {medicao.mes}/{medicao.ano} da escola {escola.nome} "
        f"passou de {terceirizada_anterior} para {terceirizada_nova}."
    )


def _dividir_medicao_da_escola(
    escola, terceirizada_anterior, terceirizada_nova, data_virada
):
    original = _buscar_medicao_da_empresa_anterior(
        escola, terceirizada_anterior, terceirizada_nova, data_virada
    )
    if original is None:
        return None

    original.rastro_terceirizada = terceirizada_anterior
    original.data_final = data_virada - datetime.timedelta(days=1)
    original.save(update_fields=["rastro_terceirizada", "data_final"])

    nova = SolicitacaoMedicaoInicial.objects.create(
        escola=escola,
        mes=original.mes,
        ano=original.ano,
        criado_por=original.criado_por,
        ue_possui_alunos_periodo_parcial=original.ue_possui_alunos_periodo_parcial,
        rastro_terceirizada=terceirizada_nova,
        data_inicial=data_virada,
    )
    nova.tipos_contagem_alimentacao.set(original.tipos_contagem_alimentacao.all())
    copiar_responsaveis(original, nova)
    if nova.ue_possui_alunos_periodo_parcial:
        copiar_alunos_periodo_parcial(original, nova)
    if original.medicoes.exists():
        nova.cria_medicoes_dos_periodos()

    usuario_sistema = Usuario.objects.get(email=EMAIL_USUARIO_SISTEMA)
    # O hook de `inicia_fluxo` preserva o `rastro_terceirizada` já definido.
    nova.inicia_fluxo(user=usuario_sistema)

    logger.info(
        f"Medição Inicial {original.mes}/{original.ano} da escola {escola.nome} "
        f"dividida: {terceirizada_anterior} até {original.data_final}, "
        f"{terceirizada_nova} a partir de {data_virada}."
    )
    return nova
