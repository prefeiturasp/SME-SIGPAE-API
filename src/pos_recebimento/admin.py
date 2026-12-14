from django.contrib import admin

from .models import (
    AnexoOcorrenciaMemorando,
    AssinaturaTermoRecebimentoProvisorio,
    CronogramaTermoRecebimentoProvisorio,
    LoteOcorrenciaMemorando,
    MemorandoOcorrencia,
    OcorrenciaMemorando,
    TermoRecebimentoProvisorio,
)


class CronogramaTermoRecebimentoProvisorioInline(admin.TabularInline):
    """Inline dos cronogramas do termo com a quantidade total recebida
    (edição em linha no formulário do termo)."""

    model = CronogramaTermoRecebimentoProvisorio
    extra = 0
    fields = ("cronograma", "quantidade_total_recebida")


@admin.register(TermoRecebimentoProvisorio)
class TermoRecebimentoProvisorioAdmin(admin.ModelAdmin):
    """Admin do Termo de Recebimento Provisório com inline dos cronogramas."""

    list_display = (
        "uuid",
        "empresa",
        "contrato",
        "valor_contrato",
        "status",
        "criado_em",
        "alterado_em",
    )
    inlines = (CronogramaTermoRecebimentoProvisorioInline,)
    readonly_fields = ("uuid", "criado_em", "alterado_em", "criado_por")
    search_fields = ("empresa__nome_fantasia", "contrato__numero", "uuid")
    list_filter = ("status",)


@admin.register(CronogramaTermoRecebimentoProvisorio)
class CronogramaTermoRecebimentoProvisorioAdmin(admin.ModelAdmin):
    """Admin dos cronogramas vinculados aos termos de recebimento provisório."""

    list_display = (
        "termo",
        "cronograma",
        "quantidade_total_recebida",
    )
    search_fields = ("termo__uuid", "cronograma__numero")


@admin.register(AssinaturaTermoRecebimentoProvisorio)
class AssinaturaTermoRecebimentoProvisorioAdmin(admin.ModelAdmin):
    """Admin das assinaturas dos termos de recebimento provisório."""

    list_display = (
        "termo",
        "usuario",
        "criado_em",
    )
    search_fields = ("termo__uuid", "usuario__nome", "usuario__email")


class OcorrenciaMemorandoInline(admin.TabularInline):
    """Inline das ocorrências do memorando."""

    model = OcorrenciaMemorando
    extra = 0
    fields = (
        "ordem",
        "categoria",
        "produto",
        "tipo_ocorrencia",
        "motivo",
        "unidade_medida",
    )


class LoteOcorrenciaMemorandoInline(admin.TabularInline):
    """Inline dos lotes da ocorrência do memorando."""

    model = LoteOcorrenciaMemorando
    extra = 0
    fields = (
        "lote",
        "marca",
        "data_fabricacao",
        "data_validade",
        "quantidade_problema_devolucao",
        "ordem",
    )


class AnexoOcorrenciaMemorandoInline(admin.TabularInline):
    """Inline dos anexos da ocorrência do memorando."""

    model = AnexoOcorrenciaMemorando
    extra = 0
    fields = ("nome", "arquivo")


@admin.register(MemorandoOcorrencia)
class MemorandoOcorrenciaAdmin(admin.ModelAdmin):
    """Admin do Memorando de Ocorrência com inline das ocorrências."""

    list_display = (
        "numero",
        "uuid",
        "escola",
        "status",
        "criado_por",
        "criado_em",
    )
    list_filter = ("status",)
    inlines = (OcorrenciaMemorandoInline,)
    readonly_fields = ("numero", "uuid", "criado_em", "alterado_em", "criado_por")
    search_fields = (
        "numero",
        "escola__nome",
        "escola__codigo_eol",
        "uuid",
        "ocorrencias__produto",
    )
    list_select_related = ("escola", "criado_por")


@admin.register(OcorrenciaMemorando)
class OcorrenciaMemorandoAdmin(admin.ModelAdmin):
    """Admin da Ocorrência do Memorando com inlines de lotes e anexos."""

    list_display = (
        "uuid",
        "memorando",
        "ordem",
        "categoria",
        "produto",
        "tipo_ocorrencia",
        "criado_em",
    )
    list_filter = ("categoria", "tipo_ocorrencia")
    inlines = (LoteOcorrenciaMemorandoInline, AnexoOcorrenciaMemorandoInline)
    readonly_fields = ("uuid", "criado_em", "alterado_em")
    search_fields = ("memorando__uuid", "memorando__escola__nome", "produto", "uuid")
    list_select_related = ("memorando", "memorando__escola", "unidade_medida")


@admin.register(LoteOcorrenciaMemorando)
class LoteOcorrenciaMemorandoAdmin(admin.ModelAdmin):
    """Admin dos lotes das ocorrências dos memorandos."""

    list_display = (
        "ocorrencia",
        "lote",
        "marca",
        "data_fabricacao",
        "data_validade",
        "quantidade_problema_devolucao",
        "ordem",
    )
    search_fields = ("ocorrencia__uuid", "ocorrencia__memorando__uuid", "lote", "marca")
    list_select_related = ("ocorrencia",)


@admin.register(AnexoOcorrenciaMemorando)
class AnexoOcorrenciaMemorandoAdmin(admin.ModelAdmin):
    """Admin dos anexos das ocorrências dos memorandos."""

    list_display = (
        "ocorrencia",
        "nome",
        "arquivo",
        "criado_em",
    )
    search_fields = ("ocorrencia__uuid", "ocorrencia__memorando__uuid", "nome")
    list_select_related = ("ocorrencia",)
