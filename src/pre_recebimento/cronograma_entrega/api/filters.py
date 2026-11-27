from django_filters import rest_framework as filters

from src.terceirizada.models import Terceirizada

from ....dados_comuns.fluxo_status import (
    CronogramaAlteracaoWorkflow,
    CronogramaWorkflow,
)

from src.terceirizada.models import Contrato
from django.db.models import Q


class CronogramaFilter(filters.FilterSet):
    """Filtros para listagem de Cronogramas.

    Permite filtrar por:
    - ``uuid``: UUID exato.
    - ``numero``: Parte do número do cronograma.
    - ``nome_empresa``: Nome fantasia da empresa fornecedora.
    - ``nome_produto``: Nome do produto (via ficha técnica).
    - ``data_inicial`` / ``data_final``: Intervalo de datas programadas (etapas).
    - ``status``: Um ou mais status do workflow.
    - ``armazem`` / ``empresa``: UUIDs dos respectivos modelos.
    """
    uuid = filters.CharFilter(
        field_name="uuid",
        lookup_expr="exact",
    )
    numero = filters.CharFilter(
        field_name="numero",
        lookup_expr="icontains",
    )
    nome_empresa = filters.CharFilter(
        field_name="empresa__nome_fantasia",
        lookup_expr="icontains",
    )
    nome_produto = filters.CharFilter(
        field_name="ficha_tecnica__produto__nome",
        lookup_expr="icontains",
    )
    data_inicial = filters.DateFilter(
        field_name="etapas__data_programada",
        lookup_expr="gte",
    )
    data_final = filters.DateFilter(
        field_name="etapas__data_programada",
        lookup_expr="lte",
    )
    status = filters.MultipleChoiceFilter(
        field_name="status",
        choices=[(str(state), state) for state in CronogramaWorkflow.states],
    )
    armazem = filters.ModelMultipleChoiceFilter(
        field_name="armazem__uuid",
        to_field_name="uuid",
        queryset=Terceirizada.objects.filter(
            tipo_servico=Terceirizada.DISTRIBUIDOR_ARMAZEM
        ),
    )
    empresa = filters.ModelMultipleChoiceFilter(
        field_name="empresa__uuid",
        to_field_name="uuid",
        queryset=Terceirizada.objects.filter(
            tipo_servico__in=[
                Terceirizada.FORNECEDOR,
                Terceirizada.FORNECEDOR_E_DISTRIBUIDOR,
            ]
        ),
    )
    tipo_programa = filters.MultipleChoiceFilter(
        field_name="contrato__programa",
        choices=Contrato.PROGRAMA_CHOICES,
        method="filtrar_tipo_programa",
    )
    MODALIDADES_CHOICES = (
        ("CHAMADA_PUBLICA", "Chamada Pública"),
        ("CONTRATACAO_DIRETA", "Contratação Direta"),
        ("NAO_INFORMADO", "Não Informado"),
        ("PREGAO_ELETRONICO", "Pregão Eletrônico"),
    )

    modalidade = filters.MultipleChoiceFilter(
        field_name="contrato__modalidade__nome",
        choices=MODALIDADES_CHOICES,
        method="filtrar_modalidade",
    )

    def filtrar_tipo_programa(self, cronogramas, nome, programas):
        if not programas:
            return cronogramas

        if len(set(programas)) == len(Contrato.PROGRAMA_CHOICES):
            return cronogramas
        return cronogramas.filter(contrato__programa__in=programas)

    def filtrar_modalidade(self, cronogramas, nome, modalidades):
        if not modalidades:
            return cronogramas

        if len(set(modalidades)) == len(self.MODALIDADES_CHOICES):
            return cronogramas

        nomes_modalidades = dict(self.MODALIDADES_CHOICES)
        condicoes = Q()

        for modalidade in modalidades:
            if modalidade == "NAO_INFORMADO":
                condicoes |= (
                    Q(contrato__isnull=True)
                    | Q(contrato__modalidade__isnull=True)
                    | Q(contrato__modalidade__nome="")
                )

            condicoes |= Q(
                contrato__modalidade__nome__iexact=nomes_modalidades[modalidade]
            )

        return cronogramas.filter(condicoes)


class SolicitacaoAlteracaoCronogramaFilter(filters.FilterSet):
    """Filtros para listagem de Solicitações de Alteração de Cronograma.

    Permite filtrar por:
    - ``numero_cronograma``: Número do cronograma original.
    - ``fornecedor``: Nome fantasia do fornecedor.
    - ``data``: Intervalo de data de criação (DateFromToRangeFilter).
    - ``status``: Um ou mais status do fluxo de alteração.
    """
    numero_cronograma = filters.CharFilter(
        field_name="cronograma__numero",
        lookup_expr="icontains",
    )
    fornecedor = filters.CharFilter(
        field_name="cronograma__empresa__nome_fantasia",
        lookup_expr="icontains",
    )
    data = filters.DateFromToRangeFilter(
        field_name="criado_em",
    )
    status = filters.MultipleChoiceFilter(
        field_name="status",
        choices=[(str(state), state) for state in CronogramaAlteracaoWorkflow.states],
    )
