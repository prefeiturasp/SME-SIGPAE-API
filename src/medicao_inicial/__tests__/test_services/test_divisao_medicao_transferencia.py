import calendar
import datetime

import pytest
from dateutil.relativedelta import relativedelta
from model_bakery import baker
from rest_framework import status

from src.dados_comuns.fluxo_status import SolicitacaoMedicaoInicialWorkflow
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.medicao_inicial.models import Responsavel, SolicitacaoMedicaoInicial
from src.medicao_inicial.services.divisao_medicao_transferencia import (
    dividir_medicoes_por_transferencia_de_lote,
)
from src.medicao_inicial.tasks import buscar_solicitacao_mes_anterior

pytestmark = pytest.mark.django_db

EM_PREENCHIMENTO = SolicitacaoMedicaoInicialWorkflow.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
VIRADA = datetime.date(2026, 6, 18)


@pytest.fixture
def empresa_anterior(escola):
    return escola.lote.terceirizada


@pytest.fixture
def empresa_nova():
    return baker.make("Terceirizada", nome_fantasia="EMPRESA NOVA")


@pytest.fixture
def medicao_junho(escola, empresa_anterior, usuario_admin):
    contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    medicao = baker.make(
        SolicitacaoMedicaoInicial,
        escola=escola,
        mes="06",
        ano="2026",
        criado_por=usuario_admin,
        rastro_terceirizada=empresa_anterior,
        status=EM_PREENCHIMENTO,
    )
    medicao.tipos_contagem_alimentacao.set([contagem])
    baker.make(
        Responsavel,
        solicitacao_medicao_inicial=medicao,
        nome="Fulano",
        rf="1234567",
    )
    return medicao


def _medicoes_de_junho(escola):
    return SolicitacaoMedicaoInicial.objects.filter(
        escola=escola, mes="06", ano="2026", recreio_nas_ferias__isnull=True
    )


class TestDividirMedicoes:
    def test_divide_a_medicao_do_mes_entre_as_empresas(
        self, escola, medicao_junho, empresa_anterior, empresa_nova
    ):
        novas = dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        )

        assert len(novas) == 1
        nova = novas[0]
        medicao_junho.refresh_from_db()
        nova.refresh_from_db()

        assert medicao_junho.rastro_terceirizada == empresa_anterior
        assert medicao_junho.data_inicial is None
        assert medicao_junho.data_final == datetime.date(2026, 6, 17)
        assert medicao_junho.status == EM_PREENCHIMENTO

        assert nova.rastro_terceirizada == empresa_nova
        assert nova.data_inicial == VIRADA
        assert nova.data_final is None
        assert nova.status == EM_PREENCHIMENTO
        assert nova.rastro_lote == escola.lote
        assert nova.criado_por == medicao_junho.criado_por
        assert list(nova.tipos_contagem_alimentacao.all()) == list(
            medicao_junho.tipos_contagem_alimentacao.all()
        )
        assert nova.responsaveis.filter(nome="Fulano", rf="1234567").exists()
        assert LogSolicitacoesUsuario.objects.filter(uuid_original=nova.uuid).exists()

        assert _medicoes_de_junho(escola).count() == 2

    def test_e_idempotente(self, escola, medicao_junho, empresa_anterior, empresa_nova):
        dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        )
        novas = dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        )

        assert novas == []
        assert _medicoes_de_junho(escola).count() == 2

    def test_original_sem_rastro_recebe_a_empresa_anterior(
        self, escola, medicao_junho, empresa_anterior, empresa_nova
    ):
        SolicitacaoMedicaoInicial.objects.filter(pk=medicao_junho.pk).update(
            rastro_terceirizada=None
        )

        dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        )

        medicao_junho.refresh_from_db()
        assert medicao_junho.rastro_terceirizada == empresa_anterior
        assert medicao_junho.data_final == datetime.date(2026, 6, 17)

    @pytest.mark.parametrize(
        "cenario",
        ["virada_no_dia_1", "sem_empresa_anterior", "mesma_empresa"],
    )
    def test_nao_divide(self, escola, medicao_junho, empresa_anterior, empresa_nova, cenario):
        anterior, nova, virada = empresa_anterior, empresa_nova, VIRADA
        if cenario == "virada_no_dia_1":
            virada = datetime.date(2026, 6, 1)
        elif cenario == "sem_empresa_anterior":
            anterior = None
        else:
            nova = empresa_anterior

        assert dividir_medicoes_por_transferencia_de_lote(
            escola.lote, anterior, nova, virada
        ) == []
        medicao_junho.refresh_from_db()
        assert medicao_junho.data_final is None
        assert _medicoes_de_junho(escola).count() == 1

    def test_nao_divide_escola_que_nao_e_emef(
        self, escola, medicao_junho, empresa_anterior, empresa_nova
    ):
        escola.tipo_unidade = baker.make("TipoUnidadeEscolar", iniciais="CEI DIRET")
        escola.save()

        assert dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        ) == []
        assert _medicoes_de_junho(escola).count() == 1

    def test_sem_medicao_no_mes_nao_faz_nada(
        self, escola, empresa_anterior, empresa_nova, usuario_admin
    ):
        assert dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        ) == []
        assert not _medicoes_de_junho(escola).exists()

    def test_nao_divide_medicao_de_recreio(
        self, escola, empresa_anterior, empresa_nova, usuario_admin
    ):
        baker.make(
            SolicitacaoMedicaoInicial,
            escola=escola,
            mes="06",
            ano="2026",
            recreio_nas_ferias=baker.make("RecreioNasFerias"),
        )

        assert dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        ) == []


class TestTransferirLote:
    def test_transferir_lote_divide_as_medicoes(
        self, escola, medicao_junho, empresa_anterior, empresa_nova
    ):
        escola.lote.transferir_lote(empresa_nova, data_da_virada=VIRADA)

        assert set(
            _medicoes_de_junho(escola).values_list("rastro_terceirizada", flat=True)
        ) == {empresa_anterior.id, empresa_nova.id}


class TestHookInicioFluxo:
    def test_medicao_sem_rastro_recebe_a_empresa_do_lote(self, escola, usuario_admin):
        medicao = baker.make(
            SolicitacaoMedicaoInicial, escola=escola, mes="07", ano="2026"
        )

        medicao.inicia_fluxo(user=usuario_admin)

        medicao.refresh_from_db()
        assert medicao.rastro_terceirizada == escola.lote.terceirizada
        assert medicao.rastro_lote == escola.lote

    def test_medicao_com_rastro_preserva_a_empresa(
        self, escola, empresa_nova, usuario_admin
    ):
        medicao = baker.make(
            SolicitacaoMedicaoInicial,
            escola=escola,
            mes="07",
            ano="2026",
            rastro_terceirizada=empresa_nova,
        )

        medicao.inicia_fluxo(user=usuario_admin)

        medicao.refresh_from_db()
        assert medicao.rastro_terceirizada == empresa_nova


class TestBuscarSolicitacaoMesAnterior:
    def test_mes_dividido_retorna_a_medicao_da_empresa_nova(
        self, escola, medicao_junho, empresa_anterior, empresa_nova
    ):
        nova = dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        )[0]

        assert buscar_solicitacao_mes_anterior(escola, VIRADA) == nova

    def test_mes_normal_retorna_a_unica_medicao(self, escola, medicao_junho):
        assert buscar_solicitacao_mes_anterior(escola, VIRADA) == medicao_junho

    def test_sem_medicao_levanta_does_not_exist(self, escola):
        with pytest.raises(SolicitacaoMedicaoInicial.DoesNotExist):
            buscar_solicitacao_mes_anterior(escola, VIRADA)


class TestEndpointSolicitacoesLancadas:
    """O endpoint só lista medições do ano corrente/últimos 12 meses, então
    as datas são relativas ao mês atual (sem congelar o relógio)."""

    URL = "/medicao-inicial/solicitacao-medicao-inicial/solicitacoes-lancadas/"

    @pytest.fixture
    def virada(self):
        hoje = datetime.date.today()
        return datetime.date(hoje.year, hoje.month, 18)

    @pytest.fixture
    def medicoes(self, escola, empresa_anterior, empresa_nova, usuario_admin, virada):
        baker.make(
            SolicitacaoMedicaoInicial,
            escola=escola,
            mes=f"{virada.month:02d}",
            ano=str(virada.year),
            criado_por=usuario_admin,
            rastro_terceirizada=empresa_anterior,
            status=EM_PREENCHIMENTO,
        )
        dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, virada
        )
        # medição normal em preenchimento: nunca deve aparecer
        mes_anterior = virada - relativedelta(months=1)
        baker.make(
            SolicitacaoMedicaoInicial,
            escola=escola,
            mes=f"{mes_anterior.month:02d}",
            ano=str(mes_anterior.year),
            status=EM_PREENCHIMENTO,
        )

    def test_sem_parametro_mantem_comportamento(
        self, client_autenticado_da_escola, escola, medicoes
    ):
        response = client_autenticado_da_escola.get(f"{self.URL}?escola={escola.uuid}")

        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    def test_incluir_divididas_retorna_as_medicoes_divididas_em_preenchimento(
        self, client_autenticado_da_escola, escola, medicoes, empresa_nova, virada
    ):
        response = client_autenticado_da_escola.get(
            f"{self.URL}?escola={escola.uuid}&incluir_divididas=true"
        )

        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == 2
        for item in response.data:
            assert item["mes"] == f"{virada.month:02d}"
            assert item["status"] == EM_PREENCHIMENTO
            assert item["eh_medicao_dividida"] is True

        formato = "%d/%m/%Y"  # formato de data padrão da API
        ultimo_dia = virada.replace(
            day=calendar.monthrange(virada.year, virada.month)[1]
        )
        periodos = {
            (
                item["terceirizada_responsavel"]["nome_fantasia"],
                item["data_inicio_apontamento"],
                item["data_fim_apontamento"],
            )
            for item in response.data
        }
        assert (
            empresa_nova.nome_fantasia,
            virada.strftime(formato),
            ultimo_dia.strftime(formato),
        ) in periodos
        assert (
            virada.replace(day=1).strftime(formato),
            datetime.date(virada.year, virada.month, 17).strftime(formato),
        ) in {p[1:] for p in periodos}
