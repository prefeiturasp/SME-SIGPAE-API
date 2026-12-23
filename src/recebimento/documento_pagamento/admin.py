from django.contrib import admin
from nested_inline.admin import NestedModelAdmin, NestedStackedInline

from .models import (
    ArquivoDoTipoDeDocumentoDePagamento,
    DocumentoDePagamento,
    NotaFiscalDocumentoDePagamento,
    TipoDeDocumentoDePagamento,
)


class NotaFiscalDocumentoDePagamentoInline(NestedStackedInline):
    """Inline das notas fiscais vinculadas ao documento de pagamento."""

    model = NotaFiscalDocumentoDePagamento
    extra = 0
    fk_name = "documento_pagamento"
    readonly_fields = ("uuid",)
    show_change_link = True


class ArquivoDoTipoDeDocumentoDePagamentoInline(NestedStackedInline):
    """Inline dos arquivos de um tipo de documento complementar."""

    model = ArquivoDoTipoDeDocumentoDePagamento
    extra = 0
    fk_name = "tipo_de_documento"
    readonly_fields = ("uuid",)
    show_change_link = True


class TipoDeDocumentoDePagamentoInline(NestedStackedInline):
    """Inline dos tipos de documento complementar, com arquivos aninhados."""

    model = TipoDeDocumentoDePagamento
    extra = 0
    fk_name = "documento_pagamento"
    readonly_fields = ("uuid",)
    show_change_link = True
    inlines = [ArquivoDoTipoDeDocumentoDePagamentoInline]


class DocumentoDePagamentoAdmin(NestedModelAdmin):
    """Admin do Documento de Pagamento com inlines de notas fiscais e anexos."""

    list_display = (
        "get_cronograma",
        "get_produto",
        "etapa_cronograma",
        "cronograma_semanal",
        "criado_em",
    )
    search_fields = (
        "cronograma__numero",
        "cronograma__ficha_tecnica__produto__nome",
        "notas_fiscais__numero",
    )
    readonly_fields = ("uuid", "criado_em", "alterado_em")
    inlines = [
        NotaFiscalDocumentoDePagamentoInline,
        TipoDeDocumentoDePagamentoInline,
    ]

    def get_produto(self, obj):
        """Retorna o nome do produto vinculado ao cronograma."""
        try:
            return obj.cronograma.ficha_tecnica.produto.nome
        except AttributeError:
            return ""

    get_produto.short_description = "Produto"

    def get_cronograma(self, obj):
        """Retorna o número do cronograma vinculado."""
        return obj.cronograma.numero

    get_cronograma.short_description = "Cronograma"


admin.site.register(DocumentoDePagamento, DocumentoDePagamentoAdmin)
