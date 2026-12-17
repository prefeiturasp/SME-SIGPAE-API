"""Visibilidade das Medições Iniciais para o perfil Terceirizada.

Na transferência de lote a medição do mês é dividida em duas, cada uma com a
sua empresa. Cada empresa só vê a sua; medições sem empresa gravada
continuam visíveis para todas.
"""

import datetime
from unittest.mock import patch

import pytest
from model_bakery import baker
from rest_framework import status
from rest_framework.test import APIClient

from src.dados_comuns.constants import ADMINISTRADOR_EMPRESA, DJANGO_ADMIN_PASSWORD
from src.dados_comuns.fluxo_status import SolicitacaoMedicaoInicialWorkflow
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.medicao_inicial.models import SolicitacaoMedicaoInicial
from src.perfil.models import Perfil

pytestmark = pytest.mark.django_db

URL = "/medicao-inicial/solicitacao-medicao-inicial/"
VIEWSETS = "src.medicao_inicial.api.viewsets"
APROVADA_DRE = SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_DRE


def _client_da_empresa(django_user_model, empresa, email):
    usuario = django_user_model.objects.create_user(
        username=email,
        password=DJANGO_ADMIN_PASSWORD,
        email=email,
        registro_funcional=email[:7],
    )
    perfil, _ = Perfil.objects.get_or_create(
        nome=ADMINISTRADOR_EMPRESA, defaults={"ativo": True}
    )
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=empresa,
        perfil=perfil,
        data_inicial=datetime.date.today(),
        ativo=True,
    )
    client = APIClient()
    client.login(username=email, password=DJANGO_ADMIN_PASSWORD)
    return client


@pytest.fixture
def empresa_anterior(escola):
    return escola.lote.terceirizada


@pytest.fixture
def empresa_nova():
    return baker.make("Terceirizada", nome_fantasia="EMPRESA NOVA")


@pytest.fixture
def client_anterior(django_user_model, empresa_anterior):
    return _client_da_empresa(django_user_model, empresa_anterior, "1000001@a.com")


@pytest.fixture
def client_nova(django_user_model, empresa_nova):
    return _client_da_empresa(django_user_model, empresa_nova, "2000002@n.com")


def _cria_solicitacao(escola, empresa, **kwargs):
    dados = {"mes": "06", "ano": "2026", "status": APROVADA_DRE, **kwargs}
    solicitacao = baker.make(
        SolicitacaoMedicaoInicial,
        escola=escola,
        rastro_terceirizada=empresa,
        rastro_lote=escola.lote,
        **dados,
    )
    baker.make(LogSolicitacoesUsuario, uuid_original=solicitacao.uuid)
    return solicitacao


@pytest.fixture
def medicao_anterior(escola, empresa_anterior):
    return _cria_solicitacao(
        escola, empresa_anterior, data_final=datetime.date(2026, 6, 17)
    )


@pytest.fixture
def medicao_nova(escola, empresa_nova):
    return _cria_solicitacao(
        escola, empresa_nova, data_inicial=datetime.date(2026, 6, 18)
    )


@pytest.fixture
def medicoes(medicao_anterior, medicao_nova):
    return {"anterior": medicao_anterior, "nova": medicao_nova}


@pytest.fixture
def lote_transferido(escola, empresa_nova, medicoes):
    """Estado real após a transferência: o lote passa para a empresa nova."""
    escola.lote.terceirizada = empresa_nova
    escola.lote.save()


def _cria_itens(solicitacao):
    """Medição, valor, dia para corrigir e ocorrência da solicitação."""
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=baker.make("PeriodoEscolar"),
        grupo=None,
    )
    categoria = baker.make("CategoriaMedicao")
    return {
        "medicao": medicao,
        "valor": baker.make(
            "ValorMedicao", medicao=medicao, categoria_medicao=categoria, valor="10"
        ),
        "dia": baker.make(
            "DiaParaCorrigir",
            medicao=medicao,
            categoria_medicao=categoria,
            dia="01",
            habilitado_correcao=True,
        ),
        "ocorrencia": baker.make(
            "OcorrenciaMedicaoInicial", solicitacao_medicao_inicial=solicitacao
        ),
    }


def _uuids_dashboard(client, filtros=""):
    response = client.get(
        f"{URL}dashboard-resultados/?status=TODOS_OS_LANCAMENTOS&limit=50{filtros}"
    )
    assert response.status_code == status.HTTP_200_OK
    return {item["uuid"] for item in response.data["results"]["dados"]}


@pytest.mark.usefixtures("lote_transferido")
class TestAcompanhamento:
    @pytest.mark.parametrize("empresa", ["anterior", "nova"])
    def test_meses_anos_traz_so_a_opcao_da_empresa(self, request, empresa):
        client = request.getfixturevalue(f"client_{empresa}")
        terceirizada = request.getfixturevalue(f"empresa_{empresa}")

        response = client.get(f"{URL}meses-anos/?separar_medicoes_divididas=true")

        assert response.status_code == status.HTTP_200_OK
        assert [item["terceirizada"]["uuid"] for item in response.data["results"]] == [
            str(terceirizada.uuid)
        ]

    def test_historico_da_empresa_anterior_permanece(
        self, client_anterior, client_nova, escola, empresa_anterior
    ):
        historica = _cria_solicitacao(escola, empresa_anterior, mes="05")

        assert str(historica.uuid) in _uuids_dashboard(client_anterior)
        assert str(historica.uuid) not in _uuids_dashboard(client_nova)

    def test_outros_perfis_continuam_vendo_as_duas(
        self, client_autenticado_codae_medicao, medicoes
    ):
        assert _uuids_dashboard(client_autenticado_codae_medicao) == {
            str(medicao.uuid) for medicao in medicoes.values()
        }


@pytest.mark.usefixtures("lote_transferido")
class TestAcessoDireto:
    @pytest.mark.parametrize(
        "rota",
        [
            "periodos-grupos-medicao/?uuid_solicitacao=",
            "dias-frequencia-zerada/?uuid_solicitacao=",
        ],
    )
    def test_consultas_por_uuid(self, client_anterior, medicoes, rota):
        propria = client_anterior.get(f"{URL}{rota}{medicoes['anterior'].uuid}")
        outra = client_anterior.get(f"{URL}{rota}{medicoes['nova'].uuid}")

        assert propria.status_code == status.HTTP_200_OK
        assert outra.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.parametrize(
        "rota, item",
        [("valores-medicao", "valor"), ("dias-para-corrigir", "dia")],
    )
    def test_listas_de_itens_da_medicao(self, client_anterior, medicoes, rota, item):
        itens = {nome: _cria_itens(medicoes[nome])[item] for nome in medicoes}
        url = f"/medicao-inicial/{rota}/?uuid_solicitacao_medicao="

        propria = client_anterior.get(f"{url}{medicoes['anterior'].uuid}")
        outra = client_anterior.get(f"{url}{medicoes['nova'].uuid}")

        assert len(propria.data) == 1
        assert str(propria.data[0]["uuid"]) == str(itens["anterior"].uuid)
        assert outra.data == []

    @pytest.mark.parametrize("item", ["medicao", "ocorrencia"])
    def test_detalhe_dos_itens_da_medicao(self, client_anterior, medicoes, item):
        uuids = {nome: _cria_itens(medicoes[nome])[item].uuid for nome in medicoes}
        url = f"/medicao-inicial/{item}/"

        propria = client_anterior.get(f"{url}{uuids['anterior']}/")
        outra = client_anterior.get(f"{url}{uuids['nova']}/")

        assert propria.status_code == status.HTTP_200_OK
        assert outra.status_code == status.HTTP_404_NOT_FOUND

    def test_nao_lanca_na_medicao_de_outra_empresa(self, client_anterior, medicoes):
        periodo = baker.make("PeriodoEscolar", nome="INTEGRAL")

        response = client_anterior.post(
            "/medicao-inicial/medicao/",
            data={
                "solicitacao_medicao_inicial": str(medicoes["nova"].uuid),
                "periodo_escolar": periodo.nome,
            },
            format="json",
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert not medicoes["nova"].medicoes.exists()


@pytest.mark.usefixtures("lote_transferido")
class TestFiltroDeDRE:
    """A empresa que perdeu o lote ainda precisa escolher a DRE para consultar
    as próprias medições."""

    URL_DRES = "/diretorias-regionais-simplissima/"

    def _uuids(self, client, filtros=""):
        response = client.get(f"{self.URL_DRES}{filtros}")
        assert response.status_code == status.HTTP_200_OK
        return [item["uuid"] for item in response.data["results"]]

    def test_com_medicoes_inclui_dre_das_medicoes_da_empresa(
        self, client_anterior, escola, empresa_anterior
    ):
        _cria_solicitacao(escola, empresa_anterior, mes="05")
        baker.make("DiretoriaRegional", nome="DRE SEM MEDICAO")

        assert self._uuids(client_anterior) == []
        assert self._uuids(client_anterior, "?com_medicoes=true") == [
            str(escola.diretoria_regional.uuid)
        ]

    def test_com_medicoes_ignora_medicao_nao_aprovada_pela_dre(
        self, client_anterior, medicao_anterior
    ):
        SolicitacaoMedicaoInicial.objects.filter(pk=medicao_anterior.pk).update(
            status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_ENVIADA_PELA_UE
        )

        assert self._uuids(client_anterior, "?com_medicoes=true") == []

    def test_com_medicoes_mantem_dre_dos_lotes_atuais(
        self, client_nova, escola, empresa_nova
    ):
        SolicitacaoMedicaoInicial.objects.all().delete()
        contrato = baker.make(
            "Contrato",
            terceirizada=empresa_nova,
            edital=baker.make("Edital"),
            encerrado=False,
        )
        contrato.lotes.set([escola.lote])
        dre_do_lote = [str(escola.lote.diretoria_regional.uuid)]

        assert self._uuids(client_nova) == dre_do_lote
        assert self._uuids(client_nova, "?com_medicoes=true") == dre_do_lote
