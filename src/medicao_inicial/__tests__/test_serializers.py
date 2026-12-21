import json
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from freezegun import freeze_time
from model_bakery import baker
from rest_framework import serializers

from src.core.fixtures.factories.escola_factory import (
    AlunosMatriculadosPeriodoEscolaFactory,
    LogAlunosMatriculadosPeriodoEscolaFactory,
    PeriodoEscolarFactory,
)
from src.dados_comuns.constants import (
    TIPOS_GESTAO,
    TIPOS_UNIDADE_ESCOLAR,
    StringsValidationErrors,
)
from src.dieta_especial.logs_models.models import (
    LogQuantidadeDietasAutorizadasCEI,
)
from src.dieta_especial.solicitacao_dieta_especial.models import (
    ClassificacaoDieta,
)
from src.medicao_inicial.api.serializers import (
    ParametrizacaoFinanceiraSerializer,
    RelatorioFinanceiroSerializer,
)
from src.medicao_inicial.api.serializers_create import (
    MedicaoCreateUpdateSerializer,
    SolicitacaoMedicaoInicialCreateSerializer,
)
from src.medicao_inicial.fixtures.factories.base_factory import (
    CategoriaMedicaoFactory,
)
from src.medicao_inicial.fixtures.factories.solicitacao_medicao_inicial_base_factory import (
    MedicaoFactory,
    SolicitacaoMedicaoInicialFactory,
)
from src.medicao_inicial.models import (
    CategoriaMedicao,
    GrupoMedicao,
    Medicao,
    SolicitacaoMedicaoInicial,
    ValorMedicao,
)
from src.medicao_inicial.recreio_nas_ferias.fixtures.factories.base_factory import (
    RecreioNasFeriasFactory,
    RecreioNasFeriasUnidadeParticipanteFactory,
)
from src.perfil.fixtures.factories.perfil_base_factories import (
    UsuarioFactory,
)

pytestmark = pytest.mark.django_db


def _serializer_recreio_context(usuario, finaliza_medicao=True):
    class FakeRequest:
        user = usuario
        data = {"finaliza_medicao": finaliza_medicao}

    return {"request": FakeRequest}


def _cria_solicitacao_com_medicoes_para_recreio(data_fim):
    recreio_nas_ferias = RecreioNasFeriasFactory.create(
        data_inicio=data_fim - timedelta(days=5),
        data_fim=data_fim,
    )
    solicitacao = SolicitacaoMedicaoInicialFactory.create(
        recreio_nas_ferias=recreio_nas_ferias,
    )
    solicitacao.status = (
        solicitacao.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
    )
    solicitacao.save(update_fields=["status"])

    medicao_manha = MedicaoFactory.create(
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=PeriodoEscolarFactory.create(nome="MANHA"),
    )
    medicao_tarde = MedicaoFactory.create(
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=PeriodoEscolarFactory.create(nome="TARDE"),
    )
    for medicao in [medicao_manha, medicao_tarde]:
        medicao.status = medicao.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
        medicao.save(update_fields=["status"])

    return solicitacao, [medicao_manha, medicao_tarde]


def _cria_usuario_com_vinculo_escola(escola):
    usuario = UsuarioFactory.create()
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=escola,
        perfil__nome="DIRETOR_UE",
        ativo=True,
        data_inicial=date.today(),
    )
    return usuario


def test_nao_cria_valores_medicao_cei_sem_faixa_etaria(
    solicitacao_medicao_inicial_sem_valores,
    escola,
    periodo_escolar,
    categoria_dieta_b,
    categoria_dieta_a,
):
    baker.make("Aluno", escola=escola, periodo_escolar=periodo_escolar)
    baker.make(
        "CategoriaMedicao",
        nome=CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
    )

    medicao = Medicao.objects.create(
        solicitacao_medicao_inicial=solicitacao_medicao_inicial_sem_valores,
        periodo_escolar=periodo_escolar,
    )

    classificacao = ClassificacaoDieta.objects.create(
        nome="DIETA ESPECIAL - TIPO B - Sem lactose"
    )

    LogQuantidadeDietasAutorizadasCEI.objects.create(
        escola=escola,
        periodo_escolar=periodo_escolar,
        classificacao=classificacao,
        quantidade=10,
        faixa_etaria=None,
        data=date(2022, 12, 1),
    )

    serializer = SolicitacaoMedicaoInicialCreateSerializer()
    serializer.cria_valores_medicao_logs_dietas_autorizadas_cei(
        solicitacao_medicao_inicial_sem_valores
    )

    valores = ValorMedicao.objects.filter(
        medicao=medicao,
        categoria_medicao=categoria_dieta_b,
        nome_campo="dietas_autorizadas",
    )

    assert valores.count() == 0


def test_cria_valores_medicao_cei_com_faixa_etaria(
    solicitacao_medicao_inicial_sem_valores,
    escola,
    periodo_escolar,
    faixa_etaria,
    categoria_dieta_b,
    categoria_dieta_a,
):
    baker.make("Aluno", escola=escola, periodo_escolar=periodo_escolar)
    baker.make(
        "CategoriaMedicao",
        nome=CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
    )

    medicao = Medicao.objects.create(
        solicitacao_medicao_inicial=solicitacao_medicao_inicial_sem_valores,
        periodo_escolar=periodo_escolar,
    )

    classificacao = ClassificacaoDieta.objects.create(
        nome="DIETA ESPECIAL - TIPO B - Apenas fruta"
    )
    AlunosMatriculadosPeriodoEscolaFactory.create(
        escola=escola,
        tipo_turma="REGULAR",
        periodo_escolar=periodo_escolar,
        quantidade_alunos=100,
    )
    log = LogAlunosMatriculadosPeriodoEscolaFactory.create(
        escola=escola,
        tipo_turma="REGULAR",
        periodo_escolar=periodo_escolar,
        quantidade_alunos=100,
    )
    log.criado_em = date(2022, 12, 1)
    log.save()

    LogQuantidadeDietasAutorizadasCEI.objects.create(
        escola=escola,
        periodo_escolar=periodo_escolar,
        classificacao=classificacao,
        quantidade=7,
        faixa_etaria=faixa_etaria,
        data=date(2022, 12, 1),
    )

    serializer = SolicitacaoMedicaoInicialCreateSerializer()
    serializer.cria_valores_medicao_logs_dietas_autorizadas_cei(
        solicitacao_medicao_inicial_sem_valores
    )

    valores = ValorMedicao.objects.filter(
        medicao=medicao,
        categoria_medicao=categoria_dieta_b,
        nome_campo="dietas_autorizadas",
    )
    assert valores.count() == 1
    assert valores.first().valor == "7"
    assert valores.first().faixa_etaria == faixa_etaria


def test_finaliza_recreio_nas_ferias_retorna_erro_quando_ainda_nao_pode_finalizar():
    solicitacao, medicoes = _cria_solicitacao_com_medicoes_para_recreio(
        data_fim=date(2026, 1, 31)
    )
    usuario = _cria_usuario_com_vinculo_escola(solicitacao.escola)
    serializer = SolicitacaoMedicaoInicialCreateSerializer(
        context=_serializer_recreio_context(usuario)
    )

    with patch.object(
        serializer, "_process_anexos", return_value=[]
    ) as processa_anexos:
        with patch(
            "src.medicao_inicial.api.serializers_create.obter_data_atual",
            return_value=solicitacao.recreio_nas_ferias.data_fim,
        ):
            with pytest.raises(serializers.ValidationError) as exc_info:
                serializer._finaliza_recreio_nas_ferias(
                    solicitacao,
                    {"com_ocorrencias": False},
                )

    solicitacao.refresh_from_db()
    for medicao in medicoes:
        medicao.refresh_from_db()

    assert (
        str(exc_info.value.detail[0])
        == "A medição só pode ser finalizada 1 dia após a data fim do Recreio nas Férias."
    )
    assert (
        solicitacao.status
        == solicitacao.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
    )
    assert all(
        medicao.status == medicao.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
        for medicao in medicoes
    )
    processa_anexos.assert_not_called()


def test_finaliza_recreio_nas_ferias_envia_solicitacao_e_medicoes():
    solicitacao, medicoes = _cria_solicitacao_com_medicoes_para_recreio(
        data_fim=date(2026, 1, 31)
    )
    usuario = _cria_usuario_com_vinculo_escola(solicitacao.escola)
    serializer = SolicitacaoMedicaoInicialCreateSerializer(
        context=_serializer_recreio_context(usuario)
    )

    with patch.object(
        serializer, "_process_anexos", return_value=[]
    ) as processa_anexos:
        with patch(
            "src.medicao_inicial.api.serializers_create.obter_data_atual",
            return_value=(solicitacao.recreio_nas_ferias.data_fim + timedelta(days=1)),
        ):
            serializer._finaliza_recreio_nas_ferias(
                solicitacao,
                {"com_ocorrencias": False},
            )

    solicitacao.refresh_from_db()
    for medicao in medicoes:
        medicao.refresh_from_db()

    assert solicitacao.status == solicitacao.workflow_class.MEDICAO_ENVIADA_PELA_UE
    assert all(
        medicao.status == medicao.workflow_class.MEDICAO_ENVIADA_PELA_UE
        for medicao in medicoes
    )
    processa_anexos.assert_called_once_with(solicitacao)


@pytest.mark.django_db
def test_atualizar_status_relatorio_financeiro(
    relatorio_financeiro_cei,
):
    assert relatorio_financeiro_cei.status == "RELATORIO_FINANCEIRO_GERADO"

    payload = {
        "status": "EM_ANALISE",
    }

    serializer_update = RelatorioFinanceiroSerializer(
        instance=relatorio_financeiro_cei,
        data=payload,
        partial=True,
    )

    assert serializer_update.is_valid(), serializer_update.errors

    relatorio_atualizado = serializer_update.save()
    relatorio_atualizado.refresh_from_db()

    assert relatorio_atualizado.status == "EM_ANALISE"


def test_medicao_get_or_create_nao_duplica():
    """Verifica que get_or_create não cria Medicao duplicadas (regressão race condition)."""
    solicitacao = baker.make("SolicitacaoMedicaoInicial")
    periodo = baker.make("PeriodoEscolar", nome="MANHA")

    medicao1, created1 = Medicao.objects.get_or_create(
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=periodo,
    )
    assert created1 is True
    assert Medicao.objects.count() == 1

    medicao2, created2 = Medicao.objects.get_or_create(
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=periodo,
    )
    assert created2 is False
    assert Medicao.objects.count() == 1
    assert medicao2.pk == medicao1.pk


def test_cria_valores_medicao_logs_matriculados_emef_emei_nao_duplica(
    escola, periodo_escolar
):
    """Verifica que método EMEF/EMEI não duplica Medicao ao ser chamado 2x."""
    CategoriaMedicao.objects.get_or_create(nome=CategoriaMedicao.ALIMENTACAO)

    AlunosMatriculadosPeriodoEscolaFactory(
        escola=escola,
        tipo_turma="REGULAR",
        periodo_escolar=periodo_escolar,
        quantidade_alunos=100,
    )
    log = LogAlunosMatriculadosPeriodoEscolaFactory(
        escola=escola,
        tipo_turma="REGULAR",
        periodo_escolar=periodo_escolar,
        quantidade_alunos=100,
    )
    log.criado_em = date(2022, 12, 1)
    log.save()

    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=12,
        ano=2022,
        escola=escola,
        rastro_lote=escola.lote,
    )

    serializer = SolicitacaoMedicaoInicialCreateSerializer()
    serializer.cria_valores_medicao_logs_alunos_matriculados_emef_emei(solicitacao)

    total = solicitacao.medicoes.count()
    assert total > 0

    serializer.cria_valores_medicao_logs_alunos_matriculados_emef_emei(solicitacao)

    assert solicitacao.medicoes.count() == total


def test_cria_valores_medicao_logs_matriculados_cei_nao_duplica(
    escola_cei, periodo_escolar
):
    """Verifica que método CEI não duplica Medicao ao ser chamado 2x."""
    CategoriaMedicao.objects.get_or_create(nome=CategoriaMedicao.ALIMENTACAO)

    AlunosMatriculadosPeriodoEscolaFactory(
        escola=escola_cei,
        tipo_turma="REGULAR",
        periodo_escolar=periodo_escolar,
        quantidade_alunos=100,
    )
    log = LogAlunosMatriculadosPeriodoEscolaFactory(
        escola=escola_cei,
        tipo_turma="REGULAR",
        periodo_escolar=periodo_escolar,
        quantidade_alunos=100,
    )
    log.criado_em = date(2022, 12, 1)
    log.save()

    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=12,
        ano=2022,
        escola=escola_cei,
        rastro_lote=escola_cei.lote,
    )

    serializer = SolicitacaoMedicaoInicialCreateSerializer()
    serializer.cria_valores_medicao_logs_alunos_matriculados_cei(solicitacao)

    total = solicitacao.medicoes.count()
    assert total > 0

    serializer.cria_valores_medicao_logs_alunos_matriculados_cei(solicitacao)

    assert solicitacao.medicoes.count() == total


def test_cria_valores_medicao_logs_matriculados_emef_emei_periodo_vigente(
    escola,
    periodo_escolar_manha,
    periodo_escolar_tarde,
    periodo_escolar_noite,
):
    """Verifica que método EMEF/EMEI não cria valores para período não vigente."""
    CategoriaMedicao.objects.get_or_create(nome=CategoriaMedicao.ALIMENTACAO)

    for periodo in [periodo_escolar_manha, periodo_escolar_tarde]:
        AlunosMatriculadosPeriodoEscolaFactory(
            escola=escola,
            tipo_turma="REGULAR",
            periodo_escolar=periodo,
            quantidade_alunos=100,
        )
        log = LogAlunosMatriculadosPeriodoEscolaFactory(
            escola=escola,
            tipo_turma="REGULAR",
            periodo_escolar=periodo,
            quantidade_alunos=100,
        )
        log.criado_em = date(2026, 4, 1)
        log.save()

    AlunosMatriculadosPeriodoEscolaFactory(
        escola=escola,
        tipo_turma="REGULAR",
        periodo_escolar=periodo_escolar_noite,
        quantidade_alunos=100,
    )
    log = LogAlunosMatriculadosPeriodoEscolaFactory(
        escola=escola,
        tipo_turma="REGULAR",
        periodo_escolar=periodo_escolar_noite,
        quantidade_alunos=100,
    )
    log.criado_em = date(2026, 3, 1)
    log.save()

    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=4,
        ano=2026,
        escola=escola,
        rastro_lote=escola.lote,
    )

    serializer = SolicitacaoMedicaoInicialCreateSerializer()
    serializer.cria_valores_medicao_logs_alunos_matriculados_emef_emei(solicitacao)

    total = solicitacao.medicoes.count()
    assert total == 2
    assert solicitacao.medicoes.count() == total


def test_cria_valores_medicao_logs_matriculados_cei_periodo_vigente(
    escola_cei,
    periodo_escolar_manha,
    periodo_escolar_tarde,
):
    """Verifica que método CEI não cria valores para período não vigente."""
    CategoriaMedicao.objects.get_or_create(nome=CategoriaMedicao.ALIMENTACAO)

    for periodo in [
        (periodo_escolar_manha, date(2026, 4, 1)),
        (periodo_escolar_tarde, date(2026, 3, 1)),
    ]:
        AlunosMatriculadosPeriodoEscolaFactory(
            escola=escola_cei,
            tipo_turma="REGULAR",
            periodo_escolar=periodo[0],
            quantidade_alunos=100,
        )
        log = LogAlunosMatriculadosPeriodoEscolaFactory(
            escola=escola_cei,
            tipo_turma="REGULAR",
            periodo_escolar=periodo[0],
            quantidade_alunos=100,
        )
        log.criado_em = periodo[1]
        log.save()

    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=4,
        ano=2026,
        escola=escola_cei,
        rastro_lote=escola_cei.lote,
    )

    serializer = SolicitacaoMedicaoInicialCreateSerializer()
    serializer.cria_valores_medicao_logs_alunos_matriculados_cei(solicitacao)

    total = solicitacao.medicoes.count()
    assert total == 1
    assert solicitacao.medicoes.count() == total


class TestCriaValoresKitLancheLancheEmergencialRecreio:
    """
    Testes para verificar que kits lanche e lanches emergenciais contidos
    em períodos de Recreio nas Férias são ignorados pela função
    cria_valores_medicao_logs_kit_lanche_lanches_emergenciais_emef_emei.
    """

    def _setup_escola_emef(self):
        tipo_unidade = baker.make(
            "TipoUnidadeEscolar", iniciais=TIPOS_UNIDADE_ESCOLAR.EMEF.value
        )
        terceirizada = baker.make("Terceirizada")
        diretoria_regional = baker.make("DiretoriaRegional")
        lote = baker.make(
            "Lote",
            nome="1",
            terceirizada=terceirizada,
            diretoria_regional=diretoria_regional,
        )
        tipo_gestao = baker.make("TipoGestao", nome=TIPOS_GESTAO.TERC_TOTAL.value)
        return baker.make(
            "Escola",
            nome="EMEF TESTE KIT",
            tipo_unidade=tipo_unidade,
            lote=lote,
            diretoria_regional=diretoria_regional,
            tipo_gestao=tipo_gestao,
            codigo_eol="999999",
        )

    def _setup_solicitacao(self, escola, mes="05", ano="2025"):
        return SolicitacaoMedicaoInicialFactory.create(
            escola=escola,
            mes=mes,
            ano=ano,
        )

    def _setup_categoria(self):
        return CategoriaMedicaoFactory.create(
            nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO
        )

    def _setup_grupo_solicitacoes_alimentacao(self):
        grupo, _ = GrupoMedicao.objects.get_or_create(
            nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
        return grupo

    def _setup_kit_lanche(self, escola, data):
        from src.kit_lanche.fixtures.factories.base_factory import (
            KitLancheFactory,
            SolicitacaoKitLancheAvulsaFactory,
        )

        kit = KitLancheFactory.create()

        kit_lanche = SolicitacaoKitLancheAvulsaFactory.create(
            solicitacao_kit_lanche__data=data,
            solicitacao_kit_lanche__kits=[kit],
            escola=escola,
            rastro_escola=escola,
            rastro_lote=escola.lote,
            rastro_dre=escola.lote.diretoria_regional,
            rastro_terceirizada=escola.lote.terceirizada,
            quantidade_alunos=100,
            status="CODAE_AUTORIZADO",
        )
        return kit_lanche

    def _setup_recreio_com_participante(self, escola, data_inicio, data_fim):
        recreio = RecreioNasFeriasFactory.create(
            data_inicio=data_inicio,
            data_fim=data_fim,
        )
        RecreioNasFeriasUnidadeParticipanteFactory.create(
            recreio_nas_ferias=recreio,
            unidade_educacional=escola,
            lote=escola.lote,
            liberar_medicao=True,
        )
        return recreio

    def test_kit_lanche_fora_do_recreio_cria_valor_medicao(self):
        """
        Kit lanche com data fora do período de recreio deve gerar ValorMedicao
        normalmente.
        """
        escola = self._setup_escola_emef()
        self._setup_categoria()
        self._setup_grupo_solicitacoes_alimentacao()
        solicitacao = self._setup_solicitacao(escola)

        self._setup_kit_lanche(escola, date(2025, 5, 5))

        self._setup_recreio_com_participante(
            escola,
            date(2025, 5, 10),
            date(2025, 5, 20),
        )

        serializer = SolicitacaoMedicaoInicialCreateSerializer()
        serializer.cria_valores_medicao_logs_kit_lanche_lanches_emergenciais_emef_emei(
            solicitacao
        )

        medicao = solicitacao.medicoes.get(
            grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
        categoria = CategoriaMedicao.objects.get(
            nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
        valor = ValorMedicao.objects.filter(
            medicao=medicao,
            categoria_medicao=categoria,
            dia="05",
            nome_campo="kit_lanche",
        ).first()

        assert valor is not None
        assert int(valor.valor) > 0

    def test_kit_lanche_dentro_do_recreio_nao_cria_valor_medicao(self):
        """
        Kit lanche com data dentro do período de recreio NÃO deve gerar
        ValorMedicao, pois deve ser ignorado.
        """
        escola = self._setup_escola_emef()
        self._setup_categoria()
        self._setup_grupo_solicitacoes_alimentacao()
        solicitacao = self._setup_solicitacao(escola)

        self._setup_kit_lanche(escola, date(2025, 5, 15))

        self._setup_recreio_com_participante(
            escola,
            date(2025, 5, 10),
            date(2025, 5, 20),
        )

        serializer = SolicitacaoMedicaoInicialCreateSerializer()
        serializer.cria_valores_medicao_logs_kit_lanche_lanches_emergenciais_emef_emei(
            solicitacao
        )

        categoria = CategoriaMedicao.objects.get(
            nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
        valor = ValorMedicao.objects.filter(
            categoria_medicao=categoria,
            dia="15",
            nome_campo="kit_lanche",
        ).first()

        assert valor is None

    def test_sem_recreio_cria_valor_medicao_normalmente(self):
        """
        Sem RecreioNasFerias cadastrado, kit lanche deve gerar ValorMedicao
        normalmente.
        """
        escola = self._setup_escola_emef()
        self._setup_categoria()
        self._setup_grupo_solicitacoes_alimentacao()
        solicitacao = self._setup_solicitacao(escola)

        self._setup_kit_lanche(escola, date(2025, 5, 15))

        serializer = SolicitacaoMedicaoInicialCreateSerializer()
        serializer.cria_valores_medicao_logs_kit_lanche_lanches_emergenciais_emef_emei(
            solicitacao
        )

        medicao = solicitacao.medicoes.get(
            grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
        categoria = CategoriaMedicao.objects.get(
            nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
        valor = ValorMedicao.objects.filter(
            medicao=medicao,
            categoria_medicao=categoria,
            dia="15",
            nome_campo="kit_lanche",
        ).first()

        assert valor is not None
        assert int(valor.valor) > 0


def _parametrizacao_vigente(parametrizacao):
    return ParametrizacaoFinanceiraSerializer(parametrizacao).data["vigente"]


def test_parametrizacao_financeira_serializer_vigente(parametrizacao_financeira_emef):
    parametrizacao_financeira_emef.refresh_from_db()

    with freeze_time("2025-10-15"):
        assert _parametrizacao_vigente(parametrizacao_financeira_emef) is True

    with freeze_time("2025-10-01"):
        assert _parametrizacao_vigente(parametrizacao_financeira_emef) is True

    with freeze_time("2025-10-30"):
        assert _parametrizacao_vigente(parametrizacao_financeira_emef) is True

    with freeze_time("2025-09-30"):
        assert _parametrizacao_vigente(parametrizacao_financeira_emef) is False

    with freeze_time("2025-10-31"):
        assert _parametrizacao_vigente(parametrizacao_financeira_emef) is False

    parametrizacao_financeira_emef.data_final = None
    parametrizacao_financeira_emef.save(update_fields=["data_final"])
    parametrizacao_financeira_emef.refresh_from_db()

    with freeze_time("2025-11-01"):
        assert _parametrizacao_vigente(parametrizacao_financeira_emef) is True


def test_autosave_nao_sobrescreve_status_da_solicitacao():
    """Um autosave com dados antigos não pode reverter o status do fluxo.

    Cenário do bug: a requisição de envio/correção grava o novo status, mas
    outra requisição concorrente, com a instância carregada antes da transição,
    salvava a linha inteira e devolvia o status antigo.
    """
    solicitacao = SolicitacaoMedicaoInicialFactory.create()
    solicitacao_desatualizada = SolicitacaoMedicaoInicial.objects.get(pk=solicitacao.pk)
    novo_status = SolicitacaoMedicaoInicial.workflow_class.MEDICAO_ENVIADA_PELA_UE
    solicitacao.status = novo_status
    solicitacao.save(update_fields=["status"])

    serializer = SolicitacaoMedicaoInicialCreateSerializer()
    serializer._update_instance_fields(
        solicitacao_desatualizada, {"com_ocorrencias": True}
    )

    solicitacao.refresh_from_db()
    assert solicitacao.status == novo_status
    assert solicitacao.com_ocorrencias is True


def test_autosave_da_medicao_nao_sobrescreve_status():
    """O salvamento dos valores de um período não pode reverter o status."""
    usuario = UsuarioFactory.create()
    solicitacao = SolicitacaoMedicaoInicialFactory.create()
    medicao = MedicaoFactory.create(solicitacao_medicao_inicial=solicitacao)
    medicao_desatualizada = Medicao.objects.get(pk=medicao.pk)
    novo_status = Medicao.workflow_class.MEDICAO_ENVIADA_PELA_UE
    medicao.status = novo_status
    medicao.save(update_fields=["status"])

    serializer = MedicaoCreateUpdateSerializer(
        context=_serializer_recreio_context(usuario)
    )
    serializer.update(medicao_desatualizada, {"valores_medicao": []})

    medicao.refresh_from_db()
    assert medicao.status == novo_status


def _cria_contrato_imr(escola):
    edital = baker.make("Edital", eh_imr=True)
    contrato = baker.make(
        "Contrato",
        numero="EDITAL IMR TESTE",
        edital=edital,
        encerrado=False,
    )
    contrato.lotes.add(escola.lote)
    return contrato


def _serializer_finalizacao_context(finaliza_medicao=True):
    class FakeRequest:
        data = {"finaliza_medicao": finaliza_medicao}

    return {"request": FakeRequest()}


def test_valida_ocorrencia_obrigatoria_erro_quando_imr_sem_ocorrencia(escola):
    _cria_contrato_imr(escola)
    solicitacao = SolicitacaoMedicaoInicialFactory.create(escola=escola)
    serializer = SolicitacaoMedicaoInicialCreateSerializer(
        context=_serializer_finalizacao_context()
    )

    with pytest.raises(serializers.ValidationError) as excinfo:
        serializer._valida_ocorrencia_obrigatoria(
            solicitacao, {"com_ocorrencias": True}
        )

    assert excinfo.value.detail == [
        {
            "periodo_escolar": "OCORRENCIAS",
            "erro": "Falta anexar o arquivo em PDF",
        },
        {
            "periodo_escolar": "OCORRENCIAS",
            "erro": "Falta anexar o arquivo em Excel",
        },
    ]


@pytest.mark.parametrize(
    "extensao, tipo",
    [
        ("xls", "application/vnd.ms-excel"),
        (
            "xlsx",
            (
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
        ),
        ("xlsm", "application/vnd.ms-excel.sheet.macroEnabled.12"),
    ],
)
def test_valida_ocorrencia_obrigatoria_permite_quando_ha_pdf_e_excel(
    escola, extensao, tipo
):
    _cria_contrato_imr(escola)
    solicitacao = SolicitacaoMedicaoInicialFactory.create(escola=escola)
    contexto = _serializer_finalizacao_context()
    contexto["request"].data["anexos"] = json.dumps(
        [
            {
                "nome": "ocorrencias.pdf",
                "base64": "data:application/pdf;base64,JVBERi0xLjQKVGVzdGU=",
            },
            {
                "nome": f"ocorrencias.{extensao}",
                "base64": f"data:{tipo};base64,UGxhbmlsaGE=",
            },
        ]
    )
    serializer = SolicitacaoMedicaoInicialCreateSerializer(context=contexto)

    serializer._valida_ocorrencia_obrigatoria(
        solicitacao, {"com_ocorrencias": True}
    )


def test_valida_ocorrencia_obrigatoria_ignora_escola_sem_imr(escola):
    solicitacao = SolicitacaoMedicaoInicialFactory.create(escola=escola)
    serializer = SolicitacaoMedicaoInicialCreateSerializer(
        context=_serializer_finalizacao_context()
    )

    serializer._valida_ocorrencia_obrigatoria(
        solicitacao, {"com_ocorrencias": True}
    )


def test_valida_ocorrencia_obrigatoria_ignora_sem_finalizacao(escola):
    _cria_contrato_imr(escola)
    solicitacao = SolicitacaoMedicaoInicialFactory.create(escola=escola)
    serializer = SolicitacaoMedicaoInicialCreateSerializer(
        context=_serializer_finalizacao_context(finaliza_medicao=False)
    )

    serializer._valida_ocorrencia_obrigatoria(
        solicitacao, {"com_ocorrencias": True}
    )


@pytest.mark.parametrize("dados", [{"com_ocorrencias": False}, {}])
def test_valida_ocorrencia_obrigatoria_dispensa_anexos_sem_ocorrencias(
    escola, dados
):
    _cria_contrato_imr(escola)
    solicitacao = SolicitacaoMedicaoInicialFactory.create(escola=escola)
    serializer = SolicitacaoMedicaoInicialCreateSerializer(
        context=_serializer_finalizacao_context()
    )

    resultado = serializer._valida_ocorrencia_obrigatoria(solicitacao, dados)

    assert resultado is None


def test_valida_ocorrencia_obrigatoria_ignora_contrato_imr_encerrado(escola):
    contrato = _cria_contrato_imr(escola)
    contrato.encerrado = True
    contrato.save(update_fields=["encerrado"])
    solicitacao = SolicitacaoMedicaoInicialFactory.create(escola=escola)
    serializer = SolicitacaoMedicaoInicialCreateSerializer(
        context=_serializer_finalizacao_context()
    )

    serializer._valida_ocorrencia_obrigatoria(
        solicitacao, {"com_ocorrencias": True}
    )


def test_valida_ocorrencia_obrigatoria_ignora_finalizacao_nao_informada(
    escola,
):
    _cria_contrato_imr(escola)
    solicitacao = SolicitacaoMedicaoInicialFactory.create(escola=escola)
    contexto = _serializer_finalizacao_context()
    contexto["request"].data.pop("finaliza_medicao")
    serializer = SolicitacaoMedicaoInicialCreateSerializer(context=contexto)

    serializer._valida_ocorrencia_obrigatoria(
        solicitacao, {"com_ocorrencias": True}
    )


def test_valida_ocorrencia_obrigatoria_rejeita_json_invalido(escola):
    _cria_contrato_imr(escola)
    solicitacao = SolicitacaoMedicaoInicialFactory.create(escola=escola)
    contexto = _serializer_finalizacao_context()
    contexto["request"].data["anexos"] = "json invalido"
    serializer = SolicitacaoMedicaoInicialCreateSerializer(context=contexto)

    with pytest.raises(serializers.ValidationError) as erro:
        serializer._valida_ocorrencia_obrigatoria(
            solicitacao, {"com_ocorrencias": True}
        )

    assert erro.value.detail == {"anexos": "Formato inválido para os anexos."}


@pytest.mark.parametrize(
    "tipo_anexo, mensagens",
    [
        (
            None,
            [
                "Falta anexar o arquivo em PDF",
                "Falta anexar o arquivo em Excel",
            ],
        ),
        ("pdf", ["Falta anexar o arquivo em Excel"]),
        ("xls", ["Falta anexar o arquivo em PDF"]),
    ],
)
def test_finaliza_medicao_imr_preserva_status_quando_faltam_anexos(
    escola, tipo_anexo, mensagens
):
    _cria_contrato_imr(escola)
    fluxo = SolicitacaoMedicaoInicial.workflow_class
    status_inicial = fluxo.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
    solicitacao = SolicitacaoMedicaoInicialFactory.create(
        escola=escola,
        recreio_nas_ferias=None,
        status=status_inicial,
    )
    contexto = _serializer_finalizacao_context()
    anexos = []
    if tipo_anexo == "pdf":
        anexos.append(
            {
                "nome": "ocorrencias.pdf",
                "base64": "data:application/pdf;base64,JVBERi0xLjQKVGVzdGU=",
            }
        )
    elif tipo_anexo == "xls":
        anexos.append(
            {
                "nome": "ocorrencias.xls",
                "base64": "data:application/vnd.ms-excel;base64,UGxhbmlsaGE=",
            }
        )
    contexto["request"].data["anexos"] = json.dumps(anexos)
    serializer = SolicitacaoMedicaoInicialCreateSerializer(context=contexto)

    with patch.object(solicitacao, "ue_envia") as enviar_medicao:
        with pytest.raises(serializers.ValidationError) as erro:
            serializer._finaliza_medicao_se_necessario(
                solicitacao, {"com_ocorrencias": True}, None
            )

        enviar_medicao.assert_not_called()

    assert erro.value.detail == [
        {"periodo_escolar": "OCORRENCIAS", "erro": mensagem}
        for mensagem in mensagens
    ]
    solicitacao.refresh_from_db()
    assert solicitacao.status == status_inicial
