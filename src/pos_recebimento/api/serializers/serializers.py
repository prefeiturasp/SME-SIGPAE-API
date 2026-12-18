from rest_framework import serializers

from src.dados_comuns.api.serializers import LogSolicitacoesUsuarioSimplesSerializer
from src.dados_comuns.constants import FORMATO_DATA_BRASILEIRO
from src.perfil.api.serializers import UsuarioSimplesSerializer
from src.pre_recebimento.base.api.serializers.serializers import (
    UnidadeMedidaSimplesSerializer,
)
from src.pre_recebimento.cronograma_entrega.api.serializers.serializers import (
    CronogramaSerializer,
)
from src.terceirizada.api.serializers.serializers import (
    ContratoSimplesSerializer,
    TerceirizadaSimplesSerializer,
)

from ...models import (
    AnexoOcorrenciaMemorando,
    CronogramaTermoRecebimentoProvisorio,
    LoteOcorrenciaMemorando,
    MemorandoOcorrencia,
    OcorrenciaMemorando,
    TermoRecebimentoProvisorio,
)


class CronogramaTermoRecebimentoProvisorioSerializer(serializers.ModelSerializer):
    """Cronograma do termo com a quantidade recebida."""

    cronograma = CronogramaSerializer(read_only=True)

    class Meta:
        model = CronogramaTermoRecebimentoProvisorio
        fields = (
            "cronograma",
            "quantidade_total_recebida",
        )
        read_only_fields = fields


class TermoRecebimentoProvisorioListagemSerializer(serializers.ModelSerializer):
    """
    Serializador para a listagem de Termos de Recebimento Provisório.
    """

    nome_empresa = serializers.CharField(
        source="empresa.nome_fantasia",
        read_only=True,
    )
    cnpj_empresa = serializers.CharField(
        source="empresa.cnpj",
        read_only=True,
    )
    numero_contrato = serializers.CharField(
        source="contrato.numero",
        read_only=True,
    )
    numeros_cronogramas = serializers.SerializerMethodField()
    produtos = serializers.SerializerMethodField()
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    data_cadastro = serializers.SerializerMethodField()

    def get_data_cadastro(self, obj):
        return obj.criado_em.strftime(FORMATO_DATA_BRASILEIRO)

    def get_numeros_cronogramas(self, obj):
        """Números dos cronogramas vinculados ao termo."""
        return [cronograma.numero for cronograma in obj.cronogramas.all()]

    def get_produtos(self, obj):
        """Nomes dos produtos dos cronogramas do termo, sem duplicidades."""
        produtos = []
        for cronograma in obj.cronogramas.all():
            ficha_tecnica = cronograma.ficha_tecnica
            nome = ficha_tecnica.produto.nome if ficha_tecnica else None
            if nome and nome not in produtos:
                produtos.append(nome)
        return produtos

    class Meta:
        model = TermoRecebimentoProvisorio
        fields = (
            "uuid",
            "nome_empresa",
            "cnpj_empresa",
            "numero_contrato",
            "numeros_cronogramas",
            "produtos",
            "status",
            "status_display",
            "data_cadastro",
            "alterado_em",
        )
        read_only_fields = fields


class TermoRecebimentoProvisorioPainelAssinaturaSerializer(serializers.ModelSerializer):
    """Termo no painel de assinaturas do fiscal."""

    empresa = serializers.CharField(
        source="empresa.nome_fantasia",
        read_only=True,
    )
    razao_social = serializers.CharField(
        source="empresa.razao_social",
        read_only=True,
    )
    numero_contrato = serializers.CharField(
        source="contrato.numero",
        read_only=True,
    )
    numeros_cronogramas = serializers.SerializerMethodField()
    nomes_produtos = serializers.SerializerMethodField()
    criado_em = serializers.SerializerMethodField()

    def get_numeros_cronogramas(self, obj):
        """Números dos cronogramas vinculados ao termo."""
        return [cronograma.numero for cronograma in obj.cronogramas.all()]

    def get_nomes_produtos(self, obj):
        """Nomes dos produtos dos cronogramas do termo, sem duplicidades."""
        produtos = []
        for cronograma in obj.cronogramas.all():
            ficha_tecnica = cronograma.ficha_tecnica
            nome = ficha_tecnica.produto.nome if ficha_tecnica else None
            if nome and nome not in produtos:
                produtos.append(nome)
        return produtos

    def get_criado_em(self, obj):
        return obj.criado_em.strftime(FORMATO_DATA_BRASILEIRO)

    class Meta:
        model = TermoRecebimentoProvisorio
        fields = (
            "uuid",
            "empresa",
            "razao_social",
            "numero_contrato",
            "numeros_cronogramas",
            "nomes_produtos",
            "criado_em",
        )
        read_only_fields = fields


class TermoRecebimentoProvisorioSerializer(serializers.ModelSerializer):
    """Serializador de saída do Termo de Recebimento Provisório.

    Os modelos já existentes (empresa, contrato, cronogramas e fiscais)
    são serializados pelos serializers de seus respectivos módulos. Cada
    cronograma possui sua própria quantidade recebida;
    """

    empresa = TerceirizadaSimplesSerializer(read_only=True)
    contrato = ContratoSimplesSerializer(read_only=True)
    cronogramas = CronogramaTermoRecebimentoProvisorioSerializer(
        source="cronogramas_termo",
        many=True,
        read_only=True,
    )
    fiscal_1 = UsuarioSimplesSerializer(read_only=True)
    fiscal_2 = UsuarioSimplesSerializer(read_only=True)
    fiscal_3 = UsuarioSimplesSerializer(read_only=True)
    pode_assinar = serializers.SerializerMethodField()
    logs = LogSolicitacoesUsuarioSimplesSerializer(many=True, read_only=True)

    def get_pode_assinar(self, obj):
        """O usuário logado pode assinar o termo agora?"""
        request = self.context.get("request")
        if not request:
            return False
        return obj.pode_assinar(request.user)

    class Meta:
        model = TermoRecebimentoProvisorio
        fields = (
            "uuid",
            "empresa",
            "contrato",
            "cronogramas",
            "fiscal_1",
            "fiscal_2",
            "fiscal_3",
            "valor_contrato",
            "texto_termo",
            "status",
            "pode_assinar",
            "logs",
            "criado_em",
            "alterado_em",
        )
        read_only_fields = fields


class LoteOcorrenciaMemorandoSerializer(serializers.ModelSerializer):
    """Lote da Ocorrência do Memorando para leitura."""

    class Meta:
        model = LoteOcorrenciaMemorando
        fields = (
            "uuid",
            "lote",
            "marca",
            "data_fabricacao",
            "data_validade",
            "quantidade_problema_devolucao",
            "ordem",
        )
        read_only_fields = fields


class AnexoOcorrenciaMemorandoSerializer(serializers.ModelSerializer):
    """Anexo da Ocorrência do Memorando para leitura."""

    arquivo = serializers.FileField(read_only=True, use_url=True)

    class Meta:
        model = AnexoOcorrenciaMemorando
        fields = ("uuid", "nome", "arquivo")
        read_only_fields = fields


class OcorrenciaMemorandoSerializer(serializers.ModelSerializer):
    """Ocorrência do Memorando para leitura."""

    categoria_display = serializers.CharField(
        source="get_categoria_display",
        read_only=True,
    )
    tipo_ocorrencia_display = serializers.CharField(
        source="get_tipo_ocorrencia_display",
        read_only=True,
    )
    motivo_display = serializers.CharField(
        source="get_motivo_display",
        read_only=True,
    )
    quantidade_total_problema_devolucao = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
        read_only=True,
    )
    unidade_medida = UnidadeMedidaSimplesSerializer(read_only=True)
    lotes = LoteOcorrenciaMemorandoSerializer(many=True, read_only=True)
    anexos = AnexoOcorrenciaMemorandoSerializer(many=True, read_only=True)

    class Meta:
        model = OcorrenciaMemorando
        fields = (
            "uuid",
            "ordem",
            "categoria",
            "categoria_display",
            "produto",
            "tipo_ocorrencia",
            "tipo_ocorrencia_display",
            "motivo",
            "motivo_display",
            "descricao_detalhada",
            "unidade_medida",
            "quantidade_total_problema_devolucao",
            "lotes",
            "anexos",
        )
        read_only_fields = fields


def _valores_unicos_ordenados(itens):
    """Retorna os valores não vazios sem duplicatas preservando a ordem."""
    vistos = set()
    resultado = []
    for item in itens:
        if item and item not in vistos:
            vistos.add(item)
            resultado.append(item)
    return resultado


class MemorandoOcorrenciaListagemSerializer(serializers.ModelSerializer):
    """Serializador para a listagem de Memorandos de Ocorrências."""

    categorias = serializers.SerializerMethodField()
    produtos = serializers.SerializerMethodField()
    tipos_ocorrencia = serializers.SerializerMethodField()
    data_registro = serializers.SerializerMethodField()
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    dre = serializers.SerializerMethodField()
    ue = serializers.SerializerMethodField()

    def get_dre(self, obj):
        dre = getattr(obj.escola, "diretoria_regional", None)
        return dre.nome if dre else None

    def get_ue(self, obj):
        return obj.escola.nome if obj.escola else None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not self.context.get("eh_analise"):
            data.pop("dre", None)
            data.pop("ue", None)
        return data

    def get_categorias(self, obj):
        return _valores_unicos_ordenados(
            ocorrencia.get_categoria_display() for ocorrencia in obj.ocorrencias.all()
        )

    def get_produtos(self, obj):
        return _valores_unicos_ordenados(
            ocorrencia.produto for ocorrencia in obj.ocorrencias.all()
        )

    def get_tipos_ocorrencia(self, obj):
        return _valores_unicos_ordenados(
            ocorrencia.get_tipo_ocorrencia_display()
            for ocorrencia in obj.ocorrencias.all()
        )

    def get_data_registro(self, obj):
        return obj.criado_em.strftime(FORMATO_DATA_BRASILEIRO)

    class Meta:
        model = MemorandoOcorrencia
        fields = (
            "uuid",
            "numero",
            "categorias",
            "produtos",
            "tipos_ocorrencia",
            "data_registro",
            "status",
            "status_display",
            "dre",
            "ue",
        )
        read_only_fields = fields


class MemorandoOcorrenciaSerializer(serializers.ModelSerializer):
    """Memorando de Ocorrência para leitura."""

    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )
    ocorrencias = OcorrenciaMemorandoSerializer(many=True, read_only=True)

    class Meta:
        model = MemorandoOcorrencia
        fields = (
            "uuid",
            "numero",
            "status",
            "status_display",
            "criado_em",
            "ocorrencias",
        )
        read_only_fields = fields
