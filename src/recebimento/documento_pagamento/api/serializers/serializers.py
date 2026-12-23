from rest_framework import serializers

from src.dados_comuns.constants import FORMATO_DATA_BRASILEIRO
from src.pre_recebimento.cronograma_entrega.models import (
    Cronograma,
    EtapasDoCronograma,
)
from src.pre_recebimento.cronograma_semanal.models import CronogramaSemanal
from src.recebimento.documento_pagamento.api.helpers import formatar_label_etapa_parte
from src.recebimento.documento_pagamento.models import (
    ArquivoDoTipoDeDocumentoDePagamento,
    DocumentoDePagamento,
    NotaFiscalDocumentoDePagamento,
    TipoDeDocumentoDePagamento,
)


class CronogramaParaDocumentoPagamentoSerializer(serializers.ModelSerializer):
    """Dados básicos do cronograma para seleção no cadastro de documentos de pagamento."""

    nome_produto = serializers.SerializerMethodField()
    programa_leve_leite = serializers.SerializerMethodField()

    def get_nome_produto(self, obj):
        """Retorna o nome do produto vinculado à ficha técnica do cronograma."""
        try:
            return obj.ficha_tecnica.produto.nome
        except AttributeError:
            return None

    def get_programa_leve_leite(self, obj):
        """Indica se o produto pertence ao programa Leve Leite."""
        try:
            return obj.ficha_tecnica.programa == "LEVE_LEITE"
        except AttributeError:
            return False

    class Meta:
        model = Cronograma
        fields = (
            "uuid",
            "numero",
            "nome_produto",
            "programa_leve_leite",
            "ponto_a_ponto",
        )


class EtapaCronogramaPagamentoSerializer(serializers.ModelSerializer):
    """Opção de etapa/parte de um cronograma terminado em A."""

    nome = serializers.SerializerMethodField()

    def get_nome(self, obj):
        """Retorna o rótulo formatado 'Etapa X - Parte Y' ou 'Etapa X'."""
        return formatar_label_etapa_parte(obj)

    class Meta:
        model = EtapasDoCronograma
        fields = ("uuid", "etapa", "parte", "nome")


class CronogramaSemanalPagamentoSerializer(serializers.ModelSerializer):
    """Opção de cronograma semanal de um cronograma terminado em P."""

    nome = serializers.CharField(source="numero")

    class Meta:
        model = CronogramaSemanal
        fields = ("uuid", "numero", "nome")


class NotaFiscalDocumentoDePagamentoSerializer(serializers.ModelSerializer):
    """Serializer de leitura das notas fiscais de um documento de pagamento."""

    class Meta:
        model = NotaFiscalDocumentoDePagamento
        fields = ("uuid", "numero", "arquivo", "nome_arquivo")


class ArquivoDoTipoDeDocumentoDePagamentoSerializer(serializers.ModelSerializer):
    """Serializer de leitura dos anexos de um tipo de documento complementar."""

    class Meta:
        model = ArquivoDoTipoDeDocumentoDePagamento
        fields = ("uuid", "arquivo", "nome")


class TipoDeDocumentoDePagamentoSerializer(serializers.ModelSerializer):
    """Serializer de leitura dos tipos de documentos complementares."""

    arquivos = ArquivoDoTipoDeDocumentoDePagamentoSerializer(many=True, read_only=True)
    tipo_documento_display = serializers.CharField(
        source="get_tipo_documento_display", read_only=True
    )

    class Meta:
        model = TipoDeDocumentoDePagamento
        fields = (
            "uuid",
            "tipo_documento",
            "tipo_documento_display",
            "descricao_documento",
            "arquivos",
        )


class DocumentoDePagamentoSerializer(serializers.ModelSerializer):
    """Serializer de leitura completa do documento de pagamento cadastrado."""

    cronograma = serializers.UUIDField(source="cronograma.uuid", read_only=True)
    numero_cronograma = serializers.CharField(
        source="cronograma.numero", read_only=True
    )
    nome_produto = serializers.SerializerMethodField()
    etapa_cronograma = serializers.SerializerMethodField()
    cronograma_semanal = serializers.SerializerMethodField()
    notas_fiscais = NotaFiscalDocumentoDePagamentoSerializer(many=True, read_only=True)
    tipos_de_documentos = TipoDeDocumentoDePagamentoSerializer(
        many=True, read_only=True
    )
    criado_em = serializers.SerializerMethodField()

    def get_nome_produto(self, obj):
        """Retorna o nome do produto vinculado ao cronograma."""
        try:
            return obj.cronograma.ficha_tecnica.produto.nome
        except AttributeError:
            return None

    def get_etapa_cronograma(self, obj):
        """Retorna os dados resumidos da etapa/parte vinculada, se houver."""
        if not obj.etapa_cronograma:
            return None
        return EtapaCronogramaPagamentoSerializer(obj.etapa_cronograma).data

    def get_cronograma_semanal(self, obj):
        """Retorna os dados resumidos do cronograma semanal vinculado, se houver."""
        if not obj.cronograma_semanal:
            return None
        return CronogramaSemanalPagamentoSerializer(obj.cronograma_semanal).data

    def get_criado_em(self, obj):
        """Retorna a data de criação no formato brasileiro."""
        return obj.criado_em.strftime(FORMATO_DATA_BRASILEIRO)

    class Meta:
        model = DocumentoDePagamento
        fields = (
            "uuid",
            "id_externo",
            "cronograma",
            "numero_cronograma",
            "nome_produto",
            "etapa_cronograma",
            "cronograma_semanal",
            "notas_fiscais",
            "tipos_de_documentos",
            "criado_em",
        )
