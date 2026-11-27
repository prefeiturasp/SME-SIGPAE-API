import copy
import datetime
import json
from unittest.mock import patch

import pytest
from freezegun import freeze_time
from model_bakery import baker
from rest_framework import status

from src.cardapio.__tests__.utils import (
    _checa_se_terceirizada_marcou_conferencia_na_gestao_de_alimentacao,
)
from src.cardapio.alteracao_tipo_alimentacao.models import AlteracaoCardapio
from src.core.dias_letivos.models import DiaLetivoSIGPAE
from src.dados_comuns import constants
from src.dados_comuns.constants import (
    FORMATO_DATA_BRASILEIRO,
    PEDIDOS_CODAE,
    PEDIDOS_DRE,
    SEM_FILTRO,
    ContentTypesParaRequests,
)
from src.dados_comuns.fluxo_status import PedidoAPartirDaEscolaWorkflow
from src.dados_comuns.models import LogSolicitacoesUsuario

pytestmark = pytest.mark.django_db


ENDPOINT_ALTERACAO_CARD = "alteracoes-cardapio"


def test_permissoes_alteracao_cardapio_viewset(
    client_autenticado_vinculo_escola_cardapio,
    alteracao_cardapio,
    alteracao_cardapio_outra_dre,
):
    # pode ver os dados de uma alteração de cardápio da mesma escola
    response = client_autenticado_vinculo_escola_cardapio.get(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio.uuid}/"
    )
    assert response.status_code == status.HTTP_200_OK
    # Não pode ver dados de uma alteração de cardápio de outra escola
    client_autenticado_vinculo_escola_cardapio.get(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_outra_dre.uuid}/"
    )
    alteracao_cardapio.status = PedidoAPartirDaEscolaWorkflow.DRE_A_VALIDAR
    alteracao_cardapio.save()
    response = client_autenticado_vinculo_escola_cardapio.delete(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio.uuid}/"
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.json() == {
        "detail": constants.StringsValidationErrors.EXCLUSAO_SOMENTE_RASCUNHO.value
    }
    # pode deletar somente se for escola e se estiver como rascunho
    response = client_autenticado_vinculo_escola_cardapio.delete(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_outra_dre.uuid}/"
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    alteracao_cardapio.status = PedidoAPartirDaEscolaWorkflow.RASCUNHO
    alteracao_cardapio.save()
    response = client_autenticado_vinculo_escola_cardapio.delete(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio.uuid}/"
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT


def test_url_endpoint_alteracao_minhas_solicitacoes(
    client_autenticado_vinculo_escola_cardapio,
):
    response = client_autenticado_vinculo_escola_cardapio.get(
        f"/{ENDPOINT_ALTERACAO_CARD}/{constants.SOLICITACOES_DO_USUARIO}/"
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()["results"]) == 1


def test_url_endpoint_alt_card_inicio_403(
    client_autenticado_vinculo_dre_cardapio, alteracao_cardapio
):
    assert str(alteracao_cardapio.status) == PedidoAPartirDaEscolaWorkflow.RASCUNHO
    # somente escola pode iniciar fluxo
    response = client_autenticado_vinculo_dre_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio.uuid}/{constants.ESCOLA_INICIO_PEDIDO}/"
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.json() == {
        "detail": constants.StringsValidationErrors.PERMISSAO_NEGADA.value
    }


def test_url_endpoint_alt_card_criar_update(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio,
    escola,
    tipo_alimentacao,
    alteracao_substituicoes_params,
    periodo_escolar,
):
    hoje = datetime.date.today()
    if hoje.month == 12 and hoje.day in [28, 29, 30, 31]:
        return
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(alteracao_substituicoes_params),
    )
    assert response.status_code == status.HTTP_201_CREATED
    resp_json = response.json()

    dia_alteracao_formatada = datetime.datetime.strptime(
        alteracao_substituicoes_params["alterar_dia"], "%Y-%m-%d"
    ).strftime(FORMATO_DATA_BRASILEIRO)
    assert resp_json["data_inicial"] == dia_alteracao_formatada
    assert resp_json["data_final"] == dia_alteracao_formatada

    assert resp_json["status_explicacao"] == "RASCUNHO"
    assert resp_json["escola"] == str(alteracao_substituicoes_params["escola"])
    assert resp_json["motivo"] == str(alteracao_substituicoes_params["motivo"])

    assert len(resp_json["datas_intervalo"]) == 3

    substituicao = resp_json["substituicoes"][0]
    payload_substituicao = alteracao_substituicoes_params["substituicoes"][0]
    assert substituicao["periodo_escolar"] == str(
        payload_substituicao["periodo_escolar"]
    )
    assert substituicao["tipos_alimentacao_de"][0] == str(
        payload_substituicao["tipos_alimentacao_de"][0]
    )
    assert substituicao["tipos_alimentacao_para"][0] == str(
        payload_substituicao["tipos_alimentacao_para"][0]
    )
    assert substituicao["qtd_alunos"] == 10

    response_update = client_autenticado_vinculo_escola_cardapio.patch(
        f'/{ENDPOINT_ALTERACAO_CARD}/{resp_json["uuid"]}/',
        content_type="application/json",
        data=json.dumps(alteracao_substituicoes_params),
    )
    assert response_update.status_code == status.HTTP_200_OK
    assert len(resp_json["datas_intervalo"]) == 3


def test_url_endpoint_alt_card_inicio(
    client_autenticado_vinculo_escola_cardapio, alteracao_cardapio
):
    assert str(alteracao_cardapio.status) == PedidoAPartirDaEscolaWorkflow.RASCUNHO
    response = client_autenticado_vinculo_escola_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio.uuid}/{constants.ESCOLA_INICIO_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert json["status"] == PedidoAPartirDaEscolaWorkflow.DRE_A_VALIDAR
    assert str(json["uuid"]) == str(alteracao_cardapio.uuid)


def test_url_endpoint_alt_card_inicio_error(
    client_autenticado_vinculo_escola_cardapio, alteracao_cardapio_dre_validar
):
    assert (
        str(alteracao_cardapio_dre_validar.status)
        == PedidoAPartirDaEscolaWorkflow.DRE_A_VALIDAR
    )
    response = client_autenticado_vinculo_escola_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_dre_validar.uuid}/{constants.ESCOLA_INICIO_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'inicia_fluxo'"
        " isn't available from state 'DRE_A_VALIDAR'."
    }


def test_url_endpoint_alt_card_dre_valida(
    client_autenticado_vinculo_dre_cardapio, alteracao_cardapio_dre_validar
):
    assert (
        str(alteracao_cardapio_dre_validar.status)
        == PedidoAPartirDaEscolaWorkflow.DRE_A_VALIDAR
    )
    response = client_autenticado_vinculo_dre_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_dre_validar.uuid}/{constants.DRE_VALIDA_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert json["status"] == PedidoAPartirDaEscolaWorkflow.DRE_VALIDADO
    assert str(json["uuid"]) == str(alteracao_cardapio_dre_validar.uuid)


def test_url_endpoint_alt_card_codae_questiona(
    client_autenticado_vinculo_codae_cardapio, alteracao_cardapio_dre_validado
):
    assert (
        str(alteracao_cardapio_dre_validado.status)
        == PedidoAPartirDaEscolaWorkflow.DRE_VALIDADO
    )
    observacao_questionamento_codae = "VAI_DAR?"
    response = client_autenticado_vinculo_codae_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_dre_validado.uuid}/{constants.CODAE_QUESTIONA_PEDIDO}/",
        data=json.dumps(
            {"observacao_questionamento_codae": observacao_questionamento_codae}
        ),
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    json_ = response.json()
    assert json_["logs"][0]["justificativa"] == observacao_questionamento_codae
    assert json_["status"] == PedidoAPartirDaEscolaWorkflow.CODAE_QUESTIONADO
    assert str(json_["uuid"]) == str(alteracao_cardapio_dre_validado.uuid)
    response = client_autenticado_vinculo_codae_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_dre_validado.uuid}/{constants.CODAE_QUESTIONA_PEDIDO}/",
        data=json.dumps(
            {"observacao_questionamento_codae": observacao_questionamento_codae}
        ),
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'codae_questiona'"
        " isn't available from state 'CODAE_QUESTIONADO'."
    }


def test_url_endpoint_alt_card_terceirizada_responde_questionamento(
    client_autenticado_vinculo_terceirizada_cardapio,
    alteracao_cardapio_codae_questionado,
):
    assert (
        str(alteracao_cardapio_codae_questionado.status)
        == PedidoAPartirDaEscolaWorkflow.CODAE_QUESTIONADO
    )
    justificativa = "VAI DAR NÃO :("
    resposta_sim_nao = False
    response = client_autenticado_vinculo_terceirizada_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/"
        f"{alteracao_cardapio_codae_questionado.uuid}/"
        f"{constants.TERCEIRIZADA_RESPONDE_QUESTIONAMENTO}/",
        data={"justificativa": justificativa, "resposta_sim_nao": resposta_sim_nao},
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert json["logs"][0]["justificativa"] == justificativa
    assert (
        json["status"]
        == PedidoAPartirDaEscolaWorkflow.TERCEIRIZADA_RESPONDEU_QUESTIONAMENTO
    )
    assert str(json["uuid"]) == str(alteracao_cardapio_codae_questionado.uuid)
    response = client_autenticado_vinculo_terceirizada_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/"
        f"{alteracao_cardapio_codae_questionado.uuid}/"
        f"{constants.TERCEIRIZADA_RESPONDE_QUESTIONAMENTO}/",
        data={"justificativa": justificativa, "resposta_sim_nao": resposta_sim_nao},
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition "
        "'terceirizada_responde_questionamento' isn't available from state "
        "'TERCEIRIZADA_RESPONDEU_QUESTIONAMENTO'."
    }


@freeze_time("2019-10-1")
def test_url_endpoint_alt_card_escola_cancela(
    client_autenticado_vinculo_escola_cardapio, alteracao_cardapio_codae_questionado
):
    assert (
        str(alteracao_cardapio_codae_questionado.status)
        == PedidoAPartirDaEscolaWorkflow.CODAE_QUESTIONADO
    )
    response = client_autenticado_vinculo_escola_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_codae_questionado.uuid}/{constants.ESCOLA_CANCELA}/",
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert json["status"] == PedidoAPartirDaEscolaWorkflow.ESCOLA_CANCELOU
    assert str(json["uuid"]) == str(alteracao_cardapio_codae_questionado.uuid)
    response = client_autenticado_vinculo_escola_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_codae_questionado.uuid}/{constants.ESCOLA_CANCELA}/",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Solicitação já está cancelada"
    }


@freeze_time("2019-10-1")
def test_url_endpoint_alt_card_escola_cancela_datas_intervalo(
    client_autenticado_vinculo_escola_cardapio, alteracao_cardapio_com_datas_intervalo
):
    data = {
        "datas": [
            i.data.strftime("%Y-%m-%d")
            for i in alteracao_cardapio_com_datas_intervalo.datas_intervalo.all()[:1]
        ]
    }
    response = client_autenticado_vinculo_escola_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_com_datas_intervalo.uuid}/{constants.ESCOLA_CANCELA}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_200_OK
    alteracao_cardapio_com_datas_intervalo.refresh_from_db()
    assert alteracao_cardapio_com_datas_intervalo.status == "DRE_A_VALIDAR"

    data = {
        "datas": [
            i.data.strftime("%Y-%m-%d")
            for i in alteracao_cardapio_com_datas_intervalo.datas_intervalo.all()[1:]
        ]
    }
    response = client_autenticado_vinculo_escola_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_com_datas_intervalo.uuid}/{constants.ESCOLA_CANCELA}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_200_OK
    alteracao_cardapio_com_datas_intervalo.refresh_from_db()
    assert alteracao_cardapio_com_datas_intervalo.status == "ESCOLA_CANCELOU"


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_datas_intervalo_lanche_emergencial_erro_sem_dia_letivo(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_lanche_emergencial,
    periodo_manha,
    escola_com_vinculo_alimentacao,
    periodo_tarde,
    tipo_alimentacao,
    tipo_alimentacao_lanche_emergencial,
):
    data = {
        "motivo": f"{str(motivo_alteracao_cardapio_lanche_emergencial.uuid)}",
        "data_inicial": "18/11/2023",
        "data_final": "19/11/2023",
        "observacao": "<p>cozinha em reforma</p>",
        "escola": f"{str(escola_com_vinculo_alimentacao.uuid)}",
        "substituicoes": [
            {
                "periodo_escolar": f"{str(periodo_manha.uuid)}",
                "tipos_alimentacao_de": [f"{str(tipo_alimentacao.uuid)}"],
                "tipos_alimentacao_para": [
                    f"{str(tipo_alimentacao_lanche_emergencial.uuid)}"
                ],
                "qtd_alunos": "100",
            }
        ],
        "datas_intervalo": [{"data": "2023-11-18"}, {"data": "2023-11-19"}],
    }
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert (
        response.json()[0]
        == "Não é possível solicitar Lanche Emergencial para dia(s) não letivo(s)"
    )


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_datas_intervalo_lanche_emergencial_com_dia_letivo(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_lanche_emergencial,
    escola_com_dias_letivos,
    periodo_manha,
    periodo_tarde,
    tipo_alimentacao,
    tipo_alimentacao_lanche_emergencial,
):
    data = {
        "motivo": f"{str(motivo_alteracao_cardapio_lanche_emergencial.uuid)}",
        "data_inicial": "18/11/2023",
        "data_final": "19/11/2023",
        "observacao": "<p>cozinha em reforma</p>",
        "escola": f"{str(escola_com_dias_letivos.uuid)}",
        "substituicoes": [
            {
                "periodo_escolar": f"{str(periodo_manha.uuid)}",
                "tipos_alimentacao_de": [f"{str(tipo_alimentacao.uuid)}"],
                "tipos_alimentacao_para": [
                    f"{str(tipo_alimentacao_lanche_emergencial.uuid)}"
                ],
                "qtd_alunos": "100",
            }
        ],
        "datas_intervalo": [{"data": "2023-11-18"}, {"data": "2023-11-19"}],
    }
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_201_CREATED
    alteracao = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao.datas_intervalo.count() == 1
    assert alteracao.datas_intervalo.get().data == datetime.date(2023, 11, 18)


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_datas_intervalo_lanche_emergencial_com_inclusao_normal_autorizada(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_lanche_emergencial,
    escola_com_dias_nao_letivos,
    periodo_manha,
    periodo_tarde,
    tipo_alimentacao,
    tipo_alimentacao_lanche_emergencial,
    inclusao_normal_autorizada_periodo_manha,
):
    data = {
        "motivo": f"{str(motivo_alteracao_cardapio_lanche_emergencial.uuid)}",
        "data_inicial": "18/11/2023",
        "data_final": "19/11/2023",
        "observacao": "<p>cozinha em reforma</p>",
        "escola": f"{str(escola_com_dias_nao_letivos.uuid)}",
        "substituicoes": [
            {
                "periodo_escolar": f"{str(periodo_manha.uuid)}",
                "tipos_alimentacao_de": [f"{str(tipo_alimentacao.uuid)}"],
                "tipos_alimentacao_para": [
                    f"{str(tipo_alimentacao_lanche_emergencial.uuid)}"
                ],
                "qtd_alunos": "100",
            }
        ],
        "datas_intervalo": [{"data": "2023-11-18"}, {"data": "2023-11-19"}],
    }
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_201_CREATED
    alteracao = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao.datas_intervalo.count() == 1
    assert alteracao.datas_intervalo.get().data == datetime.date(2023, 11, 19)


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_datas_intervalo_lanche_emergencial_com_inclusao_normal_autorizada_periodo_errado(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_lanche_emergencial,
    escola_com_dias_letivos,
    periodo_manha,
    periodo_tarde,
    tipo_alimentacao,
    tipo_alimentacao_lanche_emergencial,
    inclusao_normal_autorizada_periodo_tarde,
):
    data = {
        "motivo": f"{str(motivo_alteracao_cardapio_lanche_emergencial.uuid)}",
        "data_inicial": "18/11/2023",
        "data_final": "19/11/2023",
        "observacao": "<p>cozinha em reforma</p>",
        "escola": f"{str(escola_com_dias_letivos.uuid)}",
        "substituicoes": [
            {
                "periodo_escolar": f"{str(periodo_manha.uuid)}",
                "tipos_alimentacao_de": [f"{str(tipo_alimentacao.uuid)}"],
                "tipos_alimentacao_para": [
                    f"{str(tipo_alimentacao_lanche_emergencial.uuid)}"
                ],
                "qtd_alunos": "100",
            }
        ],
        "datas_intervalo": [{"data": "2023-11-18"}, {"data": "2023-11-19"}],
    }
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_201_CREATED
    alteracao = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao.datas_intervalo.count() == 1
    assert alteracao.datas_intervalo.get().data == datetime.date(2023, 11, 18)


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_datas_intervalo_lanche_emergencial_com_inclusao_continua_autorizada(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_lanche_emergencial,
    escola_com_dias_nao_letivos,
    periodo_manha,
    periodo_tarde,
    tipo_alimentacao,
    tipo_alimentacao_lanche_emergencial,
    inclusao_continua_autorizada_periodo_manha,
):
    data = {
        "motivo": f"{str(motivo_alteracao_cardapio_lanche_emergencial.uuid)}",
        "data_inicial": "18/11/2023",
        "data_final": "19/11/2023",
        "observacao": "<p>cozinha em reforma</p>",
        "escola": f"{str(escola_com_dias_nao_letivos.uuid)}",
        "substituicoes": [
            {
                "periodo_escolar": f"{str(periodo_manha.uuid)}",
                "tipos_alimentacao_de": [f"{str(tipo_alimentacao.uuid)}"],
                "tipos_alimentacao_para": [
                    f"{str(tipo_alimentacao_lanche_emergencial.uuid)}"
                ],
                "qtd_alunos": "100",
            }
        ],
        "datas_intervalo": [{"data": "2023-11-18"}, {"data": "2023-11-19"}],
    }
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_201_CREATED
    alteracao = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao.datas_intervalo.count() == 2


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_datas_intervalo_lanche_emergencial_com_inclusao_continua_autorizada_dias_semana(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_lanche_emergencial,
    escola_com_dias_letivos,
    periodo_manha,
    periodo_tarde,
    tipo_alimentacao,
    tipo_alimentacao_lanche_emergencial,
    inclusao_continua_autorizada_periodo_manha_dias_semana,
):
    data = {
        "motivo": f"{str(motivo_alteracao_cardapio_lanche_emergencial.uuid)}",
        "data_inicial": "18/11/2023",
        "data_final": "19/11/2023",
        "observacao": "<p>cozinha em reforma</p>",
        "escola": f"{str(escola_com_dias_letivos.uuid)}",
        "substituicoes": [
            {
                "periodo_escolar": f"{str(periodo_manha.uuid)}",
                "tipos_alimentacao_de": [f"{str(tipo_alimentacao.uuid)}"],
                "tipos_alimentacao_para": [
                    f"{str(tipo_alimentacao_lanche_emergencial.uuid)}"
                ],
                "qtd_alunos": "100",
            }
        ],
        "datas_intervalo": [{"data": "2023-11-18"}, {"data": "2023-11-19"}],
    }
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_201_CREATED
    alteracao = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao.datas_intervalo.count() == 1
    assert alteracao.datas_intervalo.get().data == datetime.date(2023, 11, 18)


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_datas_intervalo_lanche_emergencial_com_inclusao_continua_autorizada_periodo_errado(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_lanche_emergencial,
    escola_com_dias_letivos,
    periodo_manha,
    periodo_tarde,
    tipo_alimentacao,
    tipo_alimentacao_lanche_emergencial,
    inclusao_continua_autorizada_periodo_tarde,
):
    data = {
        "motivo": f"{str(motivo_alteracao_cardapio_lanche_emergencial.uuid)}",
        "data_inicial": "18/11/2023",
        "data_final": "19/11/2023",
        "observacao": "<p>cozinha em reforma</p>",
        "escola": f"{str(escola_com_dias_letivos.uuid)}",
        "substituicoes": [
            {
                "periodo_escolar": f"{str(periodo_manha.uuid)}",
                "tipos_alimentacao_de": [f"{str(tipo_alimentacao.uuid)}"],
                "tipos_alimentacao_para": [
                    f"{str(tipo_alimentacao_lanche_emergencial.uuid)}"
                ],
                "qtd_alunos": "100",
            }
        ],
        "datas_intervalo": [{"data": "2023-11-18"}, {"data": "2023-11-19"}],
    }
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_201_CREATED
    alteracao = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao.datas_intervalo.count() == 1
    assert alteracao.datas_intervalo.get().data == datetime.date(2023, 11, 18)


def test_url_endpoint_alt_card_dre_valida_error(
    client_autenticado_vinculo_dre_cardapio, alteracao_cardapio
):
    assert str(alteracao_cardapio.status) == PedidoAPartirDaEscolaWorkflow.RASCUNHO
    response = client_autenticado_vinculo_dre_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio.uuid}/{constants.DRE_VALIDA_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'dre_valida'"
        " isn't available from state 'RASCUNHO'."
    }


def test_url_endpoint_alt_card_dre_nao_valida(
    client_autenticado_vinculo_dre_cardapio, alteracao_cardapio_dre_validar
):
    assert (
        str(alteracao_cardapio_dre_validar.status)
        == PedidoAPartirDaEscolaWorkflow.DRE_A_VALIDAR
    )
    response = client_autenticado_vinculo_dre_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_dre_validar.uuid}/{constants.DRE_NAO_VALIDA_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert json["status"] == PedidoAPartirDaEscolaWorkflow.DRE_NAO_VALIDOU_PEDIDO_ESCOLA
    assert str(json["uuid"]) == str(alteracao_cardapio_dre_validar.uuid)


def test_url_endpoint_alt_card_dre_nao_valida_error(
    client_autenticado_vinculo_dre_cardapio, alteracao_cardapio_dre_validado
):
    assert (
        str(alteracao_cardapio_dre_validado.status)
        == PedidoAPartirDaEscolaWorkflow.DRE_VALIDADO
    )
    response = client_autenticado_vinculo_dre_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_dre_validado.uuid}/{constants.DRE_NAO_VALIDA_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'dre_nao_valida' "
        "isn't available from state 'DRE_VALIDADO'."
    }


def test_url_endpoint_alt_card_codae_autoriza(
    client_autenticado_vinculo_codae_cardapio, alteracao_cardapio_dre_validado
):
    assert (
        str(alteracao_cardapio_dre_validado.status)
        == PedidoAPartirDaEscolaWorkflow.DRE_VALIDADO
    )
    response = client_autenticado_vinculo_codae_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_dre_validado.uuid}/{constants.CODAE_AUTORIZA_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert json["status"] == PedidoAPartirDaEscolaWorkflow.CODAE_AUTORIZADO
    assert str(json["uuid"]) == str(alteracao_cardapio_dre_validado.uuid)


def test_url_endpoint_alt_card_codae_autoriza_error(
    client_autenticado_vinculo_codae_cardapio, alteracao_cardapio
):
    assert str(alteracao_cardapio.status) == PedidoAPartirDaEscolaWorkflow.RASCUNHO
    response = client_autenticado_vinculo_codae_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio.uuid}/{constants.CODAE_AUTORIZA_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'codae_autoriza_questionamento' "
        "isn't available from state 'RASCUNHO'."
    }


def test_url_endpoint_alt_card_codae_nega(
    client_autenticado_vinculo_codae_cardapio, alteracao_cardapio_dre_validado
):
    assert (
        str(alteracao_cardapio_dre_validado.status)
        == PedidoAPartirDaEscolaWorkflow.DRE_VALIDADO
    )
    response = client_autenticado_vinculo_codae_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_dre_validado.uuid}/{constants.CODAE_NEGA_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert json["status"] == PedidoAPartirDaEscolaWorkflow.CODAE_NEGOU_PEDIDO
    assert str(json["uuid"]) == str(alteracao_cardapio_dre_validado.uuid)


def test_url_endpoint_alt_card_codae_nega_error(
    client_autenticado_vinculo_codae_cardapio, alteracao_cardapio_codae_autorizado
):
    assert (
        str(alteracao_cardapio_codae_autorizado.status)
        == PedidoAPartirDaEscolaWorkflow.CODAE_AUTORIZADO
    )
    response = client_autenticado_vinculo_codae_cardapio.patch(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio_codae_autorizado.uuid}/{constants.CODAE_NEGA_PEDIDO}/"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'codae_nega_questionamento'"
        " isn't available from state 'CODAE_AUTORIZADO'."
    }


def test_url_endpoint_alt_card_relatorio(client_autenticado, alteracao_cardapio):
    response = client_autenticado.get(
        f"/{ENDPOINT_ALTERACAO_CARD}/{alteracao_cardapio.uuid}/{constants.RELATORIO}/"
    )
    id_externo = alteracao_cardapio.id_externo
    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"] == ContentTypesParaRequests.PDF.value
    assert (
        response.headers["content-disposition"]
        == f'filename="alteracao_cardapio_{id_externo}.pdf"'
    )
    assert "PDF-1." in str(response.content)
    assert isinstance(response.content, bytes)


def test_terceirizada_marca_conferencia_alteracao_cardapio_viewset(
    client_autenticado_vinculo_terceirizada_cardapio, alteracao_cardapio
):
    _checa_se_terceirizada_marcou_conferencia_na_gestao_de_alimentacao(
        client_autenticado_vinculo_terceirizada_cardapio,
        AlteracaoCardapio,
        "alteracoes-cardapio",
    )


def test_motivos_alteracao_cardapio_queryset(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio,
    motivo_alteracao_cardapio_lanche_emergencial,
    motivo_alteracao_cardapio_inativo,
):
    response = client_autenticado_vinculo_escola_cardapio.get(
        "/motivos-alteracao-cardapio/"
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()["results"]) == 2


def test_url_alteracoes_cardapio_codae(client_autenticado_vinculo_codae_cardapio):
    response = client_autenticado_vinculo_codae_cardapio.get(
        f"/{ENDPOINT_ALTERACAO_CARD}/{PEDIDOS_CODAE}/{SEM_FILTRO}/"
    )
    data = response.json()
    assert "previous" not in data
    assert "next" not in data
    assert "count" not in data
    assert "results" in data
    assert isinstance(data["results"], list)


def test_url_alteracoes_cardapio_dre(client_autenticado_vinculo_dre_cardapio):
    response = client_autenticado_vinculo_dre_cardapio.get(
        f"/{ENDPOINT_ALTERACAO_CARD}/{PEDIDOS_DRE}/{SEM_FILTRO}/"
    )
    data = response.json()
    assert "previous" not in data
    assert "next" not in data
    assert "count" not in data
    assert "results" in data
    assert isinstance(data["results"], list)


@freeze_time("2023-11-09")
def test_url_endpoint_fluxo_periodos_autoriza_pedido_manha_e_cadastra_outro_a_tarde_na_mesma_data(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    usuario_dre_vinculo_escola_cardapio,
    usuario_vinculo_codae_dieta_cardapio,
    periodo_tarde,
    requisicao_alteracao_cardapio_periodo_manha,
):
    usuario_diretor, _ = usuario_vinculo_escola_cardapio
    usuario_dre, _ = usuario_dre_vinculo_escola_cardapio
    usuario_codae, _ = usuario_vinculo_codae_dieta_cardapio

    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )
    assert response.status_code == status.HTTP_201_CREATED
    alteracao_cardapio = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao_cardapio.status == AlteracaoCardapio.workflow_class.RASCUNHO
    alteracao_cardapio.inicia_fluxo(user=usuario_diretor)
    assert alteracao_cardapio.status == AlteracaoCardapio.workflow_class.DRE_A_VALIDAR
    alteracao_cardapio.dre_valida(user=usuario_dre)
    assert alteracao_cardapio.status == AlteracaoCardapio.workflow_class.DRE_VALIDADO
    alteracao_cardapio.codae_autoriza(user=usuario_codae, justificativa="Aceito")
    assert (
        alteracao_cardapio.status == AlteracaoCardapio.workflow_class.CODAE_AUTORIZADO
    )

    requisicao_tarde = copy.deepcopy(requisicao_alteracao_cardapio_periodo_manha)
    requisicao_tarde["substituicoes"][0]["periodo_escolar"] = str(periodo_tarde.uuid)
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_tarde),
    )
    assert response.status_code == status.HTTP_201_CREATED
    alteracao_cardapio = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao_cardapio.status == AlteracaoCardapio.workflow_class.RASCUNHO
    alteracao_cardapio.inicia_fluxo(user=usuario_diretor)
    assert alteracao_cardapio.status == AlteracaoCardapio.workflow_class.DRE_A_VALIDAR
    alteracao_cardapio.dre_valida(user=usuario_dre)
    assert alteracao_cardapio.status == AlteracaoCardapio.workflow_class.DRE_VALIDADO
    alteracao_cardapio.codae_autoriza(user=usuario_codae, justificativa="Aceito")
    assert (
        alteracao_cardapio.status == AlteracaoCardapio.workflow_class.CODAE_AUTORIZADO
    )


@freeze_time("2023-11-09")
def test_mesmo_periodo_mesma_data_codae_autorizado_deve_retornar_erro(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    usuario_dre_vinculo_escola_cardapio,
    usuario_vinculo_codae_dieta_cardapio,
    requisicao_alteracao_cardapio_periodo_manha,
):
    usuario_diretor, _ = usuario_vinculo_escola_cardapio
    usuario_dre, _ = usuario_dre_vinculo_escola_cardapio
    usuario_codae, _ = usuario_vinculo_codae_dieta_cardapio

    # --- PRIMEIRO CADASTRO (AUTORIZADO) ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )

    assert response.status_code == status.HTTP_201_CREATED

    alteracao_cardapio = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    alteracao_cardapio.inicia_fluxo(user=usuario_diretor)
    # --- SEGUNDO CADASTRO (MESMO PERÍODO + MESMA DATA) ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "non_field_errors": [
            "Já existe uma solicitação de lanche emergencial para o dia e período selecionado!"
        ]
    }

    alteracao_cardapio.dre_valida(user=usuario_dre)
    # --- TERCEIRO CADASTRO (MESMO PERÍODO + MESMA DATA) ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "non_field_errors": [
            "Já existe uma solicitação de lanche emergencial para o dia e período selecionado!"
        ]
    }

    alteracao_cardapio.codae_autoriza(user=usuario_codae, justificativa="OK")
    # --- QUARTO CADASTRO (MESMO PERÍODO + MESMA DATA) ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "non_field_errors": [
            "Já existe uma solicitação de lanche emergencial para o dia e período selecionado!"
        ]
    }


@freeze_time("2023-11-09")
def test_mesmo_periodo_mesma_data_dre_nao_valida_deve_permitir_novo_cadastro(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    usuario_dre_vinculo_escola_cardapio,
    requisicao_alteracao_cardapio_periodo_manha,
):
    usuario_diretor, _ = usuario_vinculo_escola_cardapio
    usuario_dre, _ = usuario_dre_vinculo_escola_cardapio

    # --- PRIMEIRO CADASTRO ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )
    assert response.status_code == status.HTTP_201_CREATED

    alteracao_cardapio = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    alteracao_cardapio.inicia_fluxo(user=usuario_diretor)
    alteracao_cardapio.dre_nao_valida(user=usuario_dre, justificativa="Motivo inválido")
    assert (
        alteracao_cardapio.status
        == AlteracaoCardapio.workflow_class.DRE_NAO_VALIDOU_PEDIDO_ESCOLA
    )

    # --- SEGUNDO CADASTRO (DEVE PERMITIR) ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )

    assert response.status_code == status.HTTP_201_CREATED


@freeze_time("2023-11-09")
def test_mesmo_periodo_mesma_data_codae_nega_deve_permitir_novo_cadastro(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    usuario_dre_vinculo_escola_cardapio,
    usuario_vinculo_codae_dieta_cardapio,
    requisicao_alteracao_cardapio_periodo_manha,
):
    usuario_diretor, _ = usuario_vinculo_escola_cardapio
    usuario_dre, _ = usuario_dre_vinculo_escola_cardapio
    usuario_codae, _ = usuario_vinculo_codae_dieta_cardapio

    # --- PRIMEIRO CADASTRO ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )
    assert response.status_code == status.HTTP_201_CREATED

    alteracao_cardapio = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    alteracao_cardapio.inicia_fluxo(user=usuario_diretor)
    alteracao_cardapio.dre_valida(user=usuario_dre)
    alteracao_cardapio.codae_nega(user=usuario_codae, justificativa="Recusado")
    assert (
        alteracao_cardapio.status == AlteracaoCardapio.workflow_class.CODAE_NEGOU_PEDIDO
    )

    # --- SEGUNDO CADASTRO (DEVE PERMITIR) ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )

    assert response.status_code == status.HTTP_201_CREATED


@freeze_time("2023-11-09")
def test_mesmo_periodo_mesma_data_escola_cancela_deve_permitir_novo_cadastro(
    client_autenticado_vinculo_escola_cardapio,
    usuario_vinculo_escola_cardapio,
    requisicao_alteracao_cardapio_periodo_manha,
):
    usuario_diretor, _ = usuario_vinculo_escola_cardapio

    # --- PRIMEIRO CADASTRO ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )
    assert response.status_code == status.HTTP_201_CREATED

    alteracao_cardapio = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao_cardapio.status == AlteracaoCardapio.workflow_class.RASCUNHO
    alteracao_cardapio.inicia_fluxo(user=usuario_diretor)
    assert alteracao_cardapio.status == AlteracaoCardapio.workflow_class.DRE_A_VALIDAR

    # Escola cancela
    cancelamento = {"datas": ["2023-11-18"], "justificativa": "Dia errado"}
    response = client_autenticado_vinculo_escola_cardapio.patch(
        f"/alteracoes-cardapio/{alteracao_cardapio.uuid}/escola-cancela-pedido-48h-antes/",
        content_type="application/json",
        data=json.dumps(cancelamento),
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "ESCOLA_CANCELOU"

    # --- SEGUNDO CADASTRO (DEVE PERMITIR) ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )

    assert response.status_code == status.HTTP_201_CREATED


@freeze_time("2023-11-09")
def test_mesmo_periodo_mesma_data_escola_cadastra_rascunho_deve_permitir_novo_cadastro(
    client_autenticado_vinculo_escola_cardapio,
    requisicao_alteracao_cardapio_periodo_manha,
):

    # --- PRIMEIRO CADASTRO ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )
    assert response.status_code == status.HTTP_201_CREATED

    alteracao_cardapio = AlteracaoCardapio.objects.get(uuid=response.json()["uuid"])
    assert alteracao_cardapio.status == AlteracaoCardapio.workflow_class.RASCUNHO

    # --- SEGUNDO CADASTRO (DEVE PERMITIR) ---
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(requisicao_alteracao_cardapio_periodo_manha),
    )

    assert response.status_code == status.HTTP_201_CREATED


def _payload_rpl(
    escola,
    motivo_rpl,
    periodo_manha,
    tipo_alimentacao_refeicao,
    tipo_alimentacao_lanche,
    data_iso="2023-11-18",
):
    data_br = datetime.datetime.strptime(data_iso, "%Y-%m-%d").strftime(
        FORMATO_DATA_BRASILEIRO
    )
    return {
        "motivo": str(motivo_rpl.uuid),
        "data_inicial": data_br,
        "data_final": data_br,
        "observacao": "<p>dia do aniversariante</p>",
        "escola": str(escola.uuid),
        "substituicoes": [
            {
                "periodo_escolar": str(periodo_manha.uuid),
                "tipos_alimentacao_de": [str(tipo_alimentacao_refeicao.uuid)],
                "tipos_alimentacao_para": [str(tipo_alimentacao_lanche.uuid)],
                "qtd_alunos": "100",
            }
        ],
        "datas_intervalo": [{"data": data_iso}],
    }


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_rpl_sem_dia_letivo_ou_inclusao_deve_bloquear(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_rpl,
    escola_com_vinculo_alimentacao,
    periodo_manha,
    tipo_alimentacao,
    tipo_alimentacao_lanche,
):
    data = _payload_rpl(
        escola_com_vinculo_alimentacao,
        motivo_alteracao_cardapio_rpl,
        periodo_manha,
        tipo_alimentacao,
        tipo_alimentacao_lanche,
    )
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "non_field_errors": [
            "Dia 18/11 não é um dia letivo ou não existe uma inclusão de "
            "alimentação para a data"
        ]
    }


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_rpl_com_dia_letivo_sigpae(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_rpl,
    escola_com_vinculo_alimentacao,
    periodo_manha,
    tipo_alimentacao,
    tipo_alimentacao_lanche,
):
    dia_letivo = baker.make(DiaLetivoSIGPAE, data=datetime.date(2023, 11, 18))
    dia_letivo.escolas.add(escola_com_vinculo_alimentacao)
    data = _payload_rpl(
        escola_com_vinculo_alimentacao,
        motivo_alteracao_cardapio_rpl,
        periodo_manha,
        tipo_alimentacao,
        tipo_alimentacao_lanche,
    )
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_201_CREATED


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_rpl_com_dia_calendario_letivo(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_rpl,
    escola_com_vinculo_alimentacao,
    periodo_manha,
    tipo_alimentacao,
    tipo_alimentacao_lanche,
):
    baker.make(
        "DiaCalendario",
        escola=escola_com_vinculo_alimentacao,
        data=datetime.date(2023, 11, 15),
        dia_letivo=True,
    )
    data = _payload_rpl(
        escola_com_vinculo_alimentacao,
        motivo_alteracao_cardapio_rpl,
        periodo_manha,
        tipo_alimentacao,
        tipo_alimentacao_lanche,
        "2023-11-15",
    )
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_201_CREATED


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_rpl_inclusao_periodo_nao_autorizado(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_rpl,
    escola_com_vinculo_alimentacao,
    periodo_manha,
    periodo_tarde,
    tipo_alimentacao,
    tipo_alimentacao_lanche,
):
    grupo = baker.make(
        "GrupoInclusaoAlimentacaoNormal",
        escola=escola_com_vinculo_alimentacao,
        status="CODAE_AUTORIZADO",
    )
    baker.make(
        "InclusaoAlimentacaoNormal",
        grupo_inclusao=grupo,
        data=datetime.date(2023, 11, 18),
    )
    quantidade = baker.make(
        "QuantidadePorPeriodo",
        grupo_inclusao_normal=grupo,
        numero_alunos=100,
        periodo_escolar=periodo_manha,
    )
    quantidade.tipos_alimentacao.set([tipo_alimentacao, tipo_alimentacao_lanche])

    data = _payload_rpl(
        escola_com_vinculo_alimentacao,
        motivo_alteracao_cardapio_rpl,
        periodo_tarde,
        tipo_alimentacao,
        tipo_alimentacao_lanche,
    )
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "non_field_errors": [
            "Para o dia 18/11, a inclusão está autorizada somente nos "
            "períodos MANHA."
        ]
    }


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_rpl_com_inclusao_normal_autorizada(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_rpl,
    escola_com_vinculo_alimentacao,
    periodo_manha,
    tipo_alimentacao,
    tipo_alimentacao_lanche,
):
    grupo = baker.make(
        "GrupoInclusaoAlimentacaoNormal",
        escola=escola_com_vinculo_alimentacao,
        status="CODAE_AUTORIZADO",
    )
    baker.make(
        "InclusaoAlimentacaoNormal",
        grupo_inclusao=grupo,
        data=datetime.date(2023, 11, 18),
    )
    quantidade = baker.make(
        "QuantidadePorPeriodo",
        grupo_inclusao_normal=grupo,
        numero_alunos=100,
        periodo_escolar=periodo_manha,
    )
    quantidade.tipos_alimentacao.set([tipo_alimentacao, tipo_alimentacao_lanche])

    data = _payload_rpl(
        escola_com_vinculo_alimentacao,
        motivo_alteracao_cardapio_rpl,
        periodo_manha,
        tipo_alimentacao,
        tipo_alimentacao_lanche,
    )
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_201_CREATED


@freeze_time("2023-11-09")
def test_url_endpoint_alt_card_rpl_inclusao_sem_lanche_para_periodo(
    client_autenticado_vinculo_escola_cardapio,
    motivo_alteracao_cardapio_rpl,
    escola_com_vinculo_alimentacao,
    periodo_manha,
    tipo_alimentacao,
    tipo_alimentacao_lanche,
):
    grupo = baker.make(
        "GrupoInclusaoAlimentacaoNormal",
        escola=escola_com_vinculo_alimentacao,
        status="CODAE_AUTORIZADO",
    )
    baker.make(
        "InclusaoAlimentacaoNormal",
        grupo_inclusao=grupo,
        data=datetime.date(2023, 11, 18),
    )
    quantidade = baker.make(
        "QuantidadePorPeriodo",
        grupo_inclusao_normal=grupo,
        numero_alunos=100,
        periodo_escolar=periodo_manha,
    )
    quantidade.tipos_alimentacao.set([tipo_alimentacao])

    data = _payload_rpl(
        escola_com_vinculo_alimentacao,
        motivo_alteracao_cardapio_rpl,
        periodo_manha,
        tipo_alimentacao,
        tipo_alimentacao_lanche,
    )
    response = client_autenticado_vinculo_escola_cardapio.post(
        f"/{ENDPOINT_ALTERACAO_CARD}/",
        content_type="application/json",
        data=json.dumps(data),
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "non_field_errors": [
            "Para o dia 18/11, a inclusão autorizada não possui Refeição e "
            "Lanche autorizado para o periodo MANHA."
        ]
    }


@freeze_time("2019-10-01")
@patch(
    "src.cardapio.alteracao_tipo_alimentacao.api.viewsets.enviar_email_ue_cancelar_pedido_parcialmente"
)
def test_url_endpoint_alt_card_cancelamento_parcial_repetido_nao_cancela_total_nem_duplica(
    mock_envia_email,
    client_autenticado_vinculo_escola_cardapio,
    alteracao_cardapio_com_datas_intervalo,
):
    primeira_data = alteracao_cardapio_com_datas_intervalo.datas_intervalo.first()
    payload = {"datas": [primeira_data.data.strftime("%Y-%m-%d")]}
    url = (
        f"/{ENDPOINT_ALTERACAO_CARD}/"
        f"{alteracao_cardapio_com_datas_intervalo.uuid}/{constants.ESCOLA_CANCELA}/"
    )

    response_1 = client_autenticado_vinculo_escola_cardapio.patch(
        url, content_type="application/json", data=json.dumps(payload)
    )
    response_2 = client_autenticado_vinculo_escola_cardapio.patch(
        url, content_type="application/json", data=json.dumps(payload)
    )

    assert response_1.status_code == status.HTTP_200_OK
    assert response_2.status_code == status.HTTP_400_BAD_REQUEST
    alteracao_cardapio_com_datas_intervalo.refresh_from_db()
    assert (
        str(alteracao_cardapio_com_datas_intervalo.status)
        == PedidoAPartirDaEscolaWorkflow.DRE_A_VALIDAR
    )
    assert mock_envia_email.call_count == 1
    assert (
        LogSolicitacoesUsuario.objects.filter(
            uuid_original=alteracao_cardapio_com_datas_intervalo.uuid,
            status_evento=LogSolicitacoesUsuario.ESCOLA_CANCELOU,
        ).count()
        == 0
    )
