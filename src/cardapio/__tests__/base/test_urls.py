import datetime
import json
from unittest.mock import patch

import pytest
from django.utils import timezone
from model_bakery import baker
from rest_framework import status
from rest_framework.exceptions import ValidationError

from src.cardapio.base.models import (
    HistoricoHorarioAlimentacao,
    HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
    VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar,
)
from src.core.models import PeriodoEscolar
from src.dados_comuns import constants as dados_comuns_constants
from src.dados_comuns.constants import (
    TIPO_UNIDADE_CEI_DIRET,
    TIPOS_ALIMENTACAO,
    TIPOS_GESTAO,
    TIPOS_UNIDADE_ESCOLAR,
    StringsCaminhoModelos,
)
from src.inclusao_alimentacao.models import (
    DiasMotivosInclusaoDeAlimentacaoCEMEI,
    InclusaoDeAlimentacaoCEMEI,
    MotivoInclusaoNormal,
    QuantidadeDeAlunosEMEIInclusaoDeAlimentacaoCEMEI,
)

pytestmark = pytest.mark.django_db


ENDPOINT_HORARIO_DO_COMBO = "horario-do-combo-tipo-de-alimentacao-por-unidade-escolar"
ENDPOINT_VINCULOS_ALIMENTACAO = "vinculos-tipo-alimentacao-u-e-periodo-escolar"


def test_url_endpoint_alterar_tipos_alimentacao(
    client_autenticado_vinculo_escola_cardapio, alterar_tipos_alimentacao_data
):
    vinculo = alterar_tipos_alimentacao_data["vinculo"]
    tipos_alimentacao = alterar_tipos_alimentacao_data["tipos_alimentacao"]
    dict_params = {
        "periodo_escolar": str(vinculo.periodo_escolar.uuid),
        "tipo_unidade_escolar": str(vinculo.tipo_unidade_escolar.uuid),
        "tipos_alimentacao": [str(tp.uuid) for tp in tipos_alimentacao],
        "uuid": str(vinculo.uuid),
    }
    url = f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/atualizar_lista_de_vinculos/"
    response = client_autenticado_vinculo_escola_cardapio.put(
        url,
        content_type="application/json",
        data=json.dumps({"vinculos": [dict_params]}),
    )
    vinculo_atualizado = (
        VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.first()
    )
    assert response.status_code == status.HTTP_200_OK
    assert vinculo_atualizado.tipos_alimentacao.count() == 2


def test_url_endpoint_get_vinculos_tipo_alimentacao(
    client_autenticado_vinculo_escola, vinculo_tipo_alimentacao
):
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    assert json[0]["uuid"] == str(vinculo_tipo_alimentacao.uuid)
    assert json[0]["periodo_escolar"]["uuid"] == str(
        vinculo_tipo_alimentacao.periodo_escolar.uuid
    )
    assert json[0]["tipo_unidade_escolar"]["uuid"] == str(
        vinculo_tipo_alimentacao.tipo_unidade_escolar.uuid
    )
    assert len(json[0]["tipos_alimentacao"]) == 5

    # testa endpoint de filtro tipo_ue
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/tipo_unidade_escolar/{vinculo_tipo_alimentacao.tipo_unidade_escolar.uuid}/",
    )
    json = response.json()["results"]
    assert json[0]["uuid"] == str(vinculo_tipo_alimentacao.uuid)
    assert json[0]["periodo_escolar"]["uuid"] == str(
        vinculo_tipo_alimentacao.periodo_escolar.uuid
    )
    assert json[0]["tipo_unidade_escolar"]["uuid"] == str(
        vinculo_tipo_alimentacao.tipo_unidade_escolar.uuid
    )
    assert len(json[0]["tipos_alimentacao"]) == 5


def test_endpoint_horario_do_combo_tipo_alimentacao_unidade_escolar(
    client_autenticado_vinculo_escola, horario_tipo_alimentacao
):
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/escola/{horario_tipo_alimentacao.escola.uuid}/"
    )
    json = response.json()["results"]
    assert response.status_code == status.HTTP_200_OK
    assert json[0]["uuid"] == str(horario_tipo_alimentacao.uuid)
    assert json[0]["hora_inicial"] == horario_tipo_alimentacao.hora_inicial
    assert json[0]["hora_final"] == horario_tipo_alimentacao.hora_final
    assert json[0]["tipo_alimentacao"] == {
        "uuid": "c42a24bb-14f8-4871-9ee8-05bc42cf3061",
        "posicao": 2,
        "nome": TIPOS_ALIMENTACAO.LANCHE.value,
    }
    assert json[0]["periodo_escolar"] == {
        "uuid": "22596464-271e-448d-bcb3-adaba43fffc8",
        "tipo_turno": None,
        "nome": "TARDE",
        "posicao": None,
        "possui_alunos_regulares": None,
    }
    assert json[0]["escola"] == {
        "uuid": "a627fc63-16fd-482c-a877-16ebc1a82e57",
        "nome": "EMEF JOAO MENDES",
        "codigo_eol": "000546",
        "quantidade_alunos": 0,
    }


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_emef(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_emef
):
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_emef.uuid}/?ano=2025"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    assert len(json) == 4
    assert json[0]["periodo_escolar"]["nome"] == "MANHA"
    assert json[1]["periodo_escolar"]["nome"] == "TARDE"
    assert json[2]["periodo_escolar"]["nome"] == "INTEGRAL"
    assert json[3]["periodo_escolar"]["nome"] == "NOITE"


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_emei(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_emei
):
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_emei.uuid}/?ano=2025"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    assert len(json) == 3
    assert json[0]["periodo_escolar"]["nome"] == "MANHA"
    assert json[1]["periodo_escolar"]["nome"] == "TARDE"
    assert json[2]["periodo_escolar"]["nome"] == "INTEGRAL"


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_cei(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_cei
):
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_cei.uuid}/?ano=2025"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    assert len(json) == 4
    assert json[0]["periodo_escolar"]["nome"] == "INTEGRAL"
    assert json[1]["periodo_escolar"]["nome"] == "PARCIAL"
    assert json[2]["periodo_escolar"]["nome"] == "MANHA"
    assert json[3]["periodo_escolar"]["nome"] == "TARDE"


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_cieja(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_cieja
):
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_cieja.uuid}/?ano=2025"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    assert len(json) == 5
    assert json[0]["periodo_escolar"]["nome"] == "MANHA"
    assert json[1]["periodo_escolar"]["nome"] == "INTERMEDIARIO"
    assert json[2]["periodo_escolar"]["nome"] == "TARDE"
    assert json[3]["periodo_escolar"]["nome"] == "VESPERTINO"
    assert json[4]["periodo_escolar"]["nome"] == "NOITE"


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_ceu_gestao(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_ceu_gestao
):
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_ceu_gestao.uuid}/?ano=2025"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    assert len(json) == 4
    assert json[0]["periodo_escolar"]["nome"] == "MANHA"
    assert json[1]["periodo_escolar"]["nome"] == "TARDE"
    assert json[2]["periodo_escolar"]["nome"] == "INTEGRAL"
    assert json[3]["periodo_escolar"]["nome"] == "NOITE"


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_emebs(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_emebs
):
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_emebs.uuid}/?ano=2025"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    assert len(json) == 4
    assert json[0]["periodo_escolar"]["nome"] == "MANHA"
    assert json[1]["periodo_escolar"]["nome"] == "TARDE"
    assert json[2]["periodo_escolar"]["nome"] == "INTEGRAL"
    assert json[3]["periodo_escolar"]["nome"] == "NOITE"


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_cemei(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_cemei
):
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_cemei.uuid}/?ano=2025"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    assert len(json) == 4

    assert json[0]["tipo_unidade_escolar"]["iniciais"] == TIPO_UNIDADE_CEI_DIRET
    assert json[0]["periodo_escolar"]["nome"] == "INTEGRAL"

    assert (
        json[1]["tipo_unidade_escolar"]["iniciais"] == TIPOS_UNIDADE_ESCOLAR.EMEI.value
    )
    assert json[1]["periodo_escolar"]["nome"] == "MANHA"

    assert (
        json[1]["tipo_unidade_escolar"]["iniciais"] == TIPOS_UNIDADE_ESCOLAR.EMEI.value
    )
    assert json[2]["periodo_escolar"]["nome"] == "TARDE"

    assert (
        json[1]["tipo_unidade_escolar"]["iniciais"] == TIPOS_UNIDADE_ESCOLAR.EMEI.value
    )
    assert json[3]["periodo_escolar"]["nome"] == "INTEGRAL"


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_com_mes_ano(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_emef
):
    """Testa endpoint com parâmetros de mês e ano para filtragem precisa"""
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_emef.uuid}/?ano=2025&mes=5"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    # Deve retornar períodos filtrados por mês e ano
    assert len(json) > 0


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_apenas_ano_retrocompatibilidade(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_emef
):
    """Testa retrocompatibilidade quando apenas parâmetro ano é fornecido"""
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_emef.uuid}/?ano=2025"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    # Deve funcionar como antes quando apenas ano é fornecido
    assert len(json) == 4
    assert json[0]["periodo_escolar"]["nome"] == "MANHA"
    assert json[1]["periodo_escolar"]["nome"] == "TARDE"
    assert json[2]["periodo_escolar"]["nome"] == "INTEGRAL"
    assert json[3]["periodo_escolar"]["nome"] == "NOITE"


def test_url_endpoint_get_vinculos_tipo_alimentacao_escola_mes_diferente(
    client_autenticado_vinculo_escola, vinculo_alimentacao_periodo_escolar_emef
):
    """Testa endpoint com mês diferente para garantir que filtragem funciona corretamente"""
    response = client_autenticado_vinculo_escola.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{vinculo_alimentacao_periodo_escolar_emef.uuid}/?ano=2025&mes=12"
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()["results"]
    # Deve retornar períodos filtrados para dezembro de 2025
    assert len(json) > 0


def test_url_endpoint_vinculos_inclusoes_evento_especifico_cemei(
    client,
    django_user_model,
):
    terceirizada = baker.make("Terceirizada")
    lote = baker.make("Lote", terceirizada=terceirizada)
    tipo_gestao = baker.make("TipoGestao", nome=TIPOS_GESTAO.TERC_TOTAL.value)
    tipo_unidade_cemei = baker.make(
        "escola.TipoUnidadeEscolar", iniciais=TIPOS_UNIDADE_ESCOLAR.CEMEI.value
    )
    diretoria_regional = baker.make("DiretoriaRegional")
    escola_cemei = baker.make(
        StringsCaminhoModelos.MODEL_ESCOLA.value,
        lote=lote,
        nome="CEMEI JOAO MENDES",
        codigo_eol="000546",
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_cemei,
    )

    email = "test_cemei_evento@test.com"
    password = dados_comuns_constants.DJANGO_ADMIN_PASSWORD
    user = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="8888889"
    )
    perfil_diretor = baker.make("Perfil", nome="DIRETOR_UE", ativo=True)
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=user,
        instituicao=escola_cemei,
        perfil=perfil_diretor,
        data_inicial=hoje,
        ativo=True,
    )
    client.login(username=email, password=password)

    motivo = baker.make(
        MotivoInclusaoNormal, nome=MotivoInclusaoNormal.EVENTO_ESPECIFICO
    )
    periodo_manha = baker.make(PeriodoEscolar, nome="MANHA")
    refeicao = baker.make(
        StringsCaminhoModelos.MODEL_TIPOALIMENTACAO.value, nome="Refeicao"
    )

    inclusao = baker.make(
        InclusaoDeAlimentacaoCEMEI,
        escola=escola_cemei,
        rastro_escola=escola_cemei,
        rastro_lote=lote,
        rastro_dre=diretoria_regional,
        status="CODAE_AUTORIZADO",
    )

    baker.make(
        DiasMotivosInclusaoDeAlimentacaoCEMEI,
        inclusao_alimentacao_cemei=inclusao,
        motivo=motivo,
        data="2025-02-03",
    )

    baker.make(
        QuantidadeDeAlunosEMEIInclusaoDeAlimentacaoCEMEI,
        inclusao_alimentacao_cemei=inclusao,
        periodo_escolar=periodo_manha,
        quantidade_alunos=20,
        tipos_alimentacao=[refeicao],
    )

    tipo_unidade_emei = baker.make(
        "escola.TipoUnidadeEscolar", iniciais=TIPOS_UNIDADE_ESCOLAR.EMEI.value
    )
    baker.make(
        "cardapio.VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar",
        tipo_unidade_escolar=tipo_unidade_emei,
        periodo_escolar=periodo_manha,
        ativo=True,
        tipos_alimentacao=[refeicao],
    )

    response = client.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/vinculos-inclusoes-evento-especifico-autorizadas/"
        f"?escola_uuid={escola_cemei.uuid}"
        f"&mes=2"
        f"&ano=2025"
        f"&tipo_solicitacao=Inclus%C3%A3o+de"
    )

    assert response.status_code == status.HTTP_200_OK
    results = response.json()
    assert len(results) > 0
    periodos_nomes = [r["periodo_escolar"]["nome"] for r in results]
    assert "MANHA" in periodos_nomes


def _consultar_vinculos_medicao(cliente, escola, considerar_inclusoes=True):
    parametros = {"ano": 2025, "mes": 5, "escola": str(escola.uuid)}
    if considerar_inclusoes:
        parametros["mes_inclusao_continua"] = 5
    resposta = cliente.get(
        f"/{ENDPOINT_VINCULOS_ALIMENTACAO}/escola/{escola.uuid}/", parametros
    )
    assert resposta.status_code == status.HTTP_200_OK
    return resposta.json()["results"]


@pytest.mark.parametrize("considerar_inclusoes", [False, True])
def test_url_vinculos_cemei_medicao_sem_inclusao_mantem_periodos_regulares(
    client_autenticado_vinculo_dre_cardapio,
    vinculos_cemei_medicao,
    considerar_inclusoes,
):
    resultados = _consultar_vinculos_medicao(
        client_autenticado_vinculo_dre_cardapio,
        vinculos_cemei_medicao["escola"],
        considerar_inclusoes,
    )
    vinculos = vinculos_cemei_medicao["vinculos_regulares"]
    assert [resultado["uuid"] for resultado in resultados] == [
        str(vinculo.uuid) for vinculo in vinculos
    ]
    for resultado, vinculo in zip(resultados, vinculos):
        assert {tipo["uuid"] for tipo in resultado["tipos_alimentacao"]} == {
            str(tipo.uuid) for tipo in vinculo.tipos_alimentacao.all()
        }


def test_url_vinculos_cemei_medicao_inclusao_autorizada_retorna_noite(
    client_autenticado_vinculo_dre_cardapio,
    vinculos_cemei_medicao,
    inclusao_continua_cemei_medicao,
):
    escola = vinculos_cemei_medicao["escola"]
    resultados_anteriores = _consultar_vinculos_medicao(
        client_autenticado_vinculo_dre_cardapio, escola, considerar_inclusoes=False
    )
    resultados = _consultar_vinculos_medicao(
        client_autenticado_vinculo_dre_cardapio, escola
    )
    vinculo_noite = vinculos_cemei_medicao["vinculo_noite"]
    assert resultados[:-1] == resultados_anteriores
    assert resultados[-1]["uuid"] == str(vinculo_noite.uuid)
    assert resultados[-1]["periodo_escolar"]["nome"] == "NOITE"
    assert (
        resultados[-1]["tipo_unidade_escolar"]["iniciais"]
        == TIPOS_UNIDADE_ESCOLAR.EMEI.value
    )
    assert resultados[-1]["tipos_alimentacao"][0]["nome"] == "Lanche 4h"
    assert resultados[-1]["tipos_alimentacao"][0]["uuid"] == str(
        vinculo_noite.tipos_alimentacao.get().uuid
    )


@pytest.mark.parametrize("nome_periodo", ["MANHA", "TARDE", "INTEGRAL"])
def test_url_vinculos_cemei_medicao_inclusao_regular_nao_duplica_vinculos(
    client_autenticado_vinculo_dre_cardapio,
    vinculos_cemei_medicao,
    inclusao_continua_cemei_medicao,
    nome_periodo,
):
    quantidade = inclusao_continua_cemei_medicao
    quantidade.periodo_escolar = PeriodoEscolar.objects.get(nome=nome_periodo)
    quantidade.save(update_fields=["periodo_escolar"])
    escola = vinculos_cemei_medicao["escola"]
    resultados_anteriores = _consultar_vinculos_medicao(
        client_autenticado_vinculo_dre_cardapio, escola, considerar_inclusoes=False
    )
    resultados = _consultar_vinculos_medicao(
        client_autenticado_vinculo_dre_cardapio, escola
    )
    assert resultados == resultados_anteriores
    assert len(resultados) == 4
    assert len({resultado["uuid"] for resultado in resultados}) == 4


@pytest.mark.parametrize(
    "alteracoes_inclusao, alteracoes_quantidade",
    [
        ({"status": "RASCUNHO"}, {}),
        ({"status": "DRE_VALIDADO"}, {}),
        ({"status": "CODAE_NEGOU_PEDIDO"}, {}),
        ({}, {"cancelado": True}),
        (
            {
                "data_inicial": datetime.date(2025, 4, 7),
                "data_final": datetime.date(2025, 4, 11),
            },
            {},
        ),
        (
            {
                "data_inicial": datetime.date(2025, 6, 2),
                "data_final": datetime.date(2025, 6, 6),
            },
            {},
        ),
        ({}, {"encerrado_a_partir_de": datetime.date(2025, 4, 30)}),
        ({}, {"dias_semana": [5]}),
    ],
    ids=[
        "rascunho",
        "validada_pela_dre",
        "negada_pela_codae",
        "periodo_cancelado",
        "mes_anterior",
        "mes_posterior",
        "encerrada_antes_do_mes",
        "sem_dia_da_semana_no_intervalo",
    ],
)
def test_url_vinculos_cemei_medicao_inclusao_nao_vigente_nao_retorna_noite(
    client_autenticado_vinculo_dre_cardapio,
    vinculos_cemei_medicao,
    inclusao_continua_cemei_medicao,
    alteracoes_inclusao,
    alteracoes_quantidade,
):
    quantidade = inclusao_continua_cemei_medicao
    inclusao = quantidade.inclusao_alimentacao_continua
    for campo, valor in alteracoes_inclusao.items():
        setattr(inclusao, campo, valor)
    inclusao.save()
    for campo, valor in alteracoes_quantidade.items():
        setattr(quantidade, campo, valor)
    quantidade.save()
    resultados = _consultar_vinculos_medicao(
        client_autenticado_vinculo_dre_cardapio, vinculos_cemei_medicao["escola"]
    )
    assert [resultado["uuid"] for resultado in resultados] == [
        str(vinculo.uuid) for vinculo in vinculos_cemei_medicao["vinculos_regulares"]
    ]


def test_url_vinculos_medicao_escola_emef_mantem_tipo_e_vinculos_ativos(
    client_autenticado_vinculo_dre_cardapio,
    escola,
    vinculos_cemei_medicao,
    inclusao_continua_cemei_medicao,
):
    quantidade = inclusao_continua_cemei_medicao
    inclusao = quantidade.inclusao_alimentacao_continua
    inclusao.escola = escola
    inclusao.rastro_escola = escola
    inclusao.save(update_fields=["escola", "rastro_escola"])
    VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.filter(
        tipo_unidade_escolar=escola.tipo_unidade,
        periodo_escolar=quantidade.periodo_escolar,
    ).update(ativo=False)
    vinculo_manha = baker.make(
        VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar,
        tipo_unidade_escolar=escola.tipo_unidade,
        periodo_escolar=PeriodoEscolar.objects.get(nome="MANHA"),
        tipos_alimentacao=list(quantidade.tipos_alimentacao.all()),
        ativo=True,
    )
    resultados_anteriores = _consultar_vinculos_medicao(
        client_autenticado_vinculo_dre_cardapio, escola, considerar_inclusoes=False
    )
    resultados = _consultar_vinculos_medicao(
        client_autenticado_vinculo_dre_cardapio, escola
    )
    assert resultados == resultados_anteriores
    assert [resultado["uuid"] for resultado in resultados] == [str(vinculo_manha.uuid)]
    assert (
        resultados[0]["tipo_unidade_escolar"]["iniciais"]
        == TIPOS_UNIDADE_ESCOLAR.EMEF.value
    )


def test_salvar_horarios_comuns_e_especiais_juntos(
    client_autenticado_vinculo_escola_cardapio,
    escola,
    tipo_alimentacao,
    alimentacao_especial_horario,
    dados_horario_alimentacao,
    dados_horario_especial,
    permissao_alimentacao_especial_horario,
):
    resposta = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
        data=json.dumps([dados_horario_alimentacao, dados_horario_especial]),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    horarios = HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar.objects.filter(
        escola=escola
    )
    assert horarios.count() == 2
    comum = horarios.get(tipo_alimentacao=tipo_alimentacao)
    especial = horarios.get(
        alimentacao_lancamento_especial=alimentacao_especial_horario
    )
    assert comum.alimentacao_lancamento_especial is None
    assert especial.tipo_alimentacao is None
    assert comum.hora_inicial == datetime.time(7, 0)
    assert comum.hora_final == datetime.time(8, 0)
    assert especial.hora_inicial == datetime.time(10, 0)
    assert especial.hora_final == datetime.time(11, 0)
    assert {horario["uuid"] for horario in resposta.json()} == {
        str(comum.uuid),
        str(especial.uuid),
    }


def test_registrar_primeiro_cadastro_no_historico(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    escola,
    dados_horario_alimentacao,
):
    usuario = usuario_vinculo_escola_cardapio[0]
    usuario.nome = "Maria da Silva"
    usuario.save(update_fields=["nome"])
    antes_do_cadastro = timezone.now()

    resposta = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
        data=json.dumps([dados_horario_alimentacao]),
        content_type="application/json",
    )

    depois_do_cadastro = timezone.now()
    assert resposta.status_code == status.HTTP_200_OK
    registros = HistoricoHorarioAlimentacao.objects.filter(escola=escola)
    assert registros.count() == 1
    cadastro = registros.get(
        tipo_acao=HistoricoHorarioAlimentacao.PRIMEIRO_CADASTRO
    )
    assert cadastro.usuario_id == usuario.pk
    assert cadastro.nome_escola == escola.nome
    assert cadastro.nome_responsavel == "Maria da Silva"
    assert cadastro.perfil_responsavel == usuario.vinculo_atual.perfil.nome
    assert cadastro.registro_funcional_responsavel == usuario.registro_funcional
    assert cadastro.data_acao is not None
    assert antes_do_cadastro <= cadastro.data_acao <= depois_do_cadastro


def test_editar_preserva_primeiro_cadastro(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    escola,
    dados_horario_alimentacao,
):
    usuario = usuario_vinculo_escola_cardapio[0]
    usuario.nome = "Maria da Silva"
    usuario.save(update_fields=["nome"])
    resposta_cadastro = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
        data=json.dumps([dados_horario_alimentacao]),
        content_type="application/json",
    )
    assert resposta_cadastro.status_code == status.HTTP_200_OK
    cadastro_inicial = HistoricoHorarioAlimentacao.objects.filter(
        escola=escola,
        tipo_acao=HistoricoHorarioAlimentacao.PRIMEIRO_CADASTRO,
    )
    dados_originais = cadastro_inicial.values().get()
    usuario.nome = "João Santos"
    usuario.save(update_fields=["nome"])
    dados_edicao = {
        **dados_horario_alimentacao,
        "hora_inicial": "09:00",
        "hora_final": "10:00",
    }

    resposta = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
        data=json.dumps([dados_edicao]),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert cadastro_inicial.count() == 1
    assert cadastro_inicial.values().get() == dados_originais
    assert HistoricoHorarioAlimentacao.objects.filter(escola=escola).count() == 2


def test_substituir_ultima_alteracao_no_historico(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    escola,
    dados_horario_alimentacao,
):
    usuario = usuario_vinculo_escola_cardapio[0]
    usuario.nome = "Maria da Silva"
    usuario.save(update_fields=["nome"])
    url = f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/"
    resposta_cadastro = client_autenticado_vinculo_escola_cardapio.post(
        url,
        data=json.dumps([dados_horario_alimentacao]),
        content_type="application/json",
    )
    assert resposta_cadastro.status_code == status.HTTP_200_OK
    primeira_edicao = {
        **dados_horario_alimentacao,
        "hora_inicial": "08:00",
        "hora_final": "09:00",
    }
    resposta_edicao = client_autenticado_vinculo_escola_cardapio.post(
        url,
        data=json.dumps([primeira_edicao]),
        content_type="application/json",
    )
    assert resposta_edicao.status_code == status.HTTP_200_OK
    alteracao = HistoricoHorarioAlimentacao.objects.get(
        escola=escola,
        tipo_acao=HistoricoHorarioAlimentacao.ULTIMA_ALTERACAO,
    )
    uuid_alteracao = alteracao.uuid
    assert alteracao.nome_responsavel == "Maria da Silva"
    usuario.nome = "João Santos"
    usuario.save(update_fields=["nome"])
    segunda_edicao = {
        **dados_horario_alimentacao,
        "hora_inicial": "10:00",
        "hora_final": "11:00",
    }
    antes_da_edicao = timezone.now()

    resposta = client_autenticado_vinculo_escola_cardapio.post(
        url,
        data=json.dumps([segunda_edicao]),
        content_type="application/json",
    )

    depois_da_edicao = timezone.now()
    assert resposta.status_code == status.HTTP_200_OK
    alteracao.refresh_from_db()
    assert alteracao.uuid == uuid_alteracao
    assert alteracao.usuario_id == usuario.pk
    assert alteracao.nome_responsavel == "João Santos"
    assert alteracao.perfil_responsavel == usuario.vinculo_atual.perfil.nome
    assert alteracao.registro_funcional_responsavel == usuario.registro_funcional
    assert antes_da_edicao <= alteracao.data_acao <= depois_da_edicao
    registros = HistoricoHorarioAlimentacao.objects.filter(escola=escola)
    assert registros.count() == 2
    assert registros.filter(
        tipo_acao=HistoricoHorarioAlimentacao.ULTIMA_ALTERACAO
    ).count() == 1


def test_horarios_iguais_preservam_historico(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    escola,
    dados_horario_alimentacao,
):
    usuario = usuario_vinculo_escola_cardapio[0]
    usuario.nome = "Maria da Silva"
    usuario.save(update_fields=["nome"])
    url = f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/"
    resposta_cadastro = client_autenticado_vinculo_escola_cardapio.post(
        url,
        data=json.dumps([dados_horario_alimentacao]),
        content_type="application/json",
    )
    assert resposta_cadastro.status_code == status.HTTP_200_OK
    dados_edicao = {
        **dados_horario_alimentacao,
        "hora_inicial": "09:00",
        "hora_final": "10:00",
    }
    resposta_edicao = client_autenticado_vinculo_escola_cardapio.post(
        url,
        data=json.dumps([dados_edicao]),
        content_type="application/json",
    )
    assert resposta_edicao.status_code == status.HTTP_200_OK
    registros = HistoricoHorarioAlimentacao.objects.filter(
        escola=escola
    ).order_by("tipo_acao")
    assert registros.count() == 2
    dados_originais = list(registros.values())
    usuario.nome = "João Santos"
    usuario.save(update_fields=["nome"])

    resposta = client_autenticado_vinculo_escola_cardapio.post(
        url,
        data=json.dumps([dados_edicao]),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert list(registros.values()) == dados_originais


def test_consultar_historico_de_horarios(
    client_autenticado_vinculo_escola_cardapio,
    escola,
):
    data_alteracao = timezone.now()
    if timezone.is_aware(data_alteracao):
        data_alteracao = timezone.localtime(data_alteracao)
    data_cadastro = data_alteracao - datetime.timedelta(days=1)
    dados_responsavel = {
        "nome_escola": escola.nome,
        "nome_responsavel": "Maria da Silva",
        "perfil_responsavel": "DIRETOR_UE",
        "registro_funcional_responsavel": "1234567",
    }
    alteracao = baker.make(
        HistoricoHorarioAlimentacao,
        escola=escola,
        tipo_acao=HistoricoHorarioAlimentacao.ULTIMA_ALTERACAO,
        data_acao=data_alteracao,
        **dados_responsavel,
    )
    cadastro = baker.make(
        HistoricoHorarioAlimentacao,
        escola=escola,
        tipo_acao=HistoricoHorarioAlimentacao.PRIMEIRO_CADASTRO,
        data_acao=data_cadastro,
        **dados_responsavel,
    )

    resposta = client_autenticado_vinculo_escola_cardapio.get(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/historico/"
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.json() == {
        "results": [
            {
                **dados_responsavel,
                "uuid": str(cadastro.uuid),
                "tipo_acao": "PRIMEIRO_CADASTRO",
                "tipo_acao_descricao": "Primeiro cadastro",
                "data_acao": data_cadastro.strftime("%d/%m/%Y %H:%M"),
            },
            {
                **dados_responsavel,
                "uuid": str(alteracao.uuid),
                "tipo_acao": "ULTIMA_ALTERACAO",
                "tipo_acao_descricao": "Última alteração",
                "data_acao": data_alteracao.strftime("%d/%m/%Y %H:%M"),
            },
        ]
    }


def test_historico_mostra_apenas_escola_do_usuario(
    client_autenticado_vinculo_escola_cardapio,
    escola,
):
    outra_escola = baker.make(
        StringsCaminhoModelos.MODEL_ESCOLA.value,
        nome="EMEF OUTRA ESCOLA",
    )
    cadastro = baker.make(
        HistoricoHorarioAlimentacao,
        escola=escola,
        nome_escola=escola.nome,
        tipo_acao=HistoricoHorarioAlimentacao.PRIMEIRO_CADASTRO,
        data_acao=None,
    )
    outro_cadastro = baker.make(
        HistoricoHorarioAlimentacao,
        escola=outra_escola,
        nome_escola=outra_escola.nome,
        tipo_acao=HistoricoHorarioAlimentacao.PRIMEIRO_CADASTRO,
        data_acao=None,
    )

    resposta = client_autenticado_vinculo_escola_cardapio.get(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/historico/",
        {"escola_uuid": str(outra_escola.uuid)},
    )

    assert resposta.status_code == status.HTTP_200_OK
    registros = resposta.json()["results"]
    assert [registro["uuid"] for registro in registros] == [str(cadastro.uuid)]
    assert registros[0]["nome_escola"] == escola.nome
    assert str(outro_cadastro.uuid) not in {
        registro["uuid"] for registro in registros
    }


def test_historico_bloqueia_usuario_sem_permissao(
    client_autenticado_vinculo_dre_cardapio,
    escola,
):
    baker.make(
        HistoricoHorarioAlimentacao,
        escola=escola,
        nome_escola=escola.nome,
        tipo_acao=HistoricoHorarioAlimentacao.PRIMEIRO_CADASTRO,
        data_acao=None,
    )

    resposta = client_autenticado_vinculo_dre_cardapio.get(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/historico/"
    )

    assert resposta.status_code == status.HTTP_403_FORBIDDEN


def test_erro_ao_salvar_preserva_horarios_e_historico(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    escola,
    dados_horario_alimentacao,
):
    usuario = usuario_vinculo_escola_cardapio[0]
    usuario.nome = "Maria da Silva"
    usuario.save(update_fields=["nome"])
    url = f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/"
    resposta_cadastro = client_autenticado_vinculo_escola_cardapio.post(
        url,
        data=json.dumps([dados_horario_alimentacao]),
        content_type="application/json",
    )
    assert resposta_cadastro.status_code == status.HTTP_200_OK
    primeira_edicao = {
        **dados_horario_alimentacao,
        "hora_inicial": "08:00",
        "hora_final": "09:00",
    }
    resposta_edicao = client_autenticado_vinculo_escola_cardapio.post(
        url,
        data=json.dumps([primeira_edicao]),
        content_type="application/json",
    )
    assert resposta_edicao.status_code == status.HTTP_200_OK
    horarios = HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar.objects.filter(
        escola=escola
    ).order_by("id")
    registros = HistoricoHorarioAlimentacao.objects.filter(
        escola=escola
    ).order_by("id")
    assert registros.count() == 2
    horarios_originais = list(horarios.values())
    historico_original = list(registros.values())
    usuario.nome = "João Santos"
    usuario.save(update_fields=["nome"])
    segunda_edicao = {
        **dados_horario_alimentacao,
        "hora_inicial": "10:00",
        "hora_final": "11:00",
    }

    with patch(
        "src.cardapio.base.api.viewsets."
        "HorarioAlimentacaoSerializer.to_representation",
        side_effect=ValidationError("Falha ao gerar a resposta."),
    ):
        resposta = client_autenticado_vinculo_escola_cardapio.post(
            url,
            data=json.dumps([segunda_edicao]),
            content_type="application/json",
        )

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert resposta.json() == ["Falha ao gerar a resposta."]
    assert list(horarios.values()) == horarios_originais
    assert list(registros.values()) == historico_original


def test_editar_horarios(
    client_autenticado_vinculo_escola_cardapio,
    escola,
    periodo_manha,
    tipo_alimentacao,
    dados_horario_alimentacao,
):
    horario = baker.make(
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
        escola=escola,
        periodo_escolar=periodo_manha,
        tipo_alimentacao=tipo_alimentacao,
        alimentacao_lancamento_especial=None,
        hora_inicial=datetime.time(7, 0),
        hora_final=datetime.time(8, 0),
    )
    dados = {
        **dados_horario_alimentacao,
        "hora_inicial": "09:00",
        "hora_final": "10:00",
    }

    resposta = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
        data=json.dumps([dados]),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    horario.refresh_from_db()
    assert horario.hora_inicial == datetime.time(9, 0)
    assert horario.hora_final == datetime.time(10, 0)
    assert (
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar.objects.filter(
            escola=escola,
            periodo_escolar=periodo_manha,
            tipo_alimentacao=tipo_alimentacao,
            alimentacao_lancamento_especial__isnull=True,
        ).count()
        == 1
    )
    assert len(resposta.json()) == 1
    assert resposta.json()[0]["uuid"] == str(horario.uuid)


def test_editar_sem_alterar_outros_horarios(
    client_autenticado_vinculo_escola_cardapio,
    escola,
    periodo_manha,
    tipo_alimentacao,
    tipo_alimentacao_lanche,
    dados_horario_alimentacao,
):
    vinculo = VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.get(
        tipo_unidade_escolar=escola.tipo_unidade,
        periodo_escolar=periodo_manha,
        tipos_alimentacao=tipo_alimentacao,
        ativo=True,
    )
    vinculo.tipos_alimentacao.add(tipo_alimentacao_lanche)
    refeicao = baker.make(
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
        escola=escola,
        periodo_escolar=periodo_manha,
        tipo_alimentacao=tipo_alimentacao,
        alimentacao_lancamento_especial=None,
        hora_inicial=datetime.time(7, 0),
        hora_final=datetime.time(8, 0),
    )
    lanche = baker.make(
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
        escola=escola,
        periodo_escolar=periodo_manha,
        tipo_alimentacao=tipo_alimentacao_lanche,
        alimentacao_lancamento_especial=None,
        hora_inicial=datetime.time(10, 0),
        hora_final=datetime.time(11, 0),
    )
    dados_refeicao = {
        **dados_horario_alimentacao,
        "hora_inicial": "08:00",
        "hora_final": "09:00",
    }
    dados_lanche = {
        **dados_horario_alimentacao,
        "tipo_alimentacao": str(tipo_alimentacao_lanche.uuid),
        "hora_inicial": "10:00",
        "hora_final": "11:00",
    }

    resposta = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
        data=json.dumps([dados_refeicao, dados_lanche]),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    refeicao.refresh_from_db()
    lanche.refresh_from_db()
    assert refeicao.hora_inicial == datetime.time(8, 0)
    assert refeicao.hora_final == datetime.time(9, 0)
    assert lanche.hora_inicial == datetime.time(10, 0)
    assert lanche.hora_final == datetime.time(11, 0)
    assert {horario["uuid"] for horario in resposta.json()} == {
        str(refeicao.uuid),
        str(lanche.uuid),
    }


def test_nao_salvar_horarios_iguais(
    client_autenticado_vinculo_escola_cardapio,
    escola,
    periodo_manha,
    tipo_alimentacao,
    dados_horario_alimentacao,
):
    horario = baker.make(
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
        escola=escola,
        periodo_escolar=periodo_manha,
        tipo_alimentacao=tipo_alimentacao,
        alimentacao_lancamento_especial=None,
        hora_inicial=datetime.time(7, 0),
        hora_final=datetime.time(8, 0),
    )
    with patch.object(
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
        "save",
        autospec=True,
    ) as salvar:
        resposta = client_autenticado_vinculo_escola_cardapio.post(
            f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
            data=json.dumps([dados_horario_alimentacao]),
            content_type="application/json",
        )

        assert resposta.status_code == status.HTTP_200_OK
        salvar.assert_not_called()

    horario.refresh_from_db()
    assert horario.hora_inicial == datetime.time(7, 0)
    assert horario.hora_final == datetime.time(8, 0)
    assert len(resposta.json()) == 1
    assert resposta.json()[0]["uuid"] == str(horario.uuid)


def test_criar_e_editar_horarios_juntos(
    client_autenticado_vinculo_escola_cardapio,
    escola,
    periodo_manha,
    tipo_alimentacao,
    tipo_alimentacao_lanche,
    dados_horario_alimentacao,
):
    vinculo = VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar.objects.get(
        tipo_unidade_escolar=escola.tipo_unidade,
        periodo_escolar=periodo_manha,
        tipos_alimentacao=tipo_alimentacao,
        ativo=True,
    )
    vinculo.tipos_alimentacao.add(tipo_alimentacao_lanche)
    refeicao = baker.make(
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
        escola=escola,
        periodo_escolar=periodo_manha,
        tipo_alimentacao=tipo_alimentacao,
        alimentacao_lancamento_especial=None,
        hora_inicial=datetime.time(7, 0),
        hora_final=datetime.time(8, 0),
    )
    dados_refeicao = {
        **dados_horario_alimentacao,
        "hora_inicial": "08:00",
        "hora_final": "09:00",
    }
    dados_lanche = {
        **dados_horario_alimentacao,
        "tipo_alimentacao": str(tipo_alimentacao_lanche.uuid),
        "hora_inicial": "10:00",
        "hora_final": "11:00",
    }

    resposta = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
        data=json.dumps([dados_refeicao, dados_lanche]),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    refeicao.refresh_from_db()
    assert refeicao.hora_inicial == datetime.time(8, 0)
    assert refeicao.hora_final == datetime.time(9, 0)
    horarios = HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar.objects.filter(
        escola=escola,
        periodo_escolar=periodo_manha,
    )
    assert horarios.count() == 2
    lanche = horarios.get(tipo_alimentacao=tipo_alimentacao_lanche)
    assert lanche.alimentacao_lancamento_especial is None
    assert lanche.hora_inicial == datetime.time(10, 0)
    assert lanche.hora_final == datetime.time(11, 0)
    assert {horario["uuid"] for horario in resposta.json()} == {
        str(refeicao.uuid),
        str(lanche.uuid),
    }


def test_editar_horario_especial(
    client_autenticado_vinculo_escola_cardapio,
    escola,
    periodo_manha,
    alimentacao_especial_horario,
    dados_horario_especial,
    permissao_alimentacao_especial_horario,
):
    horario = baker.make(
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
        escola=escola,
        periodo_escolar=periodo_manha,
        tipo_alimentacao=None,
        alimentacao_lancamento_especial=alimentacao_especial_horario,
        hora_inicial=datetime.time(10, 0),
        hora_final=datetime.time(11, 0),
    )
    dados = {
        **dados_horario_especial,
        "hora_inicial": "11:00",
        "hora_final": "12:00",
    }

    resposta = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
        data=json.dumps([dados]),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    horario.refresh_from_db()
    assert horario.hora_inicial == datetime.time(11, 0)
    assert horario.hora_final == datetime.time(12, 0)
    assert horario.tipo_alimentacao is None
    assert (
        horario.alimentacao_lancamento_especial_id
        == alimentacao_especial_horario.pk
    )
    assert (
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar.objects.filter(
            escola=escola,
            periodo_escolar=periodo_manha,
            alimentacao_lancamento_especial=alimentacao_especial_horario,
        ).count()
        == 1
    )
    assert len(resposta.json()) == 1
    assert resposta.json()[0]["uuid"] == str(horario.uuid)


def test_salvar_horarios_repetidos_nao_salva_parcialmente(
    client_autenticado_vinculo_escola_cardapio,
    escola,
    dados_horario_alimentacao,
):
    resposta = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/salvar-horarios/",
        data=json.dumps([dados_horario_alimentacao, dados_horario_alimentacao]),
        content_type="application/json",
    )

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert resposta.json() == ["Há alimentações repetidas no mesmo período."]
    assert not HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar.objects.filter(
        escola=escola
    ).exists()


@pytest.mark.parametrize("incluir_especiais", [False, True])
def test_consulta_horarios_especiais_somente_quando_solicitado(
    client_autenticado_vinculo_escola_cardapio,
    escola,
    periodo_manha,
    tipo_alimentacao,
    alimentacao_especial_horario,
    incluir_especiais,
):
    comum = baker.make(
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
        escola=escola,
        periodo_escolar=periodo_manha,
        tipo_alimentacao=tipo_alimentacao,
        alimentacao_lancamento_especial=None,
        hora_inicial=datetime.time(7, 0),
        hora_final=datetime.time(8, 0),
    )
    especial = baker.make(
        HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
        escola=escola,
        periodo_escolar=periodo_manha,
        tipo_alimentacao=None,
        alimentacao_lancamento_especial=alimentacao_especial_horario,
        hora_inicial=datetime.time(10, 0),
        hora_final=datetime.time(11, 0),
    )
    parametros = {"incluir_lancamentos_especiais": "true"} if incluir_especiais else {}
    resposta = client_autenticado_vinculo_escola_cardapio.get(
        f"/{ENDPOINT_HORARIO_DO_COMBO}/escola/{escola.uuid}/", parametros
    )

    assert resposta.status_code == status.HTTP_200_OK
    resultados = resposta.json()["results"]
    uuids_esperados = {str(comum.uuid)}
    if incluir_especiais:
        uuids_esperados.add(str(especial.uuid))
        registro_especial = next(
            horario for horario in resultados if horario["uuid"] == str(especial.uuid)
        )
        assert registro_especial["tipo_alimentacao"] is None
        assert registro_especial["alimentacao_lancamento_especial"] == {
            "uuid": str(alimentacao_especial_horario.uuid),
            "nome": "2ª Refeição 1ª oferta",
            "name": "2_refeicao_1_oferta",
        }
    else:
        assert "alimentacao_lancamento_especial" not in resultados[0]
    assert {horario["uuid"] for horario in resultados} == uuids_esperados
