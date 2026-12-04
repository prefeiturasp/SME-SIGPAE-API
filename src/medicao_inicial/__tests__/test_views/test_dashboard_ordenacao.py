import datetime

from model_bakery import baker

from src.dados_comuns.fluxo_status import SolicitacaoMedicaoInicialWorkflow
from src.dados_comuns.models import LogSolicitacoesUsuario


def cria_solicitacao_com_log(escola, log_criado_em, status_solicitacao):
    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=10,
        ano=2025,
        escola=escola,
        status=status_solicitacao,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_DRE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        criado_em=log_criado_em,
    )


def test_dashboard_resultados_ordenados(
    client_autenticado_diretoria_regional,
    diretoria_regional,
    tipo_unidade_escolar,
    tipo_unidade_escolar_ceu_emei,
    tipo_unidade_escolar_cei,
):
    """
    Valida que 'dados' no dashboard vem ordenado pela 'Última atualização'.
    """

    escolas = []
    for i, tipo in enumerate(
        [
            tipo_unidade_escolar,
            tipo_unidade_escolar_ceu_emei,
            tipo_unidade_escolar_cei,
        ],
        start=1,
    ):
        escola = baker.make(
            "Escola",
            nome=f"{tipo.iniciais} TESTE",
            diretoria_regional=diretoria_regional,
            tipo_unidade=tipo,
            codigo_eol=f"20000{i}",
        )
        escolas.append(escola)

    cria_solicitacao_com_log(
        escolas[0],
        log_criado_em=datetime.datetime(
            2025, 10, 9, 14, 9, 11, tzinfo=datetime.timezone.utc
        ),
        status_solicitacao=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_DRE,
    )
    cria_solicitacao_com_log(
        escolas[1],
        log_criado_em=datetime.datetime(
            2025, 10, 20, 11, 30, 23, tzinfo=datetime.timezone.utc
        ),
        status_solicitacao=SolicitacaoMedicaoInicialWorkflow.MEDICAO_CORRECAO_SOLICITADA,
    )
    cria_solicitacao_com_log(
        escolas[2],
        log_criado_em=datetime.datetime(
            2025, 10, 23, 10, 15, 33, tzinfo=datetime.timezone.utc
        ),
        status_solicitacao=SolicitacaoMedicaoInicialWorkflow.MEDICAO_ENVIADA_PELA_UE,
    )

    url = (
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/?status=TODOS_OS_LANCAMENTOS"
        f"&diretoria_regional={diretoria_regional.uuid}&limit=200&mes=10&ano=2025"
    )
    resp = client_autenticado_diretoria_regional.get(url)
    assert resp.status_code == 200, resp.content

    dados = resp.json()["results"]["dados"]
    assert len(dados) == 3, f"Esperado 3 solicitações, vieram {len(dados)}"

    for item in dados:
        assert item["mes"] == "10"
        assert item["ano"] == "2025"

    assert dados[0]["escola"] == escolas[0].nome
    assert dados[1]["escola"] == escolas[1].nome
    assert dados[2]["escola"] == escolas[2].nome


def cria_solicitacao_escola_com_log(escola, mes, ano, status, log_criado_em):
    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola,
        status=status,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_ENVIADA_PELA_UE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        criado_em=log_criado_em,
    )
    return solicitacao


def test_dashboard_resultados_escola_ordena_por_periodo_decrescente(
    client_autenticado_da_escola,
    escola,
):
    """
    Valida que, para usuário de escola, os resultados são ordenados pelo
    período (mês/ano) decrescente, ignorando a data da última atualização.
    """
    periodos = [
        ("06", "2024"),
        ("12", "2024"),
        ("01", "2025"),
        ("11", "2025"),
    ]

    for indice, (mes, ano) in enumerate(periodos):
        cria_solicitacao_escola_com_log(
            escola,
            mes=mes,
            ano=ano,
            status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_ENVIADA_PELA_UE,
            log_criado_em=datetime.datetime(
                2025, 12, 1 + indice, 10, 0, 0, tzinfo=datetime.timezone.utc
            ),
        )

    url = (
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/"
        "?status=TODOS_OS_LANCAMENTOS&limit=200"
    )
    resp = client_autenticado_da_escola.get(url)
    assert resp.status_code == 200, resp.content

    dados = resp.json()["results"]["dados"]
    periodos_retornados = [(item["mes"], item["ano"]) for item in dados]
    assert periodos_retornados == [
        ("11", "2025"),
        ("01", "2025"),
        ("12", "2024"),
        ("06", "2024"),
    ]


def test_dashboard_resultados_escola_ordena_por_periodo_em_card_de_status(
    client_autenticado_da_escola,
    escola,
):
    """
    Valida que a ordenação por período também é aplicada ao filtrar um dos
    cards de status do Acompanhamento de Lançamentos.
    """
    status_enviada = SolicitacaoMedicaoInicialWorkflow.MEDICAO_ENVIADA_PELA_UE
    status_aprovada = SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_DRE

    for indice, (mes, ano, status) in enumerate(
        [
            ("05", "2024", status_enviada),
            ("10", "2024", status_aprovada),
            ("02", "2025", status_enviada),
            ("09", "2025", status_aprovada),
        ]
    ):
        cria_solicitacao_escola_com_log(
            escola,
            mes=mes,
            ano=ano,
            status=status,
            log_criado_em=datetime.datetime(
                2025, 12, 1 + indice, 10, 0, 0, tzinfo=datetime.timezone.utc
            ),
        )

    url = (
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/"
        "?status=MEDICAO_ENVIADA_PELA_UE&limit=200"
    )
    resp = client_autenticado_da_escola.get(url)
    assert resp.status_code == 200, resp.content

    dados = resp.json()["results"]["dados"]
    periodos_retornados = [(item["mes"], item["ano"]) for item in dados]
    assert periodos_retornados == [
        ("02", "2025"),
        ("05", "2024"),
    ]
