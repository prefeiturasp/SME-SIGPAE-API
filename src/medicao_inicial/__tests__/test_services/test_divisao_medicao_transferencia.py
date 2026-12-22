import calendar
import datetime
from unittest.mock import patch
from uuid import uuid4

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

EM_PREENCHIMENTO = (
    SolicitacaoMedicaoInicialWorkflow.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
)
VIRADA = datetime.date(2026, 6, 18)
VIRADA_DIA_1 = datetime.date(2026, 6, 1)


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
    def test_nao_divide(
        self, escola, medicao_junho, empresa_anterior, empresa_nova, cenario
    ):
        anterior, nova, virada = empresa_anterior, empresa_nova, VIRADA
        if cenario == "virada_no_dia_1":
            virada = VIRADA_DIA_1
        elif cenario == "sem_empresa_anterior":
            anterior = None
        else:
            nova = empresa_anterior

        assert (
            dividir_medicoes_por_transferencia_de_lote(
                escola.lote, anterior, nova, virada
            )
            == []
        )
        medicao_junho.refresh_from_db()
        assert medicao_junho.data_final is None
        assert _medicoes_de_junho(escola).count() == 1

    def test_nao_divide_escola_fora_do_escopo(
        self, escola, medicao_junho, empresa_anterior, empresa_nova
    ):
        escola.tipo_unidade = baker.make("TipoUnidadeEscolar", iniciais="CEMEI")
        escola.save()

        assert (
            dividir_medicoes_por_transferencia_de_lote(
                escola.lote, empresa_anterior, empresa_nova, VIRADA
            )
            == []
        )
        assert _medicoes_de_junho(escola).count() == 1

    def test_divide_escola_cei(
        self, escola, medicao_junho, empresa_anterior, empresa_nova
    ):
        escola.tipo_unidade = baker.make("TipoUnidadeEscolar", iniciais="CEI DIRET")
        escola.save()

        novas = dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        )

        assert len(novas) == 1
        medicao_junho.refresh_from_db()
        assert medicao_junho.rastro_terceirizada == empresa_anterior
        assert medicao_junho.data_final == datetime.date(2026, 6, 17)
        assert novas[0].rastro_terceirizada == empresa_nova
        assert novas[0].data_inicial == VIRADA
        assert _medicoes_de_junho(escola).count() == 2

    def test_sem_medicao_no_mes_nao_faz_nada(
        self, escola, empresa_anterior, empresa_nova, usuario_admin
    ):
        assert (
            dividir_medicoes_por_transferencia_de_lote(
                escola.lote, empresa_anterior, empresa_nova, VIRADA
            )
            == []
        )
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

        assert (
            dividir_medicoes_por_transferencia_de_lote(
                escola.lote, empresa_anterior, empresa_nova, VIRADA
            )
            == []
        )


class TestViradaNoDia1:
    """No dia 1 não há o que dividir: o mês inteiro é da empresa nova."""

    @pytest.mark.parametrize("iniciais", ["EMEF", "CEI DIRET"])
    @pytest.mark.parametrize("com_rastro", [True, False])
    def test_medicao_do_mes_passa_para_a_empresa_nova(
        self,
        escola,
        medicao_junho,
        empresa_anterior,
        empresa_nova,
        iniciais,
        com_rastro,
    ):
        escola.tipo_unidade = baker.make("TipoUnidadeEscolar", iniciais=iniciais)
        escola.save()
        if not com_rastro:
            SolicitacaoMedicaoInicial.objects.filter(pk=medicao_junho.pk).update(
                rastro_terceirizada=None
            )

        escola.lote.transferir_lote(empresa_nova, data_da_virada=VIRADA_DIA_1)

        medicao = _medicoes_de_junho(escola).get()
        assert medicao == medicao_junho
        assert medicao.rastro_terceirizada == empresa_nova
        assert medicao.data_inicial is None
        assert medicao.data_final is None

    def test_nao_altera_outros_meses_nem_recreio(
        self, escola, medicao_junho, empresa_anterior, empresa_nova
    ):
        maio = baker.make(
            SolicitacaoMedicaoInicial,
            escola=escola,
            mes="05",
            ano="2026",
            rastro_terceirizada=empresa_anterior,
        )
        recreio = baker.make(
            SolicitacaoMedicaoInicial,
            escola=escola,
            mes="06",
            ano="2026",
            recreio_nas_ferias=baker.make("RecreioNasFerias"),
            rastro_terceirizada=empresa_anterior,
        )

        escola.lote.transferir_lote(empresa_nova, data_da_virada=VIRADA_DIA_1)

        maio.refresh_from_db()
        recreio.refresh_from_db()
        assert maio.rastro_terceirizada == empresa_anterior
        assert recreio.rastro_terceirizada == empresa_anterior

    @pytest.mark.parametrize("iniciais", ["CEMEI", "EMEBS"])
    def test_nao_altera_escola_fora_do_escopo(
        self, escola, medicao_junho, empresa_anterior, empresa_nova, iniciais
    ):
        escola.tipo_unidade = baker.make("TipoUnidadeEscolar", iniciais=iniciais)
        escola.save()

        escola.lote.transferir_lote(empresa_nova, data_da_virada=VIRADA_DIA_1)

        medicao_junho.refresh_from_db()
        assert medicao_junho.rastro_terceirizada == empresa_anterior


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


class TestMesReferenciaPorTerceirizada:
    URL = "/medicao-inicial/solicitacao-medicao-inicial/"

    @pytest.fixture
    def outra_empresa(self):
        return baker.make("Terceirizada", nome_fantasia="OUTRA EMPRESA")

    @pytest.fixture
    def medicoes(
        self, escola, medicao_junho, empresa_anterior, empresa_nova, outra_empresa
    ):
        """Medição dividida da escola e a não dividida de outro lote da DRE."""
        dividir_medicoes_por_transferencia_de_lote(
            escola.lote, empresa_anterior, empresa_nova, VIRADA
        )
        medicao_normal = baker.make(
            SolicitacaoMedicaoInicial,
            escola=baker.make(
                "Escola",
                lote=baker.make("Lote", terceirizada=outra_empresa),
                diretoria_regional=escola.diretoria_regional,
                tipo_unidade=escola.tipo_unidade,
            ),
            mes="06",
            ano="2026",
            rastro_terceirizada=outra_empresa,
            status=EM_PREENCHIMENTO,
        )
        for solicitacao in SolicitacaoMedicaoInicial.objects.filter(
            mes="06", ano="2026"
        ):
            baker.make(LogSolicitacoesUsuario, uuid_original=solicitacao.uuid)
        return medicao_normal

    def _junho(self, response):
        return [
            item
            for item in response.data["results"]
            if (item["mes"], item["ano"]) == ("06", "2026")
        ]

    def test_meses_anos_sem_parametro_mantem_uma_opcao_por_mes(
        self, client_autenticado_codae_medicao, medicoes
    ):
        response = client_autenticado_codae_medicao.get(f"{self.URL}meses-anos/")

        assert response.status_code == status.HTTP_200_OK
        junho = self._junho(response)
        assert len(junho) == 1
        assert "terceirizada" not in junho[0]

    def test_meses_anos_lista_somente_as_empresas_das_medicoes_divididas(
        self,
        client_autenticado_codae_medicao,
        medicoes,
        empresa_anterior,
        empresa_nova,
    ):
        response = client_autenticado_codae_medicao.get(
            f"{self.URL}meses-anos/?separar_medicoes_divididas=true"
        )

        assert response.status_code == status.HTTP_200_OK
        assert [item["terceirizada"] for item in self._junho(response)] == [
            {
                "uuid": str(empresa_nova.uuid),
                "nome_fantasia": empresa_nova.nome_fantasia,
            },
            {
                "uuid": str(empresa_anterior.uuid),
                "nome_fantasia": empresa_anterior.nome_fantasia,
            },
        ]

    @pytest.mark.parametrize("empresa", ["empresa_anterior", "empresa_nova"])
    def test_dashboard_traz_as_nao_divididas_e_a_dividida_da_terceirizada(
        self, request, client_autenticado_codae_medicao, medicoes, empresa
    ):
        terceirizada = request.getfixturevalue(empresa)

        response = client_autenticado_codae_medicao.get(
            f"{self.URL}dashboard-resultados/?status=TODOS_OS_LANCAMENTOS"
            f"&mes_ano=06_2026&terceirizada_medicao_dividida={terceirizada.uuid}"
            "&limit=50"
        )

        assert response.status_code == status.HTTP_200_OK
        dividida = SolicitacaoMedicaoInicial.objects.get(
            mes="06", ano="2026", rastro_terceirizada=terceirizada
        )
        assert {item["uuid"] for item in response.data["results"]["dados"]} == {
            str(dividida.uuid),
            str(medicoes.uuid),
        }

    def test_dashboard_com_terceirizada_inexistente_nao_traz_medicoes(
        self, client_autenticado_codae_medicao, medicoes
    ):
        response = client_autenticado_codae_medicao.get(
            f"{self.URL}dashboard-resultados/?status=TODOS_OS_LANCAMENTOS"
            f"&mes_ano=06_2026&terceirizada_medicao_dividida={uuid4()}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["results"]["total"] == 0

    def _gerar_relatorio_unificado(self, client, escola, parametros_extras=""):
        grupo = baker.make("GrupoUnidadeEscolar")
        grupo.tipos_unidades.set([escola.tipo_unidade])
        with patch(
            "src.medicao_inicial.api.viewsets.gera_pdf_relatorio_unificado_async.delay"
        ) as delay:
            response = client.get(
                f"{self.URL}relatorio-unificado/?mes=06&ano=2026"
                f"&status={EM_PREENCHIMENTO}"
                f"&dre={escola.diretoria_regional.uuid}"
                f"&grupo_escolar={grupo.uuid}{parametros_extras}"
            )
        return response, delay

    @pytest.mark.parametrize("empresa", ["empresa_anterior", "empresa_nova"])
    def test_relatorio_unificado_traz_as_nao_divididas_e_a_dividida_da_terceirizada(
        self, request, client_autenticado_codae_medicao, medicoes, escola, empresa
    ):
        terceirizada = request.getfixturevalue(empresa)

        response, delay = self._gerar_relatorio_unificado(
            client_autenticado_codae_medicao,
            escola,
            f"&terceirizada_medicao_dividida={terceirizada.uuid}",
        )

        assert response.status_code == status.HTTP_200_OK
        dividida = _medicoes_de_junho(escola).get(rastro_terceirizada=terceirizada)
        assert set(delay.call_args.kwargs["ids_solicitacoes"]) == {
            dividida.uuid,
            medicoes.uuid,
        }

    def test_relatorio_unificado_sem_terceirizada_traz_todas_as_medicoes_do_mes(
        self, client_autenticado_codae_medicao, medicoes, escola
    ):
        response, delay = self._gerar_relatorio_unificado(
            client_autenticado_codae_medicao, escola
        )

        assert response.status_code == status.HTTP_200_OK
        assert set(delay.call_args.kwargs["ids_solicitacoes"]) == {
            medicoes.uuid,
            *_medicoes_de_junho(escola).values_list("uuid", flat=True),
        }
        assert len(delay.call_args.kwargs["ids_solicitacoes"]) == 3

    def _exportar_consolidado(self, client, escola, parametros_extras=""):
        grupo = baker.make("GrupoUnidadeEscolar")
        grupo.tipos_unidades.set([escola.tipo_unidade])
        with patch(
            "src.medicao_inicial.api.viewsets.exporta_relatorio_consolidado_xlsx.delay"
        ) as delay:
            response = client.get(
                f"{self.URL}relatorio-consolidado/exportar-xlsx/?mes=06&ano=2026"
                f"&status={EM_PREENCHIMENTO}"
                f"&dre={escola.diretoria_regional.uuid}"
                f"&grupo_escolar={grupo.uuid}{parametros_extras}"
            )
        assert response.status_code == status.HTTP_200_OK
        return delay.call_args.kwargs["solicitacoes"]

    @pytest.mark.parametrize("empresa", ["empresa_anterior", "empresa_nova"])
    def test_consolidado_xlsx_traz_as_nao_divididas_e_a_dividida_da_terceirizada(
        self, request, client_autenticado_codae_medicao, medicoes, escola, empresa
    ):
        terceirizada = request.getfixturevalue(empresa)

        solicitacoes = self._exportar_consolidado(
            client_autenticado_codae_medicao,
            escola,
            f"&terceirizada_medicao_dividida={terceirizada.uuid}",
        )

        dividida = SolicitacaoMedicaoInicial.objects.get(
            mes="06", ano="2026", rastro_terceirizada=terceirizada
        )
        assert set(solicitacoes) == {dividida.uuid, medicoes.uuid}

    def test_consolidado_xlsx_sem_terceirizada_traz_todas_as_medicoes_do_mes(
        self, client_autenticado_codae_medicao, medicoes, escola
    ):
        solicitacoes = self._exportar_consolidado(
            client_autenticado_codae_medicao, escola
        )

        assert len(solicitacoes) == 3

    def test_dashboard_sem_terceirizada_traz_todas_as_medicoes_do_mes(
        self, client_autenticado_codae_medicao, medicoes
    ):
        response = client_autenticado_codae_medicao.get(
            f"{self.URL}dashboard-resultados/?status=TODOS_OS_LANCAMENTOS"
            "&mes_ano=06_2026&limit=50"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["results"]["total"] == 3

    def _periodo_lancamento(self, client, parametros):
        response = client.get(
            f"{self.URL}dashboard-resultados/?status=TODOS_OS_LANCAMENTOS"
            f"&limit=50{parametros}"
        )
        assert response.status_code == status.HTTP_200_OK
        return response.data["results"]["periodo_lancamento"]

    @pytest.mark.parametrize(
        "empresa, periodo",
        [
            ("empresa_nova", ("2026-06-18", "2026-06-30")),
            ("empresa_anterior", ("2026-06-01", "2026-06-17")),
        ],
    )
    def test_dashboard_periodo_lancamento_da_metade_da_terceirizada(
        self,
        request,
        client_autenticado_codae_medicao,
        medicoes,
        escola,
        empresa,
        periodo,
    ):
        terceirizada = request.getfixturevalue(empresa)

        assert self._periodo_lancamento(
            client_autenticado_codae_medicao,
            f"&mes_ano=06_2026&escola={escola.codigo_eol}"
            f"&terceirizada_medicao_dividida={terceirizada.uuid}",
        ) == {"data_inicial": periodo[0], "data_final": periodo[1]}

    def test_dashboard_periodo_lancamento_com_nao_divididas_e_o_mes_inteiro(
        self, client_autenticado_codae_medicao, medicoes, empresa_nova
    ):
        assert self._periodo_lancamento(
            client_autenticado_codae_medicao,
            f"&mes_ano=06_2026&terceirizada_medicao_dividida={empresa_nova.uuid}",
        ) == {"data_inicial": "2026-06-01", "data_final": "2026-06-30"}

    def test_dashboard_periodo_lancamento_nulo_sem_resultados(
        self, client_autenticado_codae_medicao, medicoes
    ):
        assert (
            self._periodo_lancamento(
                client_autenticado_codae_medicao, "&mes_ano=07_2026"
            )
            is None
        )
