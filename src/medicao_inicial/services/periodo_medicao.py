import datetime
from typing import Iterable

from rest_framework import serializers

from src.dados_comuns.constants import FORMATO_DATA_BRASILEIRO
from src.terceirizada.models import Contrato


"""Regras do período de apontamento de uma Solicitação de Medição Inicial.

Medições divididas por transferência de lote só aceitam apontamentos e só
são validadas dentro de [data_inicio_apontamento, data_fim_apontamento].
Medições não divididas usam o mês inteiro.
"""


def numero_contrato_no_periodo(solicitacao) -> str | None:
    contrato = contrato_no_periodo(solicitacao)
    return contrato.numero if contrato else None


def contrato_no_periodo(solicitacao) -> Contrato | None:
    terceirizada = solicitacao.terceirizada_responsavel
    if not terceirizada:
        return None

    contratos_vigentes = (
        Contrato.objects.filter(
            terceirizada=terceirizada,
            vigencias__data_inicial__lte=solicitacao.data_fim_apontamento,
            vigencias__data_final__gte=solicitacao.data_inicio_apontamento,
        )
        .distinct()
        .order_by("numero")
    )
    lote = solicitacao.escola.lote
    contrato = lote and contratos_vigentes.filter(lotes=lote).first()
    if not contrato and contratos_vigentes.count() == 1:
        contrato = contratos_vigentes.first()
    return contrato or None


def filtrar_dias_no_periodo(solicitacao, dias: Iterable) -> list:
    if not solicitacao.eh_medicao_dividida:
        return list(dias)
    return [dia for dia in dias if solicitacao.dia_dentro_do_periodo(dia)]


def filtro_data_no_periodo(solicitacao, campo: str = "data") -> dict:
    return {
        f"{campo}__gte": solicitacao.data_inicio_apontamento,
        f"{campo}__lte": solicitacao.data_fim_apontamento,
    }


def data_no_periodo(solicitacao, data: datetime.date) -> bool:
    return (
        solicitacao.data_inicio_apontamento
        <= data
        <= solicitacao.data_fim_apontamento
    )


def _mensagem_fora_do_periodo(solicitacao, dia) -> str:
    data = datetime.date(int(solicitacao.ano), int(solicitacao.mes), int(dia))
    terceirizada = solicitacao.terceirizada_responsavel
    nome = terceirizada.nome_fantasia if terceirizada else ""
    return (
        f"Não é permitido lançar no dia {data.strftime(FORMATO_DATA_BRASILEIRO)}: "
        f"fora do período de atendimento da empresa {nome}."
    )


def filtrar_valores_medicao_no_periodo(solicitacao, valores_medicao):
    """Impede apontamentos fora do período de uma medição dividida.

    - valor preenchido fora do período → ``ValidationError``;
    - valor vazio fora do período → descartado (o front pode enviar a grade
      inteira do mês com os dias bloqueados vazios).
    """
    if not valores_medicao or not solicitacao.eh_medicao_dividida:
        return valores_medicao

    valores_no_periodo = []
    for valor_medicao in valores_medicao:
        if not valor_medicao or not valor_medicao.get("dia"):
            valores_no_periodo.append(valor_medicao)
            continue
        dia = valor_medicao.get("dia")
        if solicitacao.dia_dentro_do_periodo(dia):
            valores_no_periodo.append(valor_medicao)
        elif valor_medicao.get("valor") not in (None, ""):
            raise serializers.ValidationError(
                {"valores_medicao": _mensagem_fora_do_periodo(solicitacao, dia)}
            )
    return valores_no_periodo


def valida_dias_para_corrigir_no_periodo(solicitacao, dias_para_corrigir) -> None:
    """Impede pedir correção de dias fora do período da empresa da medição."""
    if not dias_para_corrigir or not solicitacao.eh_medicao_dividida:
        return

    dias_fora_do_periodo = sorted(
        {
            int(dia_para_corrigir["dia"])
            for dia_para_corrigir in dias_para_corrigir
            if not solicitacao.dia_dentro_do_periodo(dia_para_corrigir["dia"])
        }
    )
    if not dias_fora_do_periodo:
        return

    datas = ", ".join(
        datetime.date(int(solicitacao.ano), int(solicitacao.mes), dia).strftime(
            FORMATO_DATA_BRASILEIRO
        )
        for dia in dias_fora_do_periodo
    )
    terceirizada = solicitacao.terceirizada_responsavel
    nome = terceirizada.nome_fantasia if terceirizada else ""
    raise serializers.ValidationError(
        {
            "dias_para_corrigir": (
                f"Não é possível solicitar correção para {datas}: "
                f"fora do período de atendimento da empresa {nome}."
            )
        }
    )


def valida_envio_medicao_dividida(solicitacao, hoje: datetime.date) -> None:
    """A medição da empresa anterior pode ser enviada a partir do dia seguinte
    ao fim do seu período (sem esperar o fim do mês)."""
    if not solicitacao.eh_medicao_dividida:
        return
    if hoje <= solicitacao.data_fim_apontamento:
        liberada_em = solicitacao.data_fim_apontamento + datetime.timedelta(days=1)
        raise serializers.ValidationError(
            [
                {
                    "erro": "A medição só pode ser enviada a partir de "
                    f"{liberada_em.strftime(FORMATO_DATA_BRASILEIRO)}."
                }
            ]
        )
