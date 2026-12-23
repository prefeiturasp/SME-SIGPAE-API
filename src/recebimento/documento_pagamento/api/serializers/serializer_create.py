from django.db import transaction
from rest_framework import serializers

from src.dados_comuns.fluxo_status import CronogramaSemanalWorkflow
from src.pre_recebimento.cronograma_entrega.models import (
    Cronograma,
    EtapasDoCronograma,
)
from src.pre_recebimento.cronograma_semanal.models import CronogramaSemanal
from src.recebimento.documento_pagamento.api.helpers import (
    EXTENSOES_NOTA_FISCAL,
    EXTENSOES_OUTROS_DOCUMENTOS,
    cria_notas_fiscais,
    cria_tipos_de_documentos_pagamento,
    validar_arquivo_base64,
)
from src.recebimento.documento_pagamento.models import (
    DocumentoDePagamento,
    TipoDeDocumentoDePagamento,
)


def obter_tipo_cronograma(cronograma) -> str:
    """Identifica se o cronograma utiliza Etapa-Parte ('A') ou Cronograma Semanal ('P')."""
    numero = (cronograma.numero or "").strip().upper()
    if numero.endswith("A"):
        return "A"
    if numero.endswith("P"):
        return "P"
    return "P" if cronograma.ponto_a_ponto else "A"


class NotaFiscalDocumentoDePagamentoCreateSerializer(serializers.Serializer):
    """Serializer de validação de uma nota fiscal no cadastro de pagamento."""

    numero = serializers.CharField(max_length=100, required=True, allow_blank=False)
    arquivo = serializers.CharField(required=True, allow_blank=False)
    nome_arquivo = serializers.CharField(
        max_length=255, required=True, allow_blank=False
    )

    def validate_numero(self, value):
        """Remove espaços excedentes e impede número composto apenas por espaços."""
        numero_limpo = value.strip()
        if not numero_limpo:
            raise serializers.ValidationError("Nº da Nota Fiscal é obrigatório.")
        return numero_limpo

    def validate(self, attrs):
        """Valida que o anexo da nota fiscal é um PDF válido de até 10 MB."""
        validar_arquivo_base64(
            arquivo_base64=attrs.get("arquivo"),
            nome_arquivo=attrs.get("nome_arquivo"),
            extensoes_permitidas=EXTENSOES_NOTA_FISCAL,
        )
        return attrs


class TipoDeDocumentoDePagamentoCreateSerializer(serializers.ModelSerializer):
    """Serializer de validação de um tipo de documento complementar e seus anexos."""

    tipo_documento = serializers.ChoiceField(
        choices=TipoDeDocumentoDePagamento.TIPO_DOC_CHOICES,
        required=True,
        allow_blank=False,
    )
    arquivos_do_tipo_de_documento = serializers.ListField(
        child=serializers.DictField(),
        write_only=True,
        required=True,
        allow_empty=False,
    )
    descricao_documento = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        """Valida descrição obrigatória para Outros e regras dos arquivos anexados."""
        tipo = attrs.get("tipo_documento")
        descricao = (attrs.get("descricao_documento") or "").strip()

        if tipo == TipoDeDocumentoDePagamento.TIPO_DOC_OUTROS and not descricao:
            raise serializers.ValidationError(
                {
                    "descricao_documento": [
                        "O campo Descrição dos Documentos é obrigatório quando o tipo é Outros."
                    ]
                }
            )

        attrs["descricao_documento"] = (
            descricao if tipo == TipoDeDocumentoDePagamento.TIPO_DOC_OUTROS else ""
        )
        self._validar_arquivos(attrs.get("arquivos_do_tipo_de_documento", []))
        return attrs

    def _validar_arquivos(self, arquivos):
        """Valida cada anexo do tipo de documento complementar."""
        for arq in arquivos:
            validar_arquivo_base64(
                arquivo_base64=arq.get("arquivo"),
                nome_arquivo=arq.get("nome"),
                extensoes_permitidas=EXTENSOES_OUTROS_DOCUMENTOS,
            )

    class Meta:
        model = TipoDeDocumentoDePagamento
        fields = (
            "tipo_documento",
            "descricao_documento",
            "arquivos_do_tipo_de_documento",
        )


class DocumentoDePagamentoCreateSerializer(serializers.ModelSerializer):
    """Serializer principal de criação de Documento de Pagamento pelo fornecedor."""

    cronograma = serializers.UUIDField(required=True)
    etapa_cronograma = serializers.UUIDField(required=False, allow_null=True)
    cronograma_semanal = serializers.UUIDField(required=False, allow_null=True)
    notas_fiscais = NotaFiscalDocumentoDePagamentoCreateSerializer(
        many=True, required=True, allow_empty=False
    )
    tipos_de_documentos = TipoDeDocumentoDePagamentoCreateSerializer(
        many=True, required=True, allow_empty=False
    )

    def validate_cronograma(self, value):
        """Valida a existência do cronograma e o vínculo com a empresa do fornecedor."""
        cronograma = Cronograma.objects.filter(uuid=value).first()
        if not cronograma:
            raise serializers.ValidationError("Cronograma não existe.")

        request = self.context.get("request")
        if request and request.user.eh_fornecedor:
            empresa_usuario = request.user.vinculo_atual.instituicao
            if cronograma.empresa_id != empresa_usuario.id:
                raise serializers.ValidationError(
                    "Cronograma não pertence à empresa do usuário autenticado."
                )
        return cronograma

    def validate_notas_fiscais(self, value):
        """Valida que não há números de Nota Fiscal duplicados no mesmo cadastro."""
        numeros_vistos = set()
        for nota in value:
            numero = nota["numero"].strip()
            if numero in numeros_vistos:
                raise serializers.ValidationError(
                    f"O número da Nota Fiscal '{numero}' está duplicado no cadastro."
                )
            numeros_vistos.add(numero)
        return value

    def validate_tipos_de_documentos(self, value):
        """Valida que cada tipo de documento complementar aparece no máximo uma vez."""
        tipos_vistos = set()
        for doc in value:
            tipo = doc["tipo_documento"]
            if tipo in tipos_vistos:
                raise serializers.ValidationError(
                    f"O tipo de documento '{tipo}' foi informado mais de uma vez."
                )
            tipos_vistos.add(tipo)
        return value

    def _validar_etapa_para_cronograma_a(self, cronograma, etapa_uuid, semanal_uuid):
        """Valida obrigatoriedade da etapa/parte para cronogramas terminados em A."""
        if semanal_uuid:
            raise serializers.ValidationError(
                {
                    "cronograma_semanal": [
                        "Cronograma semanal não se aplica a cronogramas terminados em A."
                    ]
                }
            )
        if not etapa_uuid:
            raise serializers.ValidationError(
                {"etapa_cronograma": ["Nº da Etapa - Parte é obrigatório."]}
            )
        etapa = EtapasDoCronograma.objects.filter(
            uuid=etapa_uuid, cronograma=cronograma
        ).first()
        if not etapa:
            raise serializers.ValidationError(
                {
                    "etapa_cronograma": [
                        "Etapa informada não pertence ao cronograma selecionado."
                    ]
                }
            )
        return etapa

    def _validar_semanal_para_cronograma_p(self, cronograma, etapa_uuid, semanal_uuid):
        """Valida obrigatoriedade do cronograma semanal para cronogramas terminados em P."""
        if etapa_uuid:
            raise serializers.ValidationError(
                {
                    "etapa_cronograma": [
                        "Etapa - Parte não se aplica a cronogramas terminados em P."
                    ]
                }
            )
        if not semanal_uuid:
            raise serializers.ValidationError(
                {"cronograma_semanal": ["Nº do Cronograma Semanal é obrigatório."]}
            )
        cronograma_semanal = (
            CronogramaSemanal.objects.filter(
                uuid=semanal_uuid, cronograma_mensal=cronograma
            )
            .exclude(status=CronogramaSemanalWorkflow.RASCUNHO)
            .first()
        )
        if not cronograma_semanal:
            raise serializers.ValidationError(
                {
                    "cronograma_semanal": [
                        "Cronograma semanal informado não pertence ao cronograma selecionado."
                    ]
                }
            )
        return cronograma_semanal

    def validate(self, attrs):
        """Valida o campo dependente exigido conforme a terminação do cronograma."""
        cronograma = attrs["cronograma"]
        etapa_uuid = attrs.get("etapa_cronograma")
        semanal_uuid = attrs.get("cronograma_semanal")

        if obter_tipo_cronograma(cronograma) == "A":
            attrs["etapa_cronograma"] = self._validar_etapa_para_cronograma_a(
                cronograma, etapa_uuid, semanal_uuid
            )
            attrs["cronograma_semanal"] = None
        else:
            attrs["cronograma_semanal"] = self._validar_semanal_para_cronograma_p(
                cronograma, etapa_uuid, semanal_uuid
            )
            attrs["etapa_cronograma"] = None

        return attrs

    @transaction.atomic
    def create(self, validated_data):
        """Cria o documento de pagamento, suas notas fiscais e demais documentos."""
        notas_fiscais = validated_data.pop("notas_fiscais", [])
        tipos_de_documentos = validated_data.pop("tipos_de_documentos", [])

        documento_pagamento = DocumentoDePagamento.objects.create(**validated_data)
        cria_notas_fiscais(notas_fiscais, documento_pagamento)
        cria_tipos_de_documentos_pagamento(tipos_de_documentos, documento_pagamento)

        return documento_pagamento

    class Meta:
        model = DocumentoDePagamento
        fields = (
            "uuid",
            "cronograma",
            "etapa_cronograma",
            "cronograma_semanal",
            "notas_fiscais",
            "tipos_de_documentos",
        )
        read_only_fields = ("uuid",)
