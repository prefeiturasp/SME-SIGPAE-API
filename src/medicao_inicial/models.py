import calendar
import datetime
import unicodedata
import uuid
from calendar import monthcalendar, setfirstweekday

import numpy
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Count, Max, Min, Q
from django.utils.html import format_html

from src.dados_comuns.constants import StringsCaminhoModelos, StringsVerboseNameModels

from ..core.constants import CEI_OU_EMEI, INFANTIL_OU_FUNDAMENTAL
from ..core.models import Escola, PeriodoEscolar, TipoUnidadeEscolar
from ..dados_comuns.behaviors import (
    Ativavel,
    CriadoEm,
    CriadoPor,
    Nomeavel,
    Posicao,
    TemAlteradoEm,
    TemAno,
    TemChaveExterna,
    TemData,
    TemDia,
    TemIdentificadorExternoAmigavel,
    TemLogs,
    TemMes,
    TemSemana,
)
from ..dados_comuns.constants import (
    CRIADO_EM,
    FORMATO_DATA_BRASILEIRO,
)
from ..dados_comuns.fluxo_status import (
    FluxoRelatorioFinanceiroMedicaoInicial,
    FluxoSolicitacaoMedicaoInicial,
    LogSolicitacoesUsuario,
)
from ..perfil.models import Usuario
from ..terceirizada.models import Edital
from .recreio_nas_ferias.models import RecreioNasFerias

MODEL_PERIODO_ESCOLAR = StringsCaminhoModelos.MODEL_PERIODOESCOLAR.value
GRUPO_RECREIO_NAS_FERIAS_CEMEI_CEI = "Recreio nas Férias - de 0 a 3 anos e 11 meses"


class TipoSobremesaDoce(TemChaveExterna, CriadoEm, TemAlteradoEm, Nomeavel, Ativavel):

    def __str__(self):
        return self.nome

    class Meta:
        verbose_name = "Tipo de Sobremesa Doce"
        verbose_name_plural = "Tipos de Sobremesa Doce"


class DiaSobremesaDoce(TemData, TemChaveExterna, CriadoEm, CriadoPor):
    tipo = models.ForeignKey(
        TipoSobremesaDoce, on_delete=models.PROTECT, blank=True, null=True
    )
    tipo_unidade = models.ForeignKey(TipoUnidadeEscolar, on_delete=models.CASCADE)
    edital = models.ForeignKey(Edital, on_delete=models.CASCADE, blank=True, null=True)

    @property
    def tipo_unidades(self):
        return None

    @property
    def cadastros_calendario(self):
        return None

    def __str__(self):
        return f"{self.data.strftime(FORMATO_DATA_BRASILEIRO)} - {self.tipo_unidade.iniciais} - Edital {self.edital}"

    class Meta:
        verbose_name = "Dia de sobremesa doce"
        verbose_name_plural = "Dias de sobremesa doce"
        unique_together = (
            "tipo_unidade",
            "data",
            "edital",
            "tipo",
        )
        ordering = ("data",)


class SolicitacaoMedicaoInicialQuerySet(models.QuerySet):
    MEDICAO_DIVIDIDA = Q(data_inicial__isnull=False) | Q(data_final__isnull=False)

    def divididas(self):
        return self.filter(self.MEDICAO_DIVIDIDA)

    def nao_divididas_ou_da_terceirizada(self, terceirizada):
        return self.filter(~self.MEDICAO_DIVIDIDA | Q(rastro_terceirizada=terceirizada))

    def periodo_de_apontamento(self) -> tuple[datetime.date, datetime.date] | None:
        """Menor início e maior fim de apontamento das medições de um mesmo mês"""
        referencia = self.order_by().values("mes", "ano").first()
        if referencia is None:
            return None
        ano, mes = int(referencia["ano"]), int(referencia["mes"])
        agregado = self.aggregate(
            menor_inicio=Min("data_inicial"),
            maior_fim=Max("data_final"),
            sem_inicio=Count("pk", filter=Q(data_inicial__isnull=True)),
            sem_fim=Count("pk", filter=Q(data_final__isnull=True)),
        )
        inicio = (
            datetime.date(ano, mes, 1)
            if agregado["sem_inicio"]
            else agregado["menor_inicio"]
        )
        fim = (
            datetime.date(ano, mes, calendar.monthrange(ano, mes)[1])
            if agregado["sem_fim"]
            else agregado["maior_fim"]
        )
        return inicio, fim

    def visiveis_para_terceirizada(self, terceirizada):
        return self.filter(
            Q(rastro_terceirizada__isnull=True) | Q(rastro_terceirizada=terceirizada)
        )

    def filtrar_por_terceirizada_responsavel(self, terceirizada):
        """
        Medições divididas por transferência de lote guardam a empresa em
        ``rastro_terceirizada``; as demais usam a empresa atual do lote.
        """
        return self.filter(
            Q(rastro_terceirizada=terceirizada)
            | Q(
                rastro_terceirizada__isnull=True,
                escola__lote__terceirizada=terceirizada,
            )
        )


class SolicitacaoMedicaoInicial(
    TemChaveExterna,
    TemIdentificadorExternoAmigavel,
    CriadoEm,
    CriadoPor,
    TemMes,
    TemAno,
    FluxoSolicitacaoMedicaoInicial,
    TemLogs,
):
    """Solicitação de Medição Inicial."""

    escola = models.ForeignKey(
        StringsCaminhoModelos.MODEL_ESCOLA.value,
        on_delete=models.CASCADE,
        related_name="solicitacoes_medicao_inicial",
    )
    tipos_contagem_alimentacao = models.ManyToManyField(
        "TipoContagemAlimentacao", related_name="solicitacoes_medicao_inicial"
    )
    com_ocorrencias = models.BooleanField(
        StringsVerboseNameModels.COM_OCORRENCIAS.value, default=False
    )
    historico = models.JSONField(blank=True, null=True)
    ue_possui_alunos_periodo_parcial = models.BooleanField(
        StringsVerboseNameModels.POSSUI_ALUNOS_PERIODO_PARCIAL.value, default=False
    )
    logs_salvos = models.BooleanField(
        StringsVerboseNameModels.LOGS_DE_MATRICULADOS_DIETAS_AUTORIZADAS_ETC_FORAM_SALVOS.value,
        default=False,
    )
    dre_ciencia_correcao_data = models.DateTimeField(blank=True, null=True)
    dre_ciencia_correcao_usuario = models.ForeignKey(
        StringsCaminhoModelos.MODEL_USUARIO.value,
        on_delete=models.SET_NULL,
        related_name="solicitacoes_medicao_ciencia_correcao",
        blank=True,
        null=True,
    )
    relatorio_financeiro = models.ForeignKey(
        "RelatorioFinanceiro",
        on_delete=models.SET_NULL,
        related_name="solicitacoes_medicao_inicial",
        blank=True,
        null=True,
    )
    recreio_nas_ferias = models.ForeignKey(
        RecreioNasFerias,
        on_delete=models.PROTECT,
        related_name="solicitacoes_medicao_inicial",
        blank=True,
        null=True,
    )
    descricao_metodo = models.CharField(
        StringsVerboseNameModels.DESCRICAO_DO_METODO_DE_CONTAGEM.value,
        max_length=100,
        blank=True,
        null=True,
    )
    lanche_emergencial_extraordinario = models.BooleanField(
        verbose_name="Lanche Emergencial Extraordinário",
        default=False,
        help_text=(
            "Solicita a correção do apontamento de Lanche Emergencial em datas "
            "excepcionalmente autorizadas pela CODAE."
        ),
    )
    data_inicial = models.DateField(
        "Data inicial do período de apontamento",
        blank=True,
        null=True,
        help_text="Vazio: primeiro dia do mês.",
    )
    data_final = models.DateField(
        "Data final do período de apontamento",
        blank=True,
        null=True,
        help_text="Vazio: último dia do mês.",
    )

    objects = SolicitacaoMedicaoInicialQuerySet.as_manager()

    @property
    def eh_medicao_dividida(self) -> bool:
        return self.data_inicial is not None or self.data_final is not None

    @property
    def terceirizada_responsavel(self):
        if self.rastro_terceirizada_id:
            return self.rastro_terceirizada
        lote = self.escola.lote
        return lote.terceirizada if lote else None

    @property
    def data_inicio_apontamento(self) -> datetime.date:
        return self.data_inicial or datetime.date(int(self.ano), int(self.mes), 1)

    @property
    def data_fim_apontamento(self) -> datetime.date:
        if self.data_final:
            return self.data_final
        ano, mes = int(self.ano), int(self.mes)
        return datetime.date(ano, mes, calendar.monthrange(ano, mes)[1])

    def dia_dentro_do_periodo(self, dia) -> bool:
        """``dia`` é o dia do mês da solicitação (int ou str, ex.: "05")."""
        data = datetime.date(int(self.ano), int(self.mes), int(dia))
        return self.data_inicio_apontamento <= data <= self.data_fim_apontamento

    def salvar_log_transicao(self, status_evento, usuario, **kwargs):
        justificativa = kwargs.get("justificativa", "")
        LogSolicitacoesUsuario.objects.create(
            descricao=str(self),
            status_evento=status_evento,
            solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
            usuario=usuario,
            uuid_original=self.uuid,
            justificativa=justificativa,
        )

    def cria_medicoes_dos_periodos(self) -> None:
        periodos_escolares = self.escola.periodos_escolares(self.ano, int(self.mes))
        if not periodos_escolares:
            return
        grupos_cemei = {
            "MANHA": GrupoMedicao.INFANTIL_MANHA,
            "TARDE": GrupoMedicao.INFANTIL_TARDE,
            "INTEGRAL": GrupoMedicao.INFANTIL_INTEGRAL,
        }
        for periodo_escolar in periodos_escolares:
            if self.escola.eh_cemei:
                if periodo_escolar.nome == "INTEGRAL":
                    Medicao.objects.get_or_create(
                        solicitacao_medicao_inicial=self,
                        periodo_escolar=periodo_escolar,
                    )

                nome_grupo = grupos_cemei.get(periodo_escolar.nome)
                if nome_grupo:
                    grupo = GrupoMedicao.objects.get(nome=nome_grupo)
                    Medicao.objects.get_or_create(
                        solicitacao_medicao_inicial=self,
                        grupo=grupo,
                    )
            else:
                Medicao.objects.get_or_create(
                    solicitacao_medicao_inicial=self,
                    periodo_escolar=periodo_escolar,
                )

    @property
    def tem_lanche_emergencial_diario(self) -> bool:
        """
        Retorna true se escola possui permissão para lançamento de lanche emergencial diário para uma Solicitação de Medição Inicial
        """
        return (
            self.escola.lanches_emergenciais_diarios.filter(
                data_inicial__month__lte=self.mes,
                data_inicial__year__lte=self.ano,
            )
            .filter(
                Q(
                    data_final__month__gte=self.mes,
                    data_final__year__gte=self.ano,
                )
                | Q(data_final__isnull=True)
            )
            .exists()
        )

    @property
    def dias_lanche_emergencial_diario(self) -> list[int]:
        """
        Retorna os dias do mês em que há permissão para lançamento
        de lanche emergencial diário e que são dias letivos no calendário.
        """

        if not self.tem_lanche_emergencial_diario:
            return []

        mes = int(self.mes)
        ano = int(self.ano)

        primeiro_dia_mes = datetime.date(ano, mes, 1)
        ultimo_dia_mes = datetime.date(ano, mes, calendar.monthrange(ano, mes)[1])

        periodos = (
            self.escola.lanches_emergenciais_diarios.filter(
                data_inicial__lte=ultimo_dia_mes
            )
            .filter(Q(data_final__gte=primeiro_dia_mes) | Q(data_final__isnull=True))
            .only("data_inicial", "data_final")
        )

        dias = set()

        for periodo in periodos:
            inicio = max(periodo.data_inicial, primeiro_dia_mes)

            fim = (
                min(periodo.data_final, ultimo_dia_mes)
                if periodo.data_final
                else ultimo_dia_mes
            )

            dias.update(range(inicio.day, fim.day + 1))

        if not dias:
            return []

        # busca calendário escolar do mês
        calendario = {
            d.data.day: d.dia_letivo
            for d in self.escola.calendario.filter(
                data__range=(primeiro_dia_mes, ultimo_dia_mes),
                periodo_escolar__isnull=True,
            ).only("data", "dia_letivo")
        }

        dias_validos = [dia for dia in dias if calendario.get(dia) is True]

        return [f"{dia:02d}" for dia in sorted(dias_validos)]

    @property
    def data_referencia(self):
        return datetime.date(year=int(self.ano), month=int(self.mes), day=1)

    @property
    def escola_cei_com_inclusao_parcial_autorizada(self):
        if not self.escola.eh_cei_data(self.data_referencia):
            return False
        return self.escola.inclusao_alimentacao_inclusaoalimentacaodacei_rastro_escola.filter(
            status="CODAE_AUTORIZADO",
            quantidade_alunos_da_inclusao__periodo_externo__nome="INTEGRAL",
            quantidade_alunos_da_inclusao__periodo__nome__in=["TARDE", "MANHA"],
            dias_motivos_da_inclusao_cei__data__month=self.mes,
            dias_motivos_da_inclusao_cei__data__year=self.ano,
            dias_motivos_da_inclusao_cei__cancelado=False,
        ).exists()

    @property
    def todas_medicoes_e_ocorrencia_aprovados_por_medicao(self):
        ocorrencia_aprovada = True
        if self.tem_ocorrencia:
            ocorrencia_aprovada = (
                self.ocorrencia.status
                == self.ocorrencia.workflow_class.MEDICAO_APROVADA_PELA_CODAE
            )
        todas_medicoes_aprovadas = not self.medicoes.exclude(
            status="MEDICAO_APROVADA_PELA_CODAE"
        ).exists()
        return ocorrencia_aprovada and todas_medicoes_aprovadas

    @property
    def assinatura_ue(self) -> str:
        log_enviado_ue = self.logs.filter(
            status_evento=LogSolicitacoesUsuario.MEDICAO_ENVIADA_PELA_UE
        ).first()
        if not log_enviado_ue:
            return ""
        razao_social = (
            self.rastro_terceirizada.razao_social if self.rastro_terceirizada else ""
        )
        usuario_escola = log_enviado_ue.usuario
        data_enviado_ue = log_enviado_ue.criado_em.strftime("%d/%m/%Y às %H:%M")
        assinatura_escola = f"""Documento conferido e registrado eletronicamente por {usuario_escola.nome},
                                {usuario_escola.cargo}, {usuario_escola.registro_funcional},
                                {self.escola.nome_historico(self.data_referencia)} em {data_enviado_ue}. O registro eletrônico da Medição
                                Inicial é comprovação e ateste do serviço prestado à Unidade Educacional,
                                pela empresa {razao_social}."""
        return assinatura_escola

    @property
    def assinatura_dre(self):
        log_aprovado_dre = self.logs.filter(
            status_evento=LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_DRE
        ).last()
        if not log_aprovado_dre:
            return ""
        usuario_dre = self.dre_ciencia_correcao_usuario or log_aprovado_dre.usuario
        data_aprovado_dre = (
            self.dre_ciencia_correcao_data or log_aprovado_dre.criado_em
        ).strftime("%d/%m/%Y às %H:%M")
        assinatura_dre = f"""Documento conferido e aprovado eletronicamente por {usuario_dre.nome},
                             {usuario_dre.cargo}, {usuario_dre.registro_funcional},
                             {self.rastro_lote.diretoria_regional.nome} em {data_aprovado_dre}."""
        return assinatura_dre

    @property
    def tem_ocorrencia(self):
        return hasattr(self, "ocorrencia")

    @property
    def get_medicao_programas_e_projetos(self):
        try:
            return self.medicoes.get(grupo__nome=GrupoMedicao.PROGRAMAS_E_PROJETOS)
        except Medicao.DoesNotExist:
            return None

    @property
    def get_medicao_etec(self):
        try:
            return self.medicoes.get(grupo__nome="ETEC")
        except Medicao.DoesNotExist:
            return None

    @property
    def sem_lancamentos(self) -> bool:
        """
        Indica se a solicitação possui pelo menos uma medição com o status 'Sem Lançamentos'.
        """
        return self.medicoes.filter(
            status=self.workflow_class.MEDICAO_SEM_LANCAMENTOS
        ).exists()

    @property
    def justificativa_sem_lancamentos(self) -> str | None:
        """
        Retorna a justificativa fornecida pela escola ao enviar uma solicitação de medição inicial sem lançamentos.

        Só é retornada se:
        - a solicitação for sem lançamentos
        """
        if not self.sem_lancamentos:
            return None
        return (
            self.logs.filter(
                status_evento=LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_CODAE
            )
            .last()
            .justificativa
        )

    @property
    def justificativa_codae_correcao_sem_lancamentos(self) -> str | None:
        """
        Retorna a justificativa registrada pela CODAE quando a escola é solicitada
        a corrigir uma solicitação de medição inicial sem lançamentos.

        Só é retornada se:
        - o status atual for 'Medição em aberto para preenchimento pela UE', e
        - houver um log com evento de 'Medição sem lançamentos'.
        """
        if self.status != self.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE:
            return None
        uuids_medicoes = self.medicoes.values_list("uuid", flat=True)
        possui_logs_sem_lancamento = LogSolicitacoesUsuario.objects.filter(
            uuid_original__in=uuids_medicoes,
            status_evento=LogSolicitacoesUsuario.MEDICAO_SEM_LANCAMENTOS,
        ).exists()
        if not possui_logs_sem_lancamento:
            return None
        return (
            self.logs.filter(
                status_evento=LogSolicitacoesUsuario.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
            )
            .last()
            .justificativa
        )

    def get_or_create_medicao_por_periodo_e_ou_grupo(self, periodo_e_ou_grupo: str):
        periodo_e_ou_grupo = self._normaliza_nome_grupo_recreio_nas_ferias_cei(
            periodo_e_ou_grupo
        )
        if GrupoMedicao.objects.filter(nome=periodo_e_ou_grupo).exists():
            medicao_legada = self._normaliza_medicao_legada_recreio_nas_ferias_cei()
            if medicao_legada:
                return medicao_legada
            medicao = self.medicoes.filter(grupo__nome=periodo_e_ou_grupo).first()
            if medicao:
                return medicao
            grupo = GrupoMedicao.objects.filter(nome=periodo_e_ou_grupo).first()
            medicao, created = Medicao.objects.get_or_create(
                solicitacao_medicao_inicial=self, grupo=grupo
            )
            return medicao
        else:
            periodo_escolar = PeriodoEscolar.objects.get(nome=periodo_e_ou_grupo)
            medicao, created = Medicao.objects.get_or_create(
                solicitacao_medicao_inicial=self, periodo_escolar=periodo_escolar
            )
            return medicao

    def get_medicao_por_periodo_e_ou_grupo(self, periodo_e_ou_grupo: str):
        try:
            periodo_e_ou_grupo = self._normaliza_nome_grupo_recreio_nas_ferias_cei(
                periodo_e_ou_grupo
            )
            if GrupoMedicao.objects.filter(nome=periodo_e_ou_grupo).exists():
                medicao_legada = self._normaliza_medicao_legada_recreio_nas_ferias_cei()
                if medicao_legada:
                    return medicao_legada
                medicao = self.medicoes.filter(grupo__nome=periodo_e_ou_grupo).first()
                return medicao
            else:
                periodo_escolar = PeriodoEscolar.objects.get(nome=periodo_e_ou_grupo)
                medicao = Medicao.objects.get(
                    solicitacao_medicao_inicial=self, periodo_escolar=periodo_escolar
                )
            return medicao
        except Medicao.DoesNotExist:
            return None

    def _eh_grupo_legado_recreio_nas_ferias_cei(self, nome_grupo: str) -> bool:
        """Verifica se o grupo informado usa a regra de compatibilizacao de CEI.

        Para escolas CEI na data de referencia da solicitacao, tanto o nome
        padrao quanto a nomenclatura legada do grupo de Recreio nas Ferias sao
        tratados como equivalentes.

        Args:
            nome_grupo: Nome do grupo de medicao a ser avaliado.

        Returns:
            True quando a escola e CEI na data de referencia e o grupo informado
            corresponde a uma das nomenclaturas aceitas para Recreio nas Ferias.
            Caso contrario, False.
        """
        return self.escola.eh_cei_data(self.data_referencia) and nome_grupo in [
            GrupoMedicao.RECREIO_NAS_FERIAS,
            GRUPO_RECREIO_NAS_FERIAS_CEMEI_CEI,
        ]

    def _normaliza_nome_grupo_recreio_nas_ferias_cei(self, nome_grupo: str) -> str:
        """Converte o nome legado do grupo para a nomenclatura padrao.

        Quando o grupo informado se enquadra na regra de compatibilizacao para
        CEI, a funcao sempre retorna o nome padrao de Recreio nas Ferias.

        Args:
            nome_grupo: Nome do grupo de medicao recebido pela operacao.

        Returns:
            O nome padrao do grupo de Recreio nas Ferias quando houver
            compatibilizacao para CEI. Nos demais casos, retorna o valor
            original sem alteracoes.
        """
        if self._eh_grupo_legado_recreio_nas_ferias_cei(nome_grupo):
            return GrupoMedicao.RECREIO_NAS_FERIAS
        return nome_grupo

    def _normaliza_medicao_legada_recreio_nas_ferias_cei(self):
        """Migra a medicao legada de CEI para o grupo padrao.

        A rotina busca uma medicao da solicitacao atual vinculada ao grupo
        legado de Recreio nas Ferias para CEI e, quando encontrada, atualiza o
        relacionamento para o grupo padrao.

        Returns:
            A medicao atualizada para o grupo padrao quando a normalizacao e
            realizada. Retorna None quando a solicitacao nao se enquadra na
            regra, quando os grupos nao existem ou quando nao ha medicao legada
            para migrar.
        """
        if not self._eh_grupo_legado_recreio_nas_ferias_cei(
            GRUPO_RECREIO_NAS_FERIAS_CEMEI_CEI
        ):
            return None

        grupo_padrao = (
            GrupoMedicao.objects.filter(nome=GrupoMedicao.RECREIO_NAS_FERIAS)
            .order_by("-id")
            .first()
        )

        if not grupo_padrao:
            return None

        medicao_legada = (
            self.medicoes.filter(
                grupo__nome=GRUPO_RECREIO_NAS_FERIAS_CEMEI_CEI,
            )
            .order_by("-id")
            .first()
        )

        if not medicao_legada:
            return None

        medicao_legada.grupo = grupo_padrao
        medicao_legada.save(update_fields=["grupo"])
        return medicao_legada

    class Meta:
        verbose_name = "Solicitação de medição inicial"
        verbose_name_plural = "Solicitações de medição inicial"
        unique_together = (
            "escola",
            "mes",
            "ano",
            "recreio_nas_ferias",
        )
        constraints = [
            models.UniqueConstraint(
                fields=["escola", "mes", "ano"],
                condition=models.Q(
                    recreio_nas_ferias__isnull=True,
                    rastro_terceirizada__isnull=True,
                ),
                name="unique_solicitacao_sem_recreio_sem_rastro",
            ),
            models.UniqueConstraint(
                fields=["escola", "mes", "ano", "rastro_terceirizada"],
                condition=models.Q(
                    recreio_nas_ferias__isnull=True,
                    rastro_terceirizada__isnull=False,
                ),
                name="unique_solicitacao_sem_recreio_com_rastro",
            ),
        ]
        ordering = ("-ano", "-mes")

    def __str__(self):
        return f"Solicitação #{self.id_externo} -- Escola {self.escola.nome} -- {self.mes}/{self.ano}"


class OcorrenciaMedicaoInicial(
    TemChaveExterna, TemLogs, FluxoSolicitacaoMedicaoInicial
):
    """Modelo para mapear a tabela Ocorrência e salvar objetos ocorrêcia da medição inicial."""

    nome_ultimo_arquivo = models.CharField(max_length=100, null=True, blank=True)
    ultimo_arquivo = models.FileField(null=True)
    solicitacao_medicao_inicial = models.OneToOneField(
        SolicitacaoMedicaoInicial,
        on_delete=models.CASCADE,
        related_name="ocorrencia",
        blank=True,
        null=True,
    )

    def salvar_log_transicao(self, status_evento, usuario, **kwargs):
        justificativa = kwargs.get("justificativa", "")
        log_transicao = LogSolicitacoesUsuario.objects.create(
            descricao=str(self),
            justificativa=justificativa,
            status_evento=status_evento,
            solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
            usuario=usuario,
            uuid_original=self.uuid,
        )
        return log_transicao

    def deletar_log_correcao(self, status_evento, **kwargs):
        log = self.logs.last()
        if log and log.status_evento in status_evento:
            log.delete()

    def __str__(self):
        return f"Ocorrência {self.uuid} da Solicitação de Medição Inicial {self.solicitacao_medicao_inicial.uuid}"


class Responsavel(models.Model):
    nome = models.CharField(StringsVerboseNameModels.NOME.value, max_length=100)
    rf = models.CharField(max_length=11)
    solicitacao_medicao_inicial = models.ForeignKey(
        SolicitacaoMedicaoInicial, related_name="responsaveis", on_delete=models.CASCADE
    )

    def __str__(self):
        return f"Responsável {self.nome} - {self.rf}"


class TipoContagemAlimentacao(Nomeavel, TemChaveExterna, Ativavel):
    class Meta:
        verbose_name = "Tipo de contagem das alimentações"
        verbose_name_plural = "Tipos de contagem das alimentações"

    def __str__(self):
        return self.nome


class GrupoMedicao(Nomeavel, TemChaveExterna, Ativavel):
    ESCOLA_ABERTA = "Escola Aberta"
    SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS = (
        "Solicitações de Alimentação Extraordinárias"
    )
    COLABORADORES = "Colaboradores"
    RECREIO_NAS_FERIAS_4_A_14 = "Recreio nas Férias - 4 a 14 anos"
    RECREIO_NAS_FERIAS_0_A_3 = "Recreio nas Férias - de 0 a 3 anos e 11 meses"
    RECREIO_NAS_FERIAS = "Recreio nas Férias"
    INFANTIL_TARDE = "Infantil TARDE"
    INFANTIL_MANHA = "Infantil MANHA"
    INFANTIL_INTEGRAL = "Infantil INTEGRAL"
    ETEC = "ETEC"
    SOLICITACOES_DE_ALIMENTACAO = "Solicitações de Alimentação"
    PROGRAMAS_E_PROJETOS = "Programas e Projetos"

    class Meta:
        verbose_name = "Grupo de medição"
        verbose_name_plural = "Grupos de medição"

    def __str__(self):
        return self.nome


class Medicao(
    TemChaveExterna,
    TemIdentificadorExternoAmigavel,
    FluxoSolicitacaoMedicaoInicial,
    CriadoEm,
    CriadoPor,
    TemLogs,
):
    solicitacao_medicao_inicial = models.ForeignKey(
        "SolicitacaoMedicaoInicial", on_delete=models.CASCADE, related_name="medicoes"
    )
    periodo_escolar = models.ForeignKey(
        MODEL_PERIODO_ESCOLAR, blank=True, null=True, on_delete=models.DO_NOTHING
    )
    grupo = models.ForeignKey(
        GrupoMedicao, blank=True, null=True, on_delete=models.PROTECT
    )
    alterado_em = models.DateTimeField(
        StringsVerboseNameModels.ALTERADO_EM.value, null=True, blank=True
    )

    @property
    def escola(self):
        return self.solicitacao_medicao_inicial.escola

    @property
    def nome_periodo_grupo(self):
        nome_grupo = self.grupo.nome if self.grupo else None
        if (
            nome_grupo == GRUPO_RECREIO_NAS_FERIAS_CEMEI_CEI
            and self.escola.eh_cei_data(
                self.solicitacao_medicao_inicial.data_referencia
            )
        ):
            nome_grupo = GrupoMedicao.RECREIO_NAS_FERIAS
        if self.grupo and self.periodo_escolar:
            nome_periodo_grupo = f"{nome_grupo} - {self.periodo_escolar.nome}"
        elif self.grupo and not self.periodo_escolar:
            nome_periodo_grupo = f"{nome_grupo}"
        else:
            nome_periodo_grupo = f"{self.periodo_escolar.nome}"
        return nome_periodo_grupo

    def deletar_log_correcao(self, status_evento, **kwargs):
        log = self.logs.last()
        if log and log.status_evento in status_evento:
            log.delete()

    def salvar_log_transicao(self, status_evento, usuario, **kwargs):
        justificativa = kwargs.get("justificativa", "")
        LogSolicitacoesUsuario.objects.create(
            descricao=str(self),
            justificativa=justificativa,
            status_evento=status_evento,
            solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
            usuario=usuario,
            uuid_original=self.uuid,
        )

    def possui_ao_menos_uma_observacao(self) -> bool:
        return (
            self.valores_medicao.filter(nome_campo="observacoes")
            .exclude(valor="")
            .exists()
        )

    def possui_algum_lancamento(self) -> bool:
        return (
            self.valores_medicao.exclude(valor__in=["", None])
            .exclude(
                nome_campo__in=[
                    "dietas_autorizadas",
                    "matriculados",
                    "numero_de_alunos",
                    "observacoes",
                ]
            )
            .exists()
        )

    class Meta:
        verbose_name = "Medição"
        verbose_name_plural = "Medições"
        constraints = [
            models.UniqueConstraint(
                fields=["solicitacao_medicao_inicial", "periodo_escolar"],
                condition=models.Q(grupo__isnull=True),
                name="unique_medicao_periodo",
            ),
            models.UniqueConstraint(
                fields=["solicitacao_medicao_inicial", "grupo"],
                condition=models.Q(periodo_escolar__isnull=True),
                name="unique_medicao_grupo",
            ),
            models.UniqueConstraint(
                fields=["solicitacao_medicao_inicial", "periodo_escolar", "grupo"],
                condition=models.Q(periodo_escolar__isnull=False, grupo__isnull=False),
                name="unique_medicao_periodo_grupo",
            ),
        ]

    def __str__(self):
        ano = f"{self.solicitacao_medicao_inicial.ano}"
        mes = f"{self.solicitacao_medicao_inicial.mes}"

        return f"Medição #{self.id_externo} -- {self.nome_periodo_grupo} -- {mes}/{ano}"


class CategoriaMedicao(Nomeavel, Ativavel, TemChaveExterna):
    SOLICITACOES_DE_ALIMENTACAO = "SOLICITAÇÕES DE ALIMENTAÇÃO"
    DIETA_ESPECIAL_TIPO_B = "DIETA ESPECIAL - TIPO B"
    DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS = (
        "DIETA ESPECIAL - TIPO A - ENTERAL / RESTRIÇÃO DE AMINOÁCIDOS"
    )
    DIETA_ESPECIAL_TIPO_A = "DIETA ESPECIAL - TIPO A"
    ALIMENTACAO = "ALIMENTAÇÃO"

    CATEGORIA_CONTEM_DIETA_ESPECIAL = "DIETA ESPECIAL"

    class Meta:
        verbose_name = "Categoria de medição"
        verbose_name_plural = "Categorias de medições"

    def __str__(self):
        return self.nome


class ValorMedicao(
    TemChaveExterna, TemIdentificadorExternoAmigavel, CriadoEm, TemDia, TemSemana
):
    INFANTIL = "INFANTIL"
    FUNDAMENTAL = "FUNDAMENTAL"
    NA = "N/A"

    valor = models.TextField(StringsVerboseNameModels.VALOR_DO_CAMPO.value)
    nome_campo = models.CharField(max_length=100)
    medicao = models.ForeignKey(
        "Medicao", on_delete=models.CASCADE, related_name="valores_medicao"
    )
    categoria_medicao = models.ForeignKey(
        "CategoriaMedicao", on_delete=models.CASCADE, related_name="valores_medicao"
    )
    tipo_alimentacao = models.ForeignKey(
        StringsCaminhoModelos.MODEL_TIPOALIMENTACAO.value,
        blank=True,
        null=True,
        on_delete=models.DO_NOTHING,
    )
    faixa_etaria = models.ForeignKey(
        StringsCaminhoModelos.MODEL_FAIXAETARIA.value,
        blank=True,
        null=True,
        on_delete=models.DO_NOTHING,
    )
    habilitado_correcao = models.BooleanField(default=False)
    infantil_ou_fundamental = models.CharField(
        max_length=11, choices=INFANTIL_OU_FUNDAMENTAL, default="N/A"
    )

    @classmethod
    def get_week_of_month(cls, year, month, day):
        setfirstweekday(0)
        x = numpy.array(monthcalendar(year, month))
        week_of_month = numpy.nonzero(x == day)[0][0] + 1
        return week_of_month

    def __str__(self):
        categoria = f"{self.categoria_medicao.nome}"
        nome_campo = f"{self.nome_campo}"
        dia = f"{self.dia}"
        mes = f"{self.medicao.solicitacao_medicao_inicial.mes}"
        return f"#{self.id_externo} -- Categoria {categoria} -- Campo {nome_campo} -- Dia/Mês {dia}/{mes}"

    class Meta:
        verbose_name = "Valor da Medição"
        verbose_name_plural = "Valores das Medições"


class AlimentacaoLancamentoEspecial(Nomeavel, Ativavel, TemChaveExterna, Posicao):
    class Meta:
        verbose_name = "Alimentação de Lançamento Especial"
        verbose_name_plural = "Alimentações de Lançamentos Especiais"
        ordering = ["posicao"]

    @property
    def name(self):
        return (
            unicodedata.normalize("NFD", self.nome.replace(" ", "_"))
            .encode("ascii", "ignore")
            .decode("utf-8")
            .lower()
        )

    def __str__(self):
        return self.nome


class PermissaoLancamentoEspecial(
    CriadoPor, CriadoEm, TemAlteradoEm, TemChaveExterna, TemIdentificadorExternoAmigavel
):
    escola = models.ForeignKey(
        StringsCaminhoModelos.MODEL_ESCOLA.value,
        on_delete=models.CASCADE,
        related_name="permissoes_lancamento_especial",
    )
    periodo_escolar = models.ForeignKey(
        MODEL_PERIODO_ESCOLAR, blank=True, null=True, on_delete=models.DO_NOTHING
    )
    alimentacoes_lancamento_especial = models.ManyToManyField(
        AlimentacaoLancamentoEspecial
    )
    diretoria_regional = models.ForeignKey(
        StringsCaminhoModelos.MODEL_DIRETORIA_REGIONAL.value,
        related_name="permissoes_lancamento_especial",
        on_delete=models.DO_NOTHING,
    )
    data_inicial = models.DateField(
        StringsVerboseNameModels.DATA_INICIAL.value, null=True, blank=True
    )
    data_final = models.DateField(
        StringsVerboseNameModels.DATA_FINAL.value, null=True, blank=True
    )

    @property
    def ativo(self):
        hoje = datetime.datetime.today().date()
        if self.data_inicial and self.data_final:
            return self.data_inicial <= hoje <= self.data_final
        if self.data_inicial and not self.data_final:
            return self.data_inicial <= hoje
        if not self.data_inicial and self.data_final:
            return hoje <= self.data_final
        if not self.data_inicial and not self.data_final:
            return True

    class Meta:
        verbose_name = "Permissão de Lançamento Especial"
        verbose_name_plural = "Permissões de Lançamentos Especiais"
        ordering = ["-alterado_em"]

    def __str__(self):
        return f"#{self.id_externo} - {self.periodo_escolar.nome} - {self.escola.nome} -- de {self.data_inicial} até {self.data_final or '-- '}"


class LancheEmergencialDiario(models.Model):
    uuid = models.UUIDField(default=uuid.uuid4, editable=False, null=True)
    criado_em = models.DateTimeField(CRIADO_EM, auto_now_add=True, null=True)
    escola = models.ForeignKey(
        StringsCaminhoModelos.MODEL_ESCOLA.value,
        on_delete=models.CASCADE,
        related_name="lanches_emergenciais_diarios",
    )
    data_inicial = models.DateField(StringsVerboseNameModels.DATA_INICIAL.value)
    data_final = models.DateField(
        StringsVerboseNameModels.DATA_FINAL.value, null=True, blank=True
    )

    def __str__(self):
        return f"{self.escola.codigo_eol}: {self.escola.nome} - {self.data_inicial} até {self.data_final or '--'}"

    class Meta:
        verbose_name = "Lanche Emergencial Diário"
        verbose_name_plural = "Lanches Emergenciais Diários"
        ordering = ("escola__nome", "data_inicial")


class DiaParaCorrigir(
    TemChaveExterna, TemIdentificadorExternoAmigavel, TemDia, CriadoEm, CriadoPor
):
    medicao = models.ForeignKey(
        "Medicao", on_delete=models.CASCADE, related_name="dias_para_corrigir"
    )
    categoria_medicao = models.ForeignKey(
        "CategoriaMedicao", on_delete=models.CASCADE, related_name="dias_para_corrigir"
    )
    habilitado_correcao = models.BooleanField(default=True)
    infantil_ou_fundamental = models.CharField(
        max_length=11, choices=INFANTIL_OU_FUNDAMENTAL, default="N/A"
    )

    @classmethod
    def cria_dias_para_corrigir(
        cls, medicao: Medicao, usuario: Usuario, list_dias_para_corrigir: list
    ) -> None:
        if not list_dias_para_corrigir:
            return
        from .services.periodo_medicao import valida_dias_para_corrigir_no_periodo

        valida_dias_para_corrigir_no_periodo(
            medicao.solicitacao_medicao_inicial, list_dias_para_corrigir
        )
        medicao.dias_para_corrigir.all().delete()
        list_dias_para_corrigir_a_criar = []
        for dia_para_corrigir in list_dias_para_corrigir:
            categoria_medicao = CategoriaMedicao.objects.get(
                uuid=dia_para_corrigir["categoria_medicao_uuid"]
            )
            dia_obj = DiaParaCorrigir(
                medicao=medicao,
                dia=dia_para_corrigir["dia"],
                categoria_medicao=categoria_medicao,
                criado_por=usuario,
                infantil_ou_fundamental=dia_para_corrigir.get(
                    "infantil_ou_fundamental", "N/A"
                ),
            )
            list_dias_para_corrigir_a_criar.append(dia_obj)
        DiaParaCorrigir.objects.bulk_create(list_dias_para_corrigir_a_criar)

    def __str__(self):
        escola = self.medicao.solicitacao_medicao_inicial.escola.nome
        periodo_ou_grupo = (
            self.medicao.grupo.nome
            if self.medicao.grupo
            else self.medicao.periodo_escolar.nome
        )
        mes = self.medicao.solicitacao_medicao_inicial.mes
        ano = self.medicao.solicitacao_medicao_inicial.ano
        return f"# {self.id_externo} - {escola} - {periodo_ou_grupo} - {self.dia}/{mes}/{ano} - {self.infantil_ou_fundamental}"

    class Meta:
        verbose_name = "Dia da Medição para corrigir"
        verbose_name_plural = "Dias da Medição para corrigir"


class ClausulaDeDesconto(TemChaveExterna, CriadoEm, TemAlteradoEm):
    edital = models.ForeignKey(
        StringsCaminhoModelos.MODEL_EDITAL.value,
        on_delete=models.CASCADE,
        related_name="clausulas_desconto",
    )
    numero_clausula = models.CharField(
        StringsVerboseNameModels.NUMERO_DA_CLAUSULA.value, max_length=100
    )
    item_clausula = models.CharField(
        StringsVerboseNameModels.ITEM_DA_CLAUSULA.value, max_length=100
    )
    porcentagem_desconto = models.DecimalField(max_digits=6, decimal_places=2)
    descricao = models.TextField(StringsVerboseNameModels.DESCRICAO_2.value)

    def __str__(self):
        return f"Edital: {self.edital.numero} - Cláusula {self.numero_clausula} - Item {self.item_clausula}"

    class Meta:
        verbose_name = "Cláusula de Desconto"
        verbose_name_plural = "Cláusulas de Descontos"
        ordering = ["-alterado_em"]
        unique_together = ("edital", "numero_clausula", "item_clausula")


class ParametrizacaoFinanceira(TemChaveExterna, CriadoEm, TemAlteradoEm):
    edital = models.ForeignKey(
        StringsCaminhoModelos.MODEL_EDITAL.value,
        related_name="parametrizacoes_financeiras",
        on_delete=models.PROTECT,
    )
    lote = models.ForeignKey(
        StringsCaminhoModelos.MODEL_LOTE.value,
        related_name="parametrizacoes_financeiras",
        on_delete=models.PROTECT,
    )
    grupo_unidade_escolar = models.ForeignKey(
        "escola.GrupoUnidadeEscolar",
        on_delete=models.PROTECT,
        related_name="parametrizacao_financeira_grupo_unidade_escolar",
    )
    data_inicial = models.DateField(
        StringsVerboseNameModels.DATA_INICIAL.value, null=True, blank=True
    )
    data_final = models.DateField(
        StringsVerboseNameModels.DATA_FINAL.value, null=True, blank=True
    )
    legenda = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"Edital {self.edital} | Lote {self.lote} | DRE {self.lote.diretoria_regional} | Tipos de Unidades {', '.join(self.grupo_unidade_escolar.tipos_unidades.values_list('iniciais', flat=True))}"

    class Meta:
        verbose_name = "Parametrização Financeira"
        verbose_name_plural = "Parametrizações Financeiras"
        ordering = ["-alterado_em"]


class ParametrizacaoFinanceiraTabela(TemChaveExterna, CriadoEm, TemAlteradoEm):
    nome = models.CharField()
    periodo_escolar = models.ForeignKey(
        MODEL_PERIODO_ESCOLAR,
        on_delete=models.PROTECT,
        related_name="parametrizacao_financeira_tabela_periodo_escolar",
        null=True,
        blank=True,
    )
    parametrizacao_financeira = models.ForeignKey(
        ParametrizacaoFinanceira, on_delete=models.CASCADE, related_name="tabelas"
    )

    def __str__(self):
        return f"Tabela {self.nome}"

    class Meta:
        verbose_name = "Parametrização Financeira Tabela"
        verbose_name_plural = "Parametrizações Financeiras Tabelas"
        unique_together = ("nome", "parametrizacao_financeira", "periodo_escolar")


class TipoValorParametrizacaoFinanceira(Nomeavel, TemChaveExterna):
    def __str__(self):
        return self.nome


class ParametrizacaoFinanceiraTabelaValor(TemChaveExterna, CriadoEm, TemAlteradoEm):
    tabela = models.ForeignKey(
        ParametrizacaoFinanceiraTabela, on_delete=models.CASCADE, related_name="valores"
    )
    nome_campo = models.CharField(max_length=255, null=True, blank=True)
    faixa_etaria = models.ForeignKey(
        StringsCaminhoModelos.MODEL_FAIXAETARIA.value,
        on_delete=models.PROTECT,
        related_name="parametrizacao_valor_faixa_etaria",
        null=True,
        blank=True,
    )
    tipo_alimentacao = models.ForeignKey(
        StringsCaminhoModelos.MODEL_TIPOALIMENTACAO.value,
        on_delete=models.PROTECT,
        related_name="parametrizacao_valor_tipo_alimentacao",
        null=True,
        blank=True,
    )
    tipo_valor = models.ForeignKey(
        TipoValorParametrizacaoFinanceira,
        on_delete=models.PROTECT,
        related_name="parametrizacao_tipo_valor",
    )
    valor = models.CharField(max_length=10, default="0")

    def __str__(self):
        descricao = (
            f"{self.tipo_alimentacao} - {self.nome_campo}"
            if self.faixa_etaria is None
            else f"{self.faixa_etaria} - {self.nome_campo}"
        )
        return f"Tabela {self.tabela} | {descricao}"

    class Meta:
        verbose_name = "Parametrização Financeira Tabela Valor"
        verbose_name_plural = "Parametrizações Financeiras Tabelas Valores"
        unique_together = ("tabela", "nome_campo", "tipo_valor")


class RelatorioFinanceiro(
    TemMes,
    TemAno,
    FluxoRelatorioFinanceiroMedicaoInicial,
    TemChaveExterna,
    CriadoEm,
    TemAlteradoEm,
    TemLogs,
):
    grupo_unidade_escolar = models.ForeignKey(
        "escola.GrupoUnidadeEscolar",
        on_delete=models.PROTECT,
        related_name="relatorios_financeiros",
    )
    lote = models.ForeignKey(
        StringsCaminhoModelos.MODEL_LOTE.value,
        related_name="relatorios_financeiros",
        on_delete=models.PROTECT,
    )

    def __str__(self):
        unidades = ", ".join(
            self.grupo_unidade_escolar.tipos_unidades.all().values_list(
                "iniciais", flat=True
            )
        )
        return f"{self.mes} / {self.ano} | Unidades {unidades} | Lote {self.lote} | Status {self.status}"

    def salvar_log_transicao(self, status_evento, usuario, **kwargs):
        """Registra o log de transição de status do relatório financeiro."""
        return LogSolicitacoesUsuario.objects.create(
            descricao=str(self),
            status_evento=status_evento,
            solicitacao_tipo=LogSolicitacoesUsuario.RELATORIO_FINANCEIRO,
            usuario=usuario,
            uuid_original=self.uuid,
            justificativa=kwargs.get("justificativa", ""),
        )

    class Meta:
        verbose_name = "Relatório Financeiro"
        verbose_name_plural = "Relatórios Financeiros"
        ordering = ["-alterado_em"]
        unique_together = ("grupo_unidade_escolar", "lote", "mes", "ano")


class MedicaoFinal(TemChaveExterna, CriadoEm, TemAlteradoEm):
    """Dados administrativos informados ao gerar a Medição Final.

    Registrados quando o Relatório Financeiro passa para o status
    "Gerada Medição Final". O nome do responsável pela conferência é
    sempre obtido pela consulta do RF no backend.
    """

    relatorio_financeiro = models.OneToOneField(
        RelatorioFinanceiro,
        on_delete=models.CASCADE,
        related_name="medicao_final",
    )
    rf_responsavel_conferencia = models.CharField(max_length=20)
    nome_responsavel_conferencia = models.CharField(max_length=255)
    numero_processo_pagamento = models.CharField(max_length=100)
    gerado_por = models.ForeignKey(
        StringsCaminhoModelos.MODEL_USUARIO.value,
        on_delete=models.PROTECT,
        related_name="medicoes_finais_geradas",
    )

    def __str__(self):
        return f"Medição Final | {self.relatorio_financeiro}"

    @property
    def assinatura_eletronica(self) -> str:
        """Texto da assinatura eletrônica exibido na Folha de Medição Final."""
        usuario = self.gerado_por
        return format_html(
            "Documento conferido e registrado eletronicamente por "
            "<strong>{}</strong> - RF: {}, em {}, às {}. O registro eletrônico da "
            "Medição Inicial é comprovação e ateste do serviço prestado às "
            "Unidades Educacionais listadas neste relatório.",
            usuario.nome,
            usuario.registro_funcional or "-",
            self.criado_em.strftime(FORMATO_DATA_BRASILEIRO),
            self.criado_em.strftime("%H:%M"),
        )

    class Meta:
        verbose_name = "Medição Final"
        verbose_name_plural = "Medições Finais"


class DescontoFinanceiro(TemChaveExterna, CriadoEm, TemAlteradoEm):
    TIPO_LANCAMENTO_CHOICES = (
        ("ALIMENTACOES", "Alimentação"),
        ("DIETAS_TIPO_A", "Dieta Especial Tipo A"),
        ("DIETAS_TIPO_B", "Dieta Especial Tipo B"),
    )

    relatorio_financeiro = models.ForeignKey(
        RelatorioFinanceiro,
        to_field="uuid",
        on_delete=models.CASCADE,
        related_name="descontos_financeiros",
    )
    unidades_educacionais = models.ManyToManyField(
        Escola,
        related_name="descontos_financeiros",
    )
    tipo_lancamento = models.CharField(
        StringsVerboseNameModels.TIPO_DE_LANCAMENTO.value,
        max_length=30,
        choices=TIPO_LANCAMENTO_CHOICES,
    )
    tipo_alimentacao = models.ForeignKey(
        StringsCaminhoModelos.MODEL_TIPOALIMENTACAO.value,
        on_delete=models.PROTECT,
        related_name="descontos_financeiros",
        null=True,
        blank=True,
    )
    faixa_etaria = models.ForeignKey(
        StringsCaminhoModelos.MODEL_FAIXAETARIA.value,
        on_delete=models.PROTECT,
        related_name="descontos_financeiros",
        null=True,
        blank=True,
    )
    periodo_escolar = models.ForeignKey(
        PeriodoEscolar,
        on_delete=models.PROTECT,
        related_name="descontos_financeiros",
        null=True,
        blank=True,
    )
    cei_ou_emei = models.CharField(max_length=4, choices=CEI_OU_EMEI, default="N/A")
    infantil_ou_fundamental = models.CharField(
        max_length=11, choices=INFANTIL_OU_FUNDAMENTAL, default="N/A"
    )
    clausula_desconto = models.ForeignKey(
        ClausulaDeDesconto,
        on_delete=models.PROTECT,
        related_name="descontos_financeiros",
    )
    quantidade = models.PositiveIntegerField(
        StringsVerboseNameModels.QUANTIDADE.value,
    )

    def __str__(self):
        return (
            f"{self.get_tipo_lancamento_display()} - "
            f"{self.tipo_alimentacao.nome if self.tipo_alimentacao else self.faixa_etaria}"
        )

    class Meta:
        verbose_name = "Desconto Financeiro"
        verbose_name_plural = "Descontos Financeiros"
        ordering = ["-alterado_em"]


class DataFinalizaMedicaoDezembroManager(models.Manager):
    def get(self, *args, **kwargs):
        obj, _ = self.get_queryset().get_or_create(id=1)
        return obj


def valida_mes_de_dezembro(data):
    if data and data.month != 12:
        raise ValidationError("A data deve ser no mês de dezembro.")


class DataFinalizaMedicaoDezembro(TemChaveExterna, CriadoEm, TemAlteradoEm):
    """Data limite para finalizar a medição do mês de dezembro.

    Modelo singleton: apenas um registro é permitido, sempre com id 1.
    """

    id = models.PositiveIntegerField(primary_key=True, editable=False)
    data = models.DateField(
        StringsVerboseNameModels.DATA.value,
        null=True,
        blank=True,
        validators=[valida_mes_de_dezembro],
    )

    objects = DataFinalizaMedicaoDezembroManager()

    def save(self, *args, **kwargs):
        self.id = 1
        if self._state.adding:
            self._copia_campos_imutaveis_do_registro_existente()
        super().save(*args, **kwargs)

    def _copia_campos_imutaveis_do_registro_existente(self):
        registro_existente = type(self).objects.filter(pk=1).first()
        if registro_existente:
            self.criado_em = registro_existente.criado_em
            self.uuid = registro_existente.uuid

    def __str__(self):
        if self.data:
            return self.data.strftime(FORMATO_DATA_BRASILEIRO)
        return "Data não definida"

    class Meta:
        verbose_name = "Data para finalizar medição em dezembro"
        verbose_name_plural = "Data para finalizar medição em dezembro"
