import datetime

import pytest
from model_bakery import baker
from rest_framework import status

from src.dados_comuns import constants
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.imr.models import ComentarioRelatorioFiscalizacao, FormularioSupervisao

pytestmark = pytest.mark.django_db

URL_COMENTARIOS = "/imr/formulario-supervisao/{uuid}/comentarios/"
URL_FINALIZAR_ANALISE = "/imr/formulario-supervisao/{uuid}/finalizar-analise/"
STATUS_COMENTAVEL = FormularioSupervisao.workflow_class.NUTRIMANIFESTACAO_A_VALIDAR


@pytest.fixture
def client_autenticado_coordenador_gestao_alimentacao(client, django_user_model, codae):
    email = "coordenador.gestao.alimentacao@test.com"
    senha = constants.DJANGO_ADMIN_PASSWORD
    usuario = django_user_model.objects.create_user(
        username=email,
        password=senha,
        email=email,
        registro_funcional="7654321",
    )
    perfil = baker.make(
        "Perfil",
        nome=constants.COORDENADOR_GESTAO_ALIMENTACAO_TERCEIRIZADA,
        ativo=True,
    )
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=codae,
        perfil=perfil,
        data_inicial=datetime.date.today(),
        ativo=True,
    )
    client.login(username=email, password=senha)
    return client, usuario


def criar_comentario(formulario, tipo_ocorrencia, usuario, **kwargs):
    return baker.make(
        ComentarioRelatorioFiscalizacao,
        formulario_supervisao=formulario,
        tipo_ocorrencia=tipo_ocorrencia,
        usuario=usuario,
        **kwargs,
    )


def test_codae_administrador_cria_comentario(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)
    tipo_ocorrencia = tipo_ocorrencia_factory.create()

    response = client.post(
        URL_COMENTARIOS.format(uuid=formulario.uuid),
        {
            "tipo_ocorrencia": str(tipo_ocorrencia.uuid),
            "grupo": 1,
            "comentario": "Informe as correções necessárias.",
        },
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert ComentarioRelatorioFiscalizacao.objects.filter(
        formulario_supervisao=formulario,
        tipo_ocorrencia=tipo_ocorrencia,
        grupo=1,
        comentario="Informe as correções necessárias.",
    ).exists()


@pytest.mark.parametrize(
    "status_relatorio",
    [
        FormularioSupervisao.workflow_class.EM_PREENCHIMENTO,
        FormularioSupervisao.workflow_class.COM_COMENTARIOS_DE_CODAE,
        FormularioSupervisao.workflow_class.VALIDADO_POR_CODAE,
        FormularioSupervisao.workflow_class.APROVADO,
    ],
)
def test_nao_cria_comentario_fora_do_status_permitido(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
    status_relatorio,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=status_relatorio)
    tipo_ocorrencia = tipo_ocorrencia_factory.create()

    response = client.post(
        URL_COMENTARIOS.format(uuid=formulario.uuid),
        {
            "tipo_ocorrencia": str(tipo_ocorrencia.uuid),
            "grupo": 1,
            "comentario": "Comentário fora do status permitido.",
        },
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not ComentarioRelatorioFiscalizacao.objects.exists()


def test_codae_coordenador_cria_comentario(
    client_autenticado_coordenador_gestao_alimentacao,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
):
    client, usuario = client_autenticado_coordenador_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)
    tipo_ocorrencia = tipo_ocorrencia_factory.create()

    response = client.post(
        URL_COMENTARIOS.format(uuid=formulario.uuid),
        {
            "tipo_ocorrencia": str(tipo_ocorrencia.uuid),
            "grupo": 2,
            "comentario": "Ajustar o item apontado.",
        },
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    comentario = ComentarioRelatorioFiscalizacao.objects.get(
        formulario_supervisao=formulario
    )
    assert comentario.usuario == usuario
    assert comentario.grupo == 2
    assert response.json()["usuario"]["nome"] == usuario.nome
    assert (
        response.json()["usuario"]["perfil"]
        == constants.COORDENADOR_GESTAO_ALIMENTACAO_TERCEIRIZADA
    )


@pytest.mark.parametrize(
    "nome_perfil",
    [
        constants.COORDENADOR_SUPERVISAO_NUTRICAO,
        constants.ADMINISTRADOR_CODAE_GABINETE,
        constants.ADMINISTRADOR_MEDICAO,
    ],
)
def test_outros_perfis_nao_criam_comentario(
    client,
    django_user_model,
    codae,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
    nome_perfil,
):
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)
    tipo_ocorrencia = tipo_ocorrencia_factory.create()
    email = f"{nome_perfil.lower()}@test.com"
    senha = constants.DJANGO_ADMIN_PASSWORD
    usuario = django_user_model.objects.create_user(
        username=email,
        password=senha,
        email=email,
        registro_funcional="6543210",
    )
    perfil = baker.make("Perfil", nome=nome_perfil, ativo=True)
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=codae,
        perfil=perfil,
        data_inicial=datetime.date.today(),
        ativo=True,
    )
    client.login(username=email, password=senha)

    response = client.post(
        URL_COMENTARIOS.format(uuid=formulario.uuid),
        {
            "tipo_ocorrencia": str(tipo_ocorrencia.uuid),
            "grupo": 1,
            "comentario": "Comentário indevido.",
        },
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert not ComentarioRelatorioFiscalizacao.objects.exists()


@pytest.mark.parametrize(
    "comentario",
    ["", "   "],
)
def test_nao_cria_comentario_vazio(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
    comentario,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)
    tipo_ocorrencia = tipo_ocorrencia_factory.create()

    response = client.post(
        URL_COMENTARIOS.format(uuid=formulario.uuid),
        {
            "tipo_ocorrencia": str(tipo_ocorrencia.uuid),
            "grupo": 1,
            "comentario": comentario,
        },
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not ComentarioRelatorioFiscalizacao.objects.exists()


def test_nao_cria_comentario_com_mais_de_mil_caracteres(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)
    tipo_ocorrencia = tipo_ocorrencia_factory.create()

    response = client.post(
        URL_COMENTARIOS.format(uuid=formulario.uuid),
        {
            "tipo_ocorrencia": str(tipo_ocorrencia.uuid),
            "grupo": 1,
            "comentario": "a" * 1001,
        },
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not ComentarioRelatorioFiscalizacao.objects.exists()


def test_lista_comentarios_do_relatorio(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)
    tipo_ocorrencia = tipo_ocorrencia_factory.create()
    criar_comentario(formulario, tipo_ocorrencia, baker.make("perfil.Usuario"))
    criar_comentario(
        formulario,
        tipo_ocorrencia,
        baker.make("perfil.Usuario"),
        grupo=2,
    )

    response = client.get(URL_COMENTARIOS.format(uuid=formulario.uuid))

    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == 2
    assert {comentario["grupo"] for comentario in response.json()} == {1, 2}
    assert all(
        comentario["tipo_ocorrencia"] == str(tipo_ocorrencia.uuid)
        for comentario in response.json()
    )


def test_relatorio_sem_comentarios_retorna_lista_vazia(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)

    response = client.get(URL_COMENTARIOS.format(uuid=formulario.uuid))

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == []


def test_comentario_nao_altera_status_do_relatorio(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)
    status_anterior = formulario.status
    tipo_ocorrencia = tipo_ocorrencia_factory.create()

    client.post(
        URL_COMENTARIOS.format(uuid=formulario.uuid),
        {
            "tipo_ocorrencia": str(tipo_ocorrencia.uuid),
            "grupo": 1,
            "comentario": "Comentário sem alteração de status.",
        },
        content_type="application/json",
    )

    formulario.refresh_from_db()
    assert formulario.status == status_anterior


def test_nutrisupervisao_consulta_comentarios(
    client_autenticado_vinculo_coordenador_supervisao_nutricao,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
):
    client, usuario = client_autenticado_vinculo_coordenador_supervisao_nutricao
    formulario = formulario_supervisao_factory.create(formulario_base__usuario=usuario)
    tipo_ocorrencia = tipo_ocorrencia_factory.create()
    criar_comentario(formulario, tipo_ocorrencia, usuario)

    response = client.get(URL_COMENTARIOS.format(uuid=formulario.uuid))

    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == 1


def test_finaliza_analise_sem_comentarios(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)

    response = client.post(
        URL_FINALIZAR_ANALISE.format(uuid=formulario.uuid),
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    formulario.refresh_from_db()
    assert formulario.status == FormularioSupervisao.workflow_class.VALIDADO_POR_CODAE
    assert LogSolicitacoesUsuario.objects.filter(
        uuid_original=formulario.uuid,
        status_evento=LogSolicitacoesUsuario.RELATORIO_VALIDADO_PELA_CODAE,
    ).exists()


def test_finaliza_analise_com_comentarios(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
    tipo_ocorrencia_factory,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)
    tipo_ocorrencia = tipo_ocorrencia_factory.create()
    comentario = criar_comentario(
        formulario, tipo_ocorrencia, baker.make("perfil.Usuario")
    )

    response = client.post(
        URL_FINALIZAR_ANALISE.format(uuid=formulario.uuid),
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    formulario.refresh_from_db()
    assert (
        formulario.status
        == FormularioSupervisao.workflow_class.COM_COMENTARIOS_DE_CODAE
    )
    assert ComentarioRelatorioFiscalizacao.objects.filter(uuid=comentario.uuid).exists()
    assert LogSolicitacoesUsuario.objects.filter(
        uuid_original=formulario.uuid,
        status_evento=(LogSolicitacoesUsuario.RELATORIO_DEVOLVIDO_COM_COMENTARIOS),
    ).exists()


def test_nao_finaliza_analise_fora_do_status_permitido(
    client_autenticado_codae_gestao_alimentacao,
    formulario_supervisao_factory,
):
    client = client_autenticado_codae_gestao_alimentacao
    formulario = formulario_supervisao_factory.create(
        status=FormularioSupervisao.workflow_class.APROVADO
    )

    response = client.post(
        URL_FINALIZAR_ANALISE.format(uuid=formulario.uuid),
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    formulario.refresh_from_db()
    assert formulario.status == FormularioSupervisao.workflow_class.APROVADO


def test_outros_perfis_nao_finalizam_analise(
    client_autenticado_vinculo_coordenador_supervisao_nutricao,
    formulario_supervisao_factory,
):
    client, _usuario = client_autenticado_vinculo_coordenador_supervisao_nutricao
    formulario = formulario_supervisao_factory.create(status=STATUS_COMENTAVEL)

    response = client.post(
        URL_FINALIZAR_ANALISE.format(uuid=formulario.uuid),
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
