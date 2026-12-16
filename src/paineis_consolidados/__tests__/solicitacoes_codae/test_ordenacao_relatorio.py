import datetime
import io

import pytest
from freezegun import freeze_time
from model_bakery import baker
from openpyxl import load_workbook
from rest_framework import status

from src.cardapio.alteracao_tipo_alimentacao.fixtures.factories.alteracao_tipo_alimentacao_factory import (
    AlteracaoCardapioFactory,
    DataIntervaloAlteracaoCardapioFactory,
    MotivoAlteracaoCardapioFactory,
)
from src.cardapio.alteracao_tipo_alimentacao_cemei.fixtures.factories.alteracao_tipo_alimentacao_cemei_factory import (
    AlteracaoCardapioCEMEIFactory,
    DataIntervaloAlteracaoCardapioCEMEIFactory,
)
from src.cardapio.inversao_dia_cardapio.fixtures.factories.inversao_cardapio_factory import (
    InversaoCardapioFactory,
)
from src.cardapio.suspensao_alimentacao.fixtures.factories.suspensao_alimentacao_factory import (
    GrupoSuspensaoAlimentacaoFactory,
    SuspensaoAlimentacaoFactory,
)
from src.cardapio.suspensao_alimentacao_cei.fixtures.factories.suspensao_alimentacao_cei_factory import (
    SuspensaoAlimentacaoDaCEIFactory,
)
from src.core.fixtures.factories.escola_factory import EscolaFactory, LoteFactory
from src.dados_comuns.fixtures.factories.dados_comuns_factories import (
    LogSolicitacoesUsuarioFactory,
)
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.inclusao_alimentacao.fixtures.factories.base_factory import (
    DiasMotivosInclusaoDeAlimentacaoCEIFactory,
    DiasMotivosInclusaoDeAlimentacaoCEMEIFactory,
    GrupoInclusaoAlimentacaoNormalFactory,
    InclusaoAlimentacaoContinuaFactory,
    InclusaoAlimentacaoDaCEIFactory,
    InclusaoAlimentacaoNormalFactory,
    InclusaoDeAlimentacaoCEMEIFactory,
    QuantidadePorPeriodoFactory,
)
from src.kit_lanche.fixtures.factories.base_factory import (
    SolicitacaoKitLancheAvulsaFactory,
    SolicitacaoKitLancheCEIAvulsaFactory,
    SolicitacaoKitLancheFactory,
)
from src.paineis_consolidados.models import MoldeConsolidado, SolicitacoesCODAE
from src.paineis_consolidados.utils.ordenacao_relatorio import (
    ORDEM_TIPOS_SOLICITACAO_RELATORIO,
    ordena_pela_sequencia_de_uuids,
    ordena_solicitacoes_relatorio,
)
from src.terceirizada.fixtures.factories.terceirizada_factory import EmpresaFactory

pytestmark = pytest.mark.django_db

URL_TELA = "/codae-solicitacoes/filtrar-solicitacoes-ga/"
URL_CARDS = "/codae-solicitacoes/filtrar-solicitacoes-cards-totalizadores/"
URL_XLSX = "/codae-solicitacoes/exportar-xlsx/"
URL_PDF = "/codae-solicitacoes/exportar-pdf/"
COLUNA_ID_SOLICITACAO_XLSX = 4
LINHA_INICIAL_DADOS_XLSX = 5
DATA_PADRAO = datetime.date(2025, 3, 10)
TIPOS_BASE_NA_ORDEM = [
    "KIT_LANCHE_AVULSA",
    "KIT_LANCHE_UNIFICADA",
    "INC_ALIMENTA",
    "ALT_CARDAPIO",
    "SUSP_ALIMENTACAO",
    "INC_ALIMENTA_CONTINUA",
    "INV_CARDAPIO",
]


def _kit_lanche_avulsa(data, **dados):
    return SolicitacaoKitLancheAvulsaFactory.create(
        solicitacao_kit_lanche=SolicitacaoKitLancheFactory.create(data=data),
        quantidade_alunos=10,
        **dados,
    )


def _kit_lanche_cei(data, **dados):
    return SolicitacaoKitLancheCEIAvulsaFactory.create(
        solicitacao_kit_lanche=SolicitacaoKitLancheFactory.create(data=data), **dados
    )


def _kit_lanche_cemei(data, **dados):
    return baker.make("SolicitacaoKitLancheCEMEI", data=data, **dados)


def _kit_lanche_unificada(data, escola, rastro_escola, outras_escolas=(), **dados):
    solicitacao = baker.make(
        "SolicitacaoKitLancheUnificada",
        solicitacao_kit_lanche=SolicitacaoKitLancheFactory.create(data=data),
        diretoria_regional=escola.diretoria_regional,
        **dados,
    )
    for escola_atendida in [escola, *outras_escolas]:
        baker.make(
            "EscolaQuantidade",
            solicitacao_unificada=solicitacao,
            escola=escola_atendida,
            quantidade_alunos=10,
        )
    return solicitacao


def _inclusao_normal(data, **dados):
    grupo = GrupoInclusaoAlimentacaoNormalFactory.create(**dados)
    InclusaoAlimentacaoNormalFactory.create(grupo_inclusao=grupo, data=data)
    QuantidadePorPeriodoFactory.create(
        grupo_inclusao_normal=grupo, inclusao_alimentacao_continua=None
    )
    return grupo


def _inclusao_continua(data, **dados):
    inclusao = InclusaoAlimentacaoContinuaFactory.create(
        data_inicial=data, data_final=data + datetime.timedelta(days=30), **dados
    )
    QuantidadePorPeriodoFactory.create(
        inclusao_alimentacao_continua=inclusao,
        grupo_inclusao_normal=None,
        dias_semana=[0, 1],
    )
    return inclusao


def _inclusao_cei(data, **dados):
    inclusao = InclusaoAlimentacaoDaCEIFactory.create(**dados)
    DiasMotivosInclusaoDeAlimentacaoCEIFactory.create(inclusao_cei=inclusao, data=data)
    return inclusao


def _inclusao_cemei(data, **dados):
    inclusao = InclusaoDeAlimentacaoCEMEIFactory.create(**dados)
    DiasMotivosInclusaoDeAlimentacaoCEMEIFactory.create(
        inclusao_alimentacao_cemei=inclusao, data=data
    )
    return inclusao


def _alteracao(data, **dados):
    alteracao = AlteracaoCardapioFactory.create(
        data_inicial=data, data_final=data, **dados
    )
    DataIntervaloAlteracaoCardapioFactory.create(
        alteracao_cardapio=alteracao, data=data
    )
    return alteracao


def _alteracao_cei(data, **dados):
    return baker.make(
        "AlteracaoCardapioCEI",
        data=data,
        motivo=MotivoAlteracaoCardapioFactory.create(),
        **dados,
    )


def _alteracao_cemei(data, **dados):
    alteracao = AlteracaoCardapioCEMEIFactory.create(
        data_inicial=data, data_final=data, **dados
    )
    DataIntervaloAlteracaoCardapioCEMEIFactory.create(
        alteracao_cardapio_cemei=alteracao, data=data
    )
    return alteracao


def _suspensao(data, **dados):
    grupo = GrupoSuspensaoAlimentacaoFactory.create(**dados)
    SuspensaoAlimentacaoFactory.create(grupo_suspensao=grupo, data=data)
    return grupo


def _suspensao_cei(data, **dados):
    return SuspensaoAlimentacaoDaCEIFactory.create(data=data, **dados)


def _inversao(data, data_para=None, **dados):
    return InversaoCardapioFactory.create(
        data_de_inversao=data,
        data_para_inversao=data_para or data + datetime.timedelta(days=1),
        **dados,
    )


CRIADORES = {
    "KIT_LANCHE_AVULSA": _kit_lanche_avulsa,
    "KIT_LANCHE_AVULSA_CEI": _kit_lanche_cei,
    "KIT_LANCHE_CEMEI": _kit_lanche_cemei,
    "KIT_LANCHE_UNIFICADA": _kit_lanche_unificada,
    "INC_ALIMENTA": _inclusao_normal,
    "INC_ALIMENTA_CEI": _inclusao_cei,
    "INC_ALIMENTA_CEMEI": _inclusao_cemei,
    "INC_ALIMENTA_CONTINUA": _inclusao_continua,
    "ALT_CARDAPIO": _alteracao,
    "ALT_CARDAPIO_CEI": _alteracao_cei,
    "ALT_CARDAPIO_CEMEI": _alteracao_cemei,
    "SUSP_ALIMENTACAO": _suspensao,
    "SUSP_ALIMENTACAO_CEI": _suspensao_cei,
    "INV_CARDAPIO": _inversao,
}


@pytest.fixture
def cliente_codae(client_autenticado_codae_paineis_consolidados):
    client, _ = client_autenticado_codae_paineis_consolidados
    return client


@pytest.fixture
def cria_escola(diretoria_regional):
    def _cria_escola(nome, nome_lote="LOTE 1"):
        lote = LoteFactory.create(
            nome=nome_lote,
            diretoria_regional=diretoria_regional,
            terceirizada=EmpresaFactory.create(),
        )
        return EscolaFactory.create(
            nome=nome, lote=lote, diretoria_regional=diretoria_regional
        )

    return _cria_escola


@pytest.fixture
def cria_solicitacao(client_autenticado_codae_paineis_consolidados):
    _, usuario = client_autenticado_codae_paineis_consolidados

    def _cria_solicitacao(tipo_doc, escola, data=DATA_PADRAO, **extras):
        eh_suspensao = tipo_doc.startswith("SUSP_ALIMENTACAO")
        solicitacao = CRIADORES[tipo_doc](
            data,
            escola=escola,
            rastro_escola=escola,
            rastro_lote=escola.lote,
            rastro_dre=escola.diretoria_regional,
            rastro_terceirizada=escola.lote.terceirizada,
            status="INFORMADO" if eh_suspensao else "CODAE_AUTORIZADO",
            **extras,
        )
        LogSolicitacoesUsuarioFactory.create(
            uuid_original=solicitacao.uuid,
            status_evento=(
                LogSolicitacoesUsuario.INICIO_FLUXO
                if eh_suspensao
                else LogSolicitacoesUsuario.CODAE_AUTORIZOU
            ),
            usuario=usuario,
        )
        return solicitacao

    return _cria_solicitacao


def _post(client, url, **filtros):
    response = client.post(
        url,
        content_type="application/json",
        data={"status": "AUTORIZADOS", "limit": 100, **filtros},
    )
    assert response.status_code == status.HTTP_200_OK
    return response.json()


def _tipos(resposta):
    return [solicitacao["tipo_doc"] for solicitacao in resposta["results"]]


def _uuids(resposta):
    return [solicitacao["uuid"] for solicitacao in resposta["results"]]


@freeze_time("2025-03-03 12:00:00")
class TestOrdenacaoNaTela:
    def test_tipos_seguem_ordem_predefinida(
        self, cliente_codae, cria_escola, cria_solicitacao
    ):
        escola = cria_escola("EMEF ALFA")
        for tipo_doc in reversed(TIPOS_BASE_NA_ORDEM):
            cria_solicitacao(tipo_doc, escola)

        resposta = _post(cliente_codae, URL_TELA)

        assert _tipos(resposta) == TIPOS_BASE_NA_ORDEM

    def test_mesmo_tipo_ordena_da_data_mais_antiga_para_a_mais_recente(
        self, cliente_codae, cria_escola, cria_solicitacao
    ):
        escola = cria_escola("EMEF ALFA")
        datas = ["2025-03-01", "2024-12-31", "2025-01-01", "2024-02-29"]
        uuids_por_data = {
            data: str(
                cria_solicitacao(
                    "INC_ALIMENTA", escola, datetime.date.fromisoformat(data)
                ).uuid
            )
            for data in datas
        }

        resposta = _post(cliente_codae, URL_TELA)

        assert _uuids(resposta) == [uuids_por_data[data] for data in sorted(datas)]

    def test_inversao_usa_a_menor_data_exibida_como_data_do_evento(
        self, cliente_codae, cria_escola, cria_solicitacao
    ):
        escola = cria_escola("EMEF ALFA")
        segunda = cria_solicitacao("INV_CARDAPIO", escola, datetime.date(2025, 3, 10))
        primeira = cria_solicitacao(
            "INV_CARDAPIO",
            escola,
            datetime.date(2025, 3, 20),
            data_para=datetime.date(2025, 3, 5),
        )

        resposta = _post(cliente_codae, URL_TELA)

        assert _uuids(resposta) == [str(primeira.uuid), str(segunda.uuid)]

    def test_mesma_data_desempata_por_criacao_e_depois_uuid(
        self, cliente_codae, cria_escola, cria_solicitacao
    ):
        escola = cria_escola("EMEF ALFA")
        with freeze_time("2025-02-02 12:00:00"):
            mesma_criacao = [
                str(cria_solicitacao("INC_ALIMENTA", escola).uuid) for _ in range(3)
            ]
        with freeze_time("2025-02-01 12:00:00"):
            mais_antiga = str(cria_solicitacao("INC_ALIMENTA", escola).uuid)

        resposta = _post(cliente_codae, URL_TELA)

        assert _uuids(resposta) == [mais_antiga, *sorted(mesma_criacao)]

    def test_ues_mantem_ordem_alfabetica_com_tipos_agrupados(
        self, cliente_codae, cria_escola, cria_solicitacao
    ):
        nomes = ["EMEF BETA", "CEI GAMA", "EMEF ALFA"]
        tipos = ["INV_CARDAPIO", "INC_ALIMENTA", "KIT_LANCHE_AVULSA"]
        for nome in nomes:
            escola = cria_escola(nome)
            for tipo_doc in tipos:
                cria_solicitacao(tipo_doc, escola)

        resposta = _post(cliente_codae, URL_TELA)

        assert [
            (solicitacao["escola_nome"], solicitacao["tipo_doc"])
            for solicitacao in resposta["results"]
        ] == [(nome, tipo) for nome in sorted(nomes) for tipo in reversed(tipos)]

    def test_ues_homonimas_nao_intercalam_solicitacoes(
        self, cliente_codae, cria_escola, cria_solicitacao
    ):
        for _ in range(2):
            escola = cria_escola("EMEF ALFA")
            cria_solicitacao("INV_CARDAPIO", escola)
            cria_solicitacao("KIT_LANCHE_AVULSA", escola)

        resposta = _post(cliente_codae, URL_TELA)

        assert _tipos(resposta) == ["KIT_LANCHE_AVULSA", "INV_CARDAPIO"] * 2

    def test_filtro_por_tipos_mantem_ordem_relativa(
        self, cliente_codae, cria_escola, cria_solicitacao
    ):
        escola = cria_escola("EMEF ALFA")
        for tipo_doc in TIPOS_BASE_NA_ORDEM:
            cria_solicitacao(tipo_doc, escola)

        resposta = _post(
            cliente_codae,
            URL_TELA,
            tipos_solicitacao=[
                "INV_CARDAPIO",
                "KIT_LANCHE_UNIFICADO",
                "SUSP_ALIMENTACAO",
            ],
        )

        assert _tipos(resposta) == [
            "KIT_LANCHE_UNIFICADA",
            "SUSP_ALIMENTACAO",
            "INV_CARDAPIO",
        ]

    def test_ordenacao_ocorre_antes_da_paginacao(
        self, cliente_codae, cria_escola, cria_solicitacao
    ):
        escola = cria_escola("EMEF ALFA")
        for tipo_doc in reversed(TIPOS_BASE_NA_ORDEM):
            cria_solicitacao(tipo_doc, escola)

        paginas = [
            _post(cliente_codae, URL_TELA, limit=3, offset=offset)
            for offset in (0, 3, 6)
        ]

        assert [
            tipo for pagina in paginas for tipo in _tipos(pagina)
        ] == TIPOS_BASE_NA_ORDEM
        assert {pagina["count"] for pagina in paginas} == {len(TIPOS_BASE_NA_ORDEM)}

    def test_variacoes_por_tipo_de_ue_ficam_na_posicao_do_tipo_base(
        self, cliente_codae, cria_escola, cria_solicitacao
    ):
        escola = cria_escola("CEMEI ALFA")
        data_final = datetime.date(2025, 3, 31)
        for indice, tipo_doc in enumerate(CRIADORES):
            cria_solicitacao(
                tipo_doc, escola, data_final - datetime.timedelta(days=indice)
            )

        resposta = _post(cliente_codae, URL_TELA)

        posicoes = [ORDEM_TIPOS_SOLICITACAO_RELATORIO[t] for t in _tipos(resposta)]
        assert posicoes == [1, 1, 1, 2, 3, 3, 3, 4, 4, 4, 5, 5, 6, 7]
        assert _tipos(resposta)[:3] == [
            "KIT_LANCHE_CEMEI",
            "KIT_LANCHE_AVULSA_CEI",
            "KIT_LANCHE_AVULSA",
        ]


@freeze_time("2025-03-03 12:00:00")
class TestConsistenciaEntreFormatos:
    @pytest.fixture
    def solicitacoes(self, cria_escola, cria_solicitacao):
        primeira_ue = cria_escola("CEMEI ALFA", nome_lote="LOTE 9")
        segunda_ue = cria_escola("EMEF BETA", nome_lote="LOTE 1")
        for escola in (segunda_ue, primeira_ue):
            for tipo_doc in reversed(CRIADORES):
                cria_solicitacao(tipo_doc, escola)
        cria_solicitacao(
            "KIT_LANCHE_UNIFICADA",
            segunda_ue,
            datetime.date(2025, 3, 1),
            outras_escolas=[primeira_ue],
        )

    @pytest.fixture
    def arquivos_gerados(self, monkeypatch):
        arquivos = {}

        def _guarda_arquivo(_, nome_arquivo, conteudo):
            arquivos[nome_arquivo] = conteudo

        def _guarda_solicitacoes_pdf(solicitacoes, _):
            arquivos["solicitacoes_pdf"] = solicitacoes
            return b""

        modulo = "src.paineis_consolidados.tasks"
        monkeypatch.setattr(f"{modulo}.atualiza_central_download", _guarda_arquivo)
        monkeypatch.setattr(f"{modulo}.build_pdf", _guarda_solicitacoes_pdf)
        return arquivos

    @staticmethod
    def _linhas_xlsx(arquivos):
        conteudo = arquivos["relatorio_solicitacoes_alimentacao.xlsx"]
        planilha = load_workbook(io.BytesIO(conteudo)).active
        return list(
            planilha.iter_rows(min_row=LINHA_INICIAL_DADOS_XLSX, values_only=True)
        )

    @pytest.mark.parametrize(
        "filtros",
        [
            {},
            {
                "tipos_solicitacao": [
                    "INV_CARDAPIO",
                    "KIT_LANCHE_UNIFICADO",
                    "SUSP_ALIMENTACAO",
                ]
            },
        ],
    )
    @pytest.mark.usefixtures("solicitacoes")
    def test_tela_excel_e_pdf_tem_a_mesma_sequencia(
        self, cliente_codae, arquivos_gerados, filtros
    ):
        resposta = _post(cliente_codae, URL_TELA, **filtros)
        _post(cliente_codae, URL_XLSX, **filtros)
        _post(cliente_codae, URL_PDF, **filtros)

        sequencia_tela = [item["id_externo"] for item in resposta["results"]]
        sequencia_xlsx = [
            linha[COLUNA_ID_SOLICITACAO_XLSX]
            for linha in self._linhas_xlsx(arquivos_gerados)
        ]
        sequencia_pdf = [
            solicitacao["id_externo"]
            for solicitacao in arquivos_gerados["solicitacoes_pdf"]
        ]
        assert len(sequencia_tela) == resposta["count"] == (9 if filtros else 29)
        assert sequencia_xlsx == sequencia_tela
        assert sequencia_pdf == sequencia_tela

    @pytest.mark.usefixtures("solicitacoes")
    def test_nova_ordem_preserva_dados_e_totalizadores(
        self, cliente_codae, monkeypatch
    ):
        resposta = _post(cliente_codae, URL_TELA)
        cards = _post(cliente_codae, URL_CARDS)

        monkeypatch.setattr(
            "src.paineis_consolidados.api.viewsets.ordena_solicitacoes_relatorio",
            lambda queryset: queryset.order_by("escola_nome"),
        )
        resposta_anterior = _post(cliente_codae, URL_TELA)

        assert resposta["count"] == resposta_anterior["count"]
        assert sorted(resposta["results"], key=lambda item: item["uuid"]) == sorted(
            resposta_anterior["results"], key=lambda item: item["uuid"]
        )
        assert cards == _post(cliente_codae, URL_CARDS)


def test_todos_os_tipos_do_relatorio_possuem_posicao():
    tipos_do_relatorio = MoldeConsolidado.map_queryset_por_tipo_doc(
        [
            "INC_ALIMENTA",
            "ALT_CARDAPIO",
            "KIT_LANCHE_AVULSA",
            "KIT_LANCHE_UNIFICADO",
            "SUSP_ALIMENTACAO",
            "INV_CARDAPIO",
        ]
    )

    assert set(ORDEM_TIPOS_SOLICITACAO_RELATORIO) == set(tipos_do_relatorio)


def test_tipo_nao_mapeado_fica_no_fim(monkeypatch, cria_escola, cria_solicitacao):
    monkeypatch.delitem(ORDEM_TIPOS_SOLICITACAO_RELATORIO, "KIT_LANCHE_AVULSA")
    escola = cria_escola("EMEF ALFA")
    for tipo_doc in ("KIT_LANCHE_AVULSA", "INV_CARDAPIO", "INC_ALIMENTA"):
        cria_solicitacao(tipo_doc, escola)

    solicitacoes = ordena_solicitacoes_relatorio(SolicitacoesCODAE.objects.all())

    assert list(solicitacoes.values_list("tipo_doc", flat=True)) == [
        "INC_ALIMENTA",
        "INV_CARDAPIO",
        "KIT_LANCHE_AVULSA",
    ]


def test_ordena_pela_sequencia_de_uuids():
    itens = [("a", 1), ("b", 2), ("c", 3)]

    assert ordena_pela_sequencia_de_uuids(
        itens, ["3", "1", "2"], lambda item: item[1]
    ) == [("c", 3), ("a", 1), ("b", 2)]
