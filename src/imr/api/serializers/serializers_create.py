import copy
import datetime
from uuid import UUID

import environ
from rest_framework import serializers

from src.cardapio.base.models import TipoAlimentacao
from src.core.models import Escola
from src.dados_comuns.constants import (
    FORMATO_DATA_BRASILEIRO,
    StringsValidationErrors,
)
from src.dados_comuns.utils import convert_base64_to_contentfile
from src.imr.models import (
    AnexosFormularioBase,
    Equipamento,
    FormularioDiretor,
    FormularioOcorrenciasBase,
    FormularioSupervisao,
    Insumo,
    Mobiliario,
    NotificacoesAssinadasFormularioBase,
    OcorrenciaNaoSeAplica,
    ParametrizacaoOcorrencia,
    PeriodoVisita,
    ReparoEAdaptacao,
    RespostaCampoNumerico,
    RespostaCampoTextoLongo,
    RespostaCampoTextoSimples,
    RespostaDatas,
    RespostaEquipamento,
    RespostaInsumo,
    RespostaMobiliario,
    RespostaReparoEAdaptacao,
    RespostaSimNao,
    RespostaTipoAlimentacao,
    RespostaUtensilioCozinha,
    RespostaUtensilioMesa,
    TipoOcorrencia,
    UtensilioCozinha,
    UtensilioMesa,
)
from src.imr.services.validacao_quantidades import (
    identificar_campos_quantidades,
    validar_soma_quantidades,
)
from src.medicao_inicial.models import SolicitacaoMedicaoInicial


class OcorrenciaNaoSeAplicaCreateSerializer(serializers.ModelSerializer):
    tipo_ocorrencia = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=TipoOcorrencia.objects.all(),
    )
    formulario_base = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=FormularioOcorrenciasBase.objects.all(),
    )

    class Meta:
        model = OcorrenciaNaoSeAplica
        exclude = ("id",)


class RespostaDatasCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = RespostaDatas
        exclude = ("id",)


class RespostaCampoTextoLongoCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = RespostaCampoTextoLongo
        exclude = ("id",)


class RespostaCampoTextoSimplesCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = RespostaCampoTextoSimples
        exclude = ("id",)


class RespostaCampoNumericoCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = RespostaCampoNumerico
        exclude = ("id",)


class RespostaSimNaoCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = RespostaSimNao
        exclude = ("id",)


class RespostaTipoAlimentacaoCreateSerializer(serializers.ModelSerializer):
    resposta = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=TipoAlimentacao.objects.all(),
    )

    class Meta:
        model = RespostaTipoAlimentacao
        exclude = ("id",)


class RespostaEquipamentoCreateSerializer(serializers.ModelSerializer):
    resposta = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=Equipamento.objects.all(),
    )

    class Meta:
        model = RespostaEquipamento
        exclude = ("id",)


class RespostaInsumoCreateSerializer(serializers.ModelSerializer):
    resposta = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=Insumo.objects.all(),
    )

    class Meta:
        model = RespostaInsumo
        exclude = ("id",)


class RespostaMobiliarioCreateSerializer(serializers.ModelSerializer):
    resposta = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=Mobiliario.objects.all(),
    )

    class Meta:
        model = RespostaMobiliario
        exclude = ("id",)


class RespostaReparoEAdaptacaoCreateSerializer(serializers.ModelSerializer):
    resposta = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=ReparoEAdaptacao.objects.all(),
    )

    class Meta:
        model = RespostaReparoEAdaptacao
        exclude = ("id",)


class RespostaUtensilioCozinhaCreateSerializer(serializers.ModelSerializer):
    resposta = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=UtensilioCozinha.objects.all(),
    )

    class Meta:
        model = RespostaUtensilioCozinha
        exclude = ("id",)


class RespostaUtensilioMesaCreateSerializer(serializers.ModelSerializer):
    resposta = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=UtensilioMesa.objects.all(),
    )

    class Meta:
        model = RespostaUtensilioMesa
        exclude = ("id",)


class FormularioSupervisaoOcorrenciaUtilSerializer(serializers.ModelSerializer):
    ocorrencias_nao_se_aplica = serializers.ListField(required=False, allow_null=True)
    ocorrencias = serializers.ListField(required=False, allow_null=True)
    ocorrencias_sim = serializers.ListField(required=False, allow_null=True)

    class Meta:
        model = FormularioSupervisao
        exclude = ("id",)

    def get_serializer_class_by_name(self, name):
        serializer_class = globals().get(name)
        if serializer_class is None:
            raise ValueError(f"Nenhum serializer encontrado com o nome '{name}'")
        return serializer_class

    def agrupar_respostas_quantidades(self, respostas):
        respostas_por_tipo = {}
        for resposta in respostas:
            if not isinstance(resposta, dict):
                continue
            try:
                uuid_campo = UUID(str(resposta.get("parametrizacao")))
            except (ValueError, TypeError):
                continue
            respostas_por_tipo.setdefault(uuid_campo, []).append(resposta)

        return respostas_por_tipo

    def obter_erros_quantidades(self, respostas_por_tipo, maior_frequencia):
        tipos = TipoOcorrencia.objects.filter(
            parametrizacoes__uuid__in=respostas_por_tipo
        ).distinct()
        erros = []

        for tipo_ocorrencia in tipos:
            campos = identificar_campos_quantidades(tipo_ocorrencia)
            if campos is None:
                continue

            respostas_tipo = [
                resposta
                for campo in campos
                for resposta in respostas_por_tipo.get(UUID(campo), [])
            ]
            erros.extend(
                validar_soma_quantidades(
                    tipo_ocorrencia, respostas_tipo, maior_frequencia
                )
            )

        return erros

    def validar_quantidades(self, attrs):
        if environ.Env()("DJANGO_ENV", default="production") == "production":
            return

        maior_frequencia = attrs.get(
            "maior_frequencia_no_periodo",
            getattr(self.instance, "maior_frequencia_no_periodo", None),
        )
        if maior_frequencia is None:
            return

        respostas_por_tipo = self.agrupar_respostas_quantidades(
            attrs.get("ocorrencias") or []
        )
        erros = self.obter_erros_quantidades(respostas_por_tipo, maior_frequencia)
        if erros:
            raise serializers.ValidationError({"quantidades": erros})

    def _reset_ocorrencias_sim(self, ocorrencias_data):
        """Apaga todas as respostas e ocorrências não se aplica,
        caso o tipo de ocorrência tenha mudado de NAO => SIM ou  NAO_SE_APLICA => SIM"""
        for tipo_ocorrencia_UUID in ocorrencias_data:
            try:
                tipo_ocorrencia = TipoOcorrencia.objects.get(uuid=tipo_ocorrencia_UUID)
            except TipoOcorrencia.DoesNotExist:
                raise serializers.ValidationError(
                    {
                        "detail": f"TipoOcorrencia com o UUID {tipo_ocorrencia_UUID} não foi encontrada"
                    }
                )

            tipo_ocorrencia.apagar_respostas()
            tipo_ocorrencia.apagar_ocorrencias_nao_se_aplica()

    def _save_ocorrencias_nao_se_aplica(self, ocorrencias_data, form_base):
        for ocorrencia_data in ocorrencias_data:
            ocorrencia_data["formulario_base"] = str(form_base.uuid)
            uuid = ocorrencia_data.get("uuid", None)

            if uuid:
                instance = OcorrenciaNaoSeAplica.objects.get(uuid=uuid)
                instance.tipo_ocorrencia.apagar_respostas()
                serializer = OcorrenciaNaoSeAplicaCreateSerializer(
                    instance, data=ocorrencia_data
                )
            else:
                serializer = OcorrenciaNaoSeAplicaCreateSerializer(data=ocorrencia_data)

            if serializer.is_valid():
                serializer.save()
            else:
                raise serializers.ValidationError(
                    {"ocorrencias_nao_se_aplica": serializer.errors}
                )

    def _delete_ocorrencias(self, ocorrencias_data):
        for ocorrencia_data in ocorrencias_data:
            parametrizacao_uuid = ocorrencia_data["parametrizacao"]
            resposta_uuid = ocorrencia_data.get("uuid", None)

            try:
                parametrizacao = ParametrizacaoOcorrencia.objects.get(
                    uuid=parametrizacao_uuid
                )
            except ParametrizacaoOcorrencia.DoesNotExist:
                raise serializers.ValidationError(
                    {
                        "detail": f"ParametrizacaoOcorrencia com o UUID {parametrizacao_uuid} não foi encontrada"
                    }
                )

            response_model = parametrizacao.tipo_pergunta.get_model_tipo_resposta()

            try:
                resposta = response_model.objects.get(uuid=resposta_uuid)
                resposta.delete()
            except response_model.DoesNotExist:
                raise serializers.ValidationError(
                    {
                        "detail": f"{response_model.__name__} com o UUID {resposta_uuid} não foi encontrada"
                    }
                )

    def _apagar_respostas_nao_enviadas(self, ocorrencias_data, form_base):
        respostas = form_base.buscar_respostas()
        respostas_payload_uuid = []
        for ocorrencia_data in ocorrencias_data:
            if "uuid" in ocorrencia_data:
                respostas_payload_uuid.append(ocorrencia_data["uuid"])

        for resposta in respostas:
            if str(resposta.uuid) not in respostas_payload_uuid:
                resposta.delete()

    def _save_ocorrencias(self, ocorrencias_data, form_base):
        self._apagar_respostas_nao_enviadas(ocorrencias_data, form_base)

        for ocorrencia_data in ocorrencias_data:
            ocorrencia_data["formulario_base"] = form_base.pk
            parametrizacao_UUID = ocorrencia_data["parametrizacao"]
            resposta_UUID = ocorrencia_data.get("uuid", None)

            try:
                parametrizacao = ParametrizacaoOcorrencia.objects.get(
                    uuid=parametrizacao_UUID
                )
            except ParametrizacaoOcorrencia.DoesNotExist:
                raise serializers.ValidationError(
                    {
                        "detail": f"ParametrizacaoOcorrencia com o UUID {parametrizacao_UUID} não foi encontrada"
                    }
                )

            ocorrencia_data["parametrizacao"] = parametrizacao.pk

            response_model = parametrizacao.tipo_pergunta.get_model_tipo_resposta()

            response_serializer = self.get_serializer_class_by_name(
                f"{response_model.__name__}CreateSerializer"
            )

            if resposta_UUID:
                resposta = response_model.objects.get(uuid=resposta_UUID)
                ocorrencia_data["grupo"] = resposta.grupo
                serializer = response_serializer(resposta, data=ocorrencia_data)
            else:
                serializer = response_serializer(data=ocorrencia_data)

            if serializer.is_valid():
                serializer.save()
                parametrizacao.tipo_ocorrencia.apagar_ocorrencias_nao_se_aplica()

            else:
                raise serializers.ValidationError(
                    {"parametrizacao": parametrizacao.uuid, "error": serializer.errors}
                )

    def _create_anexos(self, form_base, anexos):
        for anexo in anexos:
            contentfile = convert_base64_to_contentfile(anexo.get("arquivo"))
            AnexosFormularioBase.objects.create(
                formulario_base=form_base,
                anexo=contentfile,
                nome=anexo.get("nome"),
            )

    def _create_notificacoes(self, form_base, notificacoes):
        for notificacao in notificacoes:
            contentfile = convert_base64_to_contentfile(notificacao.get("arquivo"))
            NotificacoesAssinadasFormularioBase.objects.create(
                formulario_base=form_base,
                notificacao_assinada=contentfile,
                nome=notificacao.get("nome"),
            )


class FormularioSupervisaoRascunhoCreateSerializer(
    FormularioSupervisaoOcorrenciaUtilSerializer
):
    status = serializers.BooleanField(read_only=True)
    data = serializers.DateField(required=False, allow_null=True)
    escola = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=Escola.objects.all(),
    )
    periodo_visita = serializers.SlugRelatedField(
        slug_field="uuid",
        required=False,
        allow_null=True,
        queryset=PeriodoVisita.objects.all(),
    )
    nome_nutricionista_empresa = serializers.CharField(required=False, allow_null=True)
    acompanhou_visita = serializers.BooleanField(required=False)
    formulario_base = serializers.SlugRelatedField(
        slug_field="uuid",
        required=False,
        allow_null=True,
        queryset=FormularioOcorrenciasBase.objects.all(),
    )
    anexos = serializers.JSONField(required=False, allow_null=True)
    notificacoes_assinadas = serializers.JSONField(required=False, allow_null=True)

    def validate(self, attrs):
        if "data" not in attrs:
            raise serializers.ValidationError(
                {"data": [StringsValidationErrors.CAMPO_OBRIGATORIO_EXCLAMACAO.value]}
            )

        self.validar_quantidades(attrs)

        return attrs

    def create(self, validated_data):
        usuario = self.context["request"].user
        data_visita = validated_data.pop("data", None)
        ocorrencias_nao_se_aplica = validated_data.pop("ocorrencias_nao_se_aplica", [])
        ocorrencias = validated_data.pop("ocorrencias", [])
        anexos = validated_data.pop("anexos", [])
        notificacoes_assinadas = validated_data.pop("notificacoes_assinadas", [])

        form_base = FormularioOcorrenciasBase.objects.create(
            usuario=usuario, data=data_visita
        )

        form_supervisao = FormularioSupervisao.objects.create(
            formulario_base=form_base, **validated_data
        )

        self._save_ocorrencias_nao_se_aplica(ocorrencias_nao_se_aplica, form_base)

        self._save_ocorrencias(ocorrencias, form_base)

        self._create_anexos(form_base, anexos)

        self._create_notificacoes(form_base, notificacoes_assinadas)

        return form_supervisao

    def update(self, instance, validated_data):
        data_visita = validated_data.pop("data", None)
        ocorrencias_nao_se_aplica = validated_data.pop("ocorrencias_nao_se_aplica", [])
        ocorrencias_sim = validated_data.pop("ocorrencias_sim", [])
        ocorrencias = validated_data.pop("ocorrencias", [])
        anexos = validated_data.pop("anexos", [])
        notificacoes_assinadas = validated_data.pop("notificacoes_assinadas", [])

        instance.formulario_base.data = data_visita
        instance.formulario_base.save()

        self._reset_ocorrencias_sim(ocorrencias_sim)

        self._save_ocorrencias_nao_se_aplica(
            ocorrencias_nao_se_aplica, instance.formulario_base
        )

        self._save_ocorrencias(ocorrencias, instance.formulario_base)

        instance.formulario_base.anexos.all().delete()
        self._create_anexos(instance.formulario_base, anexos)

        instance.formulario_base.notificacoes_assinadas.all().delete()
        self._create_notificacoes(instance.formulario_base, notificacoes_assinadas)

        return super(FormularioSupervisaoRascunhoCreateSerializer, self).update(
            instance, validated_data
        )

    class Meta:
        model = FormularioSupervisao
        exclude = ("id",)


class FormularioSupervisaoCreateSerializer(
    FormularioSupervisaoOcorrenciaUtilSerializer
):
    status = serializers.BooleanField(read_only=True)
    data = serializers.DateField(required=False, allow_null=True)
    escola = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=Escola.objects.all(),
    )
    periodo_visita = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        queryset=PeriodoVisita.objects.all(),
    )
    nome_nutricionista_empresa = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )
    acompanhou_visita = serializers.BooleanField(required=True)
    formulario_base = serializers.SlugRelatedField(
        slug_field="uuid",
        required=False,
        allow_null=True,
        queryset=FormularioOcorrenciasBase.objects.all(),
    )
    anexos = serializers.JSONField(required=False, allow_null=True)

    def validate(self, attrs):
        if "data" not in attrs:
            raise serializers.ValidationError(
                {"data": [StringsValidationErrors.CAMPO_OBRIGATORIO_EXCLAMACAO.value]}
            )

        if attrs["acompanhou_visita"] is True and (
            "nome_nutricionista_empresa" not in attrs
            or attrs["nome_nutricionista_empresa"] == ""
        ):
            raise serializers.ValidationError(
                {"nome_nutricionista_empresa": ["Este campo não pode ficar em branco!"]}
            )

        self.validar_quantidades(attrs)

        return attrs

    def create(self, validated_data):
        usuario = self.context["request"].user
        data_visita = validated_data.pop("data", None)
        ocorrencias_nao_se_aplica = validated_data.pop("ocorrencias_nao_se_aplica", [])
        ocorrencias = validated_data.pop("ocorrencias", [])
        anexos = validated_data.pop("anexos", [])

        form_base = FormularioOcorrenciasBase.objects.create(
            usuario=usuario, data=data_visita
        )

        instance = FormularioSupervisao.objects.create(
            formulario_base=form_base, **validated_data
        )

        self._save_ocorrencias_nao_se_aplica(ocorrencias_nao_se_aplica, form_base)

        self._save_ocorrencias(ocorrencias, form_base)

        self._create_anexos(form_base, anexos)

        instance.inicia_fluxo(usuario=usuario)

        return instance

    def update(self, instance, validated_data):
        usuario = self.context["request"].user
        data_visita = validated_data.pop("data", None)
        ocorrencias_sim = validated_data.pop("ocorrencias_sim", [])
        ocorrencias_nao_se_aplica = validated_data.pop("ocorrencias_nao_se_aplica", [])
        ocorrencias = validated_data.pop("ocorrencias", [])
        anexos = validated_data.pop("anexos", [])

        instance.formulario_base.data = data_visita
        instance.formulario_base.save()

        self._reset_ocorrencias_sim(ocorrencias_sim)

        self._save_ocorrencias_nao_se_aplica(
            ocorrencias_nao_se_aplica, instance.formulario_base
        )

        self._save_ocorrencias(ocorrencias, instance.formulario_base)

        instance.formulario_base.anexos.all().delete()

        self._create_anexos(instance.formulario_base, anexos)

        instance.inicia_fluxo(usuario=usuario)

        return super(FormularioSupervisaoCreateSerializer, self).update(
            instance, validated_data
        )

    class Meta:
        model = FormularioSupervisao
        exclude = ("id",)


def _obter_serializer_class_por_nome(name):
    serializer_class = globals().get(name)
    if serializer_class is None:
        raise ValueError(f"Nenhum serializer encontrado com o nome '{name}'")
    return serializer_class


def salvar_respostas_ocorrencia(ocorrencias_data, form_base):
    for ocorrencia_data in ocorrencias_data:
        ocorrencia_data_ = copy.deepcopy(ocorrencia_data)
        ocorrencia_data_["formulario_base"] = form_base.pk
        parametrizacao_uuid = ocorrencia_data_["parametrizacao"]

        try:
            parametrizacao = ParametrizacaoOcorrencia.objects.get(
                uuid=parametrizacao_uuid
            )
        except ParametrizacaoOcorrencia.DoesNotExist:
            raise serializers.ValidationError(
                {
                    "detail": f"ParametrizacaoOcorrencia com o UUID {parametrizacao_uuid} não foi encontrada"
                }
            )

        ocorrencia_data_["parametrizacao"] = parametrizacao.pk

        response_model_class_name = (
            parametrizacao.tipo_pergunta.get_model_tipo_resposta().__name__
        )
        response_serializer = _obter_serializer_class_por_nome(
            f"{response_model_class_name}CreateSerializer"
        )

        serializer = response_serializer(data=ocorrencia_data_)
        if serializer.is_valid():
            serializer.save()
        else:
            raise serializers.ValidationError(
                {"parametrizacao": parametrizacao.uuid, "error": serializer.errors}
            )


class FormularioDiretorCreateSerializer(serializers.ModelSerializer):
    data = serializers.DateField(required=True, allow_null=True)
    solicitacao_medicao_inicial = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=SolicitacaoMedicaoInicial.objects.all(),
    )
    formulario_base = serializers.SlugRelatedField(
        slug_field="uuid",
        required=False,
        allow_null=True,
        queryset=FormularioOcorrenciasBase.objects.all(),
    )
    ocorrencias = serializers.ListField(required=True, allow_null=True)

    def validate(self, attrs):
        if "data" not in attrs:
            raise serializers.ValidationError(
                {"data": [StringsValidationErrors.CAMPO_OBRIGATORIO_EXCLAMACAO.value]}
            )

        return attrs

    def create(self, validated_data):
        usuario = self.context["request"].user
        solicitacao_medicao_inicial = validated_data.pop("solicitacao_medicao_inicial")
        ocorrencias = validated_data.pop("ocorrencias", [])

        form_base = FormularioOcorrenciasBase.objects.create(
            usuario=usuario, data=validated_data.get("data")
        )
        form_diretor = FormularioDiretor.objects.create(
            formulario_base=form_base,
            solicitacao_medicao_inicial=solicitacao_medicao_inicial,
        )
        self._create_ocorrencias(ocorrencias, form_base)

        if ocorrencias:
            self._marcar_solicitacao_com_ocorrencias(solicitacao_medicao_inicial)

        return form_diretor

    def _marcar_solicitacao_com_ocorrencias(self, solicitacao_medicao_inicial):
        if solicitacao_medicao_inicial.com_ocorrencias:
            return

        solicitacao_medicao_inicial.com_ocorrencias = True
        solicitacao_medicao_inicial.save(update_fields=["com_ocorrencias"])

    def get_serializer_class_by_name(self, name):
        return _obter_serializer_class_por_nome(name)

    def _create_ocorrencias(self, ocorrencias_data, form_base):
        salvar_respostas_ocorrencia(ocorrencias_data, form_base)

    class Meta:
        model = FormularioDiretor
        exclude = ("id",)


class AtualizacaoOcorrenciaDiretorSerializer(serializers.Serializer):
    tipo_ocorrencia = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        queryset=TipoOcorrencia.objects.all(),
    )
    grupo = serializers.IntegerField(min_value=1)
    data = serializers.DateField(input_formats=[FORMATO_DATA_BRASILEIRO])
    ocorrencias = serializers.ListField(required=True, allow_empty=False)

    def validate(self, attrs):
        formulario = self.context["formulario"]
        data = attrs["data"]

        self._valida_data_no_periodo_da_medicao(
            data, formulario.solicitacao_medicao_inicial
        )
        self._valida_data_duplicada(data, formulario, attrs["tipo_ocorrencia"])
        self._valida_parametrizacoes(
            attrs["ocorrencias"], attrs["tipo_ocorrencia"], attrs["grupo"]
        )

        return attrs

    def _valida_data_no_periodo_da_medicao(self, data, solicitacao):
        competencia = (int(solicitacao.mes), int(solicitacao.ano))

        if (data.month, data.year) != competencia:
            raise serializers.ValidationError(
                {
                    "data": [
                        StringsValidationErrors.DATA_FORA_DA_COMPETENCIA_DA_MEDICAO.value
                    ]
                }
            )

        if data >= datetime.date.today():
            raise serializers.ValidationError(
                {"data": [StringsValidationErrors.DATA_DE_OCORRENCIA_FUTURA.value]}
            )

    def _valida_data_duplicada(self, data, formulario, tipo_ocorrencia):
        outros_formularios = (
            FormularioDiretor.objects.filter(
                solicitacao_medicao_inicial__escola=formulario.solicitacao_medicao_inicial.escola,
                formulario_base__data=data,
            )
            .exclude(pk=formulario.pk)
            .select_related("formulario_base")
        )

        for outro_formulario in outros_formularios:
            respostas = outro_formulario.formulario_base.buscar_respostas()
            if any(
                resposta.parametrizacao.tipo_ocorrencia_id == tipo_ocorrencia.pk
                for resposta in respostas
            ):
                raise serializers.ValidationError(
                    {
                        "data": [
                            StringsValidationErrors.DATA_DE_OCORRENCIA_DUPLICADA.value
                        ]
                    }
                )

    def _valida_parametrizacoes(self, ocorrencias, tipo_ocorrencia, grupo):
        parametrizacoes = {
            str(parametrizacao.uuid)
            for parametrizacao in ParametrizacaoOcorrencia.objects.filter(
                tipo_ocorrencia=tipo_ocorrencia
            )
        }

        for ocorrencia in ocorrencias:
            parametrizacao = str(ocorrencia.get("parametrizacao", ""))

            if parametrizacao not in parametrizacoes:
                raise serializers.ValidationError(
                    {
                        "ocorrencias": [
                            f"A parametrização {parametrizacao} não pertence ao tipo de ocorrência informado"
                        ]
                    }
                )

            if ocorrencia.get("grupo", grupo) != grupo:
                raise serializers.ValidationError(
                    {
                        "ocorrencias": [
                            "Todas as respostas devem pertencer ao grupo informado"
                        ]
                    }
                )

    def update(self, instance, validated_data):
        form_base = instance.formulario_base
        tipo_ocorrencia = validated_data["tipo_ocorrencia"]
        grupo = validated_data["grupo"]

        if form_base.data != validated_data["data"]:
            form_base.data = validated_data["data"]
            form_base.save(update_fields=["data", "alterado_em"])

        for resposta in form_base.buscar_respostas():
            if (
                resposta.parametrizacao.tipo_ocorrencia_id == tipo_ocorrencia.pk
                and resposta.grupo == grupo
            ):
                resposta.delete()

        OcorrenciaNaoSeAplica.objects.filter(
            formulario_base=form_base,
            tipo_ocorrencia=tipo_ocorrencia,
            grupo=grupo,
        ).delete()

        salvar_respostas_ocorrencia(validated_data["ocorrencias"], form_base)

        return instance


class FormularioDiretorManyCreateSerializer(serializers.Serializer):
    datas = serializers.ListField(required=True, allow_null=True)
    solicitacao_medicao_inicial = serializers.SlugRelatedField(
        slug_field="uuid",
        required=True,
        allow_null=True,
        queryset=SolicitacaoMedicaoInicial.objects.all(),
    )
    tipo_ocorrencia = serializers.SlugRelatedField(
        slug_field="uuid",
        required=False,
        allow_null=True,
        queryset=TipoOcorrencia.objects.all(),
    )
    ocorrencias = serializers.ListField(required=True, allow_null=True)

    def validate(self, attrs):
        solicitacao_medicao_inicial = attrs.get("solicitacao_medicao_inicial")
        datas = attrs.get("datas") or []

        if solicitacao_medicao_inicial:
            competencia = (
                int(solicitacao_medicao_inicial.mes),
                int(solicitacao_medicao_inicial.ano),
            )
            tipos_ocorrencia = self._get_tipos_ocorrencia(
                attrs.get("ocorrencias") or [],
                attrs.get("tipo_ocorrencia"),
            )

            for data in datas:
                data_formatada = self._parse_data(data)
                self._valida_data_no_periodo_da_medicao(data_formatada, competencia)
                self._valida_data_duplicada(
                    solicitacao_medicao_inicial.escola,
                    data_formatada,
                    tipos_ocorrencia,
                )

        return attrs

    def _parse_data(self, data):
        try:
            return datetime.datetime.strptime(data, FORMATO_DATA_BRASILEIRO)
        except (TypeError, ValueError):
            raise serializers.ValidationError(
                {"datas": [StringsValidationErrors.DATA_EM_FORMATO_INVALIDO.value]}
            )

    def _valida_data_no_periodo_da_medicao(self, data_formatada, competencia):
        if (data_formatada.month, data_formatada.year) != competencia:
            raise serializers.ValidationError(
                {
                    "datas": [
                        StringsValidationErrors.DATA_FORA_DA_COMPETENCIA_DA_MEDICAO.value
                    ]
                }
            )

        if data_formatada.date() >= datetime.date.today():
            raise serializers.ValidationError(
                {"datas": [StringsValidationErrors.DATA_DE_OCORRENCIA_FUTURA.value]}
            )

    def _get_tipos_ocorrencia(self, ocorrencias, tipo_ocorrencia=None):
        tipos_ocorrencia = set()
        if tipo_ocorrencia:
            tipos_ocorrencia.add(tipo_ocorrencia.pk)

        parametrizacoes_uuids = [
            ocorrencia["parametrizacao"]
            for ocorrencia in ocorrencias
            if isinstance(ocorrencia, dict) and ocorrencia.get("parametrizacao")
        ]
        if parametrizacoes_uuids:
            tipos_ocorrencia.update(
                ParametrizacaoOcorrencia.objects.filter(
                    uuid__in=parametrizacoes_uuids
                ).values_list("tipo_ocorrencia_id", flat=True)
            )

        return tipos_ocorrencia

    def _valida_data_duplicada(self, escola, data_formatada, tipos_ocorrencia):
        if not tipos_ocorrencia:
            return

        formularios = FormularioDiretor.objects.filter(
            solicitacao_medicao_inicial__escola=escola,
            formulario_base__data=data_formatada.date(),
        ).select_related("formulario_base")

        for formulario in formularios:
            respostas = formulario.formulario_base.buscar_respostas()
            if any(
                resposta.parametrizacao.tipo_ocorrencia_id in tipos_ocorrencia
                for resposta in respostas
            ):
                raise serializers.ValidationError(
                    {
                        "datas": [
                            StringsValidationErrors.DATA_DE_OCORRENCIA_DUPLICADA.value
                        ]
                    }
                )

    def create(self, validated_data):
        datas = validated_data.pop("datas")
        solicitacao_medicao_inicial = validated_data["solicitacao_medicao_inicial"]
        ocorrencias = validated_data["ocorrencias"]
        ultimo_form_diretor = None

        for data in datas:
            data_formatada = datetime.datetime.strptime(data, FORMATO_DATA_BRASILEIRO)
            validated_data_ = self._formata_dados_formulario(
                data_formatada, solicitacao_medicao_inicial, ocorrencias
            )
            serializer = FormularioDiretorCreateSerializer(context=self.context)
            ultimo_form_diretor = serializer.create(validated_data_)

        return ultimo_form_diretor

    def _formata_dados_formulario(self, data, solicitacao_medicao_inicial, ocorrencias):
        return {
            "data": data,
            "solicitacao_medicao_inicial": solicitacao_medicao_inicial,
            "ocorrencias": ocorrencias,
        }
