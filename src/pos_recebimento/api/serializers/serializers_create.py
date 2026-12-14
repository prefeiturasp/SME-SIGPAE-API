import re
from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from src.dados_comuns.constants import DEZ_MB, DILOG_QUALIDADE
from src.dados_comuns.utils import convert_base64_to_contentfile, size
from src.perfil.models import Usuario
from src.pre_recebimento.base.models import UnidadeMedida
from src.pre_recebimento.cronograma_entrega.models import Cronograma
from src.terceirizada.models import Contrato, Terceirizada

from ...models import (
    AnexoOcorrenciaMemorando,
    LoteOcorrenciaMemorando,
    MemorandoOcorrencia,
    OcorrenciaMemorando,
    TermoRecebimentoProvisorio,
)
from ...regras_memorando_ocorrencia import (
    CATEGORIAS_SEM_LOTE,
    MOTIVOS_POR_CATEGORIA_E_TIPO,
    MOTIVOS_QUE_EXIGEM_DESCRICAO,
    QUANTIDADE_MINIMA_RETIRADA_KG,
    TIPOS_POR_CATEGORIA,
    TIPOS_QUE_EXIGEM_QUANTIDADE_MINIMA,
)
from ..services import TermoRecebimentoProvisorioService

EXTENSOES_ANEXO_MEMORANDO = ("pdf", "png", "jpg", "jpeg")


class CronogramaTermoRecebimentoProvisorioCreateSerializer(serializers.Serializer):
    """Item de cronograma do Termo de Recebimento Provisório.

    Cada cronograma possui sua própria quantidade total recebida.
    """

    cronograma = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=Cronograma.objects.all(),
        error_messages={"does_not_exist": "Cronograma não encontrado."},
    )
    quantidade_total_recebida = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
    )


class TermoRecebimentoProvisorioCreateSerializer(serializers.ModelSerializer):
    """Serializador de criação do Termo de Recebimento Provisório.

    Recebe os uuids de empresa, contrato, cronogramas (cada um com sua
    quantidade recebida) e fiscais, além do valor do contrato — único por
    termo —, e valida as regras de negócio:

    - todos os campos obrigatórios;
    - empresa com ao menos uma ficha de recebimento "Assinado CODAE";
    - contrato vinculado à empresa selecionada;
    - cronogramas vinculados ao contrato/empresa selecionados;
    - fiscais com perfil DILOG_QUALIDADE;
    - valor do contrato e quantidade total recebida maiores que zero.
    """

    empresa = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=Terceirizada.objects.all(),
        error_messages={"does_not_exist": "Empresa não encontrada."},
    )
    contrato = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=Contrato.objects.all(),
        error_messages={"does_not_exist": "Contrato não encontrado."},
    )
    valor_contrato = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
    )
    cronogramas = CronogramaTermoRecebimentoProvisorioCreateSerializer(
        many=True,
        allow_empty=False,
    )
    fiscal_1 = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=Usuario.objects.all(),
        error_messages={"does_not_exist": "Fiscal 1 não encontrado."},
    )
    fiscal_2 = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=Usuario.objects.all(),
        error_messages={"does_not_exist": "Fiscal 2 não encontrado."},
    )
    fiscal_3 = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=Usuario.objects.all(),
        error_messages={"does_not_exist": "Fiscal 3 não encontrado."},
    )

    class Meta:
        model = TermoRecebimentoProvisorio
        fields = (
            "empresa",
            "contrato",
            "cronogramas",
            "fiscal_1",
            "fiscal_2",
            "fiscal_3",
            "valor_contrato",
            "texto_termo",
        )

    def _valida_empresa_com_ficha_assinada(self, empresa):
        """Empresa deve possuir ao menos uma ficha de recebimento
        'Assinado CODAE' (FichaDeRecebimentoWorkflow.ASSINADA)."""
        if not TermoRecebimentoProvisorioService.empresa_tem_ficha_assinada(empresa):
            raise serializers.ValidationError(
                "A empresa deve possuir ao menos uma ficha de recebimento "
                "assinada pela CODAE."
            )

    def _valida_contrato_da_empresa(self, empresa, contrato):
        """O contrato informado deve pertencer à empresa selecionada."""
        if contrato.terceirizada_id != empresa.id:
            raise serializers.ValidationError(
                "O contrato informado não pertence à empresa selecionada."
            )

    def _valida_cronogramas(self, empresa, contrato, cronogramas):
        """Cronogramas não podem se repetir no payload e devem pertencer
        ao contrato e à empresa selecionados."""
        uuids_informados = []
        for item in cronogramas:
            cronograma = item["cronograma"]
            if cronograma.uuid in uuids_informados:
                raise serializers.ValidationError(
                    f"O cronograma {cronograma.numero} foi informado mais de "
                    "uma vez."
                )
            uuids_informados.append(cronograma.uuid)
            if cronograma.contrato_id != contrato.id:
                raise serializers.ValidationError(
                    f"O cronograma {cronograma.numero} não pertence ao "
                    "contrato selecionado."
                )
            if cronograma.empresa_id != empresa.id:
                raise serializers.ValidationError(
                    f"O cronograma {cronograma.numero} não pertence à "
                    "empresa selecionada."
                )

    def _valida_fiscais(self, fiscais):
        """Cada fiscal deve possuir vínculo ativo com o perfil
        DILOG_QUALIDADE."""
        for campo, fiscal in fiscais:
            if not fiscal.vinculos.filter(
                perfil__nome=DILOG_QUALIDADE, ativo=True
            ).exists():
                raise serializers.ValidationError(
                    {campo: "O usuário informado não possui o perfil DILOG_QUALIDADE."}
                )

    def validate(self, attrs):
        empresa = attrs.get("empresa")
        contrato = attrs.get("contrato")
        cronogramas = attrs.get("cronogramas")

        self._valida_empresa_com_ficha_assinada(empresa)
        self._valida_contrato_da_empresa(empresa, contrato)
        self._valida_cronogramas(empresa, contrato, cronogramas)
        self._valida_fiscais(
            [
                ("fiscal_1", attrs.get("fiscal_1")),
                ("fiscal_2", attrs.get("fiscal_2")),
                ("fiscal_3", attrs.get("fiscal_3")),
            ]
        )

        errors = {}
        valor_contrato = attrs.get("valor_contrato")
        if valor_contrato is not None and valor_contrato <= 0:
            errors["valor_contrato"] = "O valor do contrato deve ser maior que zero."
        for index, item in enumerate(cronogramas):
            if (
                item["quantidade_total_recebida"] is not None
                and item["quantidade_total_recebida"] <= 0
            ):
                errors[f"cronogramas[{index}].quantidade_total_recebida"] = (
                    "A quantidade total recebida deve ser maior que zero."
                )
        if errors:
            raise serializers.ValidationError(errors)

        return attrs

    def validate_texto_termo(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("O texto do termo é obrigatório.")
        texto_limpo = re.sub(r"<[^>]*>", "", value).strip()
        if not texto_limpo:
            raise serializers.ValidationError(
                "O texto do termo é obrigatório e deve conter conteúdo."
            )
        return value


class LoteOcorrenciaMemorandoCreateSerializer(serializers.ModelSerializer):
    """Lote informado no cadastro de uma Ocorrência do Memorando."""

    quantidade_problema_devolucao = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
        min_value=0,
    )

    class Meta:
        model = LoteOcorrenciaMemorando
        fields = (
            "lote",
            "marca",
            "data_fabricacao",
            "data_validade",
            "quantidade_problema_devolucao",
        )
        extra_kwargs = {
            "lote": {"required": False, "allow_blank": True, "default": ""},
            "marca": {"required": False, "allow_blank": True, "default": ""},
            "data_fabricacao": {"required": False, "allow_null": True, "default": None},
            "data_validade": {"required": False, "allow_null": True, "default": None},
        }


class AnexoOcorrenciaMemorandoCreateSerializer(serializers.Serializer):
    """Anexo da Ocorrência do Memorando (base64 + nome)."""

    nome = serializers.CharField(max_length=200)
    arquivo = serializers.CharField()

    def validate_nome(self, nome):
        extensao = nome.rsplit(".", 1)[-1].lower() if "." in nome else ""
        if extensao not in EXTENSOES_ANEXO_MEMORANDO:
            raise serializers.ValidationError(
                "Extensão inválida. Use PDF, PNG, JPG ou JPEG."
            )
        return nome

    def validate(self, attrs):
        if size(attrs["arquivo"]) > DEZ_MB:
            raise serializers.ValidationError(
                {"arquivo": "O tamanho máximo de um arquivo é 10MB."}
            )
        return attrs


class OcorrenciaMemorandoCreateSerializer(serializers.ModelSerializer):
    """Serializador de criação de um Produto/Ocorrência do Memorando."""

    unidade_medida = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=UnidadeMedida.objects.all(),
    )
    lotes = LoteOcorrenciaMemorandoCreateSerializer(
        many=True,
        allow_empty=False,
    )
    anexos = AnexoOcorrenciaMemorandoCreateSerializer(
        many=True,
        allow_empty=False,
    )

    class Meta:
        model = OcorrenciaMemorando
        fields = (
            "categoria",
            "produto",
            "tipo_ocorrencia",
            "motivo",
            "descricao_detalhada",
            "unidade_medida",
            "lotes",
            "anexos",
        )

    def _validar_tipo_e_motivo(self, categoria, tipo, motivo, descricao):
        tipos_validos = TIPOS_POR_CATEGORIA.get(categoria, ())
        if tipo not in tipos_validos:
            raise serializers.ValidationError(
                {
                    "tipo_ocorrencia": (
                        "Tipo de ocorrência inválido para esta categoria."
                    )
                }
            )

        motivos_validos = MOTIVOS_POR_CATEGORIA_E_TIPO.get((categoria, tipo), ())
        if motivo not in motivos_validos:
            raise serializers.ValidationError(
                {
                    "motivo": (
                        "Motivo inválido para a combinação de categoria e "
                        "tipo de ocorrência."
                    )
                }
            )

        if motivo in MOTIVOS_QUE_EXIGEM_DESCRICAO and not descricao:
            raise serializers.ValidationError(
                {
                    "descricao_detalhada": (
                        "Obrigatório descrever o motivo quando a opção "
                        "exige especificação."
                    )
                }
            )

    def _validar_lotes_sem_lote(self, lotes):
        """Valida categoria FLV (item único apenas com quantidade)."""
        if len(lotes) != 1:
            raise serializers.ValidationError(
                {
                    "lotes": (
                        "Para a categoria FLV deve ser informado apenas um "
                        "item de quantidade."
                    )
                }
            )
        return [
            {
                "lote": "",
                "marca": "",
                "data_fabricacao": None,
                "data_validade": None,
                "quantidade_problema_devolucao": lotes[0][
                    "quantidade_problema_devolucao"
                ],
            }
        ]

    def _validar_campos_obrigatorios_lote(self, lote):
        erros = {}
        for campo in ("lote", "marca"):
            if not (lote.get(campo) or "").strip():
                erros[campo] = ["Este campo é obrigatório."]
        for campo in ("data_fabricacao", "data_validade"):
            if not lote.get(campo):
                erros[campo] = ["Este campo é obrigatório."]
        return erros

    def _validar_lotes_com_dados(self, lotes):
        """Valida campos obrigatórios e impede lotes duplicados na ocorrência."""
        erros_lotes = [self._validar_campos_obrigatorios_lote(lote) for lote in lotes]
        if any(erros_lotes):
            raise serializers.ValidationError({"lotes": erros_lotes})

        vistos = set()
        for lote in lotes:
            chave = (
                lote["lote"].strip(),
                lote["marca"].strip(),
                lote["data_fabricacao"],
                lote["data_validade"],
            )
            if chave in vistos:
                raise serializers.ValidationError(
                    {
                        "lotes": [
                            "Não é permitido cadastrar lotes duplicados no "
                            "mesmo produto/ocorrência."
                        ]
                    }
                )
            vistos.add(chave)

    def _validar_quantidade_minima(self, tipo, unidade, lotes):
        if (
            tipo in TIPOS_QUE_EXIGEM_QUANTIDADE_MINIMA
            and unidade
            and unidade.abreviacao.lower() == "kg"
        ):
            total = sum(
                (lote["quantidade_problema_devolucao"] for lote in lotes),
                start=Decimal("0"),
            )
            if total < QUANTIDADE_MINIMA_RETIRADA_KG:
                raise serializers.ValidationError(
                    {
                        "quantidade_problema_devolucao": (
                            f"Quantidade total mínima para retirada é de "
                            f"{QUANTIDADE_MINIMA_RETIRADA_KG:g} kg."
                        )
                    }
                )

    def validate(self, attrs):
        categoria = attrs["categoria"]
        tipo = attrs["tipo_ocorrencia"]
        motivo = attrs["motivo"]
        descricao = (attrs.get("descricao_detalhada") or "").strip()

        self._validar_tipo_e_motivo(categoria, tipo, motivo, descricao)

        if categoria in CATEGORIAS_SEM_LOTE:
            attrs["lotes"] = self._validar_lotes_sem_lote(attrs["lotes"])
        else:
            self._validar_lotes_com_dados(attrs["lotes"])

        self._validar_quantidade_minima(
            tipo, attrs.get("unidade_medida"), attrs["lotes"]
        )
        return attrs


class MemorandoOcorrenciaCreateSerializer(serializers.ModelSerializer):
    """Serializador de criação do Memorando de Ocorrência.

    A escola é derivada do vínculo do usuário autenticado e as ocorrências
    e seus respectivos lotes são persistidos na ordem em que foram informados.
    """

    ocorrencias = OcorrenciaMemorandoCreateSerializer(
        many=True,
        allow_empty=False,
    )

    class Meta:
        model = MemorandoOcorrencia
        fields = ("ocorrencias",)

    def _criar_ocorrencia(self, memorando, ordem, ocorrencia_data):
        lotes = ocorrencia_data.pop("lotes")
        anexos = ocorrencia_data.pop("anexos")
        ocorrencia = OcorrenciaMemorando.objects.create(
            memorando=memorando,
            ordem=ordem,
            **ocorrencia_data,
        )
        LoteOcorrenciaMemorando.objects.bulk_create(
            [
                LoteOcorrenciaMemorando(
                    ocorrencia=ocorrencia,
                    ordem=ordem_lote,
                    **lote,
                )
                for ordem_lote, lote in enumerate(lotes, start=1)
            ]
        )
        for anexo in anexos:
            AnexoOcorrenciaMemorando.objects.create(
                ocorrencia=ocorrencia,
                nome=anexo["nome"],
                arquivo=convert_base64_to_contentfile(anexo["arquivo"]),
            )

    @transaction.atomic
    def create(self, validated_data):
        ocorrencias = validated_data.pop("ocorrencias")
        usuario = self.context["request"].user
        memorando = MemorandoOcorrencia.objects.create(
            escola=usuario.vinculo_atual.instituicao,
            criado_por=usuario,
        )
        for ordem, ocorrencia_data in enumerate(ocorrencias, start=1):
            self._criar_ocorrencia(memorando, ordem, ocorrencia_data)
        return memorando
