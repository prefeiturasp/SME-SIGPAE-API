from django.contrib.admin.sites import AdminSite

from src.pos_recebimento.admin import (
    AnexoOcorrenciaMemorandoAdmin,
    AnexoOcorrenciaMemorandoInline,
    LoteOcorrenciaMemorandoAdmin,
    LoteOcorrenciaMemorandoInline,
    MemorandoOcorrenciaAdmin,
    OcorrenciaMemorandoAdmin,
    OcorrenciaMemorandoInline,
)
from src.pos_recebimento.models import (
    AnexoOcorrenciaMemorando,
    LoteOcorrenciaMemorando,
    MemorandoOcorrencia,
    OcorrenciaMemorando,
)


def test_memorando_ocorrencia_admin_configurado():
    admin_instance = MemorandoOcorrenciaAdmin(
        model=MemorandoOcorrencia,
        admin_site=AdminSite(),
    )

    assert admin_instance.list_display == (
        "numero",
        "uuid",
        "escola",
        "status",
        "criado_por",
        "criado_em",
    )
    assert admin_instance.list_filter == ("status",)
    assert admin_instance.inlines == (OcorrenciaMemorandoInline,)
    assert admin_instance.readonly_fields == (
        "numero",
        "uuid",
        "criado_em",
        "alterado_em",
        "criado_por",
    )
    assert admin_instance.search_fields == (
        "numero",
        "escola__nome",
        "escola__codigo_eol",
        "uuid",
        "ocorrencias__produto",
    )
    assert admin_instance.list_select_related == ("escola", "criado_por")


def test_ocorrencia_memorando_admin_configurado():
    admin_instance = OcorrenciaMemorandoAdmin(
        model=OcorrenciaMemorando,
        admin_site=AdminSite(),
    )

    assert admin_instance.list_display == (
        "uuid",
        "memorando",
        "ordem",
        "categoria",
        "produto",
        "tipo_ocorrencia",
        "criado_em",
    )
    assert admin_instance.list_filter == ("categoria", "tipo_ocorrencia")
    assert admin_instance.inlines == (
        LoteOcorrenciaMemorandoInline,
        AnexoOcorrenciaMemorandoInline,
    )
    assert admin_instance.readonly_fields == (
        "uuid",
        "criado_em",
        "alterado_em",
    )
    assert admin_instance.search_fields == (
        "memorando__uuid",
        "memorando__escola__nome",
        "produto",
        "uuid",
    )
    assert admin_instance.list_select_related == (
        "memorando",
        "memorando__escola",
        "unidade_medida",
    )


def test_lote_ocorrencia_memorando_admin_configurado():
    admin_instance = LoteOcorrenciaMemorandoAdmin(
        model=LoteOcorrenciaMemorando,
        admin_site=AdminSite(),
    )

    assert admin_instance.list_display == (
        "ocorrencia",
        "lote",
        "marca",
        "data_fabricacao",
        "data_validade",
        "quantidade_problema_devolucao",
        "ordem",
    )
    assert admin_instance.search_fields == (
        "ocorrencia__uuid",
        "ocorrencia__memorando__uuid",
        "lote",
        "marca",
    )
    assert admin_instance.list_select_related == ("ocorrencia",)


def test_anexo_ocorrencia_memorando_admin_configurado():
    admin_instance = AnexoOcorrenciaMemorandoAdmin(
        model=AnexoOcorrenciaMemorando,
        admin_site=AdminSite(),
    )

    assert admin_instance.list_display == (
        "ocorrencia",
        "nome",
        "arquivo",
        "criado_em",
    )
    assert admin_instance.search_fields == (
        "ocorrencia__uuid",
        "ocorrencia__memorando__uuid",
        "nome",
    )
    assert admin_instance.list_select_related == ("ocorrencia",)


def test_inlines_memorando_ocorrencia_configurados():
    site = AdminSite()

    inline_ocorrencia = OcorrenciaMemorandoInline(
        parent_model=MemorandoOcorrencia,
        admin_site=site,
    )
    assert inline_ocorrencia.model is OcorrenciaMemorando
    assert inline_ocorrencia.extra == 0
    assert inline_ocorrencia.fields == (
        "ordem",
        "categoria",
        "produto",
        "tipo_ocorrencia",
        "motivo",
        "unidade_medida",
    )

    inline_lote = LoteOcorrenciaMemorandoInline(
        parent_model=OcorrenciaMemorando,
        admin_site=site,
    )
    assert inline_lote.model is LoteOcorrenciaMemorando
    assert inline_lote.extra == 0
    assert inline_lote.fields == (
        "lote",
        "marca",
        "data_fabricacao",
        "data_validade",
        "quantidade_problema_devolucao",
        "ordem",
    )

    inline_anexo = AnexoOcorrenciaMemorandoInline(
        parent_model=OcorrenciaMemorando,
        admin_site=site,
    )
    assert inline_anexo.model is AnexoOcorrenciaMemorando
    assert inline_anexo.extra == 0
    assert inline_anexo.fields == ("nome", "arquivo")
