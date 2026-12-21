import unicodedata

from django.db.models import Q
from django_filters import rest_framework as filters

from ..models import (
    MemorandoOcorrencia,
    OcorrenciaMemorando,
    TermoRecebimentoProvisorio,
)


def _normalizar_termo_busca(valor):
    """Remove acentos e espaços excedentes para busca de produto."""
    texto = unicodedata.normalize("NFD", valor.strip())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


class TermoRecebimentoProvisorioFilter(filters.FilterSet):
    """Filtros para listagem de Termos de Recebimento Provisório.

    Permite filtrar por:
    - ``uuid``: UUID exato do termo.
    - ``nome_produto``: Nome do produto (via ficha técnica dos cronogramas).
    - ``nome_empresa``: Nome fantasia da empresa.
    - ``numero_cronograma``: Parte do número de algum cronograma do termo.
    - ``status``: Um ou mais status do termo.
    - ``data_inicial`` / ``data_final``: Intervalo de data de criação.
    """

    uuid = filters.CharFilter(
        field_name="uuid",
        lookup_expr="exact",
    )
    nome_produto = filters.CharFilter(
        field_name="cronogramas__ficha_tecnica__produto__nome",
        lookup_expr="icontains",
        distinct=True,
    )
    nome_empresa = filters.CharFilter(
        field_name="empresa__nome_fantasia",
        lookup_expr="icontains",
    )
    numero_cronograma = filters.CharFilter(
        field_name="cronogramas__numero",
        lookup_expr="icontains",
        distinct=True,
    )
    numero_contrato = filters.CharFilter(
        field_name="contrato__numero",
        lookup_expr="icontains",
    )
    status = filters.MultipleChoiceFilter(
        field_name="status",
        choices=[
            (str(state), state)
            for state, _ in TermoRecebimentoProvisorio.STATUS_CHOICES
        ],
    )
    data_inicial = filters.DateFilter(
        field_name="criado_em",
        lookup_expr="date__gte",
    )
    data_final = filters.DateFilter(
        field_name="criado_em",
        lookup_expr="date__lte",
    )

    class Meta:
        model = TermoRecebimentoProvisorio
        fields = ("uuid", "status")


class UUIDInFilter(filters.BaseInFilter, filters.UUIDFilter):
    """Filtro de lista de UUIDs (values separados por vírgula)."""


class MemorandoOcorrenciaFilter(filters.FilterSet):
    """Filtros para listagem de Memorandos de Ocorrências.

    Permite filtrar por:
    - ``dre``: UUID da Diretoria Regional da escola do memorando.
    - ``unidades_educacionais``: Lista de UUIDs de escolas.
    - ``categoria``: Uma ou mais categorias vinculadas às ocorrências.
    - ``produto``: Nome parcial do produto (insensível a caixa e acentos).
    - ``tipo_ocorrencia``: Um ou mais tipos de ocorrência.
    - ``status``: Um ou mais status do memorando.
    - ``data_inicial`` / ``data_final``: Período de registro (inclusivo).
    """

    dre = filters.UUIDFilter(field_name="escola__diretoria_regional__uuid")
    unidades_educacionais = UUIDInFilter(field_name="escola__uuid", lookup_expr="in")
    categoria = filters.MultipleChoiceFilter(
        field_name="ocorrencias__categoria",
        choices=OcorrenciaMemorando.CATEGORIA_CHOICES,
        distinct=True,
    )
    produto = filters.CharFilter(
        method="filtrar_produto",
    )
    tipo_ocorrencia = filters.MultipleChoiceFilter(
        field_name="ocorrencias__tipo_ocorrencia",
        choices=OcorrenciaMemorando.TIPO_OCORRENCIA_CHOICES,
        distinct=True,
    )
    status = filters.MultipleChoiceFilter(
        field_name="status",
        choices=[
            (str(state), state) for state, _ in MemorandoOcorrencia.STATUS_CHOICES
        ],
    )
    data_inicial = filters.DateFilter(
        field_name="criado_em",
        lookup_expr="date__gte",
    )
    data_final = filters.DateFilter(
        field_name="criado_em",
        lookup_expr="date__lte",
    )

    def filtrar_produto(self, queryset, name, value):
        """Filtra memorandos cujo produto contenha o termo informado."""
        termo = (value or "").strip()
        if not termo:
            return queryset
        termo_normalizado = _normalizar_termo_busca(termo)
        filtro = Q(ocorrencias__produto__icontains=termo)
        if termo_normalizado and termo_normalizado != termo:
            filtro |= Q(ocorrencias__produto__icontains=termo_normalizado)
        return queryset.filter(filtro).distinct()

    class Meta:
        model = MemorandoOcorrencia
        fields = ("status",)
