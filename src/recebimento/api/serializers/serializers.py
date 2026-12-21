"""Serializers de leitura do módulo de recebimento."""

import environ
from rest_framework import serializers

from src.dados_comuns.constants import FORMATO_DATA_BRASILEIRO
from src.pre_recebimento.cronograma_entrega.api.serializers.serializers import (
    EtapasDoCronogramaFichaDeRecebimentoSerializer,
)
from src.pre_recebimento.documento_recebimento.api.serializers.serializers import (
    DocRecebimentoFichaDeRecebimentoSerializer,
)
from src.pre_recebimento.ficha_tecnica.api.serializers.serializers import (
    FichaTecnicaSimplesSerializer,
)

from ...models import (
    ArquivoFichaRecebimento,
    FichaDeRecebimento,
    OcorrenciaFichaRecebimento,
    QuestaoConferencia,
    QuestaoFichaRecebimento,
    QuestoesPorProduto,
    ReposicaoCronogramaFichaRecebimento,
    VeiculoFichaDeRecebimento,
)


class QuestaoConferenciaSerializer(serializers.ModelSerializer):
    """Serializer da questão de conferência.

    Expõe ``uuid``, ``questao``, ``tipo_questao``, ``pergunta_obrigatoria``
    e ``posicao``.
    """

    class Meta:
        model = QuestaoConferencia
        fields = (
            "uuid",
            "questao",
            "tipo_questao",
            "pergunta_obrigatoria",
            "posicao",
        )


class QuestaoConferenciaSimplesSerializer(serializers.ModelSerializer):
    """Serializer simples da questão de conferência.

    Expõe apenas ``uuid`` e ``questao``, para uso em seletores.
    """

    class Meta:
        model = QuestaoConferencia
        fields = (
            "uuid",
            "questao",
        )


class QuestoesPorProdutoSerializer(serializers.ModelSerializer):
    """Serializer de listagem das questões por produto.

    Expõe o número da ficha técnica, o nome do produto e as questões
    primárias/secundárias (textos ordenados por posição).
    """

    numero_ficha = serializers.SerializerMethodField()
    nome_produto = serializers.SerializerMethodField()
    questoes_primarias = serializers.SerializerMethodField()
    questoes_secundarias = serializers.SerializerMethodField()

    def get_numero_ficha(self, obj):
        return obj.ficha_tecnica.numero if obj.ficha_tecnica else None

    def get_nome_produto(self, obj):
        return obj.ficha_tecnica.produto.nome if obj.ficha_tecnica else None

    def get_questoes_primarias(self, obj):
        return (
            obj.questoes_primarias.order_by("posicao", "criado_em").values_list(
                "questao", flat=True
            )
            if obj.questoes_primarias
            else []
        )

    def get_questoes_secundarias(self, obj):
        return (
            obj.questoes_secundarias.order_by("posicao", "criado_em").values_list(
                "questao", flat=True
            )
            if obj.questoes_secundarias
            else []
        )

    class Meta:
        model = QuestoesPorProduto
        fields = (
            "uuid",
            "numero_ficha",
            "nome_produto",
            "questoes_primarias",
            "questoes_secundarias",
        )


class QuestoesPorProdutoSimplesSerializer(serializers.ModelSerializer):
    """Serializer simples das questões por produto.

    Expõe ``uuid``, a ficha técnica (``FichaTecnicaSimplesSerializer``) e
    os uuids das questões primárias/secundárias.
    """

    ficha_tecnica = FichaTecnicaSimplesSerializer()
    questoes_primarias = serializers.SlugRelatedField(
        slug_field="uuid",
        read_only=True,
        many=True,
    )
    questoes_secundarias = serializers.SlugRelatedField(
        slug_field="uuid",
        read_only=True,
        many=True,
    )

    class Meta:
        model = QuestoesPorProduto
        fields = (
            "uuid",
            "ficha_tecnica",
            "questoes_primarias",
            "questoes_secundarias",
        )


class QuestoesPorProdutoDetalheSerializer(serializers.ModelSerializer):
    """Serializer de detalhe das questões por produto.

    Expõe ``uuid`` e as questões primárias/secundárias completas
    (``QuestaoConferenciaSimplesSerializer``). Usado no endpoint
    ``busca-questoes-cronograma``.
    """

    questoes_primarias = QuestaoConferenciaSimplesSerializer(many=True)
    questoes_secundarias = QuestaoConferenciaSimplesSerializer(many=True)

    class Meta:
        model = QuestoesPorProduto
        fields = (
            "uuid",
            "questoes_primarias",
            "questoes_secundarias",
        )


class QuestaoFichaRecebimentoSerializer(serializers.ModelSerializer):
    """Serializer da resposta a uma questão na ficha de recebimento."""

    class Meta:
        model = QuestaoFichaRecebimento
        exclude = ("id",)


class FichaDeRecebimentoSerializer(serializers.ModelSerializer):
    """Serializer de listagem da ficha de recebimento.

    Expõe dados resumidos da ficha: número do cronograma, nome do produto,
    fornecedor, pregão/chamada pública, data de recebimento, status (texto)
    e indicador de programa ``LEVE_LEITE``.
    """

    numero_cronograma = serializers.SerializerMethodField()
    nome_produto = serializers.SerializerMethodField()
    fornecedor = serializers.SerializerMethodField()
    pregao_chamada_publica = serializers.SerializerMethodField()
    data_recebimento = serializers.SerializerMethodField()
    status = serializers.CharField(source="get_status_display")
    programa_leve_leite = serializers.SerializerMethodField()

    def get_numero_cronograma(self, obj):
        try:
            return obj.etapa.cronograma.numero
        except AttributeError:
            None

    def get_nome_produto(self, obj):
        try:
            return obj.etapa.cronograma.ficha_tecnica.produto.nome
        except AttributeError:
            None

    def get_fornecedor(self, obj):
        try:
            return obj.etapa.cronograma.empresa.nome_fantasia
        except AttributeError:
            None

    def get_pregao_chamada_publica(self, obj):
        try:
            return obj.etapa.cronograma.contrato.pregao_chamada_publica
        except AttributeError:
            None

    def get_data_recebimento(self, obj):
        try:
            return obj.data_entrega.strftime(FORMATO_DATA_BRASILEIRO)
        except AttributeError:
            None

    def get_programa_leve_leite(self, obj):
        try:
            return obj.etapa.cronograma.ficha_tecnica.programa == "LEVE_LEITE"
        except AttributeError:
            return False

    class Meta:
        model = FichaDeRecebimento
        fields = (
            "uuid",
            "numero_cronograma",
            "nome_produto",
            "fornecedor",
            "pregao_chamada_publica",
            "data_recebimento",
            "status",
            "programa_leve_leite",
        )


class VeiculoFichaDeRecebimentoSerializer(serializers.ModelSerializer):
    """Serializer do veículo da ficha de recebimento.

    Expõe todos os campos do veículo, exceto ``id`` e
    ``ficha_recebimento``.
    """

    class Meta:
        model = VeiculoFichaDeRecebimento
        exclude = ("id", "ficha_recebimento")


class QuestaoFichaRecebimentoDetailSerializer(serializers.ModelSerializer):
    """Serializer de detalhe da resposta a uma questão na ficha.

    Inclui a questão de conferência serializada (``QuestaoConferenciaSimplesSerializer``).
    """

    questao_conferencia = QuestaoConferenciaSimplesSerializer(read_only=True)

    class Meta:
        model = QuestaoFichaRecebimento
        exclude = ("id", "ficha_recebimento")


class OcorrenciaFichaRecebimentoSerializer(serializers.ModelSerializer):
    """Serializer da ocorrência da ficha de recebimento.

    Expõe todos os campos da ocorrência, exceto ``id`` e
    ``ficha_recebimento``.
    """

    class Meta:
        model = OcorrenciaFichaRecebimento
        exclude = ("id", "ficha_recebimento")


class ArquivoFichaRecebimentoSerializer(serializers.ModelSerializer):
    """Serializer do arquivo da ficha de recebimento.

    Expõe ``nome`` e a URL completa do arquivo (prefixo da variável de
    ambiente ``URL_ANEXO``).
    """

    nome = serializers.CharField()
    arquivo = serializers.SerializerMethodField()

    def get_arquivo(self, instance):
        env = environ.Env()
        api_url = env.str("URL_ANEXO", default="http://localhost:8000")
        return f"{api_url}{instance.arquivo.url}"

    class Meta:
        model = ArquivoFichaRecebimento
        exclude = ("id", "ficha_recebimento", "uuid")


class DadosCronogramaSerializer(serializers.Serializer):
    """Serializer com os dados do cronograma para a ficha de recebimento.

    Deriva do ``etapa.cronograma`` os dados exibidos no detalhe da ficha:
    uuid, número, embalagens, pesos líquidos e sistema de vedação da ficha
    técnica.
    """

    uuid = serializers.CharField(source="cronograma.uuid")
    numero = serializers.CharField(source="cronograma.numero")
    embalagem_primaria = serializers.CharField(
        source="cronograma.ficha_tecnica.embalagem_primaria"
    )
    embalagem_secundaria = serializers.CharField(
        source="cronograma.ficha_tecnica.embalagem_secundaria"
    )
    peso_liquido_embalagem_primaria = serializers.FloatField(
        source="cronograma.ficha_tecnica.peso_liquido_embalagem_primaria"
    )
    peso_liquido_embalagem_secundaria = serializers.FloatField(
        source="cronograma.ficha_tecnica.peso_liquido_embalagem_secundaria"
    )
    sistema_vedacao_embalagem_secundaria = serializers.CharField(
        source="cronograma.ficha_tecnica.sistema_vedacao_embalagem_secundaria"
    )

    def to_representation(self, instance):
        """Retorna ``None`` quando a etapa não está mais vinculada a um cronograma."""
        if instance is None or instance.cronograma is None:
            return None
        return super().to_representation(instance)


class ReposicaoCronogramaFichaRecebimentoSerializer(serializers.ModelSerializer):
    """Serializer do tipo de reposição de cronograma.

    Expõe todos os campos do tipo de reposição, exceto ``id``.
    """

    class Meta:
        model = ReposicaoCronogramaFichaRecebimento
        exclude = ("id",)


class FichaDeRecebimentoDetalharSerializer(serializers.ModelSerializer):
    """Serializer de detalhe da ficha de recebimento.

    Expõe todos os dados da ficha: dados do cronograma, etapa, documentos
    de recebimento (com quantidade recebida), conformidades e divergências,
    veículos, questões respondidas, ocorrências, arquivos, observações e
    reposição de cronograma.
    """

    data_recebimento = serializers.SerializerMethodField()
    status = serializers.CharField(source="get_status_display")
    etapa = EtapasDoCronogramaFichaDeRecebimentoSerializer(read_only=True)
    dados_cronograma = DadosCronogramaSerializer(source="etapa", read_only=True)
    documentos_recebimento = serializers.SerializerMethodField()
    veiculos = VeiculoFichaDeRecebimentoSerializer(many=True, read_only=True)
    questoes = QuestaoFichaRecebimentoDetailSerializer(
        source="questaoficharecebimento_set", many=True, read_only=True
    )
    ocorrencias = OcorrenciaFichaRecebimentoSerializer(many=True, read_only=True)
    arquivos = ArquivoFichaRecebimentoSerializer(many=True, read_only=True)
    reposicao_cronograma = ReposicaoCronogramaFichaRecebimentoSerializer(read_only=True)

    def get_data_recebimento(self, obj):
        try:
            return (
                obj.data_entrega.strftime(FORMATO_DATA_BRASILEIRO)
                if obj.data_entrega
                else None
            )
        except AttributeError:
            return None

    def get_documentos_recebimento(self, obj):
        documentos = obj.documentos_recebimento.all()
        serializer = DocRecebimentoFichaDeRecebimentoSerializer(
            documentos, many=True, context={"ficha_recebimento": obj}
        )
        return serializer.data

    def to_internal_value(self, data):
        peso_fields = [
            "numero_paletes",
            "peso_embalagem_primaria_1",
            "peso_embalagem_primaria_2",
            "peso_embalagem_primaria_3",
            "peso_embalagem_primaria_4",
        ]

        for field in peso_fields:
            if field in data and isinstance(data[field], str):
                data[field] = data[field].replacereplace(".", "").replace(",", ".")

        return super().to_internal_value(data)

    class Meta:
        model = FichaDeRecebimento
        fields = (
            "uuid",
            "dados_cronograma",
            "data_recebimento",
            "status",
            "etapa",
            "data_entrega",
            "documentos_recebimento",
            "lote_fabricante_de_acordo",
            "lote_fabricante_divergencia",
            "data_fabricacao_de_acordo",
            "data_fabricacao_divergencia",
            "data_validade_de_acordo",
            "data_validade_divergencia",
            "numero_lote_armazenagem",
            "numero_paletes",
            "peso_embalagem_primaria_1",
            "peso_embalagem_primaria_2",
            "peso_embalagem_primaria_3",
            "peso_embalagem_primaria_4",
            "sistema_vedacao_embalagem_secundaria",
            "observacao",
            "observacoes_conferencia",
            "veiculos",
            "questoes",
            "houve_ocorrencia",
            "ocorrencias",
            "arquivos",
            "alterado_em",
            "reposicao_cronograma",
        )
