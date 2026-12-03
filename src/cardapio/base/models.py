from django.db import models
from django.utils import timezone

from src.dados_comuns.behaviors import (
    Ativavel,
    Nomeavel,
    Posicao,
    TemChaveExterna,
)
from src.dados_comuns.constants import (
    TIPOS_ALIMENTACAO,
    StringsCaminhoModelos,
)


class TipoAlimentacao(Nomeavel, TemChaveExterna, Posicao):
    """Representa um tipo de alimentação que pode compor o cardápio escolar.

    Os registros deste modelo são reutilizados em vínculos com período escolar,
    configurações de horário por unidade educacional e solicitações que
    dependem do tipo de alimentação servido.

    Tipos cadastrados:
        - Desjejum
        - Colação
        - Almoço
        - Refeição
        - Sobremesa
        - Lanche
        - Lanche 4h
        - Lanche Emergencial

    Tipos de alimentação de CEI:
        - Desjejum
        - Colação
        - Almoço
        - Refeição da Tarde

    Tipos de alimentação de EMEF/EMEI/CIEJA, etc:
        - Refeição
        - Sobremesa
        - Lanche
        - Lanche 4h
        - Lanche Emergencial
    """

    LANCHE_EMERGENCIAL = TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
    LANCHE_4H = TIPOS_ALIMENTACAO.LANCHE_4H.value

    @property
    def substituicoes_periodo_escolar(self):
        return self.substituicoes_periodo_escolar

    def __str__(self):
        return self.nome

    class Meta:
        verbose_name = "Tipo de alimentação"
        verbose_name_plural = "Tipos de alimentação"
        ordering = ["posicao"]


class HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar(TemChaveExterna):
    """Define a faixa de horário de um tipo de alimentação em uma escola.

    O cadastro relaciona uma escola, um período escolar e um tipo de
    alimentação a uma janela de atendimento. Os vínculos opcionais preservam a
    compatibilidade com registros legados e permitem configurações parciais.
    """

    hora_inicial = models.TimeField(auto_now=False, auto_now_add=False)
    hora_final = models.TimeField(auto_now=False, auto_now_add=False)
    escola = models.ForeignKey(
        StringsCaminhoModelos.MODEL_ESCOLA.value,
        blank=True,
        null=True,
        on_delete=models.DO_NOTHING,
    )
    tipo_alimentacao = models.ForeignKey(
        StringsCaminhoModelos.MODEL_TIPOALIMENTACAO.value,
        blank=True,
        null=True,
        on_delete=models.DO_NOTHING,
    )
    periodo_escolar = models.ForeignKey(
        StringsCaminhoModelos.MODEL_PERIODOESCOLAR.value,
        blank=True,
        null=True,
        on_delete=models.DO_NOTHING,
    )

    alimentacao_lancamento_especial = models.ForeignKey(
        "medicao_inicial.AlimentacaoLancamentoEspecial",
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )

    def __str__(self):
        alimentacao = self.tipo_alimentacao or self.alimentacao_lancamento_especial
        return f"{alimentacao} DE: {self.hora_inicial} ATE: {self.hora_final}"


class HistoricoHorarioAlimentacao(TemChaveExterna):
    """ Armazena o histórico de alterações nos horários de alimentação das escolas."""
    
    PRIMEIRO_CADASTRO = "PRIMEIRO_CADASTRO"
    ULTIMA_ALTERACAO = "ULTIMA_ALTERACAO"

    TIPOS_ACAO = (
        (PRIMEIRO_CADASTRO, "Primeiro cadastro"),
        (ULTIMA_ALTERACAO, "Última alteração"),
    )

    escola = models.ForeignKey(
        StringsCaminhoModelos.MODEL_ESCOLA.value,
        on_delete=models.PROTECT,
        related_name="historicos_horarios_alimentacao",
    )
    tipo_acao = models.CharField(max_length=20, choices=TIPOS_ACAO)
    usuario = models.ForeignKey(
        StringsCaminhoModelos.MODEL_USUARIO.value,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historicos_horarios_alimentacao",
    )
    nome_responsavel = models.CharField(max_length=150, blank=True)
    perfil_responsavel = models.CharField(max_length=100, blank=True)
    registro_funcional_responsavel = models.CharField(max_length=7, blank=True)
    nome_escola = models.CharField(max_length=255)
    data_acao = models.DateTimeField(
        default=timezone.now,
        null=True,
        blank=True,
    )

    def __str__(self):
        return f"{self.nome_escola} - {self.get_tipo_acao_display()}"

    class Meta:
        verbose_name = "Histórico de horário de alimentação"
        verbose_name_plural = "Históricos de horários de alimentação"
        ordering = ["data_acao", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["escola", "tipo_acao"],
                name="historico_horario_escola_acao_unico",
            ),
        ]


class VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar(
    Ativavel,
    TemChaveExterna,
):
    """Relaciona tipos de alimentação permitidos a um período escolar e tipo de U.E.

    O vínculo funciona como uma regra de negócio do cardápio, definindo quais
    tipos de alimentação podem ser servidos para uma combinação específica de
    tipo de unidade escolar e período escolar.

    Exemplos:
        - Uma CEI no período da MANHA pode servir Desjejum, Colação e Almoço.
        - Uma EMEF no período INTEGRAL pode servir Refeição, Sobremesa, Lanche, Lanche 4h e Lanche Emergencial.
    """

    tipo_unidade_escolar = models.ForeignKey(
        "escola.TipoUnidadeEscolar", null=True, on_delete=models.DO_NOTHING
    )
    periodo_escolar = models.ForeignKey(
        StringsCaminhoModelos.MODEL_PERIODOESCOLAR.value,
        null=True,
        on_delete=models.DO_NOTHING,
    )
    tipos_alimentacao = models.ManyToManyField(
        "TipoAlimentacao", related_name="vinculos", blank=True
    )

    def __str__(self):
        return f"{self.tipo_unidade_escolar.iniciais} - {self.periodo_escolar.nome}"

    class Meta:
        unique_together = [["periodo_escolar", "tipo_unidade_escolar"]]
        verbose_name = "Vínculo tipo alimentação"
        verbose_name_plural = "Vínculos tipo alimentação"


class MotivoDRENaoValida(Nomeavel, TemChaveExterna):
    """Armazena motivos usados pela DRE para não validar uma solicitação no módulo de Gestão de Alimentação.

    Os registros deste modelo são exibidos quando uma solicitação que passa
    pela Diretoria Regional de Educação é invalidada.

    Exemplos:
        - Em desacordo com o contrato
        - Preenchimento incorreto
        - Outro
    """

    def __str__(self):
        return self.nome

    class Meta:
        verbose_name = "Motivo de não validação da DRE"
        verbose_name_plural = "Motivos de não validação da DRE"
