from django.db.models import Case, IntegerField, Value, When

from ..models import MoldeConsolidado

ORDEM_TIPOS_SOLICITACAO_RELATORIO = {
    MoldeConsolidado.TP_SOL_KIT_LANCHE_AVULSA: 1,
    MoldeConsolidado.TP_SOL_KIT_LANCHE_AVULSA_CEI: 1,
    MoldeConsolidado.TP_SOL_KIT_LANCHE_CEMEI: 1,
    MoldeConsolidado.TP_SOL_KIT_LANCHE_UNIFICADA: 2,
    MoldeConsolidado.TP_SOL_INC_ALIMENTA: 3,
    MoldeConsolidado.TP_SOL_INC_ALIMENTA_CEI: 3,
    MoldeConsolidado.TP_SOL_INC_ALIMENTA_CEMEI: 3,
    MoldeConsolidado.TP_SOL_ALT_CARDAPIO: 4,
    MoldeConsolidado.TP_SOL_ALT_CARDAPIO_CEI: 4,
    MoldeConsolidado.TP_SOL_ALT_CARDAPIO_CEMEI: 4,
    MoldeConsolidado.TP_SOL_SUSP_ALIMENTACAO: 5,
    MoldeConsolidado.TP_SOL_SUSP_ALIMENTACAO_CEI: 5,
    MoldeConsolidado.TP_SOL_INC_ALIMENTA_CONTINUA: 6,
    MoldeConsolidado.TP_SOL_INV_CARDAPIO: 7,
}
POSICAO_TIPO_NAO_MAPEADO = max(ORDEM_TIPOS_SOLICITACAO_RELATORIO.values()) + 1


def ordena_solicitacoes_relatorio(queryset):
    """Ordena por UE, tipo de solicitação e data do evento.

    O uuid da escola mantém agrupadas as solicitações de UEs homônimas.
    """
    return queryset.annotate(
        ordem_tipo_solicitacao=Case(
            *[
                When(tipo_doc=tipo_doc, then=Value(posicao))
                for tipo_doc, posicao in ORDEM_TIPOS_SOLICITACAO_RELATORIO.items()
            ],
            default=Value(POSICAO_TIPO_NAO_MAPEADO),
            output_field=IntegerField(),
        )
    ).order_by(
        "escola_nome",
        "escola_uuid",
        "ordem_tipo_solicitacao",
        "data_evento",
        "criado_em",
        "uuid",
    )


def ordena_pela_sequencia_de_uuids(itens, uuids, obter_uuid):
    """Reorganiza os itens na sequência de uuids definida pela consulta do relatório."""
    posicoes = {str(uuid): posicao for posicao, uuid in enumerate(uuids)}
    return sorted(itens, key=lambda item: posicoes[str(obter_uuid(item))])
