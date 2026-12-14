import datetime

from django.db.models import Q
from rest_framework import serializers

from src.cardapio.base.api.serializers import (
    HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolarSerializer,
)
from src.cardapio.base.api.validators import (
    hora_inicio_nao_pode_ser_maior_que_hora_final,
)
from src.cardapio.base.models import (
    HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
    TipoAlimentacao,
    VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar,
    HistoricoHorarioAlimentacao,
)
from src.core.models import PeriodoEscolar
from src.medicao_inicial.models import (
    AlimentacaoLancamentoEspecial,
    PermissaoLancamentoEspecial,
)


class AlimentacaoEspecialHorarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlimentacaoLancamentoEspecial
        fields = ("uuid", "nome", "name")


class HorarioAlimentacaoSerializer(
    HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolarSerializer
):
    alimentacao_lancamento_especial = AlimentacaoEspecialHorarioSerializer()

    class Meta(HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolarSerializer.Meta):
        fields = (
            *HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolarSerializer.Meta.fields,
            "alimentacao_lancamento_especial",
        )


class SalvarHorarioAlimentacaoSerializer(serializers.ModelSerializer):
    periodo_escolar = serializers.SlugRelatedField(
        slug_field="uuid", queryset=PeriodoEscolar.objects.all()
    )
    tipo_alimentacao = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=TipoAlimentacao.objects.all(),
        required=False,
        allow_null=True,
    )
    alimentacao_lancamento_especial = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=AlimentacaoLancamentoEspecial.objects.filter(ativo=True),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar
        fields = (
            "periodo_escolar",
            "tipo_alimentacao",
            "alimentacao_lancamento_especial",
            "hora_inicial",
            "hora_final",
        )

    def validate(self, dados):
        hora_inicio_nao_pode_ser_maior_que_hora_final(
            dados["hora_inicial"], dados["hora_final"]
        )
        tipo_alimentacao = dados.get("tipo_alimentacao")
        alimentacao_especial = dados.get("alimentacao_lancamento_especial")
        if bool(tipo_alimentacao) == bool(alimentacao_especial):
            raise serializers.ValidationError(
                "Informe uma alimentação comum ou especial, exclusivamente."
            )
        escola = self.context["escola"]
        periodo = dados["periodo_escolar"]
        if alimentacao_especial:
            self.validar_alimentacao_especial(escola, periodo, alimentacao_especial)
        elif not VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.filter(
            ativo=True,
            tipo_unidade_escolar=escola.tipo_unidade,
            periodo_escolar=periodo,
            tipos_alimentacao=tipo_alimentacao,
        ).exists():
            raise serializers.ValidationError(
                "Alimentação não cadastrada para o tipo de unidade e período."
            )
        return dados

    def validar_alimentacao_especial(self, escola, periodo, alimentacao):
        if escola.tipo_unidade.iniciais != "EMEF" or alimentacao.name not in (
            "2_refeicao_1_oferta",
            "2_sobremesa_1_oferta",
        ):
            raise serializers.ValidationError(
                "Alimentação especial não disponível para esta unidade."
            )
        hoje = datetime.date.today()
        permissoes = PermissaoLancamentoEspecial.objects.filter(
            escola=escola,
            periodo_escolar=periodo,
            alimentacoes_lancamento_especial=alimentacao,
        ).filter(
            Q(data_inicial__isnull=True) | Q(data_inicial__lte=hoje),
            Q(data_final__isnull=True) | Q(data_final__gte=hoje),
        )
        if not permissoes.exists():
            raise serializers.ValidationError(
                "A escola não possui permissão vigente para esta alimentação no período."
            )


class HistoricoHorarioAlimentacaoSerializer(serializers.ModelSerializer):
    tipo_acao_descricao = serializers.CharField(
        source="get_tipo_acao_display",
        read_only=True,
    )
    data_acao = serializers.DateTimeField(
        format="%d/%m/%Y %H:%M",
        read_only=True,
    )

    class Meta:
        model = HistoricoHorarioAlimentacao
        fields = (
            "uuid",
            "tipo_acao",
            "tipo_acao_descricao",
            "nome_escola",
            "nome_responsavel",
            "perfil_responsavel",
            "registro_funcional_responsavel",
            "data_acao",
        )
        read_only_fields = fields
