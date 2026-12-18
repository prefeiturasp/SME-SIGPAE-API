from src.core.models import Escola

from django.db.models import IntegerField, Max
from django.db.models.functions import Cast

from src.medicao_inicial.models import (
    CategoriaMedicao,
    SolicitacaoMedicaoInicial,
    ValorMedicao
)

def escola_permite_busca_frequencia(escola: Escola) -> bool:
    """
    Verifica se a escola permite a busca de frequência.
    """
    if escola.eh_cemei or escola.eh_emebs:
        return False
    
    return escola.possui_alunos_regulares


def buscar_ultima_medicao_aprovada(escola: Escola) -> SolicitacaoMedicaoInicial | None:     
    """
    Busca a última medição aprovada pela CODAE para a escola.
    
    Em caso de empate ( 2 ou mais medições no mesmo mês/ano ), considera a data de criação
    mais recente. A data de aprovação pela CODAE não é utilizada
    na ordenação.
    """
    fluxo = SolicitacaoMedicaoInicial.workflow_class
    return (
        SolicitacaoMedicaoInicial.objects.filter(
            escola=escola,
            status=fluxo.MEDICAO_APROVADA_PELA_CODAE
        )
        .annotate(
            ano_numero=Cast("ano", IntegerField()),
            mes_numero=Cast("mes", IntegerField())
        )
        .order_by("-ano_numero", "-mes_numero", "-criado_em", "-id")
        .first()
    )

def buscar_maior_frequencia(solicitacao: SolicitacaoMedicaoInicial) -> int | None:
    """
    Busca a maior frequência registrada para a solicitação de medição inicial.

    Nos CEIs, compara os registros de todas as faixas etárias e
    retorna o maior valor encontrado.
    """
    resultado = (
        ValorMedicao.objects.filter(
            medicao__solicitacao_medicao_inicial=solicitacao,
            medicao__periodo_escolar__isnull=False,
            medicao__grupo__isnull=True,
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO,
            nome_campo="frequencia",
            valor__regex=r"^[0-9]+$"
        )
        .annotate(valor_numerico=Cast("valor", IntegerField()))
        .aggregate(maior_frequencia=Max("valor_numerico"))
    )

    return resultado["maior_frequencia"]