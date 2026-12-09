import datetime
import json
from unittest.mock import patch

import pytest
from freezegun import freeze_time
from model_bakery import baker
from rest_framework import status

from src.core.models import LogAlunosMatriculadosFaixaEtariaDia
from src.dados_comuns.constants import (
    DIETA_ESPECIAL_TIPO_A,
    MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO,
    TIPOS_UNIDADE_ESCOLAR,
    NomesParaTesteEscola,
    PayloadVariaveis,
    StringsValidationErrors,
)
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.medicao_inicial.models import (
    CategoriaMedicao,
    DescontoFinanceiro,
    DiaParaCorrigir,
    DiaSobremesaDoce,
    GrupoMedicao,
    LancheEmergencialDiario,
    Medicao,
    ParametrizacaoFinanceira,
    TipoValorParametrizacaoFinanceira,
    ValorMedicao,
)
from src.medicao_inicial.services.relatorio_adesao import (
    obtem_resultados_para_dia,
    obtem_resultados_para_escola,
)

TIPOS_UNIDADE_PFOM = [
    TIPOS_UNIDADE_ESCOLAR.EMEF_P_FOM.value,
    TIPOS_UNIDADE_ESCOLAR.EMEI_P_FOM.value,
]


def _configura_escola_pfom(escola, tipo_unidade_pfom):
    escola.tipo_unidade = baker.make("TipoUnidadeEscolar", iniciais=tipo_unidade_pfom)
    escola.nome = f"{tipo_unidade_pfom} TESTE"
    escola.save(update_fields=["tipo_unidade", "nome"])
    escola.refresh_from_db()


def test_url_endpoint_cria_dias_sobremesa_doce(client_autenticado_coordenador_codae):
    tipo_sobremesa_doce = baker.make("TipoSobremesaDoce", nome="Sobremesa Doce")
    tipo_sobremesa_af = baker.make("TipoSobremesaDoce", nome="Sobremesa AF")
    data = {
        "data": "2022-08-08",
        "cadastros_calendario": [
            {
                "editais": [
                    "85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2",
                    "10b56d45-b82d-4cce-9a14-36bbb082ac4d",
                ],
                "tipo_unidades": [
                    "1cc3253b-e297-42b3-8e57-ebfd115a1aba",
                    "40ee89a7-dc70-4abb-ae21-369c67f2b9e3",
                ],
                "tipo": str(tipo_sobremesa_doce.uuid),
            },
            {
                "editais": [
                    "85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2",
                    "00f008ea-3410-4547-99e6-4e91e0168af8",
                ],
                "tipo_unidades": [
                    "ac4858ff-1c11-41f3-b539-7a02696d6d1b",
                ],
                "tipo": str(tipo_sobremesa_af.uuid),
            },
        ],
    }
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/dias-sobremesa-doce/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_201_CREATED
    assert DiaSobremesaDoce.objects.count() == 6
    assert DiaSobremesaDoce.objects.filter(tipo=tipo_sobremesa_doce).count() == 4
    assert DiaSobremesaDoce.objects.filter(tipo=tipo_sobremesa_af).count() == 2

    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/dias-sobremesa-doce/lista-dias/?mes=8&ano=2022"
        "&escola_uuid=95ad02fb-d746-4e0c-95f4-0181a99bc192",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == []

    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/dias-sobremesa-doce/?mes=8&ano=2022",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == 6
    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/dias-sobremesa-doce/?mes=9&ano=2022",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == 0
    data = {"data": "2022-08-08", "cadastros_calendario": []}
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/dias-sobremesa-doce/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_201_CREATED
    assert DiaSobremesaDoce.objects.count() == 0


def test_url_endpoint_nao_permite_criar_dias_sobremesa_doce_tipos_diferentes(
    client_autenticado_coordenador_codae,
):
    tipo_doce = baker.make("TipoSobremesaDoce", nome="Sobremesa Doce")
    tipo_af = baker.make("TipoSobremesaDoce", nome="Sobremesa AF")
    data = {
        "data": "2022-08-08",
        "cadastros_calendario": [
            {
                "editais": ["85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2"],
                "tipo_unidades": ["1cc3253b-e297-42b3-8e57-ebfd115a1aba"],
                "tipo": str(tipo_doce.uuid),
            },
            {
                "editais": ["85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2"],
                "tipo_unidades": ["1cc3253b-e297-42b3-8e57-ebfd115a1aba"],
                "tipo": str(tipo_af.uuid),
            },
        ],
    }

    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/dias-sobremesa-doce/",
        content_type="application/json",
        data=data,
    )
    print(repr(response.json()))
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["non_field_errors"][0] == (
        "Não é possível realizar o cadastro. Já existe uma Sobremesa Doce "
        "cadastrada para esta Data, Edital e Tipo de Unidade."
    )
    assert DiaSobremesaDoce.objects.count() == 0


def test_url_endpoint_update_dia_sobremesa_doce(
    client_autenticado_coordenador_codae,
):
    tipo_doce = baker.make("TipoSobremesaDoce", nome="Sobremesa Doce")
    tipo_af = baker.make("TipoSobremesaDoce", nome="Sobremesa AF")
    create_data = {
        "data": "2022-08-08",
        "cadastros_calendario": [
            {
                "editais": ["85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2"],
                "tipo_unidades": ["1cc3253b-e297-42b3-8e57-ebfd115a1aba"],
                "tipo": str(tipo_doce.uuid),
            },
        ],
    }
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/dias-sobremesa-doce/",
        content_type="application/json",
        data=create_data,
    )
    assert response.status_code == status.HTTP_201_CREATED
    assert DiaSobremesaDoce.objects.count() == 1

    registro = DiaSobremesaDoce.objects.first()
    update_data = {
        "data": "2022-08-08",
        "cadastros_calendario": [
            {
                "editais": ["85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2"],
                "tipo_unidades": ["1cc3253b-e297-42b3-8e57-ebfd115a1aba"],
                "tipo": str(tipo_af.uuid),
            },
        ],
    }
    response = client_autenticado_coordenador_codae.put(
        f"/medicao-inicial/dias-sobremesa-doce/{registro.uuid}/",
        content_type="application/json",
        data=update_data,
    )
    assert response.status_code == status.HTTP_200_OK
    assert DiaSobremesaDoce.objects.count() == 1
    registro = DiaSobremesaDoce.objects.first()
    assert registro.tipo == tipo_af


def test_url_endpoint_update_dia_sobremesa_doce_nao_permite_adicionar_outro_tipo(
    client_autenticado_coordenador_codae,
):
    tipo_doce = baker.make("TipoSobremesaDoce", nome="Sobremesa Doce")
    tipo_af = baker.make("TipoSobremesaDoce", nome="Sobremesa AF")
    create_data = {
        "data": "2022-08-08",
        "cadastros_calendario": [
            {
                "editais": ["85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2"],
                "tipo_unidades": ["1cc3253b-e297-42b3-8e57-ebfd115a1aba"],
                "tipo": str(tipo_doce.uuid),
            },
        ],
    }

    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/dias-sobremesa-doce/",
        content_type="application/json",
        data=create_data,
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert DiaSobremesaDoce.objects.count() == 1

    registro = DiaSobremesaDoce.objects.first()
    update_data = {
        "data": "2022-08-08",
        "cadastros_calendario": [
            {
                "editais": ["85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2"],
                "tipo_unidades": ["1cc3253b-e297-42b3-8e57-ebfd115a1aba"],
                "tipo": str(tipo_doce.uuid),
            },
            {
                "editais": ["85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2"],
                "tipo_unidades": ["1cc3253b-e297-42b3-8e57-ebfd115a1aba"],
                "tipo": str(tipo_af.uuid),
            },
        ],
    }

    response = client_autenticado_coordenador_codae.patch(
        f"/medicao-inicial/dias-sobremesa-doce/{registro.uuid}/",
        content_type="application/json",
        data=update_data,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["non_field_errors"][0] == (
        "Não é possível realizar o cadastro. Já existe uma Sobremesa Doce "
        "cadastrada para esta Data, Edital e Tipo de Unidade."
    )

    assert DiaSobremesaDoce.objects.count() == 1
    assert DiaSobremesaDoce.objects.filter(tipo=tipo_doce).count() == 1
    assert DiaSobremesaDoce.objects.filter(tipo=tipo_af).count() == 0


def test_url_endpoint_list_dias_erro(client_autenticado_coordenador_codae):
    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/dias-sobremesa-doce/lista-dias/?mes=8&ano=2022"
        "&escola_uuid=95ad02fb-d746-4e0c-95f4-0181a99bc193",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_url_endpoint_lista_dias_filtro_tipo_padrao(
    client_autenticado_coordenador_codae,
):
    tipo_doce = baker.make("TipoSobremesaDoce", nome="Sobremesa Doce")
    create_data = {
        "data": "2022-08-08",
        "cadastros_calendario": [
            {
                "editais": ["85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2"],
                "tipo_unidades": ["1cc3253b-e297-42b3-8e57-ebfd115a1aba"],
                "tipo": str(tipo_doce.uuid),
            },
        ],
    }
    response_post = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/dias-sobremesa-doce/",
        content_type="application/json",
        data=create_data,
    )
    assert response_post.status_code == status.HTTP_201_CREATED

    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/dias-sobremesa-doce/lista-dias/?mes=8&ano=2022",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == ["2022-08-08"]


def test_url_endpoint_lista_dias_filtro_tipo_af(
    client_autenticado_coordenador_codae,
):
    tipo_af = baker.make("TipoSobremesaDoce", nome="Sobremesa AF")
    create_data = {
        "data": "2022-08-10",
        "cadastros_calendario": [
            {
                "editais": ["85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2"],
                "tipo_unidades": ["1cc3253b-e297-42b3-8e57-ebfd115a1aba"],
                "tipo": str(tipo_af.uuid),
            },
        ],
    }

    create_response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/dias-sobremesa-doce/",
        content_type="application/json",
        data=create_data,
    )

    assert create_response.status_code == status.HTTP_201_CREATED

    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/dias-sobremesa-doce/lista-dias/"
        "?mes=8&ano=2022&tipo=Sobremesa+AF",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == ["2022-08-10"]


def test_url_endpoint_lanches_emergenciais_diarios(
    client_autenticado_coordenador_codae, escola, escola_emei
):
    LancheEmergencialDiario.objects.create(
        escola=escola,
        data_inicial=datetime.date(2026, 3, 1),
        data_final=None,
    )
    LancheEmergencialDiario.objects.create(
        escola=escola,
        data_inicial=datetime.date(2026, 1, 1),
        data_final=datetime.date(2026, 2, 28),
    )
    LancheEmergencialDiario.objects.create(
        escola=escola_emei,
        data_inicial=datetime.date(2026, 3, 1),
        data_final=None,
    )

    response = client_autenticado_coordenador_codae.get(
        f"/medicao-inicial/lanches-emergenciais-diarios/?escola_uuid={escola.uuid}&mes=04&ano=2026",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == 1
    assert response.json()[0]["escola_uuid"] == str(escola.uuid)
    assert response.json()[0]["data_inicial"] == "01/03/2026"
    assert response.json()[0]["data_final"] is None


def test_url_endpoint_solicitacao_medicao_inicial(
    client_autenticado_da_escola,
    escola,
    solicitacao_medicao_inicial,
    solicitacao_medicao_inicial_sem_arquivo,
    responsavel,
    tipo_contagem_alimentacao,
    aluno,
    faixas_etarias_ativas,
    periodos_integral_parcial_e_logs,
    usuario_admin,
):
    assert escola.modulo_gestao == "TERCEIRIZADA"
    response = client_autenticado_da_escola.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/?escola={escola.uuid}&mes=09&ano=2022",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.data) == 0
    data_create = {
        "ano": 2022,
        "mes": 11,
        "escola": escola.uuid,
        "responsaveis": [{"nome": responsavel.nome, "rf": responsavel.rf}],
        "tipo_contagem_alimentacoes": [tipo_contagem_alimentacao.uuid],
        "alunos_periodo_parcial": [
            {"aluno": aluno.uuid, "data": "05/12/2022", "data_removido": "10/12/2022"}
        ],
    }
    response = client_autenticado_da_escola.post(
        "/medicao-inicial/solicitacao-medicao-inicial/",
        content_type="application/json",
        data=data_create,
    )
    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["logs"][0]["usuario"]["email"] != usuario_admin.email
    data_update = {
        "escola": str(escola.uuid),
        PayloadVariaveis.TIPO_CONTAGEM_ALIMENTACOES.value: [
            tipo_contagem_alimentacao.uuid
        ],
        "com_ocorrencias": True,
    }
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_sem_arquivo.uuid}/",
        content_type="application/json",
        data=data_update,
    )
    assert response.status_code == status.HTTP_200_OK


def test_url_endpoint_nao_tem_permissao_para_encerrar_medicao(
    client_autenticado_adm_da_escola,
    escola,
    solicitacao_medicao_inicial,
    solicitacao_medicao_inicial_sem_arquivo,
    responsavel,
    tipo_contagem_alimentacao,
    log_alunos_regulares,
    usuario_admin,
):
    data_update = {
        "escola": str(escola.uuid),
        "tipo_contagem_alimentacoes": str(tipo_contagem_alimentacao.uuid),
        "com_ocorrencias": True,
        "finaliza_medicao": True,
    }
    response = client_autenticado_adm_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_sem_arquivo.uuid}/",
        content_type="application/json",
        data=data_update,
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    json = response.json()
    assert json == {"detail": StringsValidationErrors.PERMISSAO_NEGADA.value}


def test_url_endpoint_valores_medicao_com_grupo(
    client_autenticado_da_escola, solicitacao_medicao_inicial_com_grupo
):
    url = "/medicao-inicial/valores-medicao/?nome_periodo_escolar=MANHA&nome_grupo=Programas e Projetos"
    url += f"&uuid_solicitacao_medicao={solicitacao_medicao_inicial_com_grupo.uuid}"
    response = client_autenticado_da_escola.get(url, content_type="application/json")
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == 1


def test_url_endpoint_valores_medicao(
    client_autenticado_da_escola, solicitacao_medicao_inicial
):
    url = "/medicao-inicial/valores-medicao/?nome_periodo_escolar=MANHA"
    url += f"&uuid_solicitacao_medicao={solicitacao_medicao_inicial.uuid}"
    response = client_autenticado_da_escola.get(url, content_type="application/json")
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == 1


def test_url_endpoint_medicao(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial,
    periodo_escolar,
    categoria_medicao,
    medicao,
    usuario_admin,
):
    data = {
        "periodo_escolar": periodo_escolar.nome,
        "solicitacao_medicao_inicial": solicitacao_medicao_inicial.uuid,
        "valores_medicao": [
            {
                "categoria_medicao": categoria_medicao.id,
                "dia": "01",
                "nome_campo": "repeticao_refeicao",
                "tipo_alimentacao": "",
                "valor": "100",
            }
        ],
    }
    response = client_autenticado_da_escola.post(
        "/medicao-inicial/medicao/", content_type="application/json", data=data
    )
    assert response.status_code == status.HTTP_201_CREATED
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/medicao/{medicao.uuid}/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_200_OK
    data_valor_0 = {
        "periodo_escolar": periodo_escolar.nome,
        "solicitacao_medicao_inicial": solicitacao_medicao_inicial.uuid,
        "valores_medicao": [
            {
                "categoria_medicao": categoria_medicao.id,
                "dia": "01",
                "nome_campo": "repeticao_refeicao",
                "tipo_alimentacao": "",
                "valor": 0,
            }
        ],
    }
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/medicao/{medicao.uuid}/",
        content_type="application/json",
        data=data_valor_0,
    )
    assert response.status_code == status.HTTP_200_OK

    response = client_autenticado_da_escola.delete(
        f"/medicao-inicial/valores-medicao/{medicao.valores_medicao.first().uuid}/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT


@freeze_time("2022-07-25")
def test_url_endpoint_feriados_no_mes(client_autenticado_da_escola):
    response = client_autenticado_da_escola.get(
        "/medicao-inicial/medicao/feriados-no-mes/?mes=09&ano=2022",
        content_type="application/json",
    )
    assert response.data["results"] == ["07"]
    assert response.status_code == status.HTTP_200_OK


def test_url_endpoint_meses_anos(
    client_autenticado_diretoria_regional, solicitacoes_medicao_inicial
):
    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/meses-anos/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["results"]) == 4


def test_url_endpoint_periodos_grupos_medicao(
    client_autenticado_diretoria_regional,
    solicitacao_medicao_inicial_com_valores_repeticao,
):
    uuid_solicitacao = solicitacao_medicao_inicial_com_valores_repeticao.uuid
    response = client_autenticado_diretoria_regional.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/periodos-grupos-medicao/?uuid_solicitacao={uuid_solicitacao}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    results = response.data["results"]
    assert [r["periodo_escolar"] for r in results] == [
        "MANHA",
        "TARDE",
        "INTEGRAL",
        "NOITE",
        None,
        None,
        None,
    ]
    assert [r["grupo"] for r in results] == [
        None,
        None,
        None,
        None,
        GrupoMedicao.PROGRAMAS_E_PROJETOS,
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
        "ETEC",
    ]
    assert [r["nome_periodo_grupo"] for r in results] == [
        "MANHA",
        "TARDE",
        "INTEGRAL",
        "NOITE",
        GrupoMedicao.PROGRAMAS_E_PROJETOS,
        GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
        "ETEC",
    ]


def test_url_endpoint_quantidades_alimentacoes_lancadas_periodo_grupo_escola_comum(
    client_autenticado_da_escola, solicitacao_medicao_inicial_com_valores_repeticao
):
    uuid_solicitacao = solicitacao_medicao_inicial_com_valores_repeticao.uuid
    response = client_autenticado_da_escola.get(
        "/medicao-inicial/solicitacao-medicao-inicial/quantidades-alimentacoes-lancadas-periodo-grupo/"
        f"?uuid_solicitacao={uuid_solicitacao}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert (
        len([r for r in response.data["results"] if r["nome_periodo_grupo"] == "MANHA"])
        == 1
    )
    assert [r for r in response.data["results"] if r["nome_periodo_grupo"] == "MANHA"][
        0
    ]["valor_total"] == 350


def test_url_endpoint_quantidades_alimentacoes_lancadas_extraordinaria(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
    categoria_medicao_solicitacoes_alimentacao,
):
    solicitacao = solicitacao_medicao_inicial_lanche_emergencial_extraordinario
    grupo = baker.make(
        "GrupoMedicao",
        nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
    )
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
        status="MEDICAO_CORRECAO_SOLICITADA_CODAE",
    )
    baker.make(
        "ValorMedicao",
        medicao=medicao,
        categoria_medicao=categoria_medicao_solicitacoes_alimentacao,
        dia="02",
        semana="2",
        nome_campo="lanche_emergencial",
        valor="15",
    )

    response = client_autenticado_da_escola.get(
        "/medicao-inicial/solicitacao-medicao-inicial/quantidades-alimentacoes-lancadas-periodo-grupo/"
        f"?uuid_solicitacao={solicitacao.uuid}",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    resultados = [
        r
        for r in response.data["results"]
        if r["nome_periodo_grupo"]
        == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
    ]
    assert len(resultados) == 1
    assert resultados[0]["valor_total"] == 15


def test_url_endpoint_quantidades_alimentacoes_lancadas_extraordinaria_ignora_campos_de_outros_grupos(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
    categoria_medicao_solicitacoes_alimentacao,
):
    solicitacao = solicitacao_medicao_inicial_lanche_emergencial_extraordinario
    grupo = baker.make(
        "GrupoMedicao",
        nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
    )
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    for nome_campo, valor in [
        ("lanche_emergencial", "300"),
        ("kit_lanche", "10"),
        ("lanche", "0"),
        ("lanche_4h", "0"),
        ("refeicao", "0"),
        ("sobremesa", "0"),
    ]:
        baker.make(
            "ValorMedicao",
            medicao=medicao,
            categoria_medicao=categoria_medicao_solicitacoes_alimentacao,
            dia="02",
            semana="2",
            nome_campo=nome_campo,
            valor=valor,
        )

    response = client_autenticado_da_escola.get(
        "/medicao-inicial/solicitacao-medicao-inicial/quantidades-alimentacoes-lancadas-periodo-grupo/"
        f"?uuid_solicitacao={solicitacao.uuid}",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    resultado = [
        r
        for r in response.data["results"]
        if r["nome_periodo_grupo"]
        == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
    ][0]
    assert resultado["valor_total"] == 300
    nomes_campos = [v["nome_campo"] for v in resultado["valores"]]
    assert "kit_lanche" not in nomes_campos
    assert "lanche_emergencial" in nomes_campos


def test_url_endpoint_quantidades_alimentacoes_lancadas_periodo_grupo_escola_cei(
    client_autenticado_da_escola_cei,
    solicitacao_medicao_inicial_varios_valores_escola_cei,
):
    uuid_solicitacao = solicitacao_medicao_inicial_varios_valores_escola_cei.uuid
    response = client_autenticado_da_escola_cei.get(
        "/medicao-inicial/solicitacao-medicao-inicial/quantidades-alimentacoes-lancadas-periodo-grupo/"
        f"?uuid_solicitacao={uuid_solicitacao}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert (
        len(
            [
                r
                for r in response.data["results"]
                if r["nome_periodo_grupo"] == "INTEGRAL"
            ]
        )
        == 1
    )
    assert [
        r for r in response.data["results"] if r["nome_periodo_grupo"] == "INTEGRAL"
    ][0]["quantidade_alunos"] == 20
    assert [
        r for r in response.data["results"] if r["nome_periodo_grupo"] == "INTEGRAL"
    ][0]["valor_total"] == 100
    assert (
        len(
            [
                r
                for r in response.data["results"]
                if r["nome_periodo_grupo"] == "PARCIAL"
            ]
        )
        == 1
    )
    assert [
        r for r in response.data["results"] if r["nome_periodo_grupo"] == "PARCIAL"
    ][0]["quantidade_alunos"] == 36
    assert [
        r for r in response.data["results"] if r["nome_periodo_grupo"] == "PARCIAL"
    ][0]["valor_total"] == 108
    assert (
        len([r for r in response.data["results"] if r["nome_periodo_grupo"] == "TARDE"])
        == 1
    )
    assert [r for r in response.data["results"] if r["nome_periodo_grupo"] == "TARDE"][
        0
    ]["quantidade_alunos"] == 52
    assert [r for r in response.data["results"] if r["nome_periodo_grupo"] == "TARDE"][
        0
    ]["valor_total"] == 104


def test_url_endpoint_quantidades_alimentacoes_lancadas_periodo_grupo_escola_cemei(
    client_autenticado_da_escola_cemei,
    solicitacao_medicao_inicial_varios_valores_escola_cemei,
):
    uuid_solicitacao = solicitacao_medicao_inicial_varios_valores_escola_cemei.uuid
    response = client_autenticado_da_escola_cemei.get(
        "/medicao-inicial/solicitacao-medicao-inicial/quantidades-alimentacoes-lancadas-periodo-grupo/"
        f"?uuid_solicitacao={uuid_solicitacao}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert (
        len(
            [
                r
                for r in response.data["results"]
                if r["nome_periodo_grupo"] == "INTEGRAL"
            ]
        )
        == 1
    )
    assert [
        r for r in response.data["results"] if r["nome_periodo_grupo"] == "INTEGRAL"
    ][0]["quantidade_alunos"] == 30
    assert [
        r for r in response.data["results"] if r["nome_periodo_grupo"] == "INTEGRAL"
    ][0]["valor_total"] == 150
    assert (
        len(
            [
                r
                for r in response.data["results"]
                if r["nome_periodo_grupo"] == "PARCIAL"
            ]
        )
        == 1
    )
    assert [
        r for r in response.data["results"] if r["nome_periodo_grupo"] == "PARCIAL"
    ][0]["quantidade_alunos"] == 60
    assert [
        r for r in response.data["results"] if r["nome_periodo_grupo"] == "PARCIAL"
    ][0]["valor_total"] == 180
    assert (
        len(
            [
                r
                for r in response.data["results"]
                if r["nome_periodo_grupo"] == GrupoMedicao.INFANTIL_MANHA
            ]
        )
        == 1
    )
    with pytest.raises(KeyError):
        [
            r
            for r in response.data["results"]
            if r["nome_periodo_grupo"] == GrupoMedicao.INFANTIL_MANHA
        ][0]["quantidade_alunos"]
    assert [
        r
        for r in response.data["results"]
        if r["nome_periodo_grupo"] == GrupoMedicao.INFANTIL_MANHA
    ][0]["valor_total"] == 80


def test_url_endpoint_historico_ocorrencias_pdf(
    client_autenticado_da_escola, solicitacao_medicao_inicial_com_valores_repeticao
):
    uuid_solicitacao = solicitacao_medicao_inicial_com_valores_repeticao.uuid
    response = client_autenticado_da_escola.get(
        "/medicao-inicial/solicitacao-medicao-inicial/historico-ocorrencias-pdf/"
        f"?uuid={uuid_solicitacao}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO}


def test_url_endpoint_relatorio_pdf(
    client_autenticado_da_escola, solicitacao_medicao_inicial_com_valores_repeticao
):
    uuid_solicitacao = solicitacao_medicao_inicial_com_valores_repeticao.uuid
    response = client_autenticado_da_escola.get(
        "/medicao-inicial/solicitacao-medicao-inicial/relatorio-pdf/"
        f"?uuid={uuid_solicitacao}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO}


@pytest.mark.parametrize(
    "dividida, sufixo_esperado",
    [
        (True, " (EMPRESA ANTERIOR LTDA) - 4/2023.pdf"),
        (False, "EMEF TESTE - 4/2023.pdf"),
    ],
)
def test_url_endpoint_relatorio_pdf_nome_arquivo_medicao_dividida(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_com_valores_repeticao,
    dividida,
    sufixo_esperado,
):
    solicitacao = solicitacao_medicao_inicial_com_valores_repeticao
    solicitacao.rastro_terceirizada = baker.make(
        "Terceirizada", razao_social="EMPRESA ANTERIOR LTDA"
    )
    solicitacao.data_final = datetime.date(2023, 4, 17) if dividida else None
    solicitacao.save()

    with patch(
        "src.medicao_inicial.api.viewsets."
        "gera_pdf_relatorio_solicitacao_medicao_por_escola_async.delay"
    ) as mock_delay:
        response = client_autenticado_da_escola.get(
            "/medicao-inicial/solicitacao-medicao-inicial/relatorio-pdf/"
            f"?uuid={solicitacao.uuid}",
        )

    assert response.status_code == status.HTTP_200_OK
    assert mock_delay.call_args.kwargs["nome_arquivo"].endswith(sufixo_esperado)


def test_url_endpoint_relatorio_unificado_pdf_sem_mes_referencia(
    client_autenticado_diretoria_regional,
    grupo_escolar,
    escola,
):
    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/relatorio-unificado/"
        f"?grupo_escolar={grupo_escolar}&status=MEDICAO_APROVADA_PELA_CODAE&dre={escola.diretoria_regional.uuid}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == "É necessário informar o mês/ano de referência"


def test_url_endpoint_relatorio_unificado_pdf(
    client_autenticado_diretoria_regional,
    grupo_escolar,
    escola,
):
    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/relatorio-unificado/"
        f"?mes=05&ano=2023&grupo_escolar={grupo_escolar}&status=MEDICAO_APROVADA_PELA_CODAE&dre={escola.diretoria_regional.uuid}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "erro": "Não foram encontradas Medições Iniciais para o grupo e mês de referência selecionados"
    }


def test_url_endpoint_medicao_dashboard_totalizadores_dre(
    client_autenticado_diretoria_regional, solicitacoes_medicao_inicial
):
    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-totalizadores/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()["results"]) == 9


def cria_solicitacao_dashboard_pendencia_dre(
    escola,
    mes,
    status_medicao,
):
    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola,
        mes=mes,
        ano="2025",
        status="MEDICAO_CORRIGIDA_PARA_CODAE",
    )
    baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        status=status_medicao,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_CORRIGIDA_PARA_CODAE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
    )
    return solicitacao


def test_dashboard_totalizadores_informa_pendencias_acao_dre(
    client_autenticado_diretoria_regional,
    escola,
):
    cria_solicitacao_dashboard_pendencia_dre(
        escola,
        mes="08",
        status_medicao=Medicao.workflow_class.MEDICAO_APROVADA_PELA_CODAE,
    )
    cria_solicitacao_dashboard_pendencia_dre(
        escola,
        mes="09",
        status_medicao=Medicao.workflow_class.MEDICAO_CORRIGIDA_PARA_CODAE,
    )

    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-totalizadores/",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    totalizador = next(
        item
        for item in response.json()["results"]
        if item["status"] == "MEDICAO_CORRIGIDA_PARA_CODAE"
    )
    assert totalizador["total"] == 2
    assert totalizador["total_pendentes_acao_dre"] == 1
    assert totalizador["possui_pendencias_acao_dre"] is True


def test_dashboard_resultados_filtra_pendencias_acao_dre(
    client_autenticado_diretoria_regional,
    escola,
):
    solicitacao_pendente = cria_solicitacao_dashboard_pendencia_dre(
        escola,
        mes="08",
        status_medicao=Medicao.workflow_class.MEDICAO_APROVADA_PELA_CODAE,
    )
    cria_solicitacao_dashboard_pendencia_dre(
        escola,
        mes="09",
        status_medicao=Medicao.workflow_class.MEDICAO_CORRIGIDA_PARA_CODAE,
    )
    url_base = (
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/"
        "?status=MEDICAO_CORRIGIDA_PARA_CODAE"
    )
    response_sem_filtro = client_autenticado_diretoria_regional.get(
        f"{url_base}&somente_pendentes_acao_dre=false",
        content_type="application/json",
    )

    assert response_sem_filtro.status_code == status.HTTP_200_OK
    assert response_sem_filtro.json()["results"]["total"] == 2

    response = client_autenticado_diretoria_regional.get(
        f"{url_base}&somente_pendentes_acao_dre=true",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    resultados = response.json()["results"]
    assert resultados["total"] == 1
    assert resultados["dados"][0]["uuid"] == str(solicitacao_pendente.uuid)
    assert resultados["dados"][0]["pendente_acao_dre"] is True


def test_url_endpoint_medicao_dashboard_resultados_dre(
    client_autenticado_diretoria_regional, solicitacoes_medicao_inicial
):
    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["results"]["total"] == 4
    assert len(response.json()["results"]["dados"]) == 4


def test_url_endpoint_medicao_dashboard_dre_com_filtros(
    client_autenticado_diretoria_regional, solicitacoes_medicao_inicial
):
    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/?status=MEDICAO_ENVIADA_PELA_UE",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["results"]["total"] == 2
    assert len(response.json()["results"]["dados"]) == 2


def test_url_endpoint_medicao_dashboard_escola(
    client_autenticado_da_escola, solicitacoes_medicao_inicial
):
    response = client_autenticado_da_escola.get(
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["results"]["total"] == 3
    assert len(response.json()["results"]["dados"]) == 3


def test_url_endpoint_medicao_dashboard_escola_com_filtros(
    client_autenticado_da_escola, solicitacoes_medicao_inicial
):
    response = client_autenticado_da_escola.get(
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/?status=MEDICAO_ENVIADA_PELA_UE",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["results"]["total"] == 2
    assert len(response.json()["results"]["dados"]) == 2


def test_url_endpoint_medicao_dashboard_codae(
    client_autenticado_coordenador_codae, solicitacoes_medicao_inicial_codae
):
    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["results"]["total"] == 5
    assert len(response.json()["results"]["dados"]) == 5


def test_url_endpoint_medicao_dashboard_codae_com_filtros(
    client_autenticado_coordenador_codae, solicitacoes_medicao_inicial_codae
):
    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/solicitacao-medicao-inicial/dashboard-resultados/?dre=3972e0e9-2d8e-472a-9dfa-30cd219a6d9a",
        content_type="application/json",
    )
    assert response.json()["results"]["total"] == 5
    assert len(response.json()["results"]["dados"]) == 5


def test_url_dre_aprova_medicao(
    client_autenticado_diretoria_regional,
    medicao_status_enviada_pela_ue,
    medicao_aprovada_pela_dre,
):
    viewset_url = "/medicao-inicial/medicao/"
    uuid = medicao_status_enviada_pela_ue.uuid
    response = client_autenticado_diretoria_regional.patch(
        f"{viewset_url}{uuid}/dre-aprova-medicao/",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "MEDICAO_APROVADA_PELA_DRE"

    uuid = medicao_aprovada_pela_dre.uuid
    response = client_autenticado_diretoria_regional.patch(
        f"{viewset_url}{uuid}/dre-aprova-medicao/",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "Erro de transição de estado:" in response.data["detail"]


def test_url_dre_solicita_correcao_periodo(
    client_autenticado_diretoria_regional,
    medicao_status_enviada_pela_ue,
    medicao_status_inicial,
    categoria_medicao,
):
    data = {
        "uuids_valores_medicao_para_correcao": ["0b599490-477f-487b-a49e-c8e7cfdcd00b"],
        "justificativa": "<p>TESTE JUSTIFICATIVA</p>",
        "dias_para_corrigir": [
            {"dia": "01", "categoria_medicao_uuid": str(categoria_medicao.uuid)},
            {"dia": "10", "categoria_medicao_uuid": str(categoria_medicao.uuid)},
        ],
    }
    viewset_url = "/medicao-inicial/medicao/"
    uuid = medicao_status_enviada_pela_ue.uuid
    response = client_autenticado_diretoria_regional.patch(
        f"{viewset_url}{uuid}/dre-pede-correcao-medicao/",
        content_type="application/json",
        data=data,
    )

    medicao_uuid = str(response.data["valores_medicao"][0]["medicao_uuid"])
    medicao = Medicao.objects.filter(uuid=medicao_uuid).first()
    assert DiaParaCorrigir.objects.count() == 2

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "MEDICAO_CORRECAO_SOLICITADA"
    assert medicao.logs.last().justificativa == data["justificativa"]

    data["uuids_valores_medicao_para_correcao"] = [
        "128f36e2-ea93-4e05-9641-50b0c79ddb5e"
    ]
    uuid = medicao_status_inicial.uuid

    response = client_autenticado_diretoria_regional.patch(
        f"{viewset_url}{uuid}/dre-pede-correcao-medicao/",
        content_type="application/json",
        data=data,
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "MEDICAO_CORRECAO_SOLICITADA"


def test_url_escola_corrige_medicao_para_dre_sucesso(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_medicao_correcao_solicitada,
):
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_correcao_solicitada.uuid}/"
        f"escola-corrige-medicao-para-dre/"
    )
    assert response.status_code == status.HTTP_200_OK
    solicitacao_medicao_inicial_medicao_correcao_solicitada.refresh_from_db()
    assert (
        solicitacao_medicao_inicial_medicao_correcao_solicitada.status
        == solicitacao_medicao_inicial_medicao_correcao_solicitada.workflow_class.MEDICAO_CORRIGIDA_PELA_UE
    )

    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_correcao_solicitada.uuid}/"
        f"escola-corrige-medicao-para-dre/"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: solicitação já está no status Corrigido para DRE"
    }


@pytest.mark.parametrize(
    "tipo_unidade_pfom",
    TIPOS_UNIDADE_PFOM,
    ids=["emef-p-fom", "emei-p-fom"],
)
def test_url_escola_corrige_medicao_para_dre_pfom_nao_recebe_403(
    client_autenticado_adm_da_escola,
    escola,
    log_alunos_regulares,
    solicitacao_medicao_inicial_medicao_correcao_solicitada,
    tipo_unidade_pfom,
):
    _configura_escola_pfom(escola, tipo_unidade_pfom)

    assert escola.eh_p_fom is True
    assert escola.possui_alunos_regulares is True

    response = client_autenticado_adm_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_correcao_solicitada.uuid}/"
        f"escola-corrige-medicao-para-dre/"
    )

    assert response.status_code == status.HTTP_200_OK


def test_url_escola_corrige_medicao_para_dre_erro_transicao(
    client_autenticado_da_escola, solicitacao_medicao_inicial
):
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial.uuid}/"
        f"escola-corrige-medicao-para-dre/"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'ue_corrige' isn't available from state "
        "'MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE'."
    }


def test_url_escola_corrige_medicao_para_dre_erro_403(
    client_autenticado_diretoria_regional, solicitacao_medicao_inicial
):
    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial.uuid}/"
        f"escola-corrige-medicao-para-dre/"
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_url_dre_solicita_correcao_medicao(
    client_autenticado_diretoria_regional,
    solicitacao_medicao_inicial_medicao_enviada_pela_ue,
):
    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_enviada_pela_ue.uuid}/"
        f"dre-solicita-correcao-medicao/"
    )
    assert response.status_code == status.HTTP_200_OK
    solicitacao_medicao_inicial_medicao_enviada_pela_ue.refresh_from_db()
    assert (
        solicitacao_medicao_inicial_medicao_enviada_pela_ue.status
        == solicitacao_medicao_inicial_medicao_enviada_pela_ue.workflow_class.MEDICAO_CORRECAO_SOLICITADA
    )


def test_url_dre_solicita_correcao_medicao_erro_403(
    client_autenticado_da_escola, solicitacao_medicao_inicial_medicao_enviada_pela_ue
):
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_enviada_pela_ue.uuid}/"
        f"dre-solicita-correcao-medicao/"
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_url_dre_solicita_correcao_ocorrencia(
    client_autenticado_diretoria_regional,
    anexo_ocorrencia_medicao_inicial,
    anexo_ocorrencia_medicao_inicial_status_inicial,
):
    data = {"justificativa": "TESTE JUSTIFICATIVA"}
    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/ocorrencia/{anexo_ocorrencia_medicao_inicial.uuid}/dre-pede-correcao-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_200_OK
    assert (
        response.data["logs"][-1]["status_evento_explicacao"] == "Correção solicitada"
    )
    assert response.data["logs"][-1]["justificativa"] == data["justificativa"]

    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/ocorrencia/{anexo_ocorrencia_medicao_inicial_status_inicial.uuid}"
        f"/dre-pede-correcao-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "MEDICAO_CORRECAO_SOLICITADA"


def test_url_dre_aprova_ocorrencia(
    client_autenticado_diretoria_regional,
    anexo_ocorrencia_medicao_inicial,
    anexo_ocorrencia_medicao_inicial_status_inicial,
):
    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/ocorrencia/{anexo_ocorrencia_medicao_inicial.uuid}/dre-aprova-ocorrencia/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.data["logs"][-1]["status_evento_explicacao"] == "Aprovado pela DRE"

    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/ocorrencia/{anexo_ocorrencia_medicao_inicial_status_inicial.uuid}"
        f"/dre-pede-correcao-ocorrencia/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "MEDICAO_CORRECAO_SOLICITADA"


def test_url_ue_atualiza_ocorrencia_para_dre(
    client_autenticado_da_escola,
    sol_med_inicial_devolvida_pela_dre_para_ue,
    anexo_ocorrencia_medicao_inicial_status_inicial,
    usuario_admin,
):
    solicitacao = sol_med_inicial_devolvida_pela_dre_para_ue
    data = {"com_ocorrencias": "false", "justificativa": "TESTE 1"}
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao.uuid}/ue-atualiza-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.data["com_ocorrencias"] is False
    assert len(response.data["ocorrencia"]["logs"][-1]["anexos"]) == 0
    assert (
        response.data["ocorrencia"]["logs"][-1]["status_evento_explicacao"]
        == "Ocorrência excluída pela Escola"
    )

    anexos = [
        {"nome": "2.pdf", "base64": "data:application/pdf;base64,"},
        {
            "nome": "1.xlsx",
            "base64": "data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,",
        },
    ]
    anexos_json_string = json.dumps(anexos)
    data = {
        "com_ocorrencias": "true",
        "justificativa": "TESTE 2",
        "anexos": anexos_json_string,
    }
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao.uuid}/ue-atualiza-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.data["com_ocorrencias"] is True
    assert len(response.data["ocorrencia"]["logs"][-1]["anexos"]) == 2
    assert (
        response.data["ocorrencia"]["logs"][-1]["status_evento_explicacao"]
        == "Corrigido para DRE"
    )

    solicitacao = (
        anexo_ocorrencia_medicao_inicial_status_inicial.solicitacao_medicao_inicial
    )
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao.uuid}/ue-atualiza-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "Erro de transição de estado:" in response.data["detail"]


@pytest.mark.parametrize(
    "tipo_unidade_pfom",
    TIPOS_UNIDADE_PFOM,
    ids=["emef-p-fom", "emei-p-fom"],
)
def test_url_ue_atualiza_ocorrencia_pfom_nao_recebe_403(
    client_autenticado_adm_da_escola,
    escola,
    log_alunos_regulares,
    sol_med_inicial_devolvida_pela_dre_para_ue,
    tipo_unidade_pfom,
):
    _configura_escola_pfom(escola, tipo_unidade_pfom)

    assert escola.eh_p_fom is True
    assert escola.possui_alunos_regulares is True

    response = client_autenticado_adm_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{sol_med_inicial_devolvida_pela_dre_para_ue.uuid}/ue-atualiza-ocorrencia/",
        content_type="application/json",
        data={"com_ocorrencias": "false", "justificativa": "TESTE PFOM"},
    )

    assert response.status_code == status.HTTP_200_OK


def test_url_ue_atualiza_ocorrencia_para_codae(
    client_autenticado_da_escola,
    sol_med_inicial_devolvida_pela_codae_para_ue,
    anexo_ocorrencia_medicao_inicial_status_inicial,
):
    solicitacao = sol_med_inicial_devolvida_pela_codae_para_ue
    data = {"com_ocorrencias": "false", "justificativa": "TESTE 1"}
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao.uuid}/ue-atualiza-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.data["com_ocorrencias"] is False
    assert len(response.data["ocorrencia"]["logs"][-1]["anexos"]) == 0
    assert (
        response.data["ocorrencia"]["logs"][-1]["status_evento_explicacao"]
        == "Ocorrência excluída pela Escola"
    )

    anexos = [
        {"nome": "2.pdf", "base64": "data:application/pdf;base64,"},
        {
            "nome": "1.xlsx",
            "base64": "data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,",
        },
    ]
    anexos_json_string = json.dumps(anexos)
    data = {
        "com_ocorrencias": "true",
        "justificativa": "TESTE 2",
        "anexos": anexos_json_string,
    }
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao.uuid}/ue-atualiza-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.data["com_ocorrencias"] is True
    assert len(response.data["ocorrencia"]["logs"][-1]["anexos"]) == 2
    assert (
        response.data["ocorrencia"]["logs"][-1]["status_evento_explicacao"]
        == "Corrigido para CODAE"
    )

    solicitacao = (
        anexo_ocorrencia_medicao_inicial_status_inicial.solicitacao_medicao_inicial
    )
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao.uuid}/ue-atualiza-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "Erro de transição de estado:" in response.data["detail"]


@freeze_time("2023-07-18")
def test_url_endpoint_solicitacoes_lancadas(
    client_autenticado_da_escola, escola, solicitacoes_medicao_inicial
):
    assert escola.modulo_gestao == "TERCEIRIZADA"
    response = client_autenticado_da_escola.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/solicitacoes-lancadas/?escola={escola.uuid}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.data) == 2


def test_url_dre_aprova_solicitacao_medicao(
    client_autenticado_diretoria_regional,
    solicitacao_medicao_inicial_medicao_enviada_pela_ue,
):
    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_enviada_pela_ue.uuid}/"
        f"dre-aprova-solicitacao-medicao/"
    )
    assert response.status_code == status.HTTP_200_OK
    solicitacao_medicao_inicial_medicao_enviada_pela_ue.refresh_from_db()
    assert (
        solicitacao_medicao_inicial_medicao_enviada_pela_ue.status
        == solicitacao_medicao_inicial_medicao_enviada_pela_ue.workflow_class.MEDICAO_APROVADA_PELA_DRE
    )


def test_url_dre_aprova_solicitacao_medicao_erro_pendencias(
    client_autenticado_diretoria_regional,
    solicitacao_medicao_inicial_medicao_enviada_pela_ue_nok,
):
    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_enviada_pela_ue_nok.uuid}/"
        f"dre-aprova-solicitacao-medicao/"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {"detail": "Erro: existe(m) pendência(s) de análise"}


def test_url_dre_aprova_solicitacao_medicao_erro_transicao(
    client_autenticado_diretoria_regional,
    solicitacao_medicao_inicial_medicao_enviada_pela_ue_nok__2,
):
    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/"
        f"{solicitacao_medicao_inicial_medicao_enviada_pela_ue_nok__2.uuid}/"
        f"dre-aprova-solicitacao-medicao/"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'dre_aprova' isn't available from state "
        "'MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE'."
    }


def test_url_codae_aprova_solicitacao_medicao(
    client_autenticado_codae_medicao,
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok,
):
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.uuid}/"
        f"codae-aprova-solicitacao-medicao/"
    )
    assert response.status_code == status.HTTP_200_OK
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.refresh_from_db()
    assert (
        solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.status
        == solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.workflow_class.MEDICAO_APROVADA_PELA_CODAE
    )


def test_url_codae_aprova_solicitacao_medicao_erro_pendencias(
    client_autenticado_codae_medicao,
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_nok,
):
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/"
        f"{solicitacao_medicao_inicial_medicao_aprovada_pela_dre_nok.uuid}/"
        f"codae-aprova-solicitacao-medicao/"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {"detail": "Erro: existe(m) pendência(s) de análise"}


def test_url_codae_aprova_solicitacao_medicao_erro_transicao(
    client_autenticado_codae_medicao,
    solicitacao_medicao_inicial_medicao_enviada_pela_ue_nok,
):
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_enviada_pela_ue_nok.uuid}/"
        f"codae-aprova-solicitacao-medicao/"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'codae_aprova_medicao' isn't available from state "
        "'MEDICAO_ENVIADA_PELA_UE'."
    }


def test_url_codae_solicita_correcao_medicao(
    client_autenticado_codae_medicao,
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok,
):
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.uuid}/"
        f"codae-solicita-correcao-medicao/"
    )
    assert response.status_code == status.HTTP_200_OK
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.refresh_from_db()
    assert (
        solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.status
        == solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.workflow_class.MEDICAO_CORRECAO_SOLICITADA_CODAE
    )


def test_url_codae_solicita_correcao_medicao_erro_transicao(
    client_autenticado_codae_medicao, solicitacao_medicao_inicial
):
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial.uuid}/"
        f"codae-solicita-correcao-medicao/"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'codae_pede_correcao_medicao' isn't available from state "
        "'MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE'."
    }


def test_url_codae_solicita_correcao_medicao_erro_403(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok,
):
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.uuid}/"
        f"codae-solicita-correcao-medicao/"
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_url_codae_solicita_correcao_lanche_emergencial_extraordinario(
    client_autenticado_codae_medicao,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
    categoria_medicao,
):
    solicitacao = solicitacao_medicao_inicial_lanche_emergencial_extraordinario
    data = {
        "justificativa": "<p>TESTE JUSTIFICATIVA</p>",
        "dias_para_corrigir": [
            {"dia": "01", "categoria_medicao_uuid": str(categoria_medicao.uuid)},
            {"dia": "10", "categoria_medicao_uuid": str(categoria_medicao.uuid)},
        ],
    }
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao.uuid}/"
        f"codae-solicita-correcao-lanche-emergencial-extraordinario/",
        content_type="application/json",
        data=data,
    )

    assert response.status_code == status.HTTP_200_OK

    solicitacao.refresh_from_db()
    assert solicitacao.status == solicitacao.workflow_class.MEDICAO_APROVADA_PELA_DRE

    medicao_extraordinaria = Medicao.objects.get(
        solicitacao_medicao_inicial=solicitacao,
        grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
    )
    assert medicao_extraordinaria.status == "MEDICAO_CORRECAO_SOLICITADA_CODAE"
    assert medicao_extraordinaria.logs.last().justificativa == data["justificativa"]
    assert DiaParaCorrigir.objects.filter(medicao=medicao_extraordinaria).count() == 2


def test_url_codae_solicita_correcao_lanche_emergencial_extraordinario_sem_flag(
    client_autenticado_codae_medicao,
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok,
):
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.uuid}/"
        f"codae-solicita-correcao-lanche-emergencial-extraordinario/",
        content_type="application/json",
        data={"justificativa": "<p>x</p>", "dias_para_corrigir": []},
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Solicitação não possui lanche emergencial extraordinário."
    }


def test_url_codae_solicita_correcao_lanche_emergencial_extraordinario_erro_403(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
):
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_lanche_emergencial_extraordinario.uuid}/"
        f"codae-solicita-correcao-lanche-emergencial-extraordinario/",
        content_type="application/json",
        data={"justificativa": "<p>x</p>", "dias_para_corrigir": []},
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_url_endpoint_periodos_grupos_medicao_com_extraordinaria(
    client_autenticado_codae_medicao,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
):
    solicitacao = solicitacao_medicao_inicial_lanche_emergencial_extraordinario
    grupo = baker.make(
        "GrupoMedicao",
        nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
    )
    baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
        status="MEDICAO_CORRECAO_SOLICITADA_CODAE",
    )

    response = client_autenticado_codae_medicao.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/periodos-grupos-medicao/?uuid_solicitacao={solicitacao.uuid}",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    nomes = [r["nome_periodo_grupo"] for r in response.data["results"]]
    assert GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS in nomes
    assert nomes[-1] == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS


def test_url_endpoint_periodos_grupos_medicao_com_escola_aberta(
    client_autenticado_codae_medicao,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
):
    solicitacao = solicitacao_medicao_inicial_lanche_emergencial_extraordinario
    grupo, _ = GrupoMedicao.objects.get_or_create(
        nome=GrupoMedicao.ESCOLA_ABERTA,
        defaults={"ativo": True},
    )
    baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
        status="MEDICAO_ENVIADA_PELA_UE",
    )

    response = client_autenticado_codae_medicao.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/periodos-grupos-medicao/?uuid_solicitacao={solicitacao.uuid}",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    nomes = [r["nome_periodo_grupo"] for r in response.data["results"]]
    assert GrupoMedicao.ESCOLA_ABERTA in nomes


def test_url_escola_corrige_medicao_extraordinaria(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
    categoria_medicao,
    monkeypatch,
):
    solicitacao = solicitacao_medicao_inicial_lanche_emergencial_extraordinario
    grupo = baker.make(
        "GrupoMedicao",
        nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
    )
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
        status="MEDICAO_CORRECAO_SOLICITADA_CODAE",
    )
    baker.make(
        "DiaParaCorrigir",
        medicao=medicao,
        categoria_medicao=categoria_medicao,
        dia="02",
    )

    monkeypatch.setattr(
        "src.medicao_inicial.api.viewsets.log_alteracoes_escola_corrige_periodo",
        lambda *args, **kwargs: None,
    )

    data = [
        {
            "dia": "02",
            "nome_campo": "lanche_emergencial",
            "valor": "15",
            "categoria_medicao": categoria_medicao.id,
            "tipo_alimentacao": "",
        }
    ]
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/medicao/{medicao.uuid}/escola-corrige-medicao/",
        content_type="application/json",
        data=json.dumps(data),
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "MEDICAO_CORRIGIDA_PARA_CODAE"
    assert medicao.valores_medicao.filter(
        nome_campo="lanche_emergencial", dia="02", valor="15"
    ).exists()


def test_url_escola_corrige_medicao_extraordinaria_ignora_kit_lanche(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
    categoria_medicao_solicitacoes_alimentacao,
    monkeypatch,
):
    solicitacao = solicitacao_medicao_inicial_lanche_emergencial_extraordinario
    grupo = baker.make(
        "GrupoMedicao",
        nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
    )
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
        status="MEDICAO_CORRECAO_SOLICITADA_CODAE",
    )
    baker.make(
        "DiaParaCorrigir",
        medicao=medicao,
        categoria_medicao=categoria_medicao_solicitacoes_alimentacao,
        dia="02",
    )

    monkeypatch.setattr(
        "src.medicao_inicial.api.viewsets.log_alteracoes_escola_corrige_periodo",
        lambda *args, **kwargs: None,
    )

    data = [
        {
            "dia": "02",
            "nome_campo": "lanche_emergencial",
            "valor": "15",
            "categoria_medicao": categoria_medicao_solicitacoes_alimentacao.id,
            "tipo_alimentacao": "",
        },
        {
            "dia": "07",
            "nome_campo": "kit_lanche",
            "valor": "10",
            "categoria_medicao": categoria_medicao_solicitacoes_alimentacao.id,
            "tipo_alimentacao": "",
        },
    ]
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/medicao/{medicao.uuid}/escola-corrige-medicao/",
        content_type="application/json",
        data=json.dumps(data),
    )

    assert response.status_code == status.HTTP_200_OK
    medicao.refresh_from_db()
    assert medicao.valores_medicao.filter(
        nome_campo="lanche_emergencial", dia="02", valor="15"
    ).exists()
    assert not medicao.valores_medicao.filter(nome_campo="kit_lanche").exists()


def test_url_escola_corrige_medicao_loga_correcao_inicial(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
    categoria_medicao_solicitacoes_alimentacao,
):
    solicitacao = solicitacao_medicao_inicial_lanche_emergencial_extraordinario
    grupo = baker.make(
        "GrupoMedicao",
        nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
    )
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
        status="MEDICAO_CORRECAO_SOLICITADA_CODAE",
    )
    baker.make(
        "DiaParaCorrigir",
        medicao=medicao,
        categoria_medicao=categoria_medicao_solicitacoes_alimentacao,
        dia="02",
    )

    data = [
        {
            "dia": "02",
            "nome_campo": "lanche_emergencial",
            "valor": "5",
            "categoria_medicao": categoria_medicao_solicitacoes_alimentacao.id,
            "tipo_alimentacao": "",
        }
    ]
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/medicao/{medicao.uuid}/escola-corrige-medicao/",
        content_type="application/json",
        data=json.dumps(data),
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "MEDICAO_CORRIGIDA_PARA_CODAE"

    solicitacao.refresh_from_db()
    log_correcao = next(
        log
        for log in json.loads(solicitacao.historico)
        if log["acao"] == "MEDICAO_CORRIGIDA_PARA_CODAE"
    )
    alteracao = log_correcao["alteracoes"][0]
    assert (
        alteracao["periodo_escolar"]
        == GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS
    )
    campos = [
        campo
        for tabela in alteracao["tabelas_lancamentos"]
        for semana in tabela["semanas"]
        for dia in semana["dias"]
        for campo in dia["campos"]
    ]
    campo_lanche = next(
        campo for campo in campos if campo["campo_nome"] == "lanche_emergencial"
    )
    assert campo_lanche["de"] == ""
    assert campo_lanche["para"] == "5"


def test_url_codae_aprova_periodo_extraordinaria(
    client_autenticado_codae_medicao,
    solicitacao_medicao_inicial_lanche_emergencial_extraordinario,
):
    solicitacao = solicitacao_medicao_inicial_lanche_emergencial_extraordinario
    grupo = baker.make(
        "GrupoMedicao",
        nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
    )
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=None,
        grupo=grupo,
        status="MEDICAO_CORRECAO_SOLICITADA_CODAE",
    )

    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/medicao/{medicao.uuid}/codae-aprova-periodo/",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "MEDICAO_APROVADA_PELA_CODAE"


def test_url_codae_solicita_correcao_ocorrencia(
    client_autenticado_vinculo_nutrimanifestacao,
    anexo_ocorrencia_medicao_inicial_status_aprovado_dre,
    anexo_ocorrencia_medicao_inicial_status_inicial,
):
    client, _ = client_autenticado_vinculo_nutrimanifestacao
    data = {"justificativa": "TESTE JUSTIFICATIVA"}
    viewset_url = "/medicao-inicial/ocorrencia/"
    uuid = anexo_ocorrencia_medicao_inicial_status_aprovado_dre.uuid
    response = client.patch(
        f"{viewset_url}{uuid}/codae-pede-correcao-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_200_OK
    assert (
        response.data["logs"][-1]["status_evento_explicacao"]
        == "Correção solicitada pela CODAE"
    )
    assert response.data["logs"][-1]["justificativa"] == data["justificativa"]

    response = client.patch(
        f"/medicao-inicial/ocorrencia/{anexo_ocorrencia_medicao_inicial_status_inicial.uuid}"
        f"/dre-pede-correcao-ocorrencia/",
        content_type="application/json",
        data=data,
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_url_codae_solicita_correcao_periodo(
    client_autenticado_codae_medicao, medicao_aprovada_pela_dre, medicao_status_inicial
):
    data = {
        "uuids_valores_medicao_para_correcao": ["0b599490-477f-487b-a49e-c8e7cfdcd00b"],
        "justificativa": "<p>TESTE JUSTIFICATIVA</p>",
    }
    viewset_url = "/medicao-inicial/medicao/"
    uuid = medicao_aprovada_pela_dre.uuid
    response = client_autenticado_codae_medicao.patch(
        f"{viewset_url}{uuid}/codae-pede-correcao-periodo/",
        content_type="application/json",
        data=data,
    )

    medicao_uuid = str(response.data["valores_medicao"][0]["medicao_uuid"])
    medicao = Medicao.objects.filter(uuid=medicao_uuid).first()

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "MEDICAO_CORRECAO_SOLICITADA_CODAE"
    assert medicao.logs.last().justificativa == data["justificativa"]

    data["uuids_valores_medicao_para_correcao"] = [
        "128f36e2-ea93-4e05-9641-50b0c79ddb5e"
    ]
    uuid = medicao_status_inicial.uuid
    response = client_autenticado_codae_medicao.patch(
        f"{viewset_url}{uuid}/codae-pede-correcao-periodo/",
        content_type="application/json",
        data=data,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "Erro de transição de estado:" in response.data["detail"]


def test_url_escola_corrige_medicao_para_codae_sucesso(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_medicao_correcao_solicitada_codae,
):
    response = client_autenticado_da_escola.patch(
        "/medicao-inicial/solicitacao-medicao-inicial/"
        f"{solicitacao_medicao_inicial_medicao_correcao_solicitada_codae.uuid}/"
        f"escola-corrige-medicao-para-codae/"
    )
    assert response.status_code == status.HTTP_200_OK
    solicitacao_medicao_inicial_medicao_correcao_solicitada_codae.refresh_from_db()
    assert (
        solicitacao_medicao_inicial_medicao_correcao_solicitada_codae.status
        == solicitacao_medicao_inicial_medicao_correcao_solicitada_codae.workflow_class.MEDICAO_CORRIGIDA_PARA_CODAE
    )

    response = client_autenticado_da_escola.patch(
        "/medicao-inicial/solicitacao-medicao-inicial/"
        f"{solicitacao_medicao_inicial_medicao_correcao_solicitada_codae.uuid}/"
        f"escola-corrige-medicao-para-codae/"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: solicitação já está no status Corrigido para CODAE"
    }


@pytest.mark.parametrize(
    "tipo_unidade_pfom",
    TIPOS_UNIDADE_PFOM,
    ids=["emef-p-fom", "emei-p-fom"],
)
def test_url_escola_corrige_medicao_para_codae_pfom_nao_recebe_403(
    client_autenticado_adm_da_escola,
    escola,
    log_alunos_regulares,
    solicitacao_medicao_inicial_medicao_correcao_solicitada_codae,
    tipo_unidade_pfom,
):
    _configura_escola_pfom(escola, tipo_unidade_pfom)

    assert escola.eh_p_fom is True
    assert escola.possui_alunos_regulares is True

    response = client_autenticado_adm_da_escola.patch(
        "/medicao-inicial/solicitacao-medicao-inicial/"
        f"{solicitacao_medicao_inicial_medicao_correcao_solicitada_codae.uuid}/"
        f"escola-corrige-medicao-para-codae/"
    )

    assert response.status_code == status.HTTP_200_OK


def test_url_escola_corrige_medicao_para_codae_erro_transicao(
    client_autenticado_da_escola, solicitacao_medicao_inicial
):
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial.uuid}/"
        f"escola-corrige-medicao-para-codae/"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "Erro de transição de estado: Transition 'ue_corrige_medicao_para_codae' isn't available from state "
        "'MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE'."
    }


def test_url_escola_corrige_medicao_para_codae_erro_403(
    client_autenticado_diretoria_regional, solicitacao_medicao_inicial
):
    response = client_autenticado_diretoria_regional.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial.uuid}/"
        f"escola-corrige-medicao-para-codae/"
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_url_codae_aprova_ocorrencia(
    client_autenticado_vinculo_nutrimanifestacao,
    anexo_ocorrencia_medicao_inicial_status_aprovado_dre,
    anexo_ocorrencia_medicao_inicial_status_inicial,
):
    client, _ = client_autenticado_vinculo_nutrimanifestacao
    uuid = anexo_ocorrencia_medicao_inicial_status_aprovado_dre.uuid
    response = client.patch(
        f"/medicao-inicial/ocorrencia/{uuid}/codae-aprova-ocorrencia/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert (
        response.data["logs"][-1]["status_evento_explicacao"] == "Aprovado pela CODAE"
    )

    uuid = anexo_ocorrencia_medicao_inicial_status_inicial.uuid
    response = client.patch(
        f"/medicao-inicial/ocorrencia/{uuid}/codae-pede-correcao-ocorrencia/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "MEDICAO_CORRECAO_SOLICITADA_CODAE"


def test_url_codae_aprova_periodo(
    client_autenticado_codae_medicao, medicao_aprovada_pela_dre, medicao_status_inicial
):
    viewset_url = "/medicao-inicial/medicao/"
    uuid = medicao_aprovada_pela_dre.uuid
    response = client_autenticado_codae_medicao.patch(
        f"{viewset_url}{uuid}/codae-aprova-periodo/",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "MEDICAO_APROVADA_PELA_CODAE"

    uuid = medicao_status_inicial.uuid
    response = client_autenticado_codae_medicao.patch(
        f"{viewset_url}{uuid}/codae-aprova-periodo/",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "Erro de transição de estado:" in response.data["detail"]


@pytest.mark.parametrize(
    "tipo_unidade_pfom",
    TIPOS_UNIDADE_PFOM,
    ids=["emef-p-fom", "emei-p-fom"],
)
def test_url_medicao_escola_corrige_pfom_nao_recebe_403(
    client_autenticado_adm_da_escola,
    escola,
    log_alunos_regulares,
    medicao_status_inicial,
    tipo_unidade_pfom,
    monkeypatch,
):
    _configura_escola_pfom(escola, tipo_unidade_pfom)

    assert escola.eh_p_fom is True
    assert escola.possui_alunos_regulares is True

    monkeypatch.setattr(
        "src.medicao_inicial.api.viewsets.log_alteracoes_escola_corrige_periodo",
        lambda *args, **kwargs: None,
    )

    medicao_status_inicial.status = (
        medicao_status_inicial.workflow_class.MEDICAO_CORRECAO_SOLICITADA
    )
    medicao_status_inicial.save(update_fields=["status"])

    valor_medicao = medicao_status_inicial.valores_medicao.first()
    data = [
        {
            "dia": valor_medicao.dia,
            "nome_campo": valor_medicao.nome_campo,
            "valor": valor_medicao.valor,
            "categoria_medicao": valor_medicao.categoria_medicao.id,
            "tipo_alimentacao": str(valor_medicao.tipo_alimentacao.uuid),
        }
    ]

    response = client_autenticado_adm_da_escola.patch(
        f"/medicao-inicial/medicao/{medicao_status_inicial.uuid}/escola-corrige-medicao/",
        content_type="application/json",
        data=json.dumps(data),
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "MEDICAO_CORRIGIDA_PELA_UE"


def test_url_ceu_gestao_frequencias_dietas(
    client_autenticado_da_escola, solicitacao_medicao_inicial_com_grupo
):
    response = client_autenticado_da_escola.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_com_grupo.uuid}"
        f"/ceu-gestao-frequencias-dietas/"
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == 1


def test_finaliza_medicao_inicial_salva_logs(
    client_autenticado_da_escola,
    solicitacao_medicao_inicial_teste_salvar_logs,
    periodo_escolar_manha,
    periodo_escolar_tarde,
    periodo_escolar_noite,
    usuario_admin,
):
    tipos_contagem = (
        solicitacao_medicao_inicial_teste_salvar_logs.tipos_contagem_alimentacao.all()
    )
    tipos_contagem_uuids = tipos_contagem.values_list("uuid", flat=True)
    tipos_contagem_uuids = [str(uuid) for uuid in tipos_contagem_uuids]
    data_update = {
        "escola": str(solicitacao_medicao_inicial_teste_salvar_logs.escola.uuid),
        PayloadVariaveis.TIPO_CONTAGEM_ALIMENTACOES.value: tipos_contagem_uuids,
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_teste_salvar_logs.uuid}/",
        content_type="application/json",
        data=json.dumps(data_update),
    )
    assert response.status_code == status.HTTP_200_OK

    solicitacao_medicao_inicial_teste_salvar_logs.refresh_from_db()
    assert (
        solicitacao_medicao_inicial_teste_salvar_logs.status
        == "MEDICAO_ENVIADA_PELA_UE"
    )
    assert solicitacao_medicao_inicial_teste_salvar_logs.logs_salvos is True

    medicao_manha = solicitacao_medicao_inicial_teste_salvar_logs.medicoes.get(
        periodo_escolar=periodo_escolar_manha
    )
    assert (
        medicao_manha.valores_medicao.filter(
            nome_campo="matriculados",
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO,
        ).count()
        == 30
    )
    assert (
        medicao_manha.valores_medicao.filter(
            nome_campo="dietas_autorizadas",
            categoria_medicao__nome=DIETA_ESPECIAL_TIPO_A,
        ).count()
        == 30
    )
    assert (
        medicao_manha.valores_medicao.filter(
            nome_campo="dietas_autorizadas",
            categoria_medicao__nome=CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
        ).count()
        == 30
    )

    medicao_tarde = solicitacao_medicao_inicial_teste_salvar_logs.medicoes.get(
        periodo_escolar=periodo_escolar_tarde
    )
    assert (
        medicao_tarde.valores_medicao.filter(
            nome_campo="matriculados",
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO,
        ).count()
        == 30
    )

    medicao_noite = solicitacao_medicao_inicial_teste_salvar_logs.medicoes.get(
        periodo_escolar=periodo_escolar_noite
    )
    assert (
        medicao_noite.valores_medicao.filter(
            nome_campo="matriculados",
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO,
        ).count()
        == 30
    )

    medicao_programas_projetos = (
        solicitacao_medicao_inicial_teste_salvar_logs.medicoes.get(
            grupo__nome=GrupoMedicao.PROGRAMAS_E_PROJETOS
        )
    )
    assert (
        medicao_programas_projetos.valores_medicao.filter(
            nome_campo="numero_de_alunos",
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO,
        ).count()
        == 30
    )

    medicao_etec = solicitacao_medicao_inicial_teste_salvar_logs.medicoes.get(
        grupo__nome="ETEC"
    )
    assert (
        medicao_etec.valores_medicao.filter(
            nome_campo="numero_de_alunos",
            categoria_medicao__nome=CategoriaMedicao.ALIMENTACAO,
        ).count()
        == 30
    )

    medicao_solicitacoes_alimentacao = (
        solicitacao_medicao_inicial_teste_salvar_logs.medicoes.get(
            grupo__nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
        )
    )
    assert (
        medicao_solicitacoes_alimentacao.valores_medicao.filter(
            nome_campo="kit_lanche",
            categoria_medicao__nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO,
        ).count()
        == 1
    )
    assert (
        medicao_solicitacoes_alimentacao.valores_medicao.get(
            nome_campo="kit_lanche",
            categoria_medicao__nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO,
        ).valor
        == "200"
    )


def test_finaliza_medicao_inicial_salva_logs_cei(
    client_autenticado_da_escola_cei,
    solicitacao_medicao_inicial_teste_salvar_logs_cei,
    usuario_admin,
):
    tipos_contagem = (
        solicitacao_medicao_inicial_teste_salvar_logs_cei.tipos_contagem_alimentacao.all()
    )
    tipos_contagem_uuids = tipos_contagem.values_list("uuid", flat=True)
    tipos_contagem_uuids = [str(uuid) for uuid in tipos_contagem_uuids]
    data_update = {
        "escola": str(solicitacao_medicao_inicial_teste_salvar_logs_cei.escola.uuid),
        PayloadVariaveis.TIPO_CONTAGEM_ALIMENTACOES.value: tipos_contagem_uuids,
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_da_escola_cei.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_teste_salvar_logs_cei.uuid}/",
        content_type="application/json",
        data=json.dumps(data_update),
    )
    assert response.status_code == status.HTTP_200_OK

    solicitacao_medicao_inicial_teste_salvar_logs_cei.refresh_from_db()
    assert (
        solicitacao_medicao_inicial_teste_salvar_logs_cei.status
        == "MEDICAO_ENVIADA_PELA_UE"
    )
    assert solicitacao_medicao_inicial_teste_salvar_logs_cei.logs_salvos is True
    assert solicitacao_medicao_inicial_teste_salvar_logs_cei.medicoes.count() == 3

    medicao_integral = solicitacao_medicao_inicial_teste_salvar_logs_cei.medicoes.get(
        periodo_escolar__nome="INTEGRAL"
    )
    assert (
        medicao_integral.valores_medicao.filter(nome_campo="matriculados").count() == 31
    )
    assert (
        medicao_integral.valores_medicao.filter(nome_campo="dietas_autorizadas").count()
        == 62
    )

    medicao_parcial = solicitacao_medicao_inicial_teste_salvar_logs_cei.medicoes.get(
        periodo_escolar__nome="PARCIAL"
    )
    assert medicao_parcial.valores_medicao.count() == 93
    assert (
        medicao_parcial.valores_medicao.filter(nome_campo="dietas_autorizadas").count()
        == 62
    )
    assert (
        medicao_parcial.valores_medicao.filter(nome_campo="dietas_autorizadas")
        .values_list("faixa_etaria", flat=True)
        .distinct()
        .count()
        == 2
    )
    assert (
        medicao_parcial.valores_medicao.filter(nome_campo="matriculados")
        .values_list("faixa_etaria", flat=True)
        .distinct()
        .count()
        == 1
    )


def test_finaliza_medicao_inicial_salva_logs_ceu_gestao(
    client_autenticado_da_escola_ceu_gestao,
    solicitacao_medicao_inicial_varios_valores_ceu_gestao,
    usuario_admin,
):
    tipos_contagem = (
        solicitacao_medicao_inicial_varios_valores_ceu_gestao.tipos_contagem_alimentacao.all()
    )
    tipos_contagem_uuids = tipos_contagem.values_list("uuid", flat=True)
    tipos_contagem_uuids = [str(uuid) for uuid in tipos_contagem_uuids]
    data_update = {
        "escola": str(
            solicitacao_medicao_inicial_varios_valores_ceu_gestao.escola.uuid
        ),
        PayloadVariaveis.TIPO_CONTAGEM_ALIMENTACOES.value: tipos_contagem_uuids,
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_da_escola_ceu_gestao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_varios_valores_ceu_gestao.uuid}/",
        content_type="application/json",
        data=json.dumps(data_update),
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == [
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            "periodo_escolar": "TARDE",
        }
    ]


def test_finaliza_medicao_inicial_salva_logs_emebs(
    client_autenticado_da_escola_emebs,
    solicitacao_medicao_inicial_varios_valores_emebs,
    usuario_admin,
):
    tipos_contagem = (
        solicitacao_medicao_inicial_varios_valores_emebs.tipos_contagem_alimentacao.all()
    )
    tipos_contagem_uuids = tipos_contagem.values_list("uuid", flat=True)
    tipos_contagem_uuids = [str(uuid) for uuid in tipos_contagem_uuids]
    data_update = {
        "escola": str(solicitacao_medicao_inicial_varios_valores_emebs.escola.uuid),
        PayloadVariaveis.TIPO_CONTAGEM_ALIMENTACOES.value: tipos_contagem_uuids,
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_da_escola_emebs.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_inicial_varios_valores_emebs.uuid}/",
        content_type="application/json",
        data=json.dumps(data_update),
    )
    assert response.status_code == status.HTTP_200_OK


def test_salva_valores_medicao_inicial_cemei(
    client_autenticado_da_escola_cemei,
    escola_cemei,
    solicitacao_medicao_inicial_cemei,
    categoria_medicao,
    usuario_admin,
):
    data = {
        "valores_medicao": [
            {
                "dia": "08",
                "valor": "218",
                "nome_campo": "matriculados",
                "categoria_medicao": categoria_medicao.id,
                "faixa_etaria": "0c914b27-c7cd-4682-a439-a4874745b005",
            },
            {
                "dia": "08",
                "valor": "200",
                "nome_campo": "frequencia",
                "categoria_medicao": categoria_medicao.id,
                "faixa_etaria": "0c914b27-c7cd-4682-a439-a4874745b005",
            },
        ]
    }
    medicao_integral = solicitacao_medicao_inicial_cemei.medicoes.get(
        periodo_escolar__nome="INTEGRAL"
    )
    response = client_autenticado_da_escola_cemei.patch(
        f"/medicao-inicial/medicao/{medicao_integral.uuid}/",
        content_type="application/json",
        data=json.dumps(data),
    )

    assert response.status_code == status.HTTP_200_OK

    medicao_integral.refresh_from_db()
    assert medicao_integral.valores_medicao.count() == 3
    assert (
        medicao_integral.valores_medicao.filter(
            dia="08", nome_campo="matriculados", valor="218"
        ).exists()
        is True
    )
    assert (
        medicao_integral.valores_medicao.filter(
            dia="08", nome_campo="frequencia", valor="200"
        ).exists()
        is True
    )


def test_escolas_permissoes_lancamentos_especiais(
    client_autenticado_coordenador_codae, permissoes_lancamento_especial
):
    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/permissao-lancamentos-especiais/escolas-permissoes-lancamentos-especiais/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["results"]) == 2


def test_permissoes_lancamentos_especiais_mes_ano_por_periodo(
    client_autenticado_da_escola, escola, permissoes_lancamento_especial
):
    response_manha = client_autenticado_da_escola.get(
        "/medicao-inicial/permissao-lancamentos-especiais/permissoes-lancamentos-especiais-mes-ano-por-periodo/"
        f"?escola_uuid={escola.uuid}&mes=08&ano=2023"
        "&nome_periodo_escolar=MANHA"
    )
    assert response_manha.status_code == status.HTTP_200_OK
    assert len(response_manha.data["results"]["permissoes_por_dia"]) == 3
    assert (
        len(response_manha.data["results"]["alimentacoes_lancamentos_especiais"]) == 4
    )
    assert response_manha.data["results"]["data_inicio_permissoes"] == "13/08/2023"

    response_tarde = client_autenticado_da_escola.get(
        "/medicao-inicial/permissao-lancamentos-especiais/permissoes-lancamentos-especiais-mes-ano-por-periodo/"
        f"?escola_uuid={escola.uuid}&mes=08&ano=2023"
        "&nome_periodo_escolar=TARDE"
    )
    assert response_tarde.status_code == status.HTTP_200_OK
    assert len(response_tarde.data["results"]["permissoes_por_dia"]) == 8
    assert (
        len(response_tarde.data["results"]["alimentacoes_lancamentos_especiais"]) == 3
    )
    assert response_tarde.data["results"]["data_inicio_permissoes"] == "02/08/2023"


def test_periodos_escola_cemei_com_alunos_emei(
    client_autenticado_da_escola_cemei, logs_alunos_matriculados_periodo_escola_cemei
):
    hoje = datetime.date.today()
    response = client_autenticado_da_escola_cemei.get(
        "/medicao-inicial/solicitacao-medicao-inicial/periodos-escola-cemei-com-alunos-emei/"
        f"?mes={hoje.month}&ano={hoje.year}"
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["results"]) == 3
    dados = response.data["results"]
    assert dados[0] == GrupoMedicao.INFANTIL_MANHA
    assert dados[1] == GrupoMedicao.INFANTIL_TARDE
    assert dados[2] == GrupoMedicao.INFANTIL_INTEGRAL


def test_periodos_permissoes_lancamentos_especiais_mes_ano(
    client_autenticado_da_escola, escola, permissoes_lancamento_especial
):
    response = client_autenticado_da_escola.get(
        "/medicao-inicial/permissao-lancamentos-especiais/periodos-permissoes-lancamentos-especiais-mes-ano/"
        f"?escola_uuid={escola.uuid}&mes=08&ano=2023"
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["results"]) == 2
    assert set(
        [
            periodo_permissao
            for periodo_permissao in response.data["results"]
            if periodo_permissao["periodo"] == "TARDE"
        ][0]["alimentacoes"]
    ) == set(["Repetição 2ª Sobremesa", "2º Lanche 5h", "Repetição 2ª Refeição"])
    assert set(
        [
            periodo_permissao
            for periodo_permissao in response.data["results"]
            if periodo_permissao["periodo"] == "MANHA"
        ][0]["alimentacoes"]
    ) == set(
        [
            "2ª Sobremesa 1ª oferta",
            "2º Lanche 5h",
            "Lanche Extra",
            "2ª Refeição 1ª oferta",
        ]
    )


def test_url_endpoint_relatorio_adesao_sem_periodo_lancamento(
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "03"
    ano = "2024"
    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    periodo_escolar = make_periodo_escolar("MANHA")
    medicao = make_medicao(solicitacao, periodo_escolar)

    valores = range(1, 6)
    dias = [str(x).rjust(2, "0") for x in range(1, 6)]
    total_servido = sum(valores)
    total_frequencia = sum(valores)
    total_adesao = round(total_servido / total_frequencia, 4)

    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/", {"mes_ano": f"{mes}_{ano}"}
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "resultados": {
            medicao.nome_periodo_grupo: {
                tipo_alimentacao_refeicao.nome.upper(): {
                    "total_servido": total_servido,
                    "total_frequencia": total_frequencia,
                    "total_adesao": total_adesao,
                }
            }
        },
        "possui_resultados": True,
    }


def test_url_endpoint_relatorio_adesao_com_periodo_lancamento(
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "03"
    ano = "2024"
    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    periodo_escolar = make_periodo_escolar("MANHA")
    medicao = make_medicao(solicitacao, periodo_escolar)
    periodo_lancamento_de = f"01/{mes}/{ano}"
    periodo_lancamento_ate = f"03/{mes}/{ano}"

    valores = range(1, 6)
    dias = [str(x).rjust(2, "0") for x in range(1, 6)]
    total_servido = sum(valores[:3])
    total_frequencia = sum(valores[:3])
    total_adesao = round(total_servido / total_frequencia, 4)

    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/",
        {
            "mes_ano": f"{mes}_{ano}",
            "periodo_lancamento_de": periodo_lancamento_de,
            "periodo_lancamento_ate": periodo_lancamento_ate,
        },
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "resultados": {
            medicao.nome_periodo_grupo: {
                tipo_alimentacao_refeicao.nome.upper(): {
                    "total_servido": total_servido,
                    "total_frequencia": total_frequencia,
                    "total_adesao": total_adesao,
                }
            }
        },
        "possui_resultados": True,
    }


def test_url_endpoint_relatorio_adesao_sem_mes_ano(
    client_autenticado_coordenador_codae,
):
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/", {}
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_url_endpoint_relatorio_adesao_com_escolas_paginado(
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "03"
    ano = "2024"
    valores = range(1, 6)
    total_servido = sum(valores)
    total_frequencia = sum(valores)
    total_adesao = round(total_servido / total_frequencia, 4)

    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    periodo_escolar = make_periodo_escolar("MANHA")
    medicao = make_medicao(solicitacao, periodo_escolar)

    dias = [str(dia).rjust(2, "0") for dia in range(1, 6)]
    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    escola2 = baker.make(
        "Escola",
        nome="EMEF DOIS",
        lote=escola.lote,
        diretoria_regional=escola.diretoria_regional,
        tipo_gestao=escola.tipo_gestao,
        tipo_unidade=escola.tipo_unidade,
        codigo_eol="654321",
    )
    solicitacao2 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola2,
        rastro_lote=escola2.lote,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao2 = make_medicao(solicitacao2, periodo_escolar)
    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao2,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao2,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    url_params = {
        "mes_ano": f"{mes}_{ano}",
        PayloadVariaveis.ESCOLA_UUID.value: [str(escola.uuid), str(escola2.uuid)],
    }
    url = "/medicao-inicial/relatorios/relatorio-adesao/"

    primeira_pagina = client_autenticado_coordenador_codae.post(url, url_params)
    segunda_pagina = client_autenticado_coordenador_codae.post(
        url, {**url_params, "page": 2}
    )

    assert primeira_pagina.status_code == status.HTTP_200_OK
    assert segunda_pagina.status_code == status.HTTP_200_OK

    data_primeira = primeira_pagina.json()
    assert data_primeira["count"] == 2
    assert data_primeira["page_size"] == 1
    assert len(data_primeira["results"]) == 1
    assert data_primeira["next"]
    assert data_primeira["results"][0]["escola"]["nome"]
    assert data_primeira["results"][0]["escola"]["codigo_eol"]
    assert data_primeira["results"][0]["resultados"] == {
        medicao.nome_periodo_grupo: {
            tipo_alimentacao_refeicao.nome.upper(): {
                "total_servido": total_servido,
                "total_frequencia": total_frequencia,
                "total_adesao": total_adesao,
            }
        }
    }

    data_segunda = segunda_pagina.json()
    assert len(data_segunda["results"]) == 1
    assert data_segunda["previous"]

    codigos_eol_por_pagina = {
        data_primeira["results"][0]["escola"]["codigo_eol"],
        data_segunda["results"][0]["escola"]["codigo_eol"],
    }
    assert codigos_eol_por_pagina == {escola.codigo_eol, escola2.codigo_eol}


def test_url_endpoint_relatorio_adesao_com_escolas_corpo_json(
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    # arrange
    mes = "03"
    ano = "2024"
    valores = range(1, 6)
    total_servido = sum(valores)
    total_frequencia = sum(valores)
    total_adesao = round(total_servido / total_frequencia, 4)

    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    periodo_escolar = make_periodo_escolar("MANHA")
    medicao = make_medicao(solicitacao, periodo_escolar)
    dias = [str(dia).rjust(2, "0") for dia in range(1, 6)]
    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    escola2 = baker.make(
        "Escola",
        nome="EMEF DOIS",
        lote=escola.lote,
        diretoria_regional=escola.diretoria_regional,
        tipo_gestao=escola.tipo_gestao,
        tipo_unidade=escola.tipo_unidade,
        codigo_eol="654321",
    )
    solicitacao2 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola2,
        rastro_lote=escola2.lote,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao2 = make_medicao(solicitacao2, periodo_escolar)
    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao2,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao2,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    # act - corpo JSON com a chave escola__uuid sem os colchetes []
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/",
        data=json.dumps(
            {
                "mes_ano": f"{mes}_{ano}",
                "escola__uuid": [str(escola.uuid), str(escola2.uuid)],
                "page": 1,
            }
        ),
        content_type="application/json",
    )

    # assert
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["count"] == 2
    assert data["page_size"] == 1
    assert len(data["results"]) == 1
    assert data["results"][0]["escola"]["nome"]
    assert data["results"][0]["escola"]["codigo_eol"]
    assert data["results"][0]["resultados"] == {
        medicao.nome_periodo_grupo: {
            tipo_alimentacao_refeicao.nome.upper(): {
                "total_servido": total_servido,
                "total_frequencia": total_frequencia,
                "total_adesao": total_adesao,
            }
        }
    }


def test_url_endpoint_relatorio_adesao_com_escolas_calcula_apenas_pagina_solicitada(
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    # arrange
    mes = "03"
    ano = "2024"
    valores = range(1, 6)

    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    periodo_escolar = make_periodo_escolar("MANHA")
    medicao = make_medicao(solicitacao, periodo_escolar)
    dias = [str(dia).rjust(2, "0") for dia in range(1, 6)]
    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    escola2 = baker.make(
        "Escola",
        nome="EMEF DOIS",
        lote=escola.lote,
        diretoria_regional=escola.diretoria_regional,
        tipo_gestao=escola.tipo_gestao,
        tipo_unidade=escola.tipo_unidade,
        codigo_eol="654321",
    )
    solicitacao2 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola2,
        rastro_lote=escola2.lote,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao2 = make_medicao(solicitacao2, periodo_escolar)
    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao2,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao2,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    url_params = {
        "mes_ano": f"{mes}_{ano}",
        PayloadVariaveis.ESCOLA_UUID.value: [str(escola.uuid), str(escola2.uuid)],
    }
    url = "/medicao-inicial/relatorios/relatorio-adesao/"

    # act
    with patch(
        "src.medicao_inicial.api.viewsets.obtem_resultados_para_escola",
        wraps=obtem_resultados_para_escola,
    ) as mock_obtem_resultados:
        response = client_autenticado_coordenador_codae.post(
            url, {**url_params, "page": 2}
        )

    # assert
    assert response.status_code == status.HTTP_200_OK
    assert mock_obtem_resultados.call_count == 1
    data = response.json()
    assert data["count"] == 2
    assert len(data["results"]) == 1


def test_url_endpoint_relatorio_adesao_individual_por_data_paginado(
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "08"
    ano = "2026"
    valores = [1, 2, 3, 4, 5]
    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    periodo_escolar = make_periodo_escolar("MANHA")
    medicao = make_medicao(solicitacao, periodo_escolar)
    grupo = baker.make("GrupoUnidadeEscolar", nome="Grupo 4")
    grupo.tipos_unidades.add(escola.tipo_unidade)

    dias = [str(dia).rjust(2, "0") for dia in range(1, 6)]
    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    url = "/medicao-inicial/relatorios/relatorio-adesao/"
    payload = {
        "mes_ano": f"{mes}_{ano}",
        "tipos_unidades": [str(escola.tipo_unidade.uuid)],
        "periodo_lancamento_de": f"01/{mes}/{ano}",
        "periodo_lancamento_ate": f"05/{mes}/{ano}",
        "resultado_individual_por_data": True,
    }

    primeira_pagina = client_autenticado_coordenador_codae.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
    )
    segunda_pagina = client_autenticado_coordenador_codae.post(
        url,
        data=json.dumps({**payload, "page": 2}),
        content_type="application/json",
    )

    assert primeira_pagina.status_code == status.HTTP_200_OK
    assert segunda_pagina.status_code == status.HTTP_200_OK

    data_primeira = primeira_pagina.json()
    assert data_primeira["count"] == 5
    assert data_primeira["page_size"] == 1
    assert len(data_primeira["results"]) == 1
    assert data_primeira["next"]
    assert data_primeira["previous"] is None
    assert data_primeira["results"][0]["data"] == f"01/{mes}/{ano}"
    assert (
        data_primeira["results"][0]["tipo_unidade"]
        == f"Grupo 4 - {escola.tipo_unidade.iniciais}"
    )
    assert data_primeira["results"][0]["resultados"] == {
        medicao.nome_periodo_grupo: {
            tipo_alimentacao_refeicao.nome.upper(): {
                "total_servido": 1,
                "total_frequencia": 1,
                "total_adesao": 1.0,
            }
        }
    }

    data_segunda = segunda_pagina.json()
    assert data_segunda["results"][0]["data"] == f"02/{mes}/{ano}"
    assert data_segunda["previous"]
    assert data_segunda["results"][0]["resultados"] == {
        medicao.nome_periodo_grupo: {
            tipo_alimentacao_refeicao.nome.upper(): {
                "total_servido": 2,
                "total_frequencia": 2,
                "total_adesao": 1.0,
            }
        }
    }


def test_url_endpoint_relatorio_adesao_individual_por_data_ignora_escola_uuid(
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "08"
    ano = "2026"
    periodo_escolar = make_periodo_escolar("MANHA")
    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    medicao = make_medicao(solicitacao, periodo_escolar)
    make_valores_medicao(
        medicao=medicao,
        categoria_medicao=categoria_medicao,
        valor="10",
        tipo_alimentacao=tipo_alimentacao_refeicao,
        dia="01",
    )
    make_valores_medicao(
        medicao=medicao,
        categoria_medicao=categoria_medicao,
        valor="10",
        nome_campo="frequencia",
        dia="01",
    )

    escola2 = baker.make(
        "Escola",
        nome="EMEF DOIS",
        lote=escola.lote,
        diretoria_regional=escola.diretoria_regional,
        tipo_gestao=escola.tipo_gestao,
        tipo_unidade=escola.tipo_unidade,
        codigo_eol="654321",
    )
    solicitacao2 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola2,
        rastro_lote=escola2.lote,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao2 = make_medicao(solicitacao2, periodo_escolar)
    make_valores_medicao(
        medicao=medicao2,
        categoria_medicao=categoria_medicao,
        valor="14",
        tipo_alimentacao=tipo_alimentacao_refeicao,
        dia="01",
    )
    make_valores_medicao(
        medicao=medicao2,
        categoria_medicao=categoria_medicao,
        valor="14",
        nome_campo="frequencia",
        dia="01",
    )

    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/",
        data=json.dumps(
            {
                "mes_ano": f"{mes}_{ano}",
                "tipos_unidades": [str(escola.tipo_unidade.uuid)],
                "escola__uuid": [str(escola.uuid)],
                "periodo_lancamento_de": f"01/{mes}/{ano}",
                "periodo_lancamento_ate": f"01/{mes}/{ano}",
                "resultado_individual_por_data": True,
            }
        ),
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "escola" not in data["results"][0]
    assert data["results"][0]["data"] == f"01/{mes}/{ano}"
    assert data["results"][0]["resultados"] == {
        medicao.nome_periodo_grupo: {
            tipo_alimentacao_refeicao.nome.upper(): {
                "total_servido": 24,
                "total_frequencia": 24,
                "total_adesao": 1.0,
            }
        }
    }


def test_url_endpoint_relatorio_adesao_individual_por_data_calcula_apenas_pagina_solicitada(
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "08"
    ano = "2026"
    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    periodo_escolar = make_periodo_escolar("MANHA")
    medicao = make_medicao(solicitacao, periodo_escolar)
    for dia, valor in zip(["01", "02", "03"], [1, 2, 3]):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor),
            nome_campo="frequencia",
            dia=dia,
        )

    with patch(
        "src.medicao_inicial.api.viewsets.obtem_resultados_para_dia",
        wraps=obtem_resultados_para_dia,
    ) as mock_obtem_resultados:
        response = client_autenticado_coordenador_codae.post(
            "/medicao-inicial/relatorios/relatorio-adesao/",
            data=json.dumps(
                {
                    "mes_ano": f"{mes}_{ano}",
                    "tipos_unidades": [str(escola.tipo_unidade.uuid)],
                    "periodo_lancamento_de": f"01/{mes}/{ano}",
                    "periodo_lancamento_ate": f"03/{mes}/{ano}",
                    "resultado_individual_por_data": True,
                    "page": 2,
                }
            ),
            content_type="application/json",
        )

    assert response.status_code == status.HTTP_200_OK
    assert mock_obtem_resultados.call_count == 1
    data = response.json()
    assert data["count"] == 3
    assert data["results"][0]["data"] == f"02/{mes}/{ano}"


def test_url_endpoint_relatorio_adesao_individual_por_data_sem_periodo(
    client_autenticado_coordenador_codae,
    escola,
):
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/",
        data=json.dumps(
            {
                "mes_ano": "08_2026",
                "tipos_unidades": [str(escola.tipo_unidade.uuid)],
                "resultado_individual_por_data": True,
            }
        ),
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detail": "Para resultado individual por data, 'periodo_lancamento_de' e "
        "'periodo_lancamento_ate' são obrigatórios"
    }


def test_url_endpoint_relatorio_adesao_individual_por_data_sem_tipos_unidades(
    client_autenticado_coordenador_codae,
):
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/",
        data=json.dumps(
            {
                "mes_ano": "08_2026",
                "periodo_lancamento_de": "01/08/2026",
                "periodo_lancamento_ate": "05/08/2026",
                "resultado_individual_por_data": True,
            }
        ),
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detail": "Para resultado individual por data, 'tipos_unidades' é obrigatório"
    }


def test_url_endpoint_relatorio_adesao_sem_periodo_lancamento_ate(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"
    periodo_lancamento_de = f"01/{mes}/{ano}"
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/",
        {
            "mes_ano": f"{mes}_{ano}",
            "periodo_lancamento_de": periodo_lancamento_de,
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detail": "Ambos 'periodo_lancamento_de' e 'periodo_lancamento_ate' devem ser informados juntos"
    }


def test_url_endpoint_relatorio_adesao_com_periodo_lancamento_no_formato_incorreto(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"
    periodo_lancamento_de = f"01-{mes}-{ano}"
    periodo_lancamento_ate = f"03/{mes}/{ano}"
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/",
        {
            "mes_ano": f"{mes}_{ano}",
            "periodo_lancamento_de": periodo_lancamento_de,
            "periodo_lancamento_ate": periodo_lancamento_ate,
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detail": "Formato de data inválido para 'periodo_lancamento_de'. Use o formato dd/mm/yyyy"
    }


def test_url_endpoint_relatorio_adesao_com_periodo_lancamento_data_invertida(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"
    periodo_lancamento_de = f"01/{mes}/{ano}"
    periodo_lancamento_ate = f"03/{mes}/{ano}"
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/",
        {
            "mes_ano": f"{mes}_{ano}",
            "periodo_lancamento_de": periodo_lancamento_ate,
            "periodo_lancamento_ate": periodo_lancamento_de,
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detail": "'periodo_lancamento_de' deve ser anterior a 'periodo_lancamento_ate'"
    }


def test_url_endpoint_relatorio_adesao_com_periodo_lancamento_com_mes_diferente_do_parametro_ano_mes(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"
    periodo_lancamento_de = f"01/03/{ano}"
    periodo_lancamento_ate = f"03/05/{ano}"
    response = client_autenticado_coordenador_codae.post(
        "/medicao-inicial/relatorios/relatorio-adesao/",
        {
            "mes_ano": f"{mes}_{ano}",
            "periodo_lancamento_de": periodo_lancamento_de,
            "periodo_lancamento_ate": periodo_lancamento_ate,
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detail": "O mês/ano de 'periodo_lancamento_ate' (05/2024) não coincide com 'mes_ano' (03_2024)."
    }


def test_url_endpoint_relatorio_adesao_exportar_xlsx(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"

    response = client_autenticado_coordenador_codae.get(
        f"/medicao-inicial/relatorios/relatorio-adesao/exportar-xlsx/?mes_ano={mes}_{ano}"
    )

    assert response.status_code == status.HTTP_200_OK


def test_url_endpoint_relatorio_adesao_exportar_xlsx_com_periodo_lancamento(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"
    periodo_lancamento_de = f"01/{mes}/{ano}"
    periodo_lancamento_ate = f"03/{mes}/{ano}"

    response = client_autenticado_coordenador_codae.get(
        f"/medicao-inicial/relatorios/relatorio-adesao/exportar-xlsx/?mes_ano={mes}_{ano}&periodo_lancamento_de={periodo_lancamento_de}&periodo_lancamento_ate={periodo_lancamento_ate}"
    )

    assert response.status_code == status.HTTP_200_OK


def test_url_endpoint_relatorio_adesao_exportar_xlsx_sem_mes_ano(
    client_autenticado_coordenador_codae,
):
    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/relatorios/relatorio-adesao/exportar-xlsx/"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_url_endpoint_relatorio_adesao_exportar_xlsx_sem_periodo_lancamento_ate(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"
    periodo_lancamento_de = f"01/{mes}/{ano}"

    response = client_autenticado_coordenador_codae.get(
        f"/medicao-inicial/relatorios/relatorio-adesao/exportar-xlsx/?mes_ano={mes}_{ano}&periodo_lancamento_de={periodo_lancamento_de}"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detail": "Ambos 'periodo_lancamento_de' e 'periodo_lancamento_ate' devem ser informados juntos"
    }


def test_url_endpoint_relatorio_adesao_exportar_pdf(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"

    response = client_autenticado_coordenador_codae.get(
        f"/medicao-inicial/relatorios/relatorio-adesao/exportar-pdf/?mes_ano={mes}_{ano}"
    )

    assert response.status_code == status.HTTP_200_OK


def test_url_endpoint_relatorio_adesao_exportar_pdf_com_periodo_lancamento(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"
    periodo_lancamento_de = f"01/{mes}/{ano}"
    periodo_lancamento_ate = f"03/{mes}/{ano}"

    response = client_autenticado_coordenador_codae.get(
        f"/medicao-inicial/relatorios/relatorio-adesao/exportar-pdf/?mes_ano={mes}_{ano}&periodo_lancamento_de={periodo_lancamento_de}&periodo_lancamento_ate={periodo_lancamento_ate}"
    )

    assert response.status_code == status.HTTP_200_OK


def test_url_endpoint_relatorio_adesao_exportar_pdf_sem_mes_ano(
    client_autenticado_coordenador_codae,
):
    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/relatorios/relatorio-adesao/exportar-pdf/"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_url_endpoint_relatorio_adesao_exportar_pdf_sem_periodo_lancamento_ate(
    client_autenticado_coordenador_codae,
):
    mes = "03"
    ano = "2024"
    periodo_lancamento_de = f"01/{mes}/{ano}"

    response = client_autenticado_coordenador_codae.get(
        f"/medicao-inicial/relatorios/relatorio-adesao/exportar-pdf/?mes_ano={mes}_{ano}&periodo_lancamento_de={periodo_lancamento_de}"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detail": "Ambos 'periodo_lancamento_de' e 'periodo_lancamento_ate' devem ser informados juntos"
    }


@patch("src.medicao_inicial.api.viewsets.exporta_relatorio_adesao_para_pdf.delay")
def test_url_endpoint_relatorio_adesao_exportar_pdf_com_escolas(
    mock_exporta_pdf,
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "03"
    ano = "2024"
    valores = range(1, 6)

    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    periodo_escolar = make_periodo_escolar("MANHA")
    medicao = make_medicao(solicitacao, periodo_escolar)
    dias = [str(dia).rjust(2, "0") for dia in range(1, 6)]
    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    escola2 = baker.make(
        "Escola",
        nome="EMEF DOIS",
        lote=escola.lote,
        diretoria_regional=escola.diretoria_regional,
        tipo_gestao=escola.tipo_gestao,
        tipo_unidade=escola.tipo_unidade,
        codigo_eol="654321",
    )

    response = client_autenticado_coordenador_codae.get(
        f"/medicao-inicial/relatorios/relatorio-adesao/exportar-pdf/?mes_ano={mes}_{ano}"
        f"&escola__uuid[]={escola.uuid}"
        f"&escola__uuid[]={escola2.uuid}"
    )

    assert response.status_code == status.HTTP_200_OK
    mock_exporta_pdf.assert_called_once()
    _, kwargs = mock_exporta_pdf.call_args
    assert len(kwargs["resultados"]) == 1
    assert (
        kwargs["resultados"][0]["escola"]["nome"]
        == NomesParaTesteEscola.EMEF_TESTE.value
    )
    assert kwargs["resultados"][0]["resultados"]


@patch("src.medicao_inicial.api.viewsets.exporta_relatorio_adesao_para_xlsx.delay")
def test_url_endpoint_relatorio_adesao_exportar_xlsx_com_escolas(
    mock_exporta_xlsx,
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    make_solicitacao_medicao_inicial,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "03"
    ano = "2024"
    valores = range(1, 6)

    solicitacao = make_solicitacao_medicao_inicial(
        mes, ano, "MEDICAO_APROVADA_PELA_CODAE"
    )
    periodo_escolar = make_periodo_escolar("MANHA")
    medicao = make_medicao(solicitacao, periodo_escolar)
    dias = [str(dia).rjust(2, "0") for dia in range(1, 6)]
    for dia, valor in zip(dias, valores):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor).rjust(2, "0"),
            nome_campo="frequencia",
            dia=dia,
        )

    escola2 = baker.make(
        "Escola",
        nome="EMEF DOIS",
        lote=escola.lote,
        diretoria_regional=escola.diretoria_regional,
        tipo_gestao=escola.tipo_gestao,
        tipo_unidade=escola.tipo_unidade,
        codigo_eol="654321",
    )

    response = client_autenticado_coordenador_codae.get(
        f"/medicao-inicial/relatorios/relatorio-adesao/exportar-xlsx/?mes_ano={mes}_{ano}"
        f"&escola__uuid[]={escola.uuid}"
        f"&escola__uuid[]={escola2.uuid}"
    )

    assert response.status_code == status.HTTP_200_OK
    mock_exporta_xlsx.assert_called_once()
    _, kwargs = mock_exporta_xlsx.call_args
    assert len(kwargs["resultados"]) == 1
    assert (
        kwargs["resultados"][0]["escola"]["nome"]
        == NomesParaTesteEscola.EMEF_TESTE.value
    )
    assert kwargs["resultados"][0]["resultados"]


@patch("src.medicao_inicial.api.viewsets.exporta_relatorio_adesao_para_xlsx.delay")
def test_url_endpoint_relatorio_adesao_exportar_xlsx_individual_por_data(
    mock_exporta_xlsx,
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    tipo_unidade_escolar_emei,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "08"
    ano = "2026"
    periodo_escolar = make_periodo_escolar("MANHA")
    escola.tipo_unidade = tipo_unidade_escolar_emei
    escola.save()

    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola,
        rastro_lote=escola.lote,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao = make_medicao(solicitacao, periodo_escolar)
    for dia, valor in zip(["01", "02"], [10, 20]):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor),
            nome_campo="frequencia",
            dia=dia,
        )

    tipo_ceu_emei = baker.make("TipoUnidadeEscolar", iniciais="CEU EMEI")
    escola_ceu = baker.make(
        "Escola",
        nome="CEU EMEI TESTE",
        lote=escola.lote,
        diretoria_regional=escola.diretoria_regional,
        tipo_gestao=escola.tipo_gestao,
        tipo_unidade=tipo_ceu_emei,
        codigo_eol="400002",
    )
    solicitacao_ceu = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola_ceu,
        rastro_lote=escola_ceu.lote,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao_ceu = make_medicao(solicitacao_ceu, periodo_escolar)
    make_valores_medicao(
        medicao=medicao_ceu,
        categoria_medicao=categoria_medicao,
        valor="14",
        tipo_alimentacao=tipo_alimentacao_refeicao,
        dia="01",
    )
    make_valores_medicao(
        medicao=medicao_ceu,
        categoria_medicao=categoria_medicao,
        valor="14",
        nome_campo="frequencia",
        dia="01",
    )

    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/relatorios/relatorio-adesao/exportar-xlsx/"
        f"?mes_ano={mes}_{ano}"
        f"&periodo_lancamento_de=01/{mes}/{ano}"
        f"&periodo_lancamento_ate=02/{mes}/{ano}"
        "&resultado_individual_por_data=true"
        f"&tipos_unidades[]={tipo_unidade_escolar_emei.uuid}"
        f"&tipos_unidades[]={tipo_ceu_emei.uuid}"
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "detail": "Solicitação de geração de arquivo recebida com sucesso."
    }
    mock_exporta_xlsx.assert_called_once()
    _, kwargs = mock_exporta_xlsx.call_args
    assert kwargs["nome_arquivo"] == (
        "Relatório de Adesão das Alimentações Servidas - EMEI, CEU EMEI - 08/2026.xlsx"
    )
    assert [(item["data"], item["tipo_unidade"]) for item in kwargs["resultados"]] == [
        ("01/08/2026", "EMEI"),
        ("01/08/2026", "CEU EMEI"),
        ("02/08/2026", "EMEI"),
    ]
    assert "escola" not in kwargs["resultados"][0]


def test_url_endpoint_relatorio_adesao_exportar_xlsx_individual_sem_periodo(
    client_autenticado_coordenador_codae,
    tipo_unidade_escolar_emei,
):
    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/relatorios/relatorio-adesao/exportar-xlsx/"
        "?mes_ano=08_2026"
        "&resultado_individual_por_data=true"
        f"&tipos_unidades[]={tipo_unidade_escolar_emei.uuid}"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detail": "Para resultado individual por data, 'periodo_lancamento_de' e "
        "'periodo_lancamento_ate' são obrigatórios"
    }


@patch("src.medicao_inicial.api.viewsets.exporta_relatorio_adesao_para_pdf.delay")
def test_url_endpoint_relatorio_adesao_exportar_pdf_individual_por_data(
    mock_exporta_pdf,
    client_autenticado_coordenador_codae,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    escola,
    tipo_unidade_escolar_emei,
    tipo_unidade_escolar_ceu_emei,
    grupo_unidade_escolar_emei,
    make_medicao,
    make_valores_medicao,
    make_periodo_escolar,
):
    mes = "08"
    ano = "2026"
    periodo_escolar = make_periodo_escolar("MANHA")
    escola.tipo_unidade = tipo_unidade_escolar_emei
    escola.save()

    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola,
        rastro_lote=escola.lote,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao = make_medicao(solicitacao, periodo_escolar)
    for dia, valor in zip(["01", "02"], [10, 20]):
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor),
            tipo_alimentacao=tipo_alimentacao_refeicao,
            dia=dia,
        )
        make_valores_medicao(
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=str(valor),
            nome_campo="frequencia",
            dia=dia,
        )

    escola_ceu = baker.make(
        "Escola",
        nome="CEU EMEI TESTE",
        lote=escola.lote,
        diretoria_regional=escola.diretoria_regional,
        tipo_gestao=escola.tipo_gestao,
        tipo_unidade=tipo_unidade_escolar_ceu_emei,
        codigo_eol="400002",
    )
    solicitacao_ceu = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola_ceu,
        rastro_lote=escola_ceu.lote,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao_ceu = make_medicao(solicitacao_ceu, periodo_escolar)
    make_valores_medicao(
        medicao=medicao_ceu,
        categoria_medicao=categoria_medicao,
        valor="14",
        tipo_alimentacao=tipo_alimentacao_refeicao,
        dia="01",
    )
    make_valores_medicao(
        medicao=medicao_ceu,
        categoria_medicao=categoria_medicao,
        valor="14",
        nome_campo="frequencia",
        dia="01",
    )

    response = client_autenticado_coordenador_codae.get(
        "/medicao-inicial/relatorios/relatorio-adesao/exportar-pdf/"
        f"?mes_ano={mes}_{ano}"
        f"&periodo_lancamento_de=01/{mes}/{ano}"
        f"&periodo_lancamento_ate=02/{mes}/{ano}"
        "&resultado_individual_por_data=true"
        f"&tipos_unidades[]={tipo_unidade_escolar_emei.uuid}"
        f"&tipos_unidades[]={tipo_unidade_escolar_ceu_emei.uuid}"
    )

    assert response.status_code == status.HTTP_200_OK
    mock_exporta_pdf.assert_called_once()
    _, kwargs = mock_exporta_pdf.call_args
    assert kwargs["nome_arquivo"] == (
        "Relatório de Adesão das Alimentações Servidas - EMEI, CEU EMEI - 08/2026.pdf"
    )
    assert [(item["data"], item["tipo_unidade"]) for item in kwargs["resultados"]] == [
        ("01/08/2026", "Grupo 3 - EMEI, CEU EMEI"),
        ("02/08/2026", "Grupo 3 - EMEI, CEU EMEI"),
    ]


@freeze_time("2025-09-30")
def test_url_endpoint_parametrizacao_financeira(
    client_autenticado_codae_medicao,
    parametrizacao_financeira_emef,
    payload_create_parametrizacao_financeira_cei,
):
    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="UNITARIO")
    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="REAJUSTE")
    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="ACRESCIMO")

    response = client_autenticado_codae_medicao.get(
        "/medicao-inicial/parametrizacao-financeira/", content_type="application/json"
    )
    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["results"]) == 1

    response = client_autenticado_codae_medicao.post(
        "/medicao-inicial/parametrizacao-financeira/",
        content_type="application/json",
        data=payload_create_parametrizacao_financeira_cei,
    )
    assert response.status_code == status.HTTP_201_CREATED

    response = client_autenticado_codae_medicao.get(
        "/medicao-inicial/parametrizacao-financeira/", content_type="application/json"
    )
    assert len(response.data["results"]) == 2

    payload_create_parametrizacao_financeira_cei["legenda"] = "teste 123"
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/parametrizacao-financeira/{parametrizacao_financeira_emef.uuid}/",
        content_type="application/json",
        data=payload_create_parametrizacao_financeira_cei,
    )
    assert response.status_code == status.HTTP_200_OK


def test_url_endpoint_relatorio_consolidado_xlsx_sem_mes_refencia(
    client_autenticado_diretoria_regional,
    grupo_escolar,
    escola,
):
    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/relatorio-consolidado/exportar-xlsx/"
        f"?grupo_escolar={grupo_escolar}&status=MEDICAO_APROVADA_PELA_CODAE&dre={escola.diretoria_regional.uuid}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == "É necessário informar o mês/ano de referência"


def test_url_endpoint_relatorio_consolidado_xlsx_com_erros(
    client_autenticado_diretoria_regional,
    grupo_escolar,
    escola,
):
    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/relatorio-consolidado/exportar-xlsx/"
        f"?mes=05&ano=2023&grupo_escolar={grupo_escolar}&status=MEDICAO_APROVADA_PELA_CODAE&dre={escola.diretoria_regional.uuid}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "erro": "Não foram encontradas Medições Iniciais. Verifique os parâmetros e tente novamente"
    }


def test_url_endpoint_relatorio_consolidado_xlsx_com_datas_fora_do_mes_referencia(
    client_autenticado_diretoria_regional,
    grupo_escolar,
    relatorio_consolidado_xlsx_emef,
    monkeypatch,
):
    called = False

    def fake_delay(**kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(
        "src.medicao_inicial.api.viewsets.exporta_relatorio_consolidado_xlsx.delay",
        fake_delay,
    )

    response = client_autenticado_diretoria_regional.get(
        "/medicao-inicial/solicitacao-medicao-inicial/relatorio-consolidado/exportar-xlsx/"
        f"?mes={relatorio_consolidado_xlsx_emef.mes}"
        f"&ano={relatorio_consolidado_xlsx_emef.ano}"
        f"&grupo_escolar={grupo_escolar}"
        f"&status=MEDICAO_APROVADA_PELA_CODAE"
        f"&dre={relatorio_consolidado_xlsx_emef.escola.diretoria_regional.uuid}"
        "&data_inicial=2025-05-01"
        "&data_final=2025-05-03",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "erro": "data_inicial e data_final devem pertencer ao mês/ano de referência informado."
    }
    assert called is False


def test_codae_solicita_correcao_sem_lancamento(
    client_autenticado_codae_medicao, solicitacao_sem_lancamento
):
    solicita_correcao = {
        "justificativa": "Houve alimentação ofertadada nesse período",
    }
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_sem_lancamento.uuid}/codae-solicita-correcao-sem-lancamentos/",
        content_type="application/json",
        data=json.dumps(solicita_correcao),
    )
    assert response.status_code == status.HTTP_200_OK
    resposta = response.json()
    assert (
        resposta["justificativa_codae_correcao_sem_lancamentos"]
        == solicita_correcao["justificativa"]
    )
    assert resposta["status"] == "MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE"


def test_codae_solicita_correcao_sem_lancamento_usuario_sem_permissao(
    client_autenticado_da_escola, solicitacao_sem_lancamento
):
    solicita_correcao = {
        "justificativa": "Houve alimentação ofertadada nesse período",
    }
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_sem_lancamento.uuid}/codae-solicita-correcao-sem-lancamentos/",
        content_type="application/json",
        data=json.dumps(solicita_correcao),
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.json() == {"detail": StringsValidationErrors.PERMISSAO_NEGADA.value}


def test_codae_solicita_correcao_sem_lancamento_solicitacao_nao_existe(
    client_autenticado_codae_medicao, escola
):
    solicita_correcao = {
        "justificativa": "Houve alimentação ofertadada nesse período",
    }
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{escola.uuid}/codae-solicita-correcao-sem-lancamentos/",
        content_type="application/json",
        data=json.dumps(solicita_correcao),
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {
        "detail": "No SolicitacaoMedicaoInicial matches the given query."
    }


def test_codae_solicita_correcao_sem_lancamento_erro_transicao(
    client_autenticado_codae_medicao, medicao_sem_lancamento_com_correcao
):
    solicita_correcao = {
        "justificativa": "Houve alimentação ofertadada nesse período",
    }
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{medicao_sem_lancamento_com_correcao.uuid}/codae-solicita-correcao-sem-lancamentos/",
        content_type="application/json",
        data=json.dumps(solicita_correcao),
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "['Solicitação Medição Inicial não pode voltar para ser preenchida novamente, pois possui lançamentos.']"
    }


def test_url_endpoint_atualiza_informacoes_basicas_medicao_nao_existe(
    client_autenticado_da_escola,
    solicitacao_medicao_informacoes_basicas,
    tipo_contagem_alimentacao,
    usuario_admin,
):
    payload = {
        "escola": str(solicitacao_medicao_informacoes_basicas.escola.uuid),
        "responsaveis": [
            {"nome": "Responsável 1", "rf": "123456"},
            {"nome": "Responsável 2", "rf": "789012"},
        ],
        PayloadVariaveis.TIPOS_CONTAGEM_ALIMENTACAO.value: str(
            tipo_contagem_alimentacao.uuid
        ),
    }
    response = client_autenticado_da_escola.patch(
        "/medicao-inicial/solicitacao-medicao-inicial/5555/informacoes-basicas/",
        data=payload,
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {"detail": "Não encontrado."}


def test_url_endpoint_atualiza_informacoes_basicas_medicao_erro_serializer(
    client_autenticado_da_escola,
    solicitacao_medicao_informacoes_basicas,
    tipo_contagem_alimentacao,
    usuario_admin,
):
    payload = {
        "escola": str(solicitacao_medicao_informacoes_basicas.escola.uuid),
        "responsaveis": 7,
    }
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_informacoes_basicas.uuid}/informacoes-basicas/",
        data=payload,
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "responsaveis": {
            "non_field_errors": ['Esperava uma lista de itens, mas recebeu tipo "int".']
        }
    }


def test_url_endpoint_atualiza_informacoes_basicas_medicao_usuario_nao_autrizado(
    client_autenticado_codae_medicao,
    solicitacao_medicao_informacoes_basicas,
    tipo_contagem_alimentacao,
):
    payload = {
        "escola": str(solicitacao_medicao_informacoes_basicas.escola.uuid),
        "responsaveis": 7,
    }
    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_informacoes_basicas.uuid}/informacoes-basicas/",
        data=payload,
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.json() == {"detail": StringsValidationErrors.PERMISSAO_NEGADA.value}


def test_url_endpoint_atualiza_informacoes_basicas(
    client_autenticado_da_escola,
    solicitacao_medicao_informacoes_basicas,
    tipo_contagem_alimentacao,
    usuario_admin,
):
    payload = {
        "escola": str(solicitacao_medicao_informacoes_basicas.escola.uuid),
        "responsaveis": [
            {"nome": "Responsável 1", "rf": "1234566"},
            {"nome": "Responsável 2", "rf": "7890126"},
        ],
        "tipos_contagem_alimentacao": [str(tipo_contagem_alimentacao.uuid)],
    }
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_medicao_informacoes_basicas.uuid}/informacoes-basicas/",
        data=payload,
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    data = response.json()

    nomes = [resp["nome"] for resp in data["responsaveis"]]
    assert "Responsável 1" in nomes
    assert "Responsável 2" in nomes
    assert data["tipos_contagem_alimentacao"] == [str(tipo_contagem_alimentacao.uuid)]
    assert data["escola"] == str(solicitacao_medicao_informacoes_basicas.escola.uuid)


@pytest.mark.django_db
def test_url_endpoint_atualiza_informacoes_basicas_aluno_parcial_sincroniza_logs_por_intervalo(
    client_autenticado_da_escola_cei,
    escola_cei,
    periodo_escolar_integral,
    periodo_escolar_parcial,
    faixas_etarias_ativas,
):
    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_cei,
        mes="04",
        ano=2023,
        ue_possui_alunos_periodo_parcial=True,
    )
    aluno = baker.make(
        "Aluno",
        escola=escola_cei,
        periodo_escolar=periodo_escolar_integral,
        data_nascimento=datetime.date(2023, 1, 15),
    )
    faixa_etaria = faixas_etarias_ativas[1]

    for dia in range(1, 31):
        data = datetime.date(2023, 4, dia)
        baker.make(
            "LogAlunosMatriculadosFaixaEtariaDia",
            escola=escola_cei,
            periodo_escolar=periodo_escolar_integral,
            faixa_etaria=faixa_etaria,
            quantidade=7,
            data=data,
        )
        baker.make(
            "LogAlunosMatriculadosFaixaEtariaDia",
            escola=escola_cei,
            periodo_escolar=periodo_escolar_parcial,
            faixa_etaria=faixa_etaria,
            quantidade=0,
            data=data,
        )

    url = (
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao.uuid}/"
        "informacoes-basicas/"
    )
    payload_base = {
        "escola": str(escola_cei.uuid),
        "responsaveis": [{"nome": "Responsável 1", "rf": "1234567"}],
        "ue_possui_alunos_periodo_parcial": True,
        "alunos_parcial_alterado": True,
    }

    response = client_autenticado_da_escola_cei.patch(
        url,
        content_type="application/json",
        data={
            **payload_base,
            "alunos_periodo_parcial": [
                {"aluno": str(aluno.uuid), "data": "10/04/2023"}
            ],
        },
    )

    assert response.status_code == status.HTTP_200_OK

    response = client_autenticado_da_escola_cei.patch(
        url,
        content_type="application/json",
        data={
            **payload_base,
            "alunos_periodo_parcial": [
                {
                    "aluno": str(aluno.uuid),
                    "data": "12/04/2023",
                    "data_removido": "15/04/2023",
                }
            ],
        },
    )

    assert response.status_code == status.HTTP_200_OK

    assert (
        LogAlunosMatriculadosFaixaEtariaDia.objects.get(
            escola=escola_cei,
            periodo_escolar=periodo_escolar_integral,
            faixa_etaria=faixa_etaria,
            data=datetime.date(2023, 4, 11),
        ).quantidade
        == 7
    )
    assert (
        LogAlunosMatriculadosFaixaEtariaDia.objects.get(
            escola=escola_cei,
            periodo_escolar=periodo_escolar_parcial,
            faixa_etaria=faixa_etaria,
            data=datetime.date(2023, 4, 11),
        ).quantidade
        == 0
    )
    assert (
        LogAlunosMatriculadosFaixaEtariaDia.objects.get(
            escola=escola_cei,
            periodo_escolar=periodo_escolar_integral,
            faixa_etaria=faixa_etaria,
            data=datetime.date(2023, 4, 12),
        ).quantidade
        == 6
    )
    assert (
        LogAlunosMatriculadosFaixaEtariaDia.objects.get(
            escola=escola_cei,
            periodo_escolar=periodo_escolar_parcial,
            faixa_etaria=faixa_etaria,
            data=datetime.date(2023, 4, 12),
        ).quantidade
        == 1
    )
    assert (
        LogAlunosMatriculadosFaixaEtariaDia.objects.get(
            escola=escola_cei,
            periodo_escolar=periodo_escolar_integral,
            faixa_etaria=faixa_etaria,
            data=datetime.date(2023, 4, 15),
        ).quantidade
        == 7
    )
    assert (
        LogAlunosMatriculadosFaixaEtariaDia.objects.get(
            escola=escola_cei,
            periodo_escolar=periodo_escolar_parcial,
            faixa_etaria=faixa_etaria,
            data=datetime.date(2023, 4, 15),
        ).quantidade
        == 0
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "client_fixture, status_experado, detail_experado",
    [
        (
            "client_autenticado_coordenador_codae",
            status.HTTP_400_BAD_REQUEST,
            "Não foram encontradas Medições Iniciais. Verifique os parâmetros e tente novamente",
        ),
        (
            "client_autenticado_diretoria_regional",
            status.HTTP_400_BAD_REQUEST,
            "Não foram encontradas Medições Iniciais. Verifique os parâmetros e tente novamente",
        ),
        (
            "client_autenticado_da_escola",
            status.HTTP_403_FORBIDDEN,
            StringsValidationErrors.PERMISSAO_NEGADA.value,
        ),
        (
            "client_autenticado_da_escola_cei",
            status.HTTP_403_FORBIDDEN,
            StringsValidationErrors.PERMISSAO_NEGADA.value,
        ),
        (
            "client_autenticado_da_escola_cemei",
            status.HTTP_403_FORBIDDEN,
            StringsValidationErrors.PERMISSAO_NEGADA.value,
        ),
        (
            "client_autenticado_da_escola_ceu_gestao",
            status.HTTP_403_FORBIDDEN,
            StringsValidationErrors.PERMISSAO_NEGADA.value,
        ),
        (
            "client_autenticado_da_escola_emebs",
            status.HTTP_403_FORBIDDEN,
            StringsValidationErrors.PERMISSAO_NEGADA.value,
        ),
        (
            "client_autenticado_adm_da_escola",
            status.HTTP_403_FORBIDDEN,
            StringsValidationErrors.PERMISSAO_NEGADA.value,
        ),
        (
            "client_autenticado_codae_medicao",
            status.HTTP_400_BAD_REQUEST,
            "Não foram encontradas Medições Iniciais. Verifique os parâmetros e tente novamente",
        ),
    ],
)
def test_url_endpoint_relatorio_consolidado_verifica_permissao(
    request, client_fixture, status_experado, detail_experado, grupo_escolar, escola
):
    client = request.getfixturevalue(client_fixture)

    response = client.get(
        "/medicao-inicial/solicitacao-medicao-inicial/relatorio-consolidado/exportar-xlsx/"
        f"?grupo_escolar={grupo_escolar}&status=MEDICAO_APROVADA_PELA_CODAE&dre={escola.diretoria_regional.uuid}&ano=2025&mes=6",
        content_type="application/json",
    )

    assert response.status_code == status_experado
    assert detail_experado in response.json().values()


def test_url_endpoint_relatorio_consolidado_com_data_final_nula(
    client_autenticado_codae_medicao,
    relatorio_financeiro_emef,
    edital,
    grupo_unidade_escolar_emef,
):
    # Cria uma parametrização financeira SEM data_final
    # para o mesmo lote e grupo do relatorio_financeiro_emef (mes=10, ano=2025)
    baker.make(
        "ParametrizacaoFinanceira",
        edital=edital,
        lote=relatorio_financeiro_emef.lote,
        grupo_unidade_escolar=grupo_unidade_escolar_emef,
        data_inicial="2025-10-01",
        data_final=None,
    )

    response = client_autenticado_codae_medicao.get(
        f"/medicao-inicial/relatorio-financeiro/relatorio-consolidado/{relatorio_financeiro_emef.uuid}/",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK, response.json()
    assert "lote" in response.json()


def test_url_endpoint_relatorio_consolidado_sem_parametrizacao_retorna_404(
    client_autenticado_codae_medicao,
    relatorio_financeiro_emef,
):
    # Sem parametrização financeira, deve retornar 404
    response = client_autenticado_codae_medicao.get(
        f"/medicao-inicial/relatorio-financeiro/relatorio-consolidado/{relatorio_financeiro_emef.uuid}/",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.json()


def test_url_endpoint_solicitacao_medicao_inicial_com_criacao_da_medicao_por_task(
    client_autenticado_da_escola,
    usuario_escola,
    solicitacao_log_medicao_usuario_system,
    periodo_escolar_tarde,
    categoria_medicao_solicitacoes_alimentacao,
    usuario_admin,
):
    usuario, _ = usuario_escola
    assert solicitacao_log_medicao_usuario_system.logs.count() == 1
    log = solicitacao_log_medicao_usuario_system.logs.first()
    assert log.usuario == usuario_admin

    data_create = {
        "week": 1,
        "mes_lancamento": "Março / 2024",
        "periodo_escolar": "TARDE",
        "semanaSelecionada": 1,
        "solicitacao_medicao_inicial": f"{solicitacao_log_medicao_usuario_system.uuid}",
        "valores_medicao": [
            {
                "dia": "01",
                "valor": "100",
                "nome_campo": "matriculados",
                "categoria_medicao": f"{categoria_medicao_solicitacoes_alimentacao.pk}",
                "tipo_alimentacao": "",
            },
            {
                "dia": "01",
                "valor": "2",
                "nome_campo": "frequencia",
                "categoria_medicao": f"{categoria_medicao_solicitacoes_alimentacao.pk}",
                "tipo_alimentacao": "",
            },
        ],
    }
    response = client_autenticado_da_escola.post(
        "/medicao-inicial/medicao/",
        content_type="application/json",
        data=data_create,
    )
    assert response.status_code == status.HTTP_201_CREATED

    assert solicitacao_log_medicao_usuario_system.logs.count() == 1
    log = solicitacao_log_medicao_usuario_system.logs.first()
    assert log.usuario == usuario


def test_url_endpoint_atualiza_informacoes_basicas_com_criacao_da_medicao_por_task(
    client_autenticado_da_escola,
    usuario_escola,
    solicitacao_log_medicao_usuario_system,
    tipo_contagem_alimentacao,
    usuario_admin,
):
    usuario, _ = usuario_escola
    assert solicitacao_log_medicao_usuario_system.logs.count() == 1
    log = solicitacao_log_medicao_usuario_system.logs.first()
    assert log.usuario == usuario_admin

    payload = {
        "escola": str(solicitacao_log_medicao_usuario_system.escola.uuid),
        "responsaveis": [
            {"nome": "Responsável 1", "rf": "1234566"},
            {"nome": "Responsável 2", "rf": "7890126"},
        ],
        "tipos_contagem_alimentacao": [str(tipo_contagem_alimentacao.uuid)],
    }
    response = client_autenticado_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_log_medicao_usuario_system.uuid}/informacoes-basicas/",
        data=payload,
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    data = response.json()

    nomes = [resp["nome"] for resp in data["responsaveis"]]
    assert "Responsável 1" in nomes
    assert "Responsável 2" in nomes
    assert data["tipos_contagem_alimentacao"] == [str(tipo_contagem_alimentacao.uuid)]
    assert data["escola"] == str(solicitacao_log_medicao_usuario_system.escola.uuid)

    assert solicitacao_log_medicao_usuario_system.logs.count() == 1
    log = solicitacao_log_medicao_usuario_system.logs.first()
    assert log.usuario == usuario


def test_url_dias_letivos_recreio(
    client_autenticado_da_escola, solicitacao_recreio_nas_ferias
):
    response = client_autenticado_da_escola.get(
        f"/medicao-inicial/recreio-nas-ferias/dias-letivos/?solictacao_uuid={solicitacao_recreio_nas_ferias.uuid}",
        content_type="application/json",
    )

    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    dias_nao_letivos = {
        "13": False,  # sábado
        "14": False,  # domingo
        "20": False,  # sábado
        "21": False,  # domingo
        "25": False,  # Natal (feriado)
        "27": False,  # sábado
        "28": False,  # domingo
    }

    for item in data:
        dia = item["dia"]
        if dia in dias_nao_letivos:
            assert item["dia_letivo"] == dias_nao_letivos[dia]
        else:
            assert item["dia_letivo"] == True


def test_url_dias_letivos_recreio_sem_parametro(client_autenticado_da_escola):
    response = client_autenticado_da_escola.get(
        "/medicao-inicial/recreio-nas-ferias/dias-letivos/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "É necessário informar o UUID da solicitação da medição de recreio nas férias"
    }


def test_url_dias_letivos_recreio_medicao_sem_recreio(
    client_autenticado_da_escola, solicitacao_dias_letivos_escola
):
    response = client_autenticado_da_escola.get(
        f"/medicao-inicial/recreio-nas-ferias/dias-letivos/?solictacao_uuid={solicitacao_dias_letivos_escola.uuid}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {"detail": "Essa medição não contém recreio nas férias"}


def test_url_dias_letivos_recreio_datas_em_meses_diferentes(
    client_autenticado_da_escola, solicitacao_recreio_incorreto
):
    response = client_autenticado_da_escola.get(
        f"/medicao-inicial/recreio-nas-ferias/dias-letivos/?solictacao_uuid={solicitacao_recreio_incorreto.uuid}",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {
        "detail": "O início e o fim do recreio devem estar no mesmo mês."
    }


def test_url_endpoint_clonar_encerrar_parametrizacao(
    client_autenticado_codae_medicao, parametrizacao_financeira_emef
):
    qtd_tabelas_origem = parametrizacao_financeira_emef.tabelas.count()
    valores_por_tabela = {
        tabela.id: tabela.valores.count()
        for tabela in parametrizacao_financeira_emef.tabelas.all()
    }

    response = client_autenticado_codae_medicao.post(
        f"/medicao-inicial/parametrizacao-financeira/clonar-encerrar/"
        f"{parametrizacao_financeira_emef.uuid}/"
    )

    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()

    parametrizacao_financeira_emef.refresh_from_db()
    assert parametrizacao_financeira_emef.data_final == (
        datetime.date.today() - datetime.timedelta(days=1)
    )

    nova_parametrizacao = ParametrizacaoFinanceira.objects.get(uuid=data["uuid"])

    assert nova_parametrizacao.edital == parametrizacao_financeira_emef.edital
    assert nova_parametrizacao.lote == parametrizacao_financeira_emef.lote
    assert (
        nova_parametrizacao.grupo_unidade_escolar
        == parametrizacao_financeira_emef.grupo_unidade_escolar
    )
    assert nova_parametrizacao.data_inicial == datetime.date.today()
    assert nova_parametrizacao.data_final is None

    assert nova_parametrizacao.tabelas.count() == qtd_tabelas_origem

    for tabela_origem in parametrizacao_financeira_emef.tabelas.all():
        tabela_nova = nova_parametrizacao.tabelas.get(
            nome=tabela_origem.nome,
            periodo_escolar=tabela_origem.periodo_escolar,
        )

        assert tabela_nova.valores.count() == valores_por_tabela[tabela_origem.id]


def test_url_codae_aprova_ocorrencia_perfil_nutrimanifestacao(
    client_autenticado_vinculo_nutrimanifestacao,
    anexo_ocorrencia_medicao_inicial_status_aprovado_dre,
    anexo_ocorrencia_medicao_inicial_status_inicial,
):
    client, user = client_autenticado_vinculo_nutrimanifestacao
    uuid = anexo_ocorrencia_medicao_inicial_status_aprovado_dre.uuid
    response = client.patch(
        f"/medicao-inicial/ocorrencia/{uuid}/codae-aprova-ocorrencia/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert (
        response.data["logs"][-1]["status_evento_explicacao"] == "Aprovado pela CODAE"
    )

    uuid = anexo_ocorrencia_medicao_inicial_status_inicial.uuid
    response = client.patch(
        f"/medicao-inicial/ocorrencia/{uuid}/codae-pede-correcao-ocorrencia/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "MEDICAO_CORRECAO_SOLICITADA_CODAE"


def test_url_endpoint_totais_atendimento_consumo(
    client_autenticado_codae_medicao,
    parametrizacao_financeira_emef,
    escola,
    solicitacao_medicao_inicial_valores_emef,
):
    params = {
        "mes": 4,
        "ano": 2025,
        "grupo_unidade_escolar": parametrizacao_financeira_emef.grupo_unidade_escolar.uuid,
        "lote": escola.lote.uuid,
        "tipo_calculo": "tipo_alimentacao",
    }

    response = client_autenticado_codae_medicao.get(
        "/medicao-inicial/solicitacao-medicao-inicial/totais-atendimento-consumo/",
        data=params,
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert isinstance(response.data, dict)

    data = response.data

    assert CategoriaMedicao.ALIMENTACAO in data
    assert DIETA_ESPECIAL_TIPO_A in data

    alimentacao = data[CategoriaMedicao.ALIMENTACAO]
    dieta_a = data[DIETA_ESPECIAL_TIPO_A]

    assert "total_refeicao" in alimentacao
    assert "refeicao" in dieta_a


def test_url_dias_frequencia_zerada(
    client_autenticado_codae_medicao, medicoes_frequencia_zerada_emef
):
    uuid_solicitaco = medicoes_frequencia_zerada_emef.uuid
    response = client_autenticado_codae_medicao.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/dias-frequencia-zerada/?uuid_solicitacao={str(uuid_solicitaco)}/",
        data={"uuid_solicitacao": uuid_solicitaco},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert isinstance(response.data, dict)

    resultado = response.json()
    assert "05" in resultado["alimentacoes"]
    assert "13" in resultado["alimentacoes"]
    assert resultado["dietas"][DIETA_ESPECIAL_TIPO_A] == ["05"]


def test_url_dias_frequencia_zerada_solicitacao_nao_encontrada(
    client_autenticado_codae_medicao,
    anexo_ocorrencia_medicao_inicial_status_aprovado_dre,
):
    uuid_solicitaco = anexo_ocorrencia_medicao_inicial_status_aprovado_dre.uuid
    response = client_autenticado_codae_medicao.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/dias-frequencia-zerada/?uuid_solicitacao={str(uuid_solicitaco)}/",
        data={"uuid_solicitacao": uuid_solicitaco},
        format="json",
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert isinstance(response.data, dict)
    assert response.json() == {"detail": "A solicitação não foi encontrada."}


def test_url_dias_frequencia_zerada_uuid_nao_enviado(client_autenticado_codae_medicao):
    response = client_autenticado_codae_medicao.get(
        "/medicao-inicial/solicitacao-medicao-inicial/dias-frequencia-zerada/"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert isinstance(response.data, dict)
    assert response.json() == {"detail": "Parâmetro 'uuid_solicitacao' é obrigatório."}


def test_url_endpoint_historico_correcoes_medicao_pdf(
    client_autenticado_da_escola, solicitacao_com_historico_correcao
):
    uuid_solicitacao = solicitacao_com_historico_correcao.uuid
    response = client_autenticado_da_escola.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/{uuid_solicitacao}/relatorio-historio-correcoes/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO}


def test_url_endpoint_historico_correcoes_medicao_pdf_sem_historico(
    client_autenticado_da_escola, medicoes_frequencia_zerada_emebs
):
    uuid_solicitacao = medicoes_frequencia_zerada_emebs.uuid
    response = client_autenticado_da_escola.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/{uuid_solicitacao}/relatorio-historio-correcoes/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {"detail": "A medição não possui histórico a ser gerado."}


def test_url_endpoint_historico_correcoes_medicao_pdf_uuid_invalido(
    client_autenticado_da_escola, kit_lanche_1
):
    uuid_solicitacao = kit_lanche_1.uuid
    response = client_autenticado_da_escola.get(
        f"/medicao-inicial/solicitacao-medicao-inicial/{uuid_solicitacao}/relatorio-historio-correcoes/",
        content_type="application/json",
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {
        "detail": "No SolicitacaoMedicaoInicial matches the given query."
    }


@pytest.mark.django_db
def test_endpoint_exportar_pdf_relatorio_financeiro_com_sucesso(
    client_autenticado_codae_medicao,
    relatorio_financeiro_cei,
):
    response = client_autenticado_codae_medicao.post(
        f"/medicao-inicial/relatorio-financeiro/exportar-pdf/{relatorio_financeiro_cei.uuid}/"
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {"detail": MENSAGEM_SOLICITACAO_GERACAO_ARQUIVO}


@pytest.mark.django_db
def test_endpoint_exportar_pdf_relatorio_financeiro_nao_encontrado(
    client_autenticado_codae_medicao,
):
    response = client_autenticado_codae_medicao.post(
        "/medicao-inicial/relatorio-financeiro/exportar-pdf/3f1d9e8a-6b4c-4a72-9f15-2c8e7b6d1a43/"
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.data == {"Erro": "Relatório financeiro não encontrado."}


def test_endpoint_atualizar_relatorio_financeiro(
    client_autenticado_codae_medicao,
    relatorio_financeiro_cei,
):
    payload = {
        "status": "EM_ANALISE",
    }

    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/relatorio-financeiro/{relatorio_financeiro_cei.uuid}/",
        content_type="application/json",
        data=json.dumps(payload),
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "EM_ANALISE"


def test_endpoint_relatorio_financeiro_nao_encontrado(
    client_autenticado_codae_medicao,
):
    payload = {
        "status": "RELATORIO_FINANCEIRO_GERADO",
    }

    response = client_autenticado_codae_medicao.patch(
        "/medicao-inicial/relatorio-financeiro/123/",
        content_type="application/json",
        data=json.dumps(payload),
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_endpoint_atualizar_relatorio_financeiro_status_incorreto(
    client_autenticado_codae_medicao,
    relatorio_financeiro_cei,
):
    payload = {
        "status": "TESTE",
    }

    response = client_autenticado_codae_medicao.patch(
        f"/medicao-inicial/relatorio-financeiro/{relatorio_financeiro_cei.uuid}/",
        content_type="application/json",
        data=json.dumps(payload),
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_url_endpoint_finaliza_medicao_recreio_emef(
    client_autenticado_adm_da_escola,
    escola,
    solicitacao_recreio_emef,
    responsavel,
    tipo_contagem_alimentacao,
):
    data_update = {
        "escola": str(escola.uuid),
        "tipo_contagem_alimentacoes": str(tipo_contagem_alimentacao.uuid),
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_adm_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_recreio_emef.uuid}/",
        content_type="application/json",
        data=data_update,
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert "logs" in json
    assert len(json["logs"]) == 1
    assert json["logs"][0]["status_evento_explicacao"] == "Enviado pela UE"


def test_url_endpoint_finaliza_medicao_recreio_emef_falta_lancamento_kit_lanche(
    client_autenticado_adm_da_escola,
    escola,
    solicitacao_recreio_emef,
    responsavel,
    tipo_contagem_alimentacao,
):
    from src.dados_comuns.fixtures.factories.dados_comuns_factories import (
        LogSolicitacoesUsuarioFactory,
    )
    from src.dados_comuns.models import LogSolicitacoesUsuario
    from src.kit_lanche.fixtures.factories.base_factory import (
        SolicitacaoKitLancheAvulsaFactory,
    )

    kit_lanche = SolicitacaoKitLancheAvulsaFactory.create(
        solicitacao_kit_lanche__data="2025-12-20",
        escola=escola,
        rastro_escola=escola,
        rastro_lote=escola.lote,
        rastro_dre=escola.lote.diretoria_regional,
        rastro_terceirizada=escola.lote.terceirizada,
        quantidade_alunos=100,
        status="CODAE_AUTORIZADO",
    )
    LogSolicitacoesUsuarioFactory.create(
        uuid_original=kit_lanche.uuid,
        status_evento=LogSolicitacoesUsuario.CODAE_AUTORIZOU,
        criado_em=datetime.datetime.now(),
    )

    data_update = {
        "escola": str(escola.uuid),
        "tipo_contagem_alimentacoes": str(tipo_contagem_alimentacao.uuid),
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_adm_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_recreio_emef.uuid}/",
        content_type="application/json",
        data=data_update,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert {
        "erro": "Restam dias a serem lançados nos Kit Lanches.",
        "periodo_escolar": GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
    } in response.json()


def test_url_endpoint_finaliza_medicao_recreio_emef_falta_lancamento(
    client_autenticado_adm_da_escola,
    escola,
    solicitacao_recreio_emef,
    responsavel,
    tipo_contagem_alimentacao,
):

    valores = ValorMedicao.objects.filter(
        medicao__solicitacao_medicao_inicial=solicitacao_recreio_emef,
        nome_campo="refeicao",
        dia="17",
    )
    assert valores.count() == 3
    valores.delete()
    assert valores.count() == 0

    data_update = {
        "escola": str(escola.uuid),
        "tipo_contagem_alimentacoes": str(tipo_contagem_alimentacao.uuid),
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_adm_da_escola.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_recreio_emef.uuid}/",
        content_type="application/json",
        data=data_update,
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    json = response.json()
    assert len(json) == 3
    erros_esperados = [
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            "periodo_escolar": "Colaboradores",
        },
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
            "periodo_escolar": GrupoMedicao.RECREIO_NAS_FERIAS,
        },
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            "periodo_escolar": GrupoMedicao.RECREIO_NAS_FERIAS,
        },
    ]

    for esperado in erros_esperados:
        assert esperado in json, f"Elemento {esperado} não encontrado"


def test_url_endpoint_finaliza_medicao_recreio_cei(
    client_autenticado_da_escola_cei,
    escola_cei,
    solicitacao_recreio_cei,
    responsavel,
    tipo_contagem_alimentacao,
):
    data_update = {
        "escola": str(escola_cei.uuid),
        "tipo_contagem_alimentacoes": str(tipo_contagem_alimentacao.uuid),
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_da_escola_cei.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_recreio_cei.uuid}/",
        content_type="application/json",
        data=data_update,
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert "logs" in json
    assert len(json["logs"]) == 1
    assert json["logs"][0]["status_evento_explicacao"] == "Enviado pela UE"


def test_url_endpoint_finaliza_medicao_recreio_cei_falta_lancamento(
    client_autenticado_da_escola_cei,
    escola_cei,
    solicitacao_recreio_cei,
    responsavel,
    tipo_contagem_alimentacao,
    faixas_etarias_ativas,
):

    valores_colaboradores = ValorMedicao.objects.filter(
        medicao__solicitacao_medicao_inicial=solicitacao_recreio_cei,
        nome_campo="refeicao",
        dia="17",
    )
    assert valores_colaboradores.count() == 1
    valores_colaboradores.delete()
    assert valores_colaboradores.count() == 0

    valores_inscritos = ValorMedicao.objects.filter(
        medicao__solicitacao_medicao_inicial=solicitacao_recreio_cei,
        nome_campo="frequencia",
        dia="17",
        faixa_etaria=faixas_etarias_ativas[0],
    )
    assert valores_inscritos.count() == 2
    valores_inscritos.delete()
    assert valores_inscritos.count() == 0

    data_update = {
        "escola": str(escola_cei.uuid),
        "tipo_contagem_alimentacoes": str(tipo_contagem_alimentacao.uuid),
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_da_escola_cei.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_recreio_cei.uuid}/",
        content_type="application/json",
        data=data_update,
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    json = response.json()
    assert len(json) == 3
    erros_esperados = [
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            "periodo_escolar": "Colaboradores",
        },
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
            "periodo_escolar": GrupoMedicao.RECREIO_NAS_FERIAS,
        },
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            "periodo_escolar": GrupoMedicao.RECREIO_NAS_FERIAS,
        },
    ]

    for esperado in erros_esperados:
        assert esperado in json, f"Elemento {esperado} não encontrado"


def test_url_endpoint_finaliza_medicao_recreio_cemei(
    client_autenticado_da_escola_cemei,
    escola_cemei,
    solicitacao_recreio_cemei,
    responsavel,
    tipo_contagem_alimentacao,
):
    data_update = {
        "escola": str(escola_cemei.uuid),
        "tipo_contagem_alimentacoes": str(tipo_contagem_alimentacao.uuid),
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_da_escola_cemei.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_recreio_cemei.uuid}/",
        content_type="application/json",
        data=data_update,
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert "logs" in json
    assert len(json["logs"]) == 1
    assert json["logs"][0]["status_evento_explicacao"] == "Enviado pela UE"


def test_url_endpoint_finaliza_medicao_recreio_cemei_falta_lancamento(
    client_autenticado_da_escola_cemei,
    escola_cemei,
    solicitacao_recreio_cemei,
    responsavel,
    tipo_contagem_alimentacao,
):

    valores = ValorMedicao.objects.filter(
        medicao__solicitacao_medicao_inicial=solicitacao_recreio_cemei,
        nome_campo="frequencia",
        dia="17",
    )
    assert valores.count() == 19
    valores.delete()
    assert valores.count() == 0

    data_update = {
        "escola": str(escola_cemei.uuid),
        "tipo_contagem_alimentacoes": str(tipo_contagem_alimentacao.uuid),
        "com_ocorrencias": False,
        "finaliza_medicao": True,
    }
    response = client_autenticado_da_escola_cemei.patch(
        f"/medicao-inicial/solicitacao-medicao-inicial/{solicitacao_recreio_cemei.uuid}/",
        content_type="application/json",
        data=data_update,
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    json = response.json()
    assert len(json) == 5
    erros_esperados = [
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            "periodo_escolar": GrupoMedicao.RECREIO_NAS_FERIAS_0_A_3,
        },
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            "periodo_escolar": "Colaboradores",
        },
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS.value,
            "periodo_escolar": GrupoMedicao.RECREIO_NAS_FERIAS_4_A_14,
        },
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
            "periodo_escolar": GrupoMedicao.RECREIO_NAS_FERIAS_4_A_14,
        },
        {
            "erro": StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value,
            "periodo_escolar": GrupoMedicao.RECREIO_NAS_FERIAS_0_A_3,
        },
    ]

    for esperado in erros_esperados:
        assert esperado in json, f"Elemento {esperado} não encontrado"


@pytest.mark.django_db
def test_url_endpoint_desconto_financeiro_cei(
    client_autenticado_codae_medicao,
    relatorio_financeiro_cei,
    escola_ceu_gestao,
    faixas_etarias_ativas,
    periodo_escolar_parcial,
    clausula_desconto,
):
    url = f"/medicao-inicial/desconto-financeiro/aplicar-descontos/{relatorio_financeiro_cei.uuid}/"

    data = [
        {
            "tipo_lancamento": "ALIMENTACOES",
            "faixa_etaria": str(faixas_etarias_ativas[0].uuid),
            "periodo_escolar": periodo_escolar_parcial.nome,
            "clausula_desconto": str(clausula_desconto.uuid),
            "quantidade": 10,
            "unidades_educacionais": [str(escola_ceu_gestao.uuid)],
        }
    ]

    response = client_autenticado_codae_medicao.put(
        url,
        content_type="application/json",
        data=data,
    )

    assert response.status_code == status.HTTP_200_OK
    assert DescontoFinanceiro.objects.count() == 1

    obj = DescontoFinanceiro.objects.first()

    assert obj.tipo_lancamento == "ALIMENTACOES"
    assert obj.quantidade == 10


@pytest.mark.django_db
def test_url_endpoint_desconto_financeiro_emei(
    client_autenticado_codae_medicao,
    relatorio_financeiro_emei,
    escola_emei,
    clausula_desconto,
):
    url = (
        f"/medicao-inicial/desconto-financeiro/aplicar-descontos/"
        f"{relatorio_financeiro_emei.uuid}/"
    )

    data = [
        {
            "tipo_lancamento": "ALIMENTACOES",
            "clausula_desconto": str(clausula_desconto.uuid),
            "quantidade": 10,
            "unidades_educacionais": [str(escola_emei.uuid)],
        }
    ]

    response = client_autenticado_codae_medicao.put(
        url,
        content_type="application/json",
        data=data,
    )

    assert response.status_code == status.HTTP_200_OK
    assert DescontoFinanceiro.objects.count() == 1

    obj = DescontoFinanceiro.objects.first()

    assert obj.relatorio_financeiro == relatorio_financeiro_emei
    assert obj.tipo_lancamento == "ALIMENTACOES"
    assert obj.quantidade == 10
    assert obj.faixa_etaria is None
    assert obj.periodo_escolar is None


@pytest.mark.django_db
def test_url_endpoint_desconto_financeiro_sem_permissao(
    client_autenticado_diretoria_regional,
    relatorio_financeiro_emei,
):
    url = (
        f"/medicao-inicial/desconto-financeiro/aplicar-descontos/"
        f"{relatorio_financeiro_emei.uuid}/"
    )

    response = client_autenticado_diretoria_regional.put(
        url,
        content_type="application/json",
        data=[],
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_url_endpoint_relatorio_reabrir_lancamentos(
    client_autenticado_codae_medicao,
    relatorio_financeiro_emei,
    escola_emefm,
):
    url = (
        f"/medicao-inicial/relatorio-financeiro/reabrir-lancamentos/"
        f"{relatorio_financeiro_emei.uuid}/"
    )

    response = client_autenticado_codae_medicao.put(
        url,
        content_type="application/json",
        data={"unidades_educacionais": [str(escola_emefm.uuid)]},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "detail": "As solicitações das unidades selecionadas foram reabertas para lançamento."
    }


@pytest.mark.django_db
def test_reabrir_lancamentos_todos_restringe_ao_lote_mes_e_ano(
    client_autenticado_codae_medicao,
    relatorio_financeiro_emei,
    solicitacao_relatorio_consolidado_grupo_emei,
    solicitacao_escola_ceuemei,
    solicitacao_relatorio_consolidado_grupo_emef,
):
    relatorio_financeiro_emei.mes = solicitacao_relatorio_consolidado_grupo_emei.mes
    relatorio_financeiro_emei.ano = solicitacao_relatorio_consolidado_grupo_emei.ano
    relatorio_financeiro_emei.save()

    grupo = relatorio_financeiro_emei.grupo_unidade_escolar
    grupo.tipos_unidades.add(
        solicitacao_relatorio_consolidado_grupo_emei.escola.tipo_unidade,
        solicitacao_relatorio_consolidado_grupo_emef.escola.tipo_unidade,
    )

    escola_outro_lote = solicitacao_escola_ceuemei.escola
    escola_outro_lote.diretoria_regional = (
        relatorio_financeiro_emei.lote.diretoria_regional
    )
    escola_outro_lote.save()

    escola_outro_periodo = solicitacao_relatorio_consolidado_grupo_emef.escola
    escola_outro_periodo.lote = relatorio_financeiro_emei.lote
    escola_outro_periodo.diretoria_regional = (
        relatorio_financeiro_emei.lote.diretoria_regional
    )
    escola_outro_periodo.save()
    solicitacao_relatorio_consolidado_grupo_emef.mes = "05"
    solicitacao_relatorio_consolidado_grupo_emef.save()

    url = (
        "/medicao-inicial/relatorio-financeiro/reabrir-lancamentos/"
        f"{relatorio_financeiro_emei.uuid}/"
    )
    response = client_autenticado_codae_medicao.put(
        url,
        content_type="application/json",
        data=json.dumps({"unidades_educacionais": []}),
    )

    assert response.status_code == status.HTTP_200_OK
    solicitacao_relatorio_consolidado_grupo_emei.refresh_from_db()
    solicitacao_escola_ceuemei.refresh_from_db()
    solicitacao_relatorio_consolidado_grupo_emef.refresh_from_db()
    assert (
        solicitacao_relatorio_consolidado_grupo_emei.status
        == solicitacao_relatorio_consolidado_grupo_emei.workflow_class.MEDICAO_APROVADA_PELA_DRE
    )
    status_codae = solicitacao_escola_ceuemei.workflow_class.MEDICAO_APROVADA_PELA_CODAE
    assert solicitacao_escola_ceuemei.status == status_codae
    assert solicitacao_relatorio_consolidado_grupo_emef.status == status_codae
