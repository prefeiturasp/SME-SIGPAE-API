import calendar
import datetime
import json
import random
from io import BytesIO
from itertools import product
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
import sass
from django.core.files.uploadedfile import SimpleUploadedFile
from model_bakery import baker
from weasyprint import CSS, HTML

from src.core.models import (
    DiaCalendario,
    Escola,
    GrupoUnidadeEscolar,
    LogAlunosMatriculadosPeriodoEscola,
    PeriodoEscolar,
    TipoTurma,
)
from src.dados_comuns import constants
from src.dados_comuns.behaviors import TempoPasseio
from src.dados_comuns.constants import (
    DIETA_ESPECIAL_TIPO_A,
    DIETA_ESPECIAL_TIPO_B,
    DJANGO_ADMIN_PASSWORD,
    HeadersExcelConsolidado,
    StringsCaminhoModelos,
    StringsParametrizacaoFinanceiraTabela,
)
from src.dados_comuns.fluxo_status import SolicitacaoMedicaoInicialWorkflow
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.dieta_especial.solicitacao_dieta_especial.models import ClassificacaoDieta
from src.medicao_inicial.models import (
    AlimentacaoLancamentoEspecial,
    CategoriaMedicao,
    GrupoMedicao,
    Medicao,
    PermissaoLancamentoEspecial,
    SolicitacaoMedicaoInicial,
    TipoValorParametrizacaoFinanceira,
)
from src.medicao_inicial.services.relatorio_consolidado_cei import (
    insere_tabela_periodos_na_planilha as cei_insere_tabela,
)
from src.medicao_inicial.services.relatorio_consolidado_cemei import (
    insere_tabela_periodos_na_planilha as cemei_insere_tabela,
)
from src.medicao_inicial.services.relatorio_consolidado_cieja_cmct import (
    insere_tabela_periodos_na_planilha as cieja_cmct_insere_tabela,
)
from src.medicao_inicial.services.relatorio_consolidado_emebs import (
    insere_tabela_periodos_na_planilha as emebs_insere_tabela,
)
from src.medicao_inicial.services.relatorio_consolidado_emei_emef import (
    insere_tabela_periodos_na_planilha as emei_emef_insere_tabela,
)
from src.medicao_inicial.services.relatorio_consolidado_recreio_cei import (
    insere_tabela_periodos_na_planilha as recreio_cei_insere_tabela,
)
from src.medicao_inicial.services.relatorio_consolidado_recreio_cemei import (
    insere_tabela_periodos_na_planilha as recreio_cemei_insere_tabela,
)
from src.medicao_inicial.services.relatorio_consolidado_recreio_emei_emef import (
    insere_tabela_periodos_na_planilha as recreio_emei_emef_insere_tabela,
)

MODEL_MEDICAO_RESPONSAVEL = "medicao_inicial.Responsavel"
PROGRAMAS_E_PROOJETOS = "PROGRAMAS E PROJETOS"


@pytest.fixture
def kit_lanche_1():
    return baker.make("KitLanche", nome="KIT 1")


@pytest.fixture
def kit_lanche_2():
    return baker.make("KitLanche", nome="KIT 2")


@pytest.fixture
def grupo_programas_e_projetos():
    return baker.make("GrupoMedicao", nome=GrupoMedicao.PROGRAMAS_E_PROJETOS)


@pytest.fixture
def grupo_etec():
    return baker.make("GrupoMedicao", nome="ETEC")


@pytest.fixture
def grupo_solicitacoes_alimentacao():
    return baker.make("GrupoMedicao", nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO)


@pytest.fixture
def grupo_infantil_integral():
    return baker.make("GrupoMedicao", nome=GrupoMedicao.INFANTIL_INTEGRAL)


@pytest.fixture
def grupo_infantil_manha():
    return baker.make("GrupoMedicao", nome=GrupoMedicao.INFANTIL_MANHA)


@pytest.fixture
def grupo_infantil_tarde():
    return baker.make("GrupoMedicao", nome=GrupoMedicao.INFANTIL_TARDE)


@pytest.fixture
def grupo_recreio_nas_ferias():
    return baker.make("GrupoMedicao", nome=GrupoMedicao.RECREIO_NAS_FERIAS)


@pytest.fixture
def grupo_colaboradores():
    return baker.make("GrupoMedicao", nome="Colaboradores")


@pytest.fixture
def grupo_recreio_nas_ferias_0_a_3_anos_e_11_meses():
    return baker.make("GrupoMedicao", nome=GrupoMedicao.RECREIO_NAS_FERIAS_0_A_3)


@pytest.fixture
def grupo_recreio_nas_ferias_4_a_14_anos():
    return baker.make("GrupoMedicao", nome=GrupoMedicao.RECREIO_NAS_FERIAS_4_A_14)


@pytest.fixture
def motivo_inclusao_continua_programas_projetos():
    return baker.make("MotivoInclusaoContinua", nome="Programas/Projetos Contínuos")


@pytest.fixture
def motivo_inclusao_continua_etec():
    return baker.make("MotivoInclusaoContinua", nome="ETEC")


@pytest.fixture
def tipo_alimentacao_refeicao():
    return baker.make(
        "TipoAlimentacao", nome=constants.TIPOS_ALIMENTACAO.REFEICAO.value
    )


@pytest.fixture
def tipo_alimentacao_lanche():
    return baker.make("TipoAlimentacao", nome=constants.TIPOS_ALIMENTACAO.LANCHE.value)


@pytest.fixture
def tipo_alimentacao_lanche_4h():
    return baker.make(
        "TipoAlimentacao", nome=constants.TIPOS_ALIMENTACAO.LANCHE_4H.value
    )


@pytest.fixture
def tipo_alimentacao_sobremesa():
    return baker.make(
        "TipoAlimentacao", nome=constants.TIPOS_ALIMENTACAO.SOBREMESA.value
    )


@pytest.fixture
def tipo_alimentacao_almoco():
    return baker.make("TipoAlimentacao", nome=constants.TIPOS_ALIMENTACAO.ALMOCO.value)


@pytest.fixture
def tipo_alimentacao_lanche_emergencial():
    return baker.make(
        "TipoAlimentacao", nome=constants.TIPOS_ALIMENTACAO.LANCHE_EMERGENCIAL.value
    )


@pytest.fixture
def classificacao_dieta_tipo_a():
    return baker.make("ClassificacaoDieta", nome=ClassificacaoDieta.TIPO_A)


@pytest.fixture
def classificacao_dieta_tipo_a_enteral():
    return baker.make("ClassificacaoDieta", nome=ClassificacaoDieta.TIPO_A_ENTERAL)


@pytest.fixture
def tipo_unidade_escolar():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEF.value
    )


@pytest.fixture
def tipo_unidade_escolar_ceu_emef():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_EMEF.value
    )


@pytest.fixture
def tipo_unidade_escolar_ceu_emei():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_EMEI.value
    )


@pytest.fixture
def tipo_unidade_escolar_emei():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value
    )


@pytest.fixture
def tipo_unidade_escolar_emefm():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEFM.value
    )


@pytest.fixture
def tipo_unidade_escolar_cieja():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CIEJA.value
    )


@pytest.fixture
def tipo_unidade_escolar_cmct():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CMCT.value
    )


@pytest.fixture
def tipo_unidade_escolar_ceu_gestao():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_GESTAO.value
    )


@pytest.fixture
def tipo_unidade_escolar_cei():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEI.value
    )


@pytest.fixture
def tipo_unidade_escolar_cei_diret():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEI_DIRET.value
    )


@pytest.fixture
def tipo_unidade_escolar_cci():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CCI.value
    )


@pytest.fixture
def tipo_unidade_escolar_cei_ceu():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value
    )


@pytest.fixture
def tipo_unidade_escolar_ceu_cemei():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_CEMEI.value
    )


@pytest.fixture
def tipo_unidade_escolar_cemei():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEMEI.value
    )


@pytest.fixture
def tipo_unidade_escolar_emebs():
    return baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEBS.value
    )


@pytest.fixture
def dia_sobremesa_doce(tipo_unidade_escolar):
    edital = baker.make(
        "Edital",
        numero="Edital de Pregão nº 13/SME/2020",
        uuid="3a9082ae-2b8c-44f6-83af-fcab9452f932",
    )
    return baker.make(
        "DiaSobremesaDoce",
        data=datetime.date(2022, 8, 8),
        tipo_unidade=tipo_unidade_escolar,
        edital=edital,
    )


@pytest.fixture
def client_autenticado_coordenador_codae(client, django_user_model):
    email, password, rf, cpf = (
        "cogestor_1@sme.prefeitura.sp.gov.br",
        DJANGO_ADMIN_PASSWORD,
        "0000001",
        "44426575052",
    )
    user = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional=rf, cpf=cpf
    )
    client.login(username=email, password=password)

    codae = baker.make(
        "Codae", nome="CODAE", uuid="b00b2cf4-286d-45ba-a18b-9ffe4e8d8dfd"
    )

    perfil_coordenador = baker.make(
        "Perfil",
        nome="COORDENADOR_GESTAO_ALIMENTACAO_TERCEIRIZADA",
        ativo=True,
        uuid="41c20c8b-7e57-41ed-9433-ccb92e8afaf1",
    )
    baker.make("Lote", uuid="143c2550-8bf0-46b4-b001-27965cfcd107")
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=user,
        instituicao=codae,
        perfil=perfil_coordenador,
        data_inicial=hoje,
        ativo=True,
    )
    emef = baker.make(
        "TipoUnidadeEscolar",
        iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEF.value,
        uuid="1cc3253b-e297-42b3-8e57-ebfd115a1aba",
    )
    baker.make("Escola", tipo_unidade=emef, uuid="95ad02fb-d746-4e0c-95f4-0181a99bc192")
    baker.make(
        "TipoUnidadeEscolar",
        iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_GESTAO.value,
        uuid="40ee89a7-dc70-4abb-ae21-369c67f2b9e3",
    )
    baker.make(
        "TipoUnidadeEscolar",
        iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CIEJA.value,
        uuid="ac4858ff-1c11-41f3-b539-7a02696d6d1b",
    )
    edital = baker.make(
        "Edital",
        numero="Edital de Pregão nº 75/SME/2022",
        uuid="85d4bdf1-79d3-4f93-87d7-9999ae4cd9c2",
    )
    edital = baker.make(
        "Edital",
        numero="Edital de Pregão nº 36/SME/2022",
        uuid="10b56d45-b82d-4cce-9a14-36bbb082ac4d",
    )
    edital = baker.make(
        "Edital",
        numero="Edital de Pregão nº 18/SME/2023",
        uuid="00f008ea-3410-4547-99e6-4e91e0168af8",
    )
    return client


@pytest.fixture
def escola(tipo_unidade_escolar, diretoria_regional):
    terceirizada = baker.make("Terceirizada")
    lote = baker.make(
        "Lote",
        nome="1",
        terceirizada=terceirizada,
        diretoria_regional=diretoria_regional,
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    return baker.make(
        "Escola",
        nome=constants.NomesParaTesteEscola.EMEF_TESTE.value,
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar,
        codigo_eol="123456",
    )


@pytest.fixture
def log_alunos_regulares(escola, periodo_escolar_manha):
    return baker.make(
        "AlunosMatriculadosPeriodoEscola",
        escola=escola,
        tipo_turma="REGULAR",
        quantidade_alunos=1,
        periodo_escolar=periodo_escolar_manha,
    )


@pytest.fixture
def escola_emefm(diretoria_regional):
    terceirizada = baker.make("Terceirizada")
    lote = baker.make(
        "Lote",
        nome="1",
        terceirizada=terceirizada,
        diretoria_regional=diretoria_regional,
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    tipo_unidade_escolar = baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEFM.value
    )
    return baker.make(
        "Escola",
        nome="EMEFM TESTE",
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar,
        codigo_eol="457692",
    )


@pytest.fixture
def escola_emei():
    terceirizada = baker.make("Terceirizada")
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    lote = baker.make(
        "Lote",
        nome="LOTE 1",
        terceirizada=terceirizada,
        diretoria_regional=diretoria_regional,
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    tipo_unidade_escolar = baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value
    )
    return baker.make(
        "Escola",
        nome=constants.NomesParaTesteEscola.EMEI_TESTE.value,
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar,
        codigo_eol="987654",
    )


@pytest.fixture
def escola_ceu_emei(tipo_unidade_escolar_ceu_emei):
    terceirizada = baker.make("Terceirizada")
    lote = baker.make("Lote", terceirizada=terceirizada)
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    return baker.make(
        "Escola",
        nome="CEU EMEI TESTE",
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar_ceu_emei,
        codigo_eol="876543",
    )


@pytest.fixture
def escola_cei(tipo_unidade_escolar_cei_diret):
    terceirizada = baker.make("Terceirizada")
    lote = baker.make("Lote", terceirizada=terceirizada)
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    return baker.make(
        "Escola",
        nome=constants.NomesParaTesteEscola.CEI_DIRET_TESTE.value,
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar_cei_diret,
        codigo_eol="765432",
    )


@pytest.fixture
def escola_cci():
    terceirizada = baker.make("Terceirizada")
    lote = baker.make("Lote", terceirizada=terceirizada)
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    tipo_unidade_escolar = baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CCI.value
    )
    return baker.make(
        "Escola",
        nome="CCI TESTE",
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar,
        codigo_eol="654321",
    )


@pytest.fixture
def log_aluno_integral_cei(escola_cei, periodo_escolar_integral):
    log = baker.make(
        "LogAlunosMatriculadosPeriodoEscola",
        escola=escola_cei,
        periodo_escolar=periodo_escolar_integral,
        quantidade_alunos=100,
    )
    log.criado_em = datetime.date(2025, 5, 5)
    log.save()
    return log


@pytest.fixture
def log_alunos_matriculados_integral_cei(escola_cei, periodo_escolar_integral):
    return baker.make(
        "AlunosMatriculadosPeriodoEscola",
        escola=escola_cei,
        periodo_escolar=periodo_escolar_integral,
        quantidade_alunos=100,
    )


@pytest.fixture
def escola_cemei():
    terceirizada = baker.make("Terceirizada")
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    lote = baker.make(
        "Lote",
        terceirizada=terceirizada,
        nome="LOTE 2",
        diretoria_regional=diretoria_regional,
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    tipo_unidade_escolar = baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEMEI.value
    )
    return baker.make(
        "Escola",
        nome=constants.NomesParaTesteEscola.CEMEI_TESTE.value,
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar,
        codigo_eol="543210",
    )


@pytest.fixture
def escola_emef():
    return baker.make(
        "Escola",
        tipo_unidade=baker.make("TipoUnidadeEscolar", iniciais="EMEF"),
    )


@pytest.fixture
def escola_ceu_cemei():
    terceirizada = baker.make("Terceirizada")
    lote = baker.make("Lote", terceirizada=terceirizada)
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    tipo_unidade_escolar = baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_CEMEI.value
    )
    return baker.make(
        "Escola",
        nome="CEU CEMEI TESTE",
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar,
        codigo_eol="432105",
    )


@pytest.fixture
def escola_emebs():
    terceirizada = baker.make("Terceirizada")
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    lote = baker.make(
        "Lote", terceirizada=terceirizada, diretoria_regional=diretoria_regional
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    tipo_unidade_escolar = baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEBS.value
    )
    return baker.make(
        "Escola",
        nome="EMEBS TESTE",
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar,
        codigo_eol="000329",
    )


@pytest.fixture
def escola_ceu_gestao():
    terceirizada = baker.make("Terceirizada")
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    lote = baker.make(
        "Lote", terceirizada=terceirizada, diretoria_regional=diretoria_regional
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    tipo_unidade_escolar = baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_GESTAO.value
    )
    return baker.make(
        "Escola",
        nome=constants.NomesParaTesteEscola.CEMEI_TESTE.value,
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar,
    )


@pytest.fixture
def escola_cmct():
    terceirizada = baker.make("Terceirizada")
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    lote = baker.make(
        "Lote", terceirizada=terceirizada, diretoria_regional=diretoria_regional
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    tipo_unidade_escolar = baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CMCT.value
    )
    return baker.make(
        "Escola",
        nome="CMCT TESTE",
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar,
    )


@pytest.fixture
def escola_cieja(tipo_unidade_escolar_cieja):
    terceirizada = baker.make("Terceirizada")
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome=constants.NomesParaTesteDiretoriaRegional.DIRETORIA_REGIONAL_TESTE.value,
    )
    lote = baker.make(
        "Lote", terceirizada=terceirizada, diretoria_regional=diretoria_regional
    )
    tipo_gestao = baker.make("TipoGestao", nome=constants.TIPOS_GESTAO.TERC_TOTAL.value)
    return baker.make(
        "Escola",
        nome="CIEJA TESTE",
        lote=lote,
        diretoria_regional=diretoria_regional,
        tipo_gestao=tipo_gestao,
        tipo_unidade=tipo_unidade_escolar_cieja,
        codigo_eol="111329",
    )


@pytest.fixture
def aluno():
    return baker.make(
        "Aluno",
        nome=constants.StringsInformacoesPessoais.NOME_ALUNO_PADRAO.value,
        codigo_eol="123456",
        data_nascimento="2000-01-01",
        uuid="2d20157a-4e52-4d25-a4c7-9c0e6b67ee18",
    )


@pytest.fixture
def solicitacao_medicao_inicial_cemei(escola_cemei, categoria_medicao):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_integral = baker.make("PeriodoEscolar", nome="INTEGRAL")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=4, ano=2023, escola=escola_cemei
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_integral,
    )
    baker.make(
        "FaixaEtaria", inicio=1, fim=10, uuid="0c914b27-c7cd-4682-a439-a4874745b005"
    )
    faixa_etaria = baker.make(
        "FaixaEtaria", inicio=1, fim=2, uuid="1d125c38-ce75-6974-b25d-a4874745b996"
    )
    baker.make(
        "ValorMedicao",
        dia="01",
        semana="1",
        nome_campo="frequencia",
        medicao=medicao,
        categoria_medicao=categoria_medicao,
        valor="10",
        faixa_etaria=faixa_etaria,
    )
    return solicitacao_medicao


@pytest.fixture
def solicitacao_medicao_inicial_cei(
    escola_cei, categoria_medicao, periodo_escolar_integral, periodo_escolar_manha
):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    baker.make(
        LogAlunosMatriculadosPeriodoEscola,
        escola=escola_cei,
        criado_em="2023-04-01",
        quantidade_alunos=100,
        periodo_escolar=periodo_escolar_manha,
    )
    baker.make(
        LogAlunosMatriculadosPeriodoEscola,
        escola=escola_cei,
        criado_em="2023-04-01",
        quantidade_alunos=100,
        periodo_escolar=periodo_escolar_integral,
    )
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=4,
        ano=2023,
        escola=escola_cei,
        ue_possui_alunos_periodo_parcial=True,
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_escolar_integral,
    )
    baker.make(
        "FaixaEtaria", inicio=1, fim=10, uuid="0c914b27-c7cd-4682-a439-a4874745b005"
    )
    baker.make("Aluno", periodo_escolar=periodo_escolar_manha, escola=escola_cei)
    return solicitacao_medicao


@pytest.fixture
def solicitacao_medicao_inicial_valores_cei(escola_cei, categoria_medicao):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_integral = baker.make("PeriodoEscolar", nome="INTEGRAL")
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=4,
        ano=2023,
        escola=escola_cei,
        ue_possui_alunos_periodo_parcial=True,
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
    )
    medicao_integral = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_integral,
    )
    faixa_etaria = baker.make(
        "FaixaEtaria", inicio=1, fim=10, uuid="0c914b27-c7cd-4682-a439-a4874745b005"
    )
    baker.make("Aluno", periodo_escolar=periodo_manha, escola=escola_cei)
    baker.make(
        "ValorMedicao",
        dia="01",
        semana="1",
        nome_campo="frequencia",
        medicao=medicao_manha,
        categoria_medicao=categoria_medicao,
        valor="10",
        faixa_etaria=faixa_etaria,
    )
    baker.make(
        "ValorMedicao",
        dia="01",
        semana="1",
        nome_campo="frequencia",
        medicao=medicao_integral,
        categoria_medicao=categoria_medicao,
        valor="05",
        faixa_etaria=faixa_etaria,
    )
    return solicitacao_medicao


@pytest.fixture
def make_solicitacao_medicao_inicial(escola):
    def handle(mes: int, ano: int, status: str | None = None):
        tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
        solicitacao_medicao = baker.make(
            "SolicitacaoMedicaoInicial",
            mes=mes,
            ano=ano,
            escola=escola,
            rastro_lote=escola.lote,
            status=status,
        )
        solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
        return solicitacao_medicao

    return handle


@pytest.fixture
def solicitacao_medicao_inicial_sem_valores(escola):
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        uuid="0c914b27-c7cd-4682-a439-a4874745b005",
        mes=12,
        ano=2022,
        escola=escola,
        rastro_lote=escola.lote,
        historico=json.dumps([]),
    )
    baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
    )
    return solicitacao_medicao


@pytest.fixture
def solicitacao_medicao_inicial(escola, categoria_medicao, aluno):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    historico = {
        "usuario": {
            "uuid": "a7f20675-50e1-46d2-a207-28543b93e19d",
            "nome": "usuario teste",
            "username": "12312312344",
            "email": "email@teste.com",
        },
        "criado_em": datetime.date.today().strftime("%Y-%m-%d %H:%M:%S"),
        "acao": "MEDICAO_CORRECAO_SOLICITADA",
        "alteracoes": [
            {
                "periodo_escolar": periodo_manha.nome,
                "tabelas_lancamentos": [
                    {
                        "categoria_medicao": CategoriaMedicao.ALIMENTACAO,
                        "semanas": [{"semana": "1", "dias": ["01"]}],
                    }
                ],
            },
        ],
    }
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        uuid="bed4d779-2d57-4c5f-bf9c-9b93ddac54d9",
        mes=12,
        ano=2022,
        escola=escola,
        rastro_lote=escola.lote,
        historico=json.dumps([historico]),
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
    )
    baker.make(
        "AlunoPeriodoParcial",
        solicitacao_medicao_inicial=solicitacao_medicao,
        aluno=aluno,
        data=datetime.date(2022, 12, 1),
    )
    baker.make(
        "ValorMedicao",
        dia="01",
        semana="1",
        nome_campo="lanche",
        medicao=medicao,
        categoria_medicao=categoria_medicao,
        valor="10",
    )
    return solicitacao_medicao


@pytest.fixture
def solicitacao_medicao_inicial_medicao_enviada_pela_ue(solicitacao_medicao_inicial):
    for medicao in solicitacao_medicao_inicial.medicoes.all():
        medicao.status = (
            solicitacao_medicao_inicial.workflow_class.MEDICAO_APROVADA_PELA_DRE
        )
        medicao.save()
    solicitacao_medicao_inicial.status = (
        solicitacao_medicao_inicial.workflow_class.MEDICAO_ENVIADA_PELA_UE
    )
    solicitacao_medicao_inicial.save()
    return solicitacao_medicao_inicial


@pytest.fixture
def solicitacao_medicao_inicial_medicao_correcao_solicitada(
    solicitacao_medicao_inicial,
):
    solicitacao_medicao_inicial.status = (
        solicitacao_medicao_inicial.workflow_class.MEDICAO_CORRECAO_SOLICITADA
    )
    solicitacao_medicao_inicial.save()
    return solicitacao_medicao_inicial


@pytest.fixture
def solicitacao_medicao_inicial_medicao_correcao_solicitada_codae(
    solicitacao_medicao_inicial,
):
    solicitacao_medicao_inicial.status = (
        solicitacao_medicao_inicial.workflow_class.MEDICAO_CORRECAO_SOLICITADA_CODAE
    )
    solicitacao_medicao_inicial.save()
    return solicitacao_medicao_inicial


@pytest.fixture
def solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok(
    solicitacao_medicao_inicial,
):
    for medicao in solicitacao_medicao_inicial.medicoes.all():
        medicao.status = (
            solicitacao_medicao_inicial.workflow_class.MEDICAO_APROVADA_PELA_CODAE
        )
        medicao.save()
    solicitacao_medicao_inicial.status = (
        solicitacao_medicao_inicial.workflow_class.MEDICAO_APROVADA_PELA_DRE
    )
    solicitacao_medicao_inicial.save()
    return solicitacao_medicao_inicial


@pytest.fixture
def solicitacao_medicao_inicial_lanche_emergencial_extraordinario(
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok,
):
    GrupoMedicao.objects.get_or_create(
        nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO_EXTRAORDINARIAS,
        defaults={"ativo": True},
    )
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.lanche_emergencial_extraordinario = (
        True
    )
    solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok.save(
        update_fields=["lanche_emergencial_extraordinario"]
    )
    return solicitacao_medicao_inicial_medicao_aprovada_pela_dre_ok


@pytest.fixture
def solicitacao_medicao_inicial_medicao_aprovada_pela_dre_nok(
    solicitacao_medicao_inicial,
):
    solicitacao_medicao_inicial.status = (
        solicitacao_medicao_inicial.workflow_class.MEDICAO_APROVADA_PELA_DRE
    )
    solicitacao_medicao_inicial.save()
    return solicitacao_medicao_inicial


@pytest.fixture
def solicitacao_medicao_inicial_medicao_enviada_pela_ue_nok(
    solicitacao_medicao_inicial,
):
    for medicao in solicitacao_medicao_inicial.medicoes.all():
        medicao.status = (
            solicitacao_medicao_inicial.workflow_class.MEDICAO_APROVADA_PELA_CODAE
        )
        medicao.save()
    solicitacao_medicao_inicial.status = (
        solicitacao_medicao_inicial.workflow_class.MEDICAO_ENVIADA_PELA_UE
    )
    solicitacao_medicao_inicial.save()
    return solicitacao_medicao_inicial


@pytest.fixture
def solicitacao_medicao_inicial_medicao_enviada_pela_ue_nok__2(
    solicitacao_medicao_inicial,
):
    for medicao in solicitacao_medicao_inicial.medicoes.all():
        medicao.status = (
            solicitacao_medicao_inicial.workflow_class.MEDICAO_APROVADA_PELA_DRE
        )
        medicao.save()
    status = (
        solicitacao_medicao_inicial.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
    )
    solicitacao_medicao_inicial.status = status
    solicitacao_medicao_inicial.save()
    return solicitacao_medicao_inicial


@pytest.fixture
def categoria_dieta_a():
    return baker.make("CategoriaMedicao", nome=DIETA_ESPECIAL_TIPO_A)


@pytest.fixture
def categoria_dieta_b():
    return baker.make("CategoriaMedicao", nome=DIETA_ESPECIAL_TIPO_B)


@pytest.fixture
def solicitacao_medicao_inicial_varios_valores(escola, categoria_medicao):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    periodo_tarde = baker.make("PeriodoEscolar", nome="TARDE")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=12, ano=2022, escola=escola
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
    )
    medicao_programas_projetos = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_tarde,
    )
    categoria_dieta_a = baker.make(
        "CategoriaMedicao",
        nome=CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
    )
    categoria_dieta_b = baker.make("CategoriaMedicao", nome=DIETA_ESPECIAL_TIPO_B)
    for dia in ["01", "02", "03", "04", "05"]:
        for campo in ["lanche", "refeicao", "lanche_emergencial", "sobremesa"]:
            for categoria in [categoria_medicao, categoria_dieta_a, categoria_dieta_b]:
                for medicao_ in [medicao, medicao_programas_projetos]:
                    baker.make(
                        "ValorMedicao",
                        dia=dia,
                        nome_campo=campo,
                        medicao=medicao_,
                        categoria_medicao=categoria,
                        valor="10",
                    )
    return solicitacao_medicao


def _cria_valores_medicao_emebs(medicoes, categorias, tipos_turmas, dias, campos):
    for dia, tipo_turma, campo, categoria, medicao_ in product(
        dias, tipos_turmas, campos, categorias, medicoes
    ):
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo=campo,
            medicao=medicao_,
            categoria_medicao=categoria,
            valor=(
                "10" if campo != "observacoes" else f"observação {tipo_turma} dia {dia}"
            ),
            infantil_ou_fundamental=tipo_turma,
        )


@pytest.fixture
def solicitacao_medicao_inicial_varios_valores_emebs(escola_emebs, categoria_medicao):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    periodo_tarde = baker.make("PeriodoEscolar", nome="TARDE")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=12,
        ano=2023,
        escola=escola_emebs,
        uuid="da921e20-50f9-41ae-b2dc-4311d47029e8",
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
    )
    medicao_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_tarde,
    )
    categoria_dieta_a = baker.make(
        "CategoriaMedicao",
        nome=CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
    )
    categoria_dieta_b = baker.make("CategoriaMedicao", nome=DIETA_ESPECIAL_TIPO_B)
    tipos_turmas = ["INFANTIL", "FUNDAMENTAL"]

    for dia in range(1, 15):
        baker.make(
            "DiaCalendario",
            escola=escola_emebs,
            data=f"2023-12-{dia:02d}",
            dia_letivo=True,
        )

    _cria_valores_medicao_emebs(
        medicoes=[medicao_manha, medicao_tarde],
        categorias=[categoria_medicao, categoria_dieta_a, categoria_dieta_b],
        tipos_turmas=tipos_turmas,
        dias=["01", "02", "03", "04", "05"],
        campos=["lanche", "refeicao", "sobremesa", "observacoes"],
    )
    return solicitacao_medicao


@pytest.fixture
def solicitacao_medicao_inicial_varios_valores_ceu_gestao(
    escola_ceu_gestao,
    categoria_medicao,
    tipo_alimentacao_refeicao,
    tipo_alimentacao_lanche,
):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    periodo_tarde = baker.make("PeriodoEscolar", nome="TARDE")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=12,
        ano=2023,
        escola=escola_ceu_gestao,
        uuid="416a47af-6022-4866-989f-9707b2213bfc",
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
    )
    categoria_dieta_a = baker.make("CategoriaMedicao", nome=DIETA_ESPECIAL_TIPO_A)
    categoria_dieta_b = baker.make("CategoriaMedicao", nome=DIETA_ESPECIAL_TIPO_B)
    for dia in ["05"]:
        for campo in [
            "numero_de_alunos",
            "frequencia",
            "lanche",
            "refeicao",
            "repeticao_refeicao",
            "sobremesa",
        ]:
            for categoria in [categoria_medicao, categoria_dieta_a, categoria_dieta_b]:
                for medicao_ in [medicao_manha]:
                    baker.make(
                        "ValorMedicao",
                        dia=dia,
                        nome_campo=campo,
                        medicao=medicao_,
                        categoria_medicao=categoria,
                        valor="10",
                    )
    grupo_inclusao_normal = baker.make(
        "GrupoInclusaoAlimentacaoNormal",
        status="CODAE_AUTORIZADO",
        rastro_escola=escola_ceu_gestao,
        escola=escola_ceu_gestao,
    )

    baker.make(
        "InclusaoAlimentacaoNormal",
        grupo_inclusao=grupo_inclusao_normal,
        data=datetime.date(2023, 12, 5),
    )

    qp_manha = baker.make(
        "QuantidadePorPeriodo",
        grupo_inclusao_normal=grupo_inclusao_normal,
        numero_alunos=15,
        periodo_escolar=periodo_manha,
    )
    qp_manha.tipos_alimentacao.add(tipo_alimentacao_refeicao, tipo_alimentacao_lanche)
    qp_manha.save()

    qp_tarde = baker.make(
        "QuantidadePorPeriodo",
        grupo_inclusao_normal=grupo_inclusao_normal,
        numero_alunos=10,
        periodo_escolar=periodo_tarde,
    )
    qp_tarde.tipos_alimentacao.add(tipo_alimentacao_lanche)
    qp_tarde.save()

    return solicitacao_medicao


@pytest.fixture
def solicitacao_medicao_inicial_varios_valores_escola_cei(
    escola_cei, categoria_medicao
):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_integral = baker.make("PeriodoEscolar", nome="INTEGRAL")
    periodo_parcial = baker.make("PeriodoEscolar", nome="PARCIAL")
    periodo_tarde = baker.make("PeriodoEscolar", nome="TARDE")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=12, ano=2022, escola=escola_cei
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao_integral = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_integral,
    )
    medicao_parcial = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_parcial,
    )
    medicao_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_tarde,
    )
    categoria_dieta_a = baker.make(
        "CategoriaMedicao",
        nome=CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
    )
    for dia in ["01", "02", "03", "04"]:
        for categoria in [categoria_medicao, categoria_dieta_a]:
            valores = ["5", "9", "13"]
            for index, medicao_ in enumerate(
                [medicao_integral, medicao_parcial, medicao_tarde]
            ):
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo="frequencia",
                    medicao=medicao_,
                    categoria_medicao=categoria,
                    valor=valores[index],
                )
    return solicitacao_medicao


def medicao_infantil_manha(solicitacao_medicao, categoria_medicao):
    periodo_infantil_manha = baker.make(
        "PeriodoEscolar", nome=GrupoMedicao.INFANTIL_MANHA
    )
    medicao_infantil_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_infantil_manha,
    )
    categoria_dieta_a = baker.make(
        "CategoriaMedicao",
        nome=CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
    )
    for dia in ["01", "02"]:
        for campo in ["lanche", "refeicao", "lanche_emergencial", "sobremesa"]:
            for categoria in [categoria_medicao, categoria_dieta_a]:
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo=campo,
                    medicao=medicao_infantil_manha,
                    categoria_medicao=categoria,
                    valor="10",
                )


@pytest.fixture
def solicitacao_medicao_inicial_varios_valores_escola_cemei(
    escola_cemei, categoria_medicao
):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_integral = baker.make("PeriodoEscolar", nome="INTEGRAL")
    periodo_parcial = baker.make("PeriodoEscolar", nome="PARCIAL")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=12, ano=2022, escola=escola_cemei
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao_integral = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_integral,
    )
    medicao_parcial = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_parcial,
    )
    categoria_dieta_a = baker.make(
        "CategoriaMedicao",
        nome=CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
    )
    for dia in ["01", "02", "03"]:
        for categoria in [categoria_medicao, categoria_dieta_a]:
            valores = ["10", "20"]
            for index, medicao_ in enumerate([medicao_integral, medicao_parcial]):
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo="frequencia",
                    medicao=medicao_,
                    categoria_medicao=categoria,
                    valor=valores[index],
                )
    medicao_infantil_manha(solicitacao_medicao, categoria_medicao)
    return solicitacao_medicao


@pytest.fixture
def solicitacao_medicao_inicial_com_valores_repeticao(escola, categoria_medicao):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    periodo_tarde = baker.make("PeriodoEscolar", nome="TARDE")
    periodo_integral = baker.make("PeriodoEscolar", nome="INTEGRAL")
    periodo_noite = baker.make("PeriodoEscolar", nome="NOITE")
    grupo_solicitacoes_alimentacao = baker.make(
        "GrupoMedicao", nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO
    )
    grupo_programas_e_projetos = baker.make(
        "GrupoMedicao", nome=GrupoMedicao.PROGRAMAS_E_PROJETOS
    )
    grupo_etec = baker.make("GrupoMedicao", nome="ETEC")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=4, ano=2023, escola=escola
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
    )
    medicao_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_tarde,
    )
    medicao_integral = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_integral,
    )
    medicao_noite = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_noite,
    )
    medicao_solicitacoes_alimentacao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        grupo=grupo_solicitacoes_alimentacao,
    )
    medicao_programas_e_projetos = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        grupo=grupo_programas_e_projetos,
    )
    medicao_etec = baker.make(
        "Medicao", solicitacao_medicao_inicial=solicitacao_medicao, grupo=grupo_etec
    )
    for dia in ["10", "11"]:
        campos = [
            "lanche",
            "refeicao",
            "lanche_emergencial",
            "sobremesa",
            "repeticao_refeicao",
            "kit_lanche",
            "repeticao_sobremesa",
        ]
        for campo in campos:
            for medicao_ in [
                medicao_manha,
                medicao_tarde,
                medicao_integral,
                medicao_noite,
                medicao_solicitacoes_alimentacao,
                medicao_programas_e_projetos,
                medicao_etec,
            ]:
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo=campo,
                    medicao=medicao_,
                    categoria_medicao=categoria_medicao,
                    valor="25",
                )
    return solicitacao_medicao


@pytest.fixture
def solicitacao_medicao_inicial_dietas(
    escola, categoria_medicao_dieta_a, categoria_medicao_dieta_b
):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    periodo_tarde = baker.make("PeriodoEscolar", nome="TARDE")
    periodo_integral = baker.make("PeriodoEscolar", nome="INTEGRAL")
    periodo_noite = baker.make("PeriodoEscolar", nome="NOITE")
    grupo_programas_e_projetos = baker.make(
        "GrupoMedicao", nome=GrupoMedicao.PROGRAMAS_E_PROJETOS
    )
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=4, ano=2023, escola=escola
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
    )
    medicao_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_tarde,
    )
    medicao_integral = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_integral,
    )
    medicao_noite = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_noite,
    )
    medicao_programas_e_projetos = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        grupo=grupo_programas_e_projetos,
    )
    for categoria in [categoria_medicao_dieta_a, categoria_medicao_dieta_b]:
        campos = [
            "lanche",
            "lanche_4h",
        ]
        if ClassificacaoDieta.TIPO_A.upper() in categoria.nome:
            campos.append("refeicao")
        for dia in ["10", "11"]:
            for campo in campos:
                for medicao_ in [
                    medicao_tarde,
                    medicao_integral,
                    medicao_noite,
                    medicao_programas_e_projetos,
                ]:
                    baker.make(
                        "ValorMedicao",
                        dia=dia,
                        nome_campo=campo,
                        medicao=medicao_,
                        categoria_medicao=categoria,
                        valor="10",
                    )
        baker.make(
            "ValorMedicao",
            dia="10",
            nome_campo="lanche",
            medicao=medicao_manha,
            categoria_medicao=categoria_medicao_dieta_a,
            valor="0",
        )
    return solicitacao_medicao


@pytest.fixture
def medicao_solicitacoes_alimentacao(escola):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    categoria = baker.make(
        "CategoriaMedicao", nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO
    )
    grupo = baker.make("GrupoMedicao", nome=GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO)
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=6, ano=2023, escola=escola
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao_solicitacoes_alimentacao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=None,
        grupo=grupo,
    )
    for dia in ["01", "02", "03", "04", "05"]:
        for campo in [
            "lanche",
            "refeicao",
            "lanche_emergencial",
            "sobremesa",
            "kit_lanche",
        ]:
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=medicao_solicitacoes_alimentacao,
                categoria_medicao=categoria,
                valor="10",
            )
    return medicao_solicitacoes_alimentacao


@pytest.fixture
def medicao_solicitacoes_alimentacao_cei(escola):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    categoria = baker.make("CategoriaMedicao", nome=CategoriaMedicao.ALIMENTACAO)
    periodo_escolar = baker.make("PeriodoEscolar", nome="INTEGRAL")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=11, ano=2023, escola=escola
    )
    faixa_etaria = baker.make("FaixaEtaria", inicio=1, fim=3)
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao_solicitacoes_alimentacao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_escolar,
        grupo=None,
    )
    for dia in ["01", "02", "03", "04", "05"]:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo="frequencia",
            medicao=medicao_solicitacoes_alimentacao,
            categoria_medicao=categoria,
            valor="10",
            faixa_etaria=faixa_etaria,
        )
    return medicao_solicitacoes_alimentacao


@pytest.fixture
def periodo_escolar_manha():
    return baker.make("PeriodoEscolar", nome="MANHA")


@pytest.fixture
def periodo_escolar_tarde():
    return baker.make("PeriodoEscolar", nome="TARDE")


@pytest.fixture
def periodo_escolar_noite():
    return baker.make("PeriodoEscolar", nome="NOITE")


@pytest.fixture
def periodo_escolar_integral():
    return baker.make("PeriodoEscolar", nome="INTEGRAL")


@pytest.fixture
def periodo_escolar_parcial():
    return baker.make("PeriodoEscolar", nome="PARCIAL")


@pytest.fixture
def categoria_alimentacoes():
    return baker.make("Cate")


@pytest.fixture
def escola_com_logs_para_medicao(
    periodo_escolar_manha,
    periodo_escolar_tarde,
    periodo_escolar_noite,
    escola,
    classificacao_dieta_tipo_a,
    classificacao_dieta_tipo_a_enteral,
    tipo_alimentacao_refeicao,
    tipo_alimentacao_lanche,
    grupo_programas_e_projetos,
    motivo_inclusao_continua_programas_projetos,
    motivo_inclusao_continua_etec,
    kit_lanche_1,
    kit_lanche_2,
):
    grupo_inclusao_normal = baker.make(
        "GrupoInclusaoAlimentacaoNormal",
        status="CODAE_AUTORIZADO",
        rastro_escola=escola,
        escola=escola,
    )

    baker.make(
        "InclusaoAlimentacaoNormal",
        grupo_inclusao=grupo_inclusao_normal,
        data=datetime.date(2023, 9, 3),
    )

    qp = baker.make(
        "QuantidadePorPeriodo",
        grupo_inclusao_normal=grupo_inclusao_normal,
        numero_alunos=100,
        periodo_escolar=periodo_escolar_manha,
    )
    qp.tipos_alimentacao.add(tipo_alimentacao_refeicao)
    qp.save()

    inclusao_continua_programas_projetos = baker.make(
        "InclusaoAlimentacaoContinua",
        escola=escola,
        rastro_escola=escola,
        data_inicial=datetime.date(2023, 9, 1),
        data_final=datetime.date(2023, 9, 30),
        motivo=motivo_inclusao_continua_programas_projetos,
        status="CODAE_AUTORIZADO",
    )

    inclusao_continua_etec = baker.make(
        "InclusaoAlimentacaoContinua",
        escola=escola,
        rastro_escola=escola,
        data_inicial=datetime.date(2023, 8, 15),
        data_final=datetime.date(2023, 9, 15),
        motivo=motivo_inclusao_continua_etec,
        status="CODAE_AUTORIZADO",
    )

    solicitacao_kit_lanche = baker.make(
        "SolicitacaoKitLanche",
        data=datetime.date(2023, 9, 12),
        tempo_passeio=TempoPasseio.OITO_OU_MAIS,
    )
    solicitacao_kit_lanche.kits.add(kit_lanche_1)
    solicitacao_kit_lanche.kits.add(kit_lanche_2)
    solicitacao_kit_lanche.save()

    baker.make(
        "SolicitacaoKitLancheAvulsa",
        solicitacao_kit_lanche=solicitacao_kit_lanche,
        status="CODAE_AUTORIZADO",
        escola=escola,
        quantidade_alunos=100,
    )

    solicitacao_unificada = baker.make(
        "SolicitacaoKitLancheUnificada",
        status="CODAE_AUTORIZADO",
        solicitacao_kit_lanche=solicitacao_kit_lanche,
        diretoria_regional=escola.lote.diretoria_regional,
        lista_kit_lanche_igual=False,
    )
    eq = baker.make(
        "EscolaQuantidade",
        solicitacao_unificada=solicitacao_unificada,
        escola=escola,
        quantidade_alunos=100,
    )
    eq.kits.add(kit_lanche_1)
    eq.kits.add(kit_lanche_2)
    eq.save()

    for periodo in [
        periodo_escolar_manha,
        periodo_escolar_tarde,
        periodo_escolar_noite,
    ]:
        qp = baker.make(
            "QuantidadePorPeriodo",
            inclusao_alimentacao_continua=inclusao_continua_programas_projetos,
            periodo_escolar=periodo,
            numero_alunos=10,
            dias_semana=[0, 1, 2, 3, 4, 5, 6],
        )
        qp.tipos_alimentacao.add(tipo_alimentacao_refeicao)
        qp.tipos_alimentacao.add(tipo_alimentacao_lanche)
        qp.save()

        qp = baker.make(
            "QuantidadePorPeriodo",
            inclusao_alimentacao_continua=inclusao_continua_etec,
            periodo_escolar=periodo,
            numero_alunos=10,
            dias_semana=[0, 1, 2, 3, 4, 5, 6],
        )
        qp.tipos_alimentacao.add(tipo_alimentacao_refeicao)
        qp.tipos_alimentacao.add(tipo_alimentacao_lanche)
        qp.save()

        baker.make(
            "AlunosMatriculadosPeriodoEscola",
            escola=escola,
            periodo_escolar=periodo,
            quantidade_alunos=100,
        )

        vinculo_alimentacao = baker.make(
            "VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar",
            tipo_unidade_escolar=escola.tipo_unidade,
            periodo_escolar=periodo,
        )
        vinculo_alimentacao.tipos_alimentacao.add(tipo_alimentacao_refeicao)
        vinculo_alimentacao.tipos_alimentacao.add(tipo_alimentacao_lanche)
        vinculo_alimentacao.save()

        baker.make("Aluno", escola=escola, periodo_escolar=periodo)

        for dia in range(1, 31):
            data = datetime.date(2023, 9, dia)
            log = baker.make(
                "LogAlunosMatriculadosPeriodoEscola",
                escola=escola,
                periodo_escolar=periodo,
                quantidade_alunos=100,
            )
            log.criado_em = data
            log.save()

            if periodo == periodo_escolar_manha:
                for classificacao in [
                    classificacao_dieta_tipo_a,
                    classificacao_dieta_tipo_a_enteral,
                ]:
                    baker.make(
                        "LogQuantidadeDietasAutorizadas",
                        data=datetime.date(2023, 9, dia),
                        escola=escola,
                        periodo_escolar=periodo,
                        classificacao=classificacao,
                        quantidade=10,
                    )
    return escola


@pytest.fixture
def solicitacao_medicao_inicial_teste_salvar_logs(
    escola_com_logs_para_medicao,
    tipo_contagem_alimentacao,
    periodo_escolar_manha,
    periodo_escolar_tarde,
    periodo_escolar_noite,
    categoria_medicao,
    categoria_medicao_dieta_a,
    grupo_programas_e_projetos,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    grupo_etec,
    grupo_solicitacoes_alimentacao,
    categoria_medicao_solicitacoes_alimentacao,
):
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        uuid="bed4d779-2d57-4c5f-bf9c-9b93ddac54d9",
        mes="09",
        ano=2023,
        escola=escola_com_logs_para_medicao,
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem_alimentacao])

    baker.make(
        "LogAlunosMatriculadosPeriodoEscola",
        escola=escola_com_logs_para_medicao,
        criado_em=datetime.date(2023, 9, 1),
        periodo_escolar=periodo_escolar_manha,
        quantidade_alunos=10,
    )

    baker.make(
        "LogAlunosMatriculadosPeriodoEscola",
        escola=escola_com_logs_para_medicao,
        criado_em=datetime.date(2023, 9, 1),
        periodo_escolar=periodo_escolar_tarde,
        quantidade_alunos=10,
    )

    baker.make(
        "LogAlunosMatriculadosPeriodoEscola",
        escola=escola_com_logs_para_medicao,
        criado_em=datetime.date(2023, 9, 1),
        periodo_escolar=periodo_escolar_noite,
        quantidade_alunos=10,
    )

    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_escolar_manha,
    )
    baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_escolar_tarde,
    )
    baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_escolar_noite,
    )
    medicao_programas_projetos = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        grupo=grupo_programas_e_projetos,
    )
    medicao_etec = baker.make(
        "Medicao", solicitacao_medicao_inicial=solicitacao_medicao, grupo=grupo_etec
    )
    baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        grupo=grupo_solicitacoes_alimentacao,
    )
    for dia in range(1, 31):
        baker.make(
            "DiaCalendario",
            escola=escola_com_logs_para_medicao,
            data=f"2023-09-{dia:02d}",
            dia_letivo=False,
        )

    for medicao_ in [medicao_manha, medicao_programas_projetos, medicao_etec]:
        for dia in range(1, 31):
            for nome_campo in [
                "numero_de_alunos",
                "frequencia",
                "lanche",
                "lanche_4h",
                "refeicao",
                "repeticao_refeicao",
                "sobremesa",
                "repeticao_sobremesa",
            ]:
                baker.make(
                    "ValorMedicao",
                    medicao=medicao_,
                    nome_campo=nome_campo,
                    dia=f"{dia:02d}",
                    categoria_medicao=categoria_medicao,
                    valor="10",
                )
    for nome_campo in [
        "frequencia",
        "lanche",
        "lanche_4h",
        "refeicao",
    ]:
        for categoria_medicao in [
            categoria_medicao_dieta_a,
            categoria_medicao_dieta_a_enteral_aminoacidos,
        ]:
            baker.make(
                "ValorMedicao",
                nome_campo=nome_campo,
                medicao=medicao_manha,
                dia="03",
                categoria_medicao=categoria_medicao,
                valor="10",
            )

    return solicitacao_medicao


@pytest.fixture
def faixas_etarias_ativas():
    faixas = [
        (0, 1),
        (1, 4),
        (4, 6),
        (6, 8),
        (8, 12),
        (12, 24),
        (24, 48),
        (48, 72),
    ]
    return [
        baker.make("FaixaEtaria", inicio=inicio, fim=fim, ativo=True)
        for (inicio, fim) in faixas
    ]


@pytest.fixture
def solicitacao_medicao_inicial_teste_salvar_logs_cei(
    escola_cei,
    tipo_contagem_alimentacao,
    faixas_etarias_ativas,
    classificacao_dieta_tipo_a,
    classificacao_dieta_tipo_a_enteral,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_a_enteral_aminoacidos,
):
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        uuid="7f7c79ec-bb92-11ee-ad73-5f84fbd2a2f0",
        mes="10",
        ano=2023,
        escola=escola_cei,
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem_alimentacao])
    solicitacao_medicao.ue_possui_alunos_periodo_parcial = True
    solicitacao_medicao.save()

    periodo_integral = baker.make("PeriodoEscolar", nome="INTEGRAL")
    periodo_parcial = baker.make("PeriodoEscolar", nome="PARCIAL")
    periodo_tarde = baker.make("PeriodoEscolar", nome="TARDE")

    baker.make("Aluno", serie="1", escola=escola_cei, periodo_escolar=periodo_integral)
    baker.make("Aluno", serie="2", escola=escola_cei, periodo_escolar=periodo_tarde)

    for periodo in [periodo_integral, periodo_parcial, periodo_tarde]:
        if periodo != periodo_parcial:
            baker.make(
                "AlunosMatriculadosPeriodoEscola",
                periodo_escolar=periodo,
                quantidade_alunos=100,
                escola=escola_cei,
                tipo_turma="REGULAR",
            )
            log = baker.make(
                "LogAlunosMatriculadosPeriodoEscola",
                periodo_escolar=periodo,
                quantidade_alunos=100,
                escola=escola_cei,
                tipo_turma="REGULAR",
            )
            log.criado_em = datetime.date(2023, 10, 1)
            log.save()
        for dia in range(1, 32):
            baker.make(
                "LogAlunosMatriculadosFaixaEtariaDia",
                escola=escola_cei,
                periodo_escolar=periodo,
                faixa_etaria=faixas_etarias_ativas[2],
                quantidade=10,
                data=datetime.date(2023, 10, dia),
            )

            for classificacao in [
                classificacao_dieta_tipo_a,
                classificacao_dieta_tipo_a_enteral,
            ]:
                baker.make(
                    "LogQuantidadeDietasAutorizadasCEI",
                    escola=escola_cei,
                    periodo_escolar=periodo,
                    faixa_etaria=faixas_etarias_ativas[2],
                    quantidade=2,
                    data=datetime.date(2023, 10, dia),
                    classificacao=classificacao,
                )
                baker.make(
                    "LogQuantidadeDietasAutorizadasCEI",
                    escola=escola_cei,
                    periodo_escolar=periodo,
                    faixa_etaria=faixas_etarias_ativas[4],
                    quantidade=2,
                    data=datetime.date(2023, 10, dia),
                    classificacao=classificacao,
                )
    return solicitacao_medicao


@pytest.fixture
def solicitacao_medicao_inicial_com_grupo(escola, categoria_medicao_dieta_a):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    grupo = baker.make("GrupoMedicao", nome=GrupoMedicao.PROGRAMAS_E_PROJETOS)
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        uuid="bed4d779-2d57-4c5f-bf9c-9b93ddac54d9",
        mes=12,
        ano=2022,
        escola=escola,
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
        grupo=grupo,
    )
    baker.make(
        "ValorMedicao",
        categoria_medicao=categoria_medicao_dieta_a,
        medicao=medicao,
        nome_campo="frequencia",
        valor="10",
    )
    return solicitacao_medicao


@pytest.fixture
def solicitacoes_medicao_inicial(escola):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    escola_2 = baker.make("Escola")
    s1 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=6,
        ano=2022,
        escola=escola,
        status="MEDICAO_ENVIADA_PELA_UE",
    )
    s1.tipos_contagem_alimentacao.set([tipo_contagem])

    s2 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=1,
        ano=2023,
        escola=escola,
        status="MEDICAO_ENVIADA_PELA_UE",
    )
    s2.tipos_contagem_alimentacao.set([tipo_contagem])

    s3 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=2,
        ano=2023,
        escola=escola,
        status="MEDICAO_CORRECAO_SOLICITADA",
    )
    s3.tipos_contagem_alimentacao.set([tipo_contagem])

    s4 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=2,
        ano=2023,
        escola=escola_2,
        status="MEDICAO_CORRECAO_SOLICITADA",
    )
    s4.tipos_contagem_alimentacao.set([tipo_contagem])

    s5 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=3,
        ano=2023,
        escola=escola,
        status="MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE",
    )
    s5.tipos_contagem_alimentacao.set([tipo_contagem])

    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s1.uuid,
        status_evento=55,  # MEDICAO_ENVIADA_PELA_UE
        solicitacao_tipo=16,
    )  # MEDICAO_INICIAL
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s2.uuid,
        status_evento=55,  # MEDICAO_ENVIADA_PELA_UE
        solicitacao_tipo=16,
    )  # MEDICAO_INICIAL
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s3.uuid,
        status_evento=64,  # MEDICAO_CORRECAO_SOLICITADA
        solicitacao_tipo=16,
    )  # MEDICAO_INICIAL
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s4.uuid,
        status_evento=64,  # MEDICAO_CORRECAO_SOLICITADA
        solicitacao_tipo=16,
    )  # MEDICAO_INICIAL
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s5.uuid,
        status_evento=54,  # MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
        solicitacao_tipo=16,
    )  # MEDICAO_INICIAL


@pytest.fixture
def solicitacoes_medicao_inicial_codae(escola):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    s1 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=4,
        ano=2022,
        escola=escola,
        status="MEDICAO_APROVADA_PELA_DRE",
    )
    s1.tipos_contagem_alimentacao.set([tipo_contagem])

    s2 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=7,
        ano=2023,
        escola=escola,
        status="MEDICAO_APROVADA_PELA_DRE",
    )
    s2.tipos_contagem_alimentacao.set([tipo_contagem])

    s3 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=2,
        ano=2023,
        escola=escola,
        status="MEDICAO_CORRECAO_SOLICITADA_CODAE",
    )
    s3.tipos_contagem_alimentacao.set([tipo_contagem])

    s4 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=12,
        ano=2023,
        escola=escola,
        status="MEDICAO_CORRIGIDA_PARA_CODAE",
    )
    s4.tipos_contagem_alimentacao.set([tipo_contagem])

    s5 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=3,
        ano=2023,
        escola=escola,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    s5.tipos_contagem_alimentacao.set([tipo_contagem])

    s6 = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=2,
        ano=2024,
        escola=escola,
        status="MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE",
    )
    s6.tipos_contagem_alimentacao.set([tipo_contagem])

    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s1.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_DRE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s2.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_DRE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s3.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_CORRECAO_SOLICITADA_CODAE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s4.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_CORRIGIDA_PARA_CODAE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s5.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_CODAE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=s6.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
    )


@pytest.fixture
def solicitacao_medicao_inicial_sem_arquivo(escola):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas COloridas")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        uuid="fb6d1870-a397-4e87-8218-13d316a0ffea",
        mes=6,
        ano=2022,
        escola=escola,
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])
    return solicitacao_medicao


@pytest.fixture
def grupo_unidade_escolar_emef(
    tipo_unidade_escolar,
    tipo_unidade_escolar_ceu_emef,
    tipo_unidade_escolar_emefm,
    tipo_unidade_escolar_ceu_gestao,
):
    return baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_4,
        tipos_unidades=[
            tipo_unidade_escolar,
            tipo_unidade_escolar_ceu_emef,
            tipo_unidade_escolar_emefm,
            tipo_unidade_escolar_ceu_gestao,
        ],
    )


@pytest.fixture
def parametrizacao_financeira_emef(
    edital,
    escola,
    grupo_unidade_escolar_emef,
    tipo_alimentacao_lanche,
    tipo_alimentacao_lanche_4h,
    tipo_alimentacao_refeicao,
):
    parametrizacao_financeira = baker.make(
        "ParametrizacaoFinanceira",
        edital=edital,
        lote=escola.lote,
        grupo_unidade_escolar=grupo_unidade_escolar_emef,
        data_inicial="2025-10-01",
        data_final="2025-10-30",
        legenda="Parametrização Financeira: Legenda Inicial",
    )

    tabela_precos = baker.make(
        "ParametrizacaoFinanceiraTabela",
        nome=StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
        periodo_escolar=None,
        parametrizacao_financeira=parametrizacao_financeira,
    )

    tabela_dieta_a = baker.make(
        "ParametrizacaoFinanceiraTabela",
        nome=StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
        periodo_escolar=None,
        parametrizacao_financeira=parametrizacao_financeira,
    )

    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="UNITARIO")
    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="REAJUSTE")
    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="ACRESCIMO")
    tipo_unitario = TipoValorParametrizacaoFinanceira.objects.get(nome="UNITARIO")
    tipo_reajuste = TipoValorParametrizacaoFinanceira.objects.get(nome="REAJUSTE")
    tipo_acrescimo = TipoValorParametrizacaoFinanceira.objects.get(nome="ACRESCIMO")

    for tipo_valor in [tipo_unitario, tipo_reajuste]:
        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_precos,
            nome_campo="refeicao",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_refeicao,
            tipo_valor=tipo_valor,
            valor="21.00",
        )

        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_precos,
            nome_campo="refeicao_-_eja",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_refeicao,
            tipo_valor=tipo_valor,
            valor="25.00",
        )

        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_precos,
            nome_campo="lanche",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_lanche,
            tipo_valor=tipo_valor,
            valor="10.50",
        )

        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_precos,
            nome_campo="lanche_4h",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_lanche_4h,
            tipo_valor=tipo_valor,
            valor="5.25",
        )

    for tipo_valor in [tipo_unitario, tipo_acrescimo]:
        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_dieta_a,
            nome_campo="lanche",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_lanche,
            tipo_valor=tipo_valor,
            valor="12.00",
        )

    return parametrizacao_financeira


@pytest.fixture
def anexo_ocorrencia_medicao_inicial(solicitacao_medicao_inicial):
    nome = constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value
    arquivo = SimpleUploadedFile(
        constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value,
        bytes("CONTENT", encoding="utf-8"),
    )
    return baker.make(
        "OcorrenciaMedicaoInicial",
        uuid="1ace193a-6c2c-4686-b9ed-60a922ad0e1a",
        nome_ultimo_arquivo=nome,
        ultimo_arquivo=arquivo,
        solicitacao_medicao_inicial=solicitacao_medicao_inicial,
        status="MEDICAO_ENVIADA_PELA_UE",
    )


@pytest.fixture
def solicitacao_com_anexo_e_medicoes_aprovadas(solicitacao_medicao_inicial):
    nome = constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value
    arquivo = SimpleUploadedFile(
        constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value,
        bytes("CONTENT", encoding="utf-8"),
    )
    baker.make(
        "OcorrenciaMedicaoInicial",
        uuid="1ace193a-6c2c-4686-b9ed-60a922ad0e1a",
        nome_ultimo_arquivo=nome,
        ultimo_arquivo=arquivo,
        solicitacao_medicao_inicial=solicitacao_medicao_inicial,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    medicao = solicitacao_medicao_inicial.medicoes.get()
    medicao.status = "MEDICAO_APROVADA_PELA_CODAE"
    medicao.save()
    usuario_escola = baker.make(
        "Usuario", nome="TESTE DA SILVA", cargo="DIRETOR DE ESCOLA"
    )
    perfil_diretor = baker.make("Perfil", nome="DIRETOR_UE", ativo=True)
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=usuario_escola,
        instituicao=solicitacao_medicao_inicial.escola,
        perfil=perfil_diretor,
        data_inicial=hoje,
        ativo=True,
    )
    usuario_dre = baker.make(
        "Usuario", nome="TESTE DA SILVA", cargo="DIRETOR DE ESCOLA"
    )
    perfil_cogestor = baker.make("Perfil", nome="COGESTOR_DRE", ativo=True)
    baker.make(
        "Vinculo",
        usuario=usuario_dre,
        instituicao=solicitacao_medicao_inicial.escola.lote.diretoria_regional,
        perfil=perfil_cogestor,
        data_inicial=hoje,
        ativo=True,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao_medicao_inicial.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_ENVIADA_PELA_UE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        usuario=usuario_escola,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao_medicao_inicial.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_DRE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        usuario=usuario_dre,
    )
    return solicitacao_medicao_inicial


@pytest.fixture
def anexo_ocorrencia_medicao_inicial_status_aprovado_dre(solicitacao_medicao_inicial):
    nome = constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value
    arquivo = SimpleUploadedFile(
        constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value,
        bytes("CONTENT", encoding="utf-8"),
    )
    return baker.make(
        "OcorrenciaMedicaoInicial",
        uuid="04fb4c1c-0e31-4936-93a7-f2760b968c3b",
        nome_ultimo_arquivo=nome,
        ultimo_arquivo=arquivo,
        solicitacao_medicao_inicial=solicitacao_medicao_inicial,
        status="MEDICAO_APROVADA_PELA_DRE",
    )


@pytest.fixture
def anexo_ocorrencia_medicao_inicial_status_inicial(escola):
    nome = constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value
    arquivo = SimpleUploadedFile(
        constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value,
        bytes("CONTENT", encoding="utf-8"),
    )
    solicitacao_medicao = baker.make("SolicitacaoMedicaoInicial", escola=escola)
    return baker.make(
        "OcorrenciaMedicaoInicial",
        uuid="2bed204b-2c1c-4686-b5e3-60a922ad0e1a",
        nome_ultimo_arquivo=nome,
        ultimo_arquivo=arquivo,
        solicitacao_medicao_inicial=solicitacao_medicao,
        status="MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE",
    )


@pytest.fixture
def anexo_ocorrencia_medicao_inicial_status_aprovado_pela_dre():
    nome = constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value
    arquivo = SimpleUploadedFile(
        constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value,
        bytes("CONTENT", encoding="utf-8"),
    )
    solicitacao_medicao = baker.make("SolicitacaoMedicaoInicial")
    return baker.make(
        "OcorrenciaMedicaoInicial",
        uuid="2bed204b-2c1c-4686-b5e3-60a922ad0e1a",
        nome_ultimo_arquivo=nome,
        ultimo_arquivo=arquivo,
        solicitacao_medicao_inicial=solicitacao_medicao,
        status="MEDICAO_APROVADO_PELA_DRE",
    )


@pytest.fixture
def sol_med_inicial_devolvida_pela_dre_para_ue(escola):
    nome = constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value
    arquivo = SimpleUploadedFile(
        constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value,
        bytes("CONTENT", encoding="utf-8"),
    )
    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola,
        status="MEDICAO_CORRECAO_SOLICITADA",
        uuid="d9de8653-4910-423e-9381-e391c2ae8ecb",
        com_ocorrencias=True,
        mes="12",
        ano="2025",
    )
    baker.make(
        "OcorrenciaMedicaoInicial",
        uuid="ea7299a3-3eb6-4858-a7b4-387446c607a1",
        nome_ultimo_arquivo=nome,
        ultimo_arquivo=arquivo,
        solicitacao_medicao_inicial=solicitacao,
        status="MEDICAO_CORRECAO_SOLICITADA",
    )
    return solicitacao


@pytest.fixture
def sol_med_inicial_devolvida_pela_codae_para_ue(escola):
    nome = constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value
    arquivo = SimpleUploadedFile(
        constants.StringsNomesArquivos.ARQUIVO_TESTE_PDF.value,
        bytes("CONTENT", encoding="utf-8"),
    )
    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola,
        status="MEDICAO_CORRECAO_SOLICITADA_CODAE",
        uuid="d9de8653-4910-423e-9381-e391c2ae8ecb",
        com_ocorrencias=True,
        mes="12",
        ano="2025",
    )
    baker.make(
        "OcorrenciaMedicaoInicial",
        uuid="ea7299a3-3eb6-4858-a7b4-387446c607a1",
        nome_ultimo_arquivo=nome,
        ultimo_arquivo=arquivo,
        solicitacao_medicao_inicial=solicitacao,
        status="MEDICAO_CORRECAO_SOLICITADA_CODAE",
    )
    return solicitacao


@pytest.fixture
def responsavel(solicitacao_medicao_inicial):
    nome = "tester"
    rf = "1234567"
    return baker.make(
        MODEL_MEDICAO_RESPONSAVEL,
        nome=nome,
        rf=rf,
        solicitacao_medicao_inicial=solicitacao_medicao_inicial,
    )


@pytest.fixture
def tipo_contagem_alimentacao():
    return baker.make("TipoContagemAlimentacao", nome="Fichas")


@pytest.fixture
def periodo_escolar():
    return baker.make("PeriodoEscolar", nome="INTEGRAL")


@pytest.fixture
def medicao(solicitacao_medicao_inicial, periodo_escolar):
    return baker.make(
        "Medicao",
        periodo_escolar=periodo_escolar,
        uuid="5a3a3941-1b91-4b9f-b410-c3547e224eb5",
        solicitacao_medicao_inicial=solicitacao_medicao_inicial,
    )


@pytest.fixture
def medicao_status_inicial(solicitacao_medicao_inicial, categoria_medicao):
    periodo_escolar = baker.make("PeriodoEscolar", nome="INTEGRAL_STATUS_INICIAL")
    medicao = baker.make(
        "Medicao",
        periodo_escolar=periodo_escolar,
        uuid="7041e451-43a7-4d2f-abc6-d0960121d2fb",
        solicitacao_medicao_inicial=solicitacao_medicao_inicial,
        status="MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE",
    )
    valor = 10
    nome_campo = "observacoes"
    tipo_alimentacao = baker.make(
        "TipoAlimentacao",
        nome=constants.TIPOS_ALIMENTACAO.LANCHE.value,
        uuid="0367af8d-26bd-40b5-83d2-9e337622ba50",
    )
    baker.make(
        "ValorMedicao",
        valor=valor,
        nome_campo=nome_campo,
        medicao=medicao,
        uuid="128f36e2-ea93-4e05-9641-50b0c79ddb5e",
        dia=22,
        categoria_medicao=categoria_medicao,
        tipo_alimentacao=tipo_alimentacao,
    )
    return medicao


@pytest.fixture
def medicao_status_enviada_pela_ue(solicitacao_medicao_inicial, categoria_medicao):
    periodo_escolar = baker.make("PeriodoEscolar", nome="INTEGRAL_STATUS_ENVIADA")
    medicao = baker.make(
        "Medicao",
        periodo_escolar=periodo_escolar,
        uuid="cbe62cc7-55e9-435d-8c3f-845b6fa20c2e",
        solicitacao_medicao_inicial=solicitacao_medicao_inicial,
        status="MEDICAO_ENVIADA_PELA_UE",
    )
    valor = 10
    nome_campo = "observacoes"
    tipo_alimentacao = baker.make(
        "TipoAlimentacao",
        nome=constants.TIPOS_ALIMENTACAO.LANCHE.value,
        uuid="837ed21a-d535-4df2-aa37-f186e4e51392",
    )
    baker.make(
        "ValorMedicao",
        valor=valor,
        nome_campo=nome_campo,
        medicao=medicao,
        uuid="932d0e67-e434-4071-99dc-b1c4bcdd9310",
        dia=22,
        categoria_medicao=categoria_medicao,
        tipo_alimentacao=tipo_alimentacao,
    )
    return medicao


@pytest.fixture
def medicao_aprovada_pela_dre(solicitacao_medicao_inicial, categoria_medicao):
    periodo_escolar = baker.make("PeriodoEscolar", nome="INTEGRAL_APROVADA_DRE")
    medicao = baker.make(
        "Medicao",
        periodo_escolar=periodo_escolar,
        uuid="65f112a5-8b4b-495b-a29e-1d75fb0b5eeb",
        solicitacao_medicao_inicial=solicitacao_medicao_inicial,
        status="MEDICAO_APROVADA_PELA_DRE",
    )
    valor = 20
    nome_campo = "observacoes"
    tipo_alimentacao = baker.make(
        "TipoAlimentacao",
        nome=constants.TIPOS_ALIMENTACAO.LANCHE.value,
        uuid="a5ea11b6-a043-47cd-ba69-d6b207312cbd",
    )
    baker.make(
        "ValorMedicao",
        valor=valor,
        nome_campo=nome_campo,
        medicao=medicao,
        uuid="0b599490-477f-487b-a49e-c8e7cfdcd00b",
        dia=25,
        categoria_medicao=categoria_medicao,
        tipo_alimentacao=tipo_alimentacao,
    )
    return medicao


@pytest.fixture
def categoria_medicao():
    return baker.make("CategoriaMedicao", nome=CategoriaMedicao.ALIMENTACAO)


@pytest.fixture
def categoria_medicao_dieta_a():
    return baker.make("CategoriaMedicao", nome=DIETA_ESPECIAL_TIPO_A)


@pytest.fixture
def categoria_medicao_dieta_a_enteral_aminoacidos():
    return baker.make(
        "CategoriaMedicao",
        nome=CategoriaMedicao.DIETA_ESPECIAL_TIPO_A_ENTERAL_RESTRICAO_AMINOACIDOS,
    )


@pytest.fixture
def categoria_medicao_dieta_b():
    return baker.make("CategoriaMedicao", nome=DIETA_ESPECIAL_TIPO_B)


@pytest.fixture
def categoria_medicao_solicitacoes_alimentacao():
    return baker.make(
        "CategoriaMedicao", nome=CategoriaMedicao.SOLICITACOES_DE_ALIMENTACAO
    )


@pytest.fixture
def valor_medicao(medicao, categoria_medicao):
    valor = 13
    nome_campo = "observacoes"
    tipo_alimentacao = baker.make(
        "TipoAlimentacao",
        nome=constants.TIPOS_ALIMENTACAO.LANCHE.value,
        uuid="b58b7946-67c4-416c-82cf-f26a470fb93e",
    )
    return baker.make(
        "ValorMedicao",
        valor=valor,
        nome_campo=nome_campo,
        medicao=medicao,
        uuid="fc2fbc0a-8dda-4c8e-b5cf-c40ecff52a5c",
        dia=13,
        categoria_medicao=categoria_medicao,
        tipo_alimentacao=tipo_alimentacao,
    )


@pytest.fixture()
def usuario_diretoria_regional(django_user_model, escola):
    email = constants.EMAIL_TESTE
    password = DJANGO_ADMIN_PASSWORD
    user = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="8888888"
    )
    perfil_cogestor = baker.make("Perfil", nome="COGESTOR_DRE", ativo=True)
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=user,
        instituicao=escola.diretoria_regional,
        perfil=perfil_cogestor,
        data_inicial=hoje,
        ativo=True,
    )
    return user, password


@pytest.fixture
def client_autenticado_diretoria_regional(client, usuario_diretoria_regional):
    usuario, password = usuario_diretoria_regional
    client.login(username=usuario.email, password=password)
    return client


@pytest.fixture
def usuario_escola(django_user_model, escola):
    email = "user@escola.com"
    password = DJANGO_ADMIN_PASSWORD
    perfil_diretor = baker.make("Perfil", nome="DIRETOR_UE", ativo=True)
    usuario = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="123456"
    )
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=escola,
        perfil=perfil_diretor,
        data_inicial=hoje,
        ativo=True,
    )

    return usuario, password


@pytest.fixture
def client_autenticado_da_escola(client, usuario_escola):
    usuario, password = usuario_escola
    client.login(username=usuario.email, password=password)
    return client


@pytest.fixture
def client_autenticado_da_escola_cmct(client, django_user_model, escola_cmct):
    email = "user@escola.com"
    password = DJANGO_ADMIN_PASSWORD
    perfil_diretor = baker.make("Perfil", nome="DIRETOR_UE", ativo=True)
    usuario = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="123456"
    )
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=escola_cmct,
        perfil=perfil_diretor,
        data_inicial=hoje,
        ativo=True,
    )
    client.login(username=email, password=password)
    return client


@pytest.fixture
def client_autenticado_da_escola_cei(client, django_user_model, escola_cei):
    email = "user@escola_cei.com"
    password = DJANGO_ADMIN_PASSWORD
    perfil_diretor = baker.make("Perfil", nome="DIRETOR_UE", ativo=True)
    usuario = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="123456"
    )
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=escola_cei,
        perfil=perfil_diretor,
        data_inicial=hoje,
        ativo=True,
    )
    client.login(username=email, password=password)
    return client


@pytest.fixture
def client_autenticado_da_escola_cemei(client, django_user_model, escola_cemei):
    email = "user@escola_cemei.com"
    password = DJANGO_ADMIN_PASSWORD
    perfil_diretor = baker.make("Perfil", nome="DIRETOR_UE", ativo=True)
    usuario = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="123456"
    )
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=escola_cemei,
        perfil=perfil_diretor,
        data_inicial=hoje,
        ativo=True,
    )
    client.login(username=email, password=password)
    return client


@pytest.fixture
def client_autenticado_da_escola_ceu_gestao(
    client, django_user_model, escola_ceu_gestao
):
    email = "user@escola_ceu_gestao.com"
    password = DJANGO_ADMIN_PASSWORD
    perfil_diretor = baker.make("Perfil", nome="DIRETOR_UE", ativo=True)
    usuario = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="123456"
    )
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=escola_ceu_gestao,
        perfil=perfil_diretor,
        data_inicial=hoje,
        ativo=True,
    )
    client.login(username=email, password=password)
    return client


@pytest.fixture
def client_autenticado_da_escola_emebs(client, django_user_model, escola_emebs):
    email = "user@escola_emebs.com"
    password = DJANGO_ADMIN_PASSWORD
    perfil_diretor = baker.make("Perfil", nome="DIRETOR_UE", ativo=True)
    usuario = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="123456"
    )
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=escola_emebs,
        perfil=perfil_diretor,
        data_inicial=hoje,
        ativo=True,
    )
    client.login(username=email, password=password)
    return client


@pytest.fixture
def client_autenticado_adm_da_escola(client, django_user_model, escola):
    email = "user@escola_adm.com"
    password = DJANGO_ADMIN_PASSWORD
    perfil_diretor = baker.make("Perfil", nome="ADMINISTRADOR_UE", ativo=True)
    usuario = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="1234567"
    )
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=escola,
        perfil=perfil_diretor,
        data_inicial=hoje,
        ativo=True,
    )
    client.login(username=email, password=password)
    return client


@pytest.fixture
def user_administrador_medicao(django_user_model):
    email = "codae@medicao.com"
    password = DJANGO_ADMIN_PASSWORD
    perfil_medicao = baker.make("Perfil", nome="ADMINISTRADOR_MEDICAO", ativo=True)
    usuario = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="1234588"
    )
    codae = baker.make("Codae")
    hoje = datetime.date.today()
    baker.make(
        "Vinculo",
        usuario=usuario,
        instituicao=codae,
        perfil=perfil_medicao,
        data_inicial=hoje,
        ativo=True,
    )
    return usuario, password


@pytest.fixture
def client_autenticado_codae_medicao(client, user_administrador_medicao):
    usuario, password = user_administrador_medicao
    client.login(username=usuario.email, password=password)
    return client


@pytest.fixture
def dia_para_corrigir(categoria_medicao, medicao):
    return baker.make(
        "DiaParaCorrigir",
        uuid="d5c33bdc-6c3e-4e70-a7f4-60603362f386",
        medicao=medicao,
        categoria_medicao=categoria_medicao,
        dia="01",
    )


@pytest.fixture
def alimentacoes_lancamentos_especiais():
    for alimentacao in [
        {"nome": "2ª Refeição 1ª oferta", "posicao": 1},
        {"nome": "Repetição 2ª Refeição", "posicao": 2},
        {"nome": "2ª Sobremesa 1ª oferta", "posicao": 3},
        {"nome": "Repetição 2ª Sobremesa", "posicao": 4},
        {"nome": "2º Lanche 4h", "posicao": 5},
        {"nome": "2º Lanche 5h", "posicao": 6},
        {"nome": "Lanche Extra", "posicao": 7},
    ]:
        if not AlimentacaoLancamentoEspecial.objects.filter(
            nome=alimentacao["nome"], posicao=alimentacao["posicao"]
        ).exists():
            AlimentacaoLancamentoEspecial.objects.create(
                nome=alimentacao["nome"], posicao=alimentacao["posicao"]
            )
    return AlimentacaoLancamentoEspecial.objects.all()


@pytest.fixture
def permissoes_lancamento_especial(
    escola, escola_emei, alimentacoes_lancamentos_especiais
):
    usuario = baker.make("Usuario", email="admin2@admin.com", is_superuser=True)
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    periodo_tarde = baker.make("PeriodoEscolar", nome="TARDE")
    alimentacoes = alimentacoes_lancamentos_especiais
    baker.make(
        "PermissaoLancamentoEspecial",
        alimentacoes_lancamento_especial=[
            alimentacoes[0],
            alimentacoes[2],
            alimentacoes[5],
            alimentacoes[6],
        ],
        criado_por=usuario,
        data_inicial="2023-08-13",
        data_final="2023-08-15",
        escola=escola,
        diretoria_regional=escola.diretoria_regional,
        periodo_escolar=periodo_manha,
    )
    baker.make(
        "PermissaoLancamentoEspecial",
        alimentacoes_lancamento_especial=[
            alimentacoes[1],
            alimentacoes[3],
            alimentacoes[5],
        ],
        criado_por=usuario,
        data_inicial="2023-08-02",
        data_final="2023-08-09",
        escola=escola,
        diretoria_regional=escola.diretoria_regional,
        periodo_escolar=periodo_tarde,
    )
    baker.make(
        "PermissaoLancamentoEspecial",
        alimentacoes_lancamento_especial=[
            alimentacoes[1],
            alimentacoes[3],
            alimentacoes[4],
            alimentacoes[5],
            alimentacoes[6],
        ],
        criado_por=usuario,
        data_inicial="2023-08-10",
        data_final="2023-08-12",
        escola=escola_emei,
        diretoria_regional=escola.diretoria_regional,
        periodo_escolar=periodo_manha,
    )
    return PermissaoLancamentoEspecial.objects.all()


@pytest.fixture
def logs_alunos_matriculados_periodo_escola_cemei(escola_cemei):
    quantidades = [10, 20]
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    periodo_tarde = baker.make("PeriodoEscolar", nome="TARDE")
    periodo_integral = baker.make("PeriodoEscolar", nome="INTEGRAL")
    for quantidade in quantidades:
        baker.make(
            LogAlunosMatriculadosPeriodoEscola,
            escola=escola_cemei,
            periodo_escolar=periodo_manha,
            quantidade_alunos=quantidade,
            tipo_turma=TipoTurma.REGULAR.name,
        )
    baker.make(
        LogAlunosMatriculadosPeriodoEscola,
        escola=escola_cemei,
        periodo_escolar=periodo_tarde,
        quantidade_alunos=50,
        tipo_turma=TipoTurma.REGULAR.name,
    )
    baker.make(
        LogAlunosMatriculadosPeriodoEscola,
        escola=escola_cemei,
        periodo_escolar=periodo_integral,
        quantidade_alunos=50,
        tipo_turma=TipoTurma.REGULAR.name,
        cei_ou_emei=constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value,
    )
    return LogAlunosMatriculadosPeriodoEscola.objects.all()


@pytest.fixture
def grupo_escolar(
    tipo_unidade_escolar,
    tipo_unidade_escolar_ceu_emef,
    tipo_unidade_escolar_emefm,
    tipo_unidade_escolar_ceu_gestao,
):
    grupo_escolar = baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_4,
        uuid="5bd9ad5c-e0ab-4812-b2b6-336fc8988960",
        tipos_unidades=[
            tipo_unidade_escolar,
            tipo_unidade_escolar_ceu_emef,
            tipo_unidade_escolar_emefm,
            tipo_unidade_escolar_ceu_gestao,
        ],
    )
    return grupo_escolar.uuid


@pytest.fixture
def diretoria_regional():
    diretoria_regional = baker.make(
        "DiretoriaRegional",
        nome="DIRETORIA REGIONAL IPIRANGA",
        uuid="3972e0e9-2d8e-472a-9dfa-30cd219a6d9a",
    )
    return diretoria_regional


@pytest.fixture
def edital():
    edital = baker.make(
        StringsCaminhoModelos.MODEL_EDITAL.value,
        numero="Edital de Pregão nº 78/SME/2024",
        uuid="f76f367c-f9c4-463e-aefb-0ff434d93ae9",
    )
    return edital


@pytest.fixture
def contrato(edital):
    terceirizada = baker.make(StringsCaminhoModelos.MODEL_TERCEIRIZADA.value)
    lote = baker.make(StringsCaminhoModelos.MODEL_LOTE.value, terceirizada=terceirizada)
    contrato = baker.make(
        "terceirizada.Contrato",
        lotes=[lote],
        edital=edital,
        numero="Contrato 78/SME/2024",
        uuid="13cb1ff3-a2c8-47ad-a17f-145b38f72ef0",
    )
    return contrato


@pytest.fixture
def faixa_etaria():
    return baker.make(
        "FaixaEtaria", inicio=1, fim=4, uuid="1d125c38-ce75-6974-b25d-a4874745b996"
    )


@pytest.fixture
def make_log_matriculados_faixa_etaria_dia(faixa_etaria):
    def handle(
        dia: int,
        escola: Escola,
        solicitacao: SolicitacaoMedicaoInicial,
        periodo_escolar: PeriodoEscolar,
    ):
        data = datetime.datetime(int(solicitacao.ano), int(solicitacao.mes), dia).date()
        baker.make(
            "LogAlunosMatriculadosFaixaEtariaDia",
            escola=escola,
            data=data,
            faixa_etaria=faixa_etaria,
            periodo_escolar=periodo_escolar,
            quantidade=10,
        )

    return handle


@pytest.fixture
def solicitacao_medicao_inicial_cemei_simples(escola_cemei):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=4, ano=2023, escola=escola_cemei
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])

    return solicitacao_medicao


@pytest.fixture
def make_dia_letivo():
    def handle(dia: int, mes: int, ano: int, escola: Escola):
        data = datetime.datetime(ano, mes, dia).date()
        return baker.make(DiaCalendario, escola=escola, data=data, dia_letivo=True)

    return handle


@pytest.fixture
def make_periodo_escolar():
    def handle(nome: str):
        if PeriodoEscolar.objects.filter(nome=nome).exists():
            return PeriodoEscolar.objects.get(nome=nome)
        return baker.make("PeriodoEscolar", nome=nome)

    return handle


@pytest.fixture
def make_medicao():
    def handle(solicitacao: SolicitacaoMedicaoInicial, periodo_escolar: PeriodoEscolar):
        return baker.make(
            "Medicao",
            solicitacao_medicao_inicial=solicitacao,
            periodo_escolar=periodo_escolar,
        )

    return handle


@pytest.fixture
def make_valor_medicao_faixa_etaria(categoria_medicao, faixa_etaria):
    def handle(medicao: Medicao, valor: str, dia: int):
        return baker.make(
            "ValorMedicao",
            dia=str(dia).rjust(2, "0"),
            semana="1",
            nome_campo="frequencia",
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor=valor,
            faixa_etaria=faixa_etaria,
        )

    return handle


@pytest.fixture
def make_valores_medicao():
    def handle(*args, **kwargs):
        return baker.make("ValorMedicao", **kwargs)

    return handle


@pytest.fixture
def usuario(django_user_model):
    return baker.make(django_user_model)


@pytest.fixture
def make_medicao_final(usuario):
    def handle(relatorio_financeiro, **kwargs):
        kwargs.setdefault("gerado_por", usuario)
        return baker.make(
            "MedicaoFinal", relatorio_financeiro=relatorio_financeiro, **kwargs
        )

    return handle


@pytest.fixture
def periodos_integral_parcial_e_logs(escola, faixas_etarias_ativas):
    periodo_integral = baker.make("PeriodoEscolar", nome="INTEGRAL")
    periodo_parcial = baker.make("PeriodoEscolar", nome="PARCIAL")

    for periodo in [periodo_integral, periodo_parcial]:
        for dia in range(1, 5):
            baker.make(
                "LogAlunosMatriculadosFaixaEtariaDia",
                escola=escola,
                periodo_escolar=periodo,
                faixa_etaria=faixas_etarias_ativas[len(faixas_etarias_ativas) - 1],
                quantidade=2,
                data=datetime.date(2022, 12, dia),
            )


@pytest.fixture
def solicitacao_escola_ceuemei(escola_ceu_emei):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_ceu_emei,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


@pytest.fixture
def solicitacao_relatorio_consolidado_grupo_emef(escola):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


@pytest.fixture
def solicitacao_relatorio_consolidado_grupo_emei(escola_emei):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_emei,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


@pytest.fixture
def medicao_grupo_solicitacao_alimentacao(
    solicitacao_relatorio_consolidado_grupo_emef,
    solicitacao_relatorio_consolidado_grupo_emei,
    grupo_solicitacoes_alimentacao,
):
    medicao_emef = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emef,
        periodo_escolar=None,
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
        grupo=grupo_solicitacoes_alimentacao,
    )

    medicao_emei = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emei,
        periodo_escolar=None,
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
        grupo=grupo_solicitacoes_alimentacao,
    )

    return medicao_emef, medicao_emei


@pytest.fixture
def medicao_grupo_alimentacao(
    solicitacao_relatorio_consolidado_grupo_emef,
    solicitacao_relatorio_consolidado_grupo_emei,
    periodo_escolar_manha,
):
    medicao_emef = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emef,
        periodo_escolar=periodo_escolar_manha,
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
        grupo=None,
    )

    medicao_emei = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emei,
        periodo_escolar=periodo_escolar_manha,
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
        grupo=None,
    )

    return medicao_emef, medicao_emei


def _cria_valores_medicao_por_dia(
    dia,
    medicao_alimentacao,
    medicao_solicitacao,
    valor_alimentacao,
    valor_dieta,
    valor_solicitacao,
    valor_matriculados,
    valor_frequencia,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_b,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    categoria_medicao_solicitacoes_alimentacao,
):
    for campo in ["lanche", "lanche_4h", "refeicao", "sobremesa"]:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo=campo,
            medicao=medicao_alimentacao,
            categoria_medicao=categoria_medicao,
            valor=valor_alimentacao,
        )
        if campo in ["lanche", "lanche_4h"]:
            for categoria in [
                categoria_medicao_dieta_a,
                categoria_medicao_dieta_b,
                categoria_medicao_dieta_a_enteral_aminoacidos,
            ]:
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo=campo,
                    medicao=medicao_alimentacao,
                    categoria_medicao=categoria,
                    valor=valor_dieta,
                )
        elif campo == "refeicao":
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=medicao_alimentacao,
                categoria_medicao=categoria_medicao_dieta_a_enteral_aminoacidos,
                valor=valor_dieta,
            )
    if dia == "05":
        for campo in ["kit_lanche", "lanche_emergencial"]:
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=medicao_solicitacao,
                categoria_medicao=categoria_medicao_solicitacoes_alimentacao,
                valor=valor_solicitacao,
            )

    baker.make(
        "ValorMedicao",
        dia=dia,
        nome_campo="matriculados",
        medicao=medicao_alimentacao,
        categoria_medicao=categoria_medicao,
        valor=valor_matriculados,
    )
    baker.make(
        "ValorMedicao",
        dia=dia,
        nome_campo="frequencia",
        medicao=medicao_alimentacao,
        categoria_medicao=categoria_medicao,
        valor=valor_frequencia,
    )


def _cria_valores_medicao_relatorio_consolidado(
    medicao_alimentacao,
    medicao_solicitacao,
    valor_alimentacao,
    valor_dieta,
    valor_solicitacao,
    valor_matriculados,
    valor_frequencia,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_b,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    categoria_medicao_solicitacoes_alimentacao,
):
    for dia in ["01", "02", "03", "04", "05"]:
        _cria_valores_medicao_por_dia(
            dia=dia,
            medicao_alimentacao=medicao_alimentacao,
            medicao_solicitacao=medicao_solicitacao,
            valor_alimentacao=valor_alimentacao,
            valor_dieta=valor_dieta,
            valor_solicitacao=valor_solicitacao,
            valor_matriculados=valor_matriculados,
            valor_frequencia=valor_frequencia,
            categoria_medicao=categoria_medicao,
            categoria_medicao_dieta_a=categoria_medicao_dieta_a,
            categoria_medicao_dieta_b=categoria_medicao_dieta_b,
            categoria_medicao_dieta_a_enteral_aminoacidos=(
                categoria_medicao_dieta_a_enteral_aminoacidos
            ),
            categoria_medicao_solicitacoes_alimentacao=(
                categoria_medicao_solicitacoes_alimentacao
            ),
        )


@pytest.fixture
def relatorio_consolidado_xlsx_emef(
    solicitacao_relatorio_consolidado_grupo_emef,
    medicao_grupo_alimentacao,
    medicao_grupo_solicitacao_alimentacao,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    categoria_medicao_dieta_b,
    categoria_medicao_solicitacoes_alimentacao,
):
    medicao_alimentacao_emef, _ = medicao_grupo_alimentacao
    medicao_solicitacao_emef, _ = medicao_grupo_solicitacao_alimentacao

    _cria_valores_medicao_relatorio_consolidado(
        medicao_alimentacao=medicao_alimentacao_emef,
        medicao_solicitacao=medicao_solicitacao_emef,
        valor_alimentacao="25",
        valor_dieta="2",
        valor_solicitacao="10",
        valor_matriculados="100",
        valor_frequencia="90",
        categoria_medicao=categoria_medicao,
        categoria_medicao_dieta_a=categoria_medicao_dieta_a,
        categoria_medicao_dieta_b=categoria_medicao_dieta_b,
        categoria_medicao_dieta_a_enteral_aminoacidos=(
            categoria_medicao_dieta_a_enteral_aminoacidos
        ),
        categoria_medicao_solicitacoes_alimentacao=(
            categoria_medicao_solicitacoes_alimentacao
        ),
    )

    return solicitacao_relatorio_consolidado_grupo_emef


@pytest.fixture
def relatorio_consolidado_xlsx_emei(
    solicitacao_relatorio_consolidado_grupo_emei,
    medicao_grupo_alimentacao,
    medicao_grupo_solicitacao_alimentacao,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    categoria_medicao_dieta_b,
    categoria_medicao_solicitacoes_alimentacao,
):
    _, medicao_alimentacao_emei = medicao_grupo_alimentacao
    _, medicao_solicitacao_emei = medicao_grupo_solicitacao_alimentacao

    _cria_valores_medicao_relatorio_consolidado(
        medicao_alimentacao=medicao_alimentacao_emei,
        medicao_solicitacao=medicao_solicitacao_emei,
        valor_alimentacao="30",
        valor_dieta="4",
        valor_solicitacao="5",
        valor_matriculados="90",
        valor_frequencia="80",
        categoria_medicao=categoria_medicao,
        categoria_medicao_dieta_a=categoria_medicao_dieta_a,
        categoria_medicao_dieta_b=categoria_medicao_dieta_b,
        categoria_medicao_dieta_a_enteral_aminoacidos=(
            categoria_medicao_dieta_a_enteral_aminoacidos
        ),
        categoria_medicao_solicitacoes_alimentacao=(
            categoria_medicao_solicitacoes_alimentacao
        ),
    )

    return solicitacao_relatorio_consolidado_grupo_emei


@pytest.fixture
def mock_query_params_excel_emef(
    solicitacao_relatorio_consolidado_grupo_emef, grupo_escolar
):
    return {
        "dre": solicitacao_relatorio_consolidado_grupo_emef.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_escolar,
        "mes": solicitacao_relatorio_consolidado_grupo_emef.mes,
        "ano": solicitacao_relatorio_consolidado_grupo_emef.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_relatorio_consolidado_grupo_emef.escola.lote.uuid,
        "lotes": [solicitacao_relatorio_consolidado_grupo_emef.escola.lote.uuid],
    }


@pytest.fixture
def mock_query_params_excel_emei(solicitacao_relatorio_consolidado_grupo_emei):
    grupo_escolar = baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_3,
        uuid="f573268f-e94b-4d4d-a92e-5ed5453b82e6",
        tipos_unidades=[
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value,
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_EMEI.value,
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEI_P_FOM.value,
            ),
        ],
    )
    return {
        "dre": solicitacao_relatorio_consolidado_grupo_emei.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_escolar,
        "mes": solicitacao_relatorio_consolidado_grupo_emei.mes,
        "ano": solicitacao_relatorio_consolidado_grupo_emei.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_relatorio_consolidado_grupo_emei.escola.lote.uuid,
        "lotes": [solicitacao_relatorio_consolidado_grupo_emei.escola.lote.uuid],
    }


@pytest.fixture
def mock_colunas():
    return [
        (GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO, "kit_lanche"),
        (GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO, "lanche_emergencial"),
        ("MANHA", "lanche"),
        ("MANHA", "lanche_4h"),
        ("MANHA", "refeicao"),
        ("MANHA", "total_refeicoes_pagamento"),
        ("MANHA", "sobremesa"),
        ("MANHA", "total_sobremesas_pagamento"),
        (DIETA_ESPECIAL_TIPO_A, "lanche"),
        (DIETA_ESPECIAL_TIPO_A, "lanche_4h"),
        (DIETA_ESPECIAL_TIPO_A, "refeicao"),
        (DIETA_ESPECIAL_TIPO_B, "lanche"),
        (DIETA_ESPECIAL_TIPO_B, "lanche_4h"),
    ]


@pytest.fixture
def mock_linhas_emef():
    return [
        [
            constants.TIPOS_UNIDADE_ESCOLAR.EMEF.value,
            "123456",
            constants.NomesParaTesteEscola.EMEF_TESTE.value,
            10.0,
            10.0,
            125.0,
            125.0,
            125.0,
            125,
            125.0,
            125,
            20.0,
            20.0,
            10.0,
            10.0,
            10.0,
        ]
    ]


@pytest.fixture
def mock_linhas_emei():
    return [
        [
            constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value,
            "987654",
            constants.NomesParaTesteEscola.EMEI_TESTE.value,
            5.0,
            5.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            40.0,
            40.0,
            20.0,
            20.0,
            20.0,
        ]
    ]


@pytest.fixture
def informacoes_excel_writer_emef(
    relatorio_consolidado_xlsx_emef, mock_colunas, mock_linhas_emef
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {relatorio_consolidado_xlsx_emef.mes}-{ relatorio_consolidado_xlsx_emef.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)
    df = emei_emef_insere_tabela(aba, mock_colunas, mock_linhas_emef, writer)
    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def informacoes_excel_writer_emei(
    relatorio_consolidado_xlsx_emei, mock_colunas, mock_linhas_emei
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {relatorio_consolidado_xlsx_emei.mes}-{ relatorio_consolidado_xlsx_emei.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)
    df = emei_emef_insere_tabela(aba, mock_colunas, mock_linhas_emei, writer)
    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def clausula_desconto(edital):
    return baker.make(
        "ClausulaDeDesconto",
        numero_clausula="N485959",
        porcentagem_desconto=0.12,
        edital=edital,
    )


@pytest.fixture
def relatorio_financeiro():
    return baker.make(
        "RelatorioFinanceiro",
        grupo_unidade_escolar=baker.make("GrupoUnidadeEscolar"),
        lote=baker.make(StringsCaminhoModelos.MODEL_LOTE.value),
        mes="10",
        ano="2025",
    )


@pytest.fixture
def solicitacao_relatorio_consolidado_grupo_cei(escola_cei):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_cei,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


@pytest.fixture
def solicitacao_escola_cci(escola_cci):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_cci,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


@pytest.fixture
def relatorio_consolidado_xlsx_cei(
    solicitacao_relatorio_consolidado_grupo_cei,
    periodo_escolar_integral,
    periodo_escolar_parcial,
    periodo_escolar_manha,
    periodo_escolar_tarde,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_b,
    faixas_etarias_ativas,
):
    medicao_integral = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cei,
        periodo_escolar=periodo_escolar_integral,
    )
    medicao_parcial = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cei,
        periodo_escolar=periodo_escolar_parcial,
    )
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cei,
        periodo_escolar=periodo_escolar_manha,
    )

    medicao_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cei,
        periodo_escolar=periodo_escolar_tarde,
    )

    for dia in ["01", "02", "03", "04"]:
        for medicao in [
            medicao_integral,
            medicao_parcial,
            medicao_manha,
            medicao_tarde,
        ]:
            if medicao in [medicao_integral, medicao_parcial]:
                for faixa in faixas_etarias_ativas:
                    baker.make(
                        "ValorMedicao",
                        dia=dia,
                        nome_campo="frequencia",
                        medicao=medicao,
                        categoria_medicao=categoria_medicao,
                        valor=20,
                        faixa_etaria=faixa,
                    )
                    baker.make(
                        "ValorMedicao",
                        dia=dia,
                        nome_campo="frequencia",
                        medicao=medicao,
                        categoria_medicao=categoria_medicao_dieta_a,
                        valor=2,
                        faixa_etaria=faixa,
                    )
                    baker.make(
                        "ValorMedicao",
                        dia=dia,
                        nome_campo="frequencia",
                        medicao=medicao,
                        categoria_medicao=categoria_medicao_dieta_b,
                        valor=2,
                        faixa_etaria=faixa,
                    )

            elif medicao == medicao_manha:
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo="frequencia",
                    medicao=medicao,
                    categoria_medicao=categoria_medicao,
                    valor=20,
                    faixa_etaria=faixas_etarias_ativas[2],
                )
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo="frequencia",
                    medicao=medicao,
                    categoria_medicao=categoria_medicao,
                    valor=15,
                    faixa_etaria=faixas_etarias_ativas[4],
                )
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo="frequencia",
                    medicao=medicao,
                    categoria_medicao=categoria_medicao_dieta_a,
                    valor=2,
                    faixa_etaria=faixas_etarias_ativas[2],
                )
            elif medicao == medicao_tarde:
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo="frequencia",
                    medicao=medicao,
                    categoria_medicao=categoria_medicao,
                    valor=15,
                    faixa_etaria=faixas_etarias_ativas[3],
                )
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo="frequencia",
                    medicao=medicao,
                    categoria_medicao=categoria_medicao,
                    valor=20,
                    faixa_etaria=faixas_etarias_ativas[6],
                )
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo="frequencia",
                    medicao=medicao,
                    categoria_medicao=categoria_medicao_dieta_b,
                    valor=1,
                    faixa_etaria=faixas_etarias_ativas[3],
                )
    return solicitacao_relatorio_consolidado_grupo_cei


@pytest.fixture
def mock_query_params_excel_cei(solicitacao_relatorio_consolidado_grupo_cei):
    grupo_escolar = baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_1,
        uuid="782d1da2-bec0-4afb-b560-d63332a719f6",
        tipos_unidades=[
            baker.make("TipoUnidadeEscolar", iniciais=constants.TIPO_UNIDADE_CEI_DIRET),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_CEI.value,
            ),
            baker.make(
                "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEI.value
            ),
            baker.make(
                "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CCI.value
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CCI_CIPS.value,
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value,
            ),
        ],
    )
    return {
        "dre": solicitacao_relatorio_consolidado_grupo_cei.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_escolar,
        "mes": solicitacao_relatorio_consolidado_grupo_cei.mes,
        "ano": solicitacao_relatorio_consolidado_grupo_cei.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_relatorio_consolidado_grupo_cei.escola.lote.uuid,
        "lotes": [solicitacao_relatorio_consolidado_grupo_cei.escola.lote.uuid],
    }


@pytest.fixture
def mock_colunas_cei(faixas_etarias_ativas):
    faixas = [faixa.id for faixa in faixas_etarias_ativas]
    colunas = []

    colunas.extend((HeadersExcelConsolidado.INTEGRAL.value, faixa) for faixa in faixas)
    colunas.extend(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_A_INTEGRAL.value, faixa)
        for faixa in faixas
    )
    colunas.extend(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_B_INTEGRAL.value, faixa)
        for faixa in faixas
    )

    colunas.extend((HeadersExcelConsolidado.PARCIAL.value, faixa) for faixa in faixas)
    colunas.extend(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_A_PARCIAL.value, faixa)
        for faixa in faixas
    )
    colunas.extend(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_B_PARCIAL.value, faixa)
        for faixa in faixas
    )

    colunas.append((HeadersExcelConsolidado.MANHA.value, faixas_etarias_ativas[2].id))
    colunas.append((HeadersExcelConsolidado.MANHA.value, faixas_etarias_ativas[4].id))

    colunas.append((HeadersExcelConsolidado.TARDE.value, faixas_etarias_ativas[3].id))
    colunas.append((HeadersExcelConsolidado.TARDE.value, faixas_etarias_ativas[6].id))

    colunas.append((DIETA_ESPECIAL_TIPO_A, faixas_etarias_ativas[2].id))
    colunas.append((DIETA_ESPECIAL_TIPO_B, faixas_etarias_ativas[3].id))

    return colunas


@pytest.fixture
def mock_linhas_cei():
    return [
        [
            constants.TIPO_UNIDADE_CEI_DIRET,
            "765432",
            constants.NomesParaTesteEscola.CEI_DIRET_TESTE.value,
            80.0,
            80.0,
            80.0,
            80.0,
            80.0,
            80.0,
            80.0,
            80.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            80.0,
            80.0,
            80.0,
            80.0,
            80.0,
            80.0,
            80.0,
            80.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            8.0,
            80.0,
            60.0,
            60.0,
            80.0,
            8.0,
            4.0,
        ]
    ]


@pytest.fixture
def informacoes_excel_writer_cei(
    relatorio_consolidado_xlsx_cei, mock_colunas_cei, mock_linhas_cei
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {relatorio_consolidado_xlsx_cei.mes}-{ relatorio_consolidado_xlsx_cei.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)
    df = cei_insere_tabela(aba, mock_colunas_cei, mock_linhas_cei, writer)
    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def solicitacao_relatorio_consolidado_grupo_cemei(escola_cemei):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_cemei,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


@pytest.fixture
def solicitacao_escola_ceu_cemei(escola_ceu_cemei):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_ceu_cemei,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


def _cria_valores_dia_05_programas_cemei(
    dia,
    solicitacao_alimentacao,
    medicao_programas_e_projetos,
    faixas_etarias_ativas,
    categoria_medicao_solicitacoes_alimentacao,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_b,
):
    for campo in ["kit_lanche", "lanche_emergencial"]:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo=campo,
            medicao=solicitacao_alimentacao,
            categoria_medicao=categoria_medicao_solicitacoes_alimentacao,
            valor="5",
        )
    for campo in [
        "numero_de_alunos",
        "frequencia",
        "dietas_autorizadas",
        "lanche",
        "lanche_4h",
        "refeicao",
        "sobremesa",
    ]:
        if campo not in ["numero_de_alunos", "refeicao", "sobremesa"]:
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=medicao_programas_e_projetos,
                categoria_medicao=categoria_medicao_dieta_a,
                valor=1,
            )
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=medicao_programas_e_projetos,
                categoria_medicao=categoria_medicao_dieta_b,
                valor=1,
            )
        if campo != "dietas_autorizadas":
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=medicao_programas_e_projetos,
                categoria_medicao=categoria_medicao,
                valor=1,
                faixa_etaria=faixas_etarias_ativas[0],
            )


def _cria_valores_frequencia_cemei(dia, medicoes, faixas_etarias_ativas, categorias):
    for medicao in medicoes:
        for faixa in faixas_etarias_ativas:
            for categoria, valor in categorias:
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo="frequencia",
                    medicao=medicao,
                    categoria_medicao=categoria,
                    valor=valor,
                    faixa_etaria=faixa,
                )


def _cria_valores_infantil_cemei(
    dia,
    medicoes_infantil,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_b,
    categoria_medicao_dieta_a_enteral_aminoacidos,
):
    for medicao in medicoes_infantil:
        for campo in ["lanche", "lanche_4h", "refeicao", "sobremesa"]:
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=medicao,
                categoria_medicao=categoria_medicao,
                valor="30",
            )
            if campo in ["lanche", "lanche_4h"]:
                for categoria in [
                    categoria_medicao_dieta_a,
                    categoria_medicao_dieta_b,
                    categoria_medicao_dieta_a_enteral_aminoacidos,
                ]:
                    baker.make(
                        "ValorMedicao",
                        dia=dia,
                        nome_campo=campo,
                        medicao=medicao,
                        categoria_medicao=categoria,
                        valor=1,
                    )
            elif campo == "refeicao":
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo=campo,
                    medicao=medicao,
                    categoria_medicao=categoria_medicao_dieta_a_enteral_aminoacidos,
                    valor=1,
                )


@pytest.fixture
def grupos_infantis_cemei(
    grupo_infantil_integral,
    grupo_infantil_manha,
    grupo_infantil_tarde,
):
    return {
        "integral": grupo_infantil_integral,
        "manha": grupo_infantil_manha,
        "tarde": grupo_infantil_tarde,
    }


@pytest.fixture
def relatorio_consolidado_xlsx_cemei(
    solicitacao_relatorio_consolidado_grupo_cemei,
    periodo_escolar_integral,
    periodo_escolar_parcial,
    faixas_etarias_ativas,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    categoria_medicao_dieta_b,
    grupos_infantis_cemei,
    grupo_solicitacoes_alimentacao,
    grupo_programas_e_projetos,
    categoria_medicao_solicitacoes_alimentacao,
):
    medicao_integral = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cemei,
        periodo_escolar=periodo_escolar_integral,
    )
    medicao_parcial = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cemei,
        periodo_escolar=periodo_escolar_parcial,
    )

    medicao_infantil_integral = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cemei,
        grupo=grupos_infantis_cemei["integral"],
    )
    medicao_infantil_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cemei,
        grupo=grupos_infantis_cemei["manha"],
    )
    medicao_infantil_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cemei,
        grupo=grupos_infantis_cemei["tarde"],
    )

    solicitacao_alimentacao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cemei,
        grupo=grupo_solicitacoes_alimentacao,
    )
    medicao_programas_e_projetos = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_cemei,
        grupo=grupo_programas_e_projetos,
    )

    for dia in ["01", "02", "03", "04", "05"]:
        if dia == "05":
            _cria_valores_dia_05_programas_cemei(
                dia=dia,
                solicitacao_alimentacao=solicitacao_alimentacao,
                medicao_programas_e_projetos=medicao_programas_e_projetos,
                faixas_etarias_ativas=faixas_etarias_ativas,
                categoria_medicao_solicitacoes_alimentacao=(
                    categoria_medicao_solicitacoes_alimentacao
                ),
                categoria_medicao=categoria_medicao,
                categoria_medicao_dieta_a=categoria_medicao_dieta_a,
                categoria_medicao_dieta_b=categoria_medicao_dieta_b,
            )

        _cria_valores_frequencia_cemei(
            dia=dia,
            medicoes=[medicao_integral, medicao_parcial],
            faixas_etarias_ativas=faixas_etarias_ativas,
            categorias=[
                (categoria_medicao, 20),
                (categoria_medicao_dieta_a, 2),
                (categoria_medicao_dieta_b, 3),
            ],
        )
        _cria_valores_infantil_cemei(
            dia=dia,
            medicoes_infantil=[
                medicao_infantil_integral,
                medicao_infantil_manha,
                medicao_infantil_tarde,
            ],
            categoria_medicao=categoria_medicao,
            categoria_medicao_dieta_a=categoria_medicao_dieta_a,
            categoria_medicao_dieta_b=categoria_medicao_dieta_b,
            categoria_medicao_dieta_a_enteral_aminoacidos=(
                categoria_medicao_dieta_a_enteral_aminoacidos
            ),
        )

    return solicitacao_relatorio_consolidado_grupo_cemei


@pytest.fixture
def mock_query_params_excel_cemei(solicitacao_relatorio_consolidado_grupo_cemei):
    grupo_escolar = baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_2,
        uuid="012dc7a2-eb11-4000-96b9-e3c5130dc64c",
        tipos_unidades=[
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEMEI.value,
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_CEMEI.value,
            ),
        ],
    )
    return {
        "dre": solicitacao_relatorio_consolidado_grupo_cemei.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_escolar,
        "mes": solicitacao_relatorio_consolidado_grupo_cemei.mes,
        "ano": solicitacao_relatorio_consolidado_grupo_cemei.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_relatorio_consolidado_grupo_cemei.escola.lote.uuid,
        "lotes": [solicitacao_relatorio_consolidado_grupo_cemei.escola.lote.uuid],
    }


@pytest.fixture
def mock_colunas_cemei(faixas_etarias_ativas):
    colunas = [
        (GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO, "kit_lanche"),
        (GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO, "lanche_emergencial"),
    ]
    faixas = [faixa.id for faixa in faixas_etarias_ativas]

    colunas.extend((HeadersExcelConsolidado.INTEGRAL.value, faixa) for faixa in faixas)
    colunas.extend(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_A_INTEGRAL.value, faixa)
        for faixa in faixas
    )
    colunas.extend(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_B_INTEGRAL.value, faixa)
        for faixa in faixas
    )
    colunas.extend((HeadersExcelConsolidado.PARCIAL.value, faixa) for faixa in faixas)
    colunas.extend(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_A_PARCIAL.value, faixa)
        for faixa in faixas
    )
    colunas.extend(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_B_PARCIAL.value, faixa)
        for faixa in faixas
    )

    for periodo in [
        GrupoMedicao.INFANTIL_INTEGRAL,
        GrupoMedicao.INFANTIL_MANHA,
        GrupoMedicao.INFANTIL_TARDE,
    ]:
        for campo in [
            "lanche",
            "lanche_4h",
            "refeicao",
            "total_refeicoes_pagamento",
            "sobremesa",
            "total_sobremesas_pagamento",
        ]:
            colunas.append((periodo, campo))

    colunas.append(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_A_INFANTIL.value, "lanche")
    )
    colunas.append(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_A_INFANTIL.value, "lanche_4h")
    )
    colunas.append(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_A_INFANTIL.value, "refeicao")
    )
    colunas.append(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_B_INFANTIL.value, "lanche")
    )
    colunas.append(
        (HeadersExcelConsolidado.DIETA_ESPECIAL_TIPO_B_INFANTIL.value, "lanche_4h")
    )

    return colunas


@pytest.fixture
def mock_linhas_cemei():
    return [
        [
            constants.TIPOS_UNIDADE_ESCOLAR.CEMEI.value,
            "543210",
            constants.NomesParaTesteEscola.CEMEI_TESTE.value,
            5.0,
            5.0,
            100.0,
            100.0,
            100.0,
            100.0,
            100.0,
            100.0,
            100.0,
            100.0,
            10.0,
            10.0,
            10.0,
            10.0,
            10.0,
            10.0,
            10.0,
            10.0,
            15.0,
            15.0,
            15.0,
            15.0,
            15.0,
            15.0,
            15.0,
            15.0,
            100.0,
            100.0,
            100.0,
            100.0,
            100.0,
            100.0,
            100.0,
            100.0,
            10.0,
            10.0,
            10.0,
            10.0,
            10.0,
            10.0,
            10.0,
            10.0,
            15.0,
            15.0,
            15.0,
            15.0,
            15.0,
            15.0,
            15.0,
            15.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            150.0,
            30.0,
            30.0,
            15.0,
            15.0,
            15.0,
        ]
    ]


@pytest.fixture
def informacoes_excel_writer_cemei(
    relatorio_consolidado_xlsx_cemei, mock_colunas_cemei, mock_linhas_cemei
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {relatorio_consolidado_xlsx_cemei.mes}-{ relatorio_consolidado_xlsx_cemei.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)
    df = cemei_insere_tabela(aba, mock_colunas_cemei, mock_linhas_cemei, writer)
    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def solicitacao_escola_emebs():
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=baker.make("Escola", nome="EMEBS PRIMEIRA"),
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


@pytest.fixture
def solicitacao_relatorio_consolidado_grupo_emebs(escola_emebs):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_emebs,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


def _cria_valores_medicao_emebs_turma(
    dia,
    medicao,
    turma,
    eh_programas,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_b,
    categoria_medicao_dieta_a_enteral_aminoacidos,
):
    if eh_programas:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo="numero_de_alunos",
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor="90",
            infantil_ou_fundamental=turma,
        )
    else:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo="matriculados",
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor="90",
            infantil_ou_fundamental=turma,
        )
    baker.make(
        "ValorMedicao",
        dia=dia,
        nome_campo="frequencia",
        medicao=medicao,
        categoria_medicao=categoria_medicao,
        valor="80",
        infantil_ou_fundamental=turma,
    )
    _cria_valores_medicao_emebs_turma_alimentacao(
        dia,
        medicao,
        turma,
        categoria_medicao,
        categoria_medicao_dieta_a,
        categoria_medicao_dieta_b,
        categoria_medicao_dieta_a_enteral_aminoacidos,
    )


def _cria_valores_medicao_emebs_turma_alimentacao(
    dia,
    medicao,
    turma,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_b,
    categoria_medicao_dieta_a_enteral_aminoacidos,
):
    for campo in ["lanche", "lanche_4h", "refeicao", "sobremesa"]:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo=campo,
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor="70",
            infantil_ou_fundamental=turma,
        )
        if campo in ["lanche", "lanche_4h"]:
            for categoria in [
                categoria_medicao_dieta_a,
                categoria_medicao_dieta_b,
                categoria_medicao_dieta_a_enteral_aminoacidos,
            ]:
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo=campo,
                    medicao=medicao,
                    categoria_medicao=categoria,
                    valor=1,
                    infantil_ou_fundamental=turma,
                )
        elif campo == "refeicao":
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=medicao,
                categoria_medicao=categoria_medicao_dieta_a_enteral_aminoacidos,
                valor=1,
                infantil_ou_fundamental=turma,
            )


def _cria_valores_medicao_emebs_por_dia(
    dia,
    medicoes,
    medicao_noite,
    medicao_programas_e_projetos,
    solicitacao_alimentacao,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    categoria_medicao_dieta_b,
    categoria_medicao_solicitacoes_alimentacao,
):
    if dia == "05":
        for campo in ["kit_lanche", "lanche_emergencial"]:
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=solicitacao_alimentacao,
                categoria_medicao=categoria_medicao_solicitacoes_alimentacao,
                valor="5",
                infantil_ou_fundamental="FUNDAMENTAL",
            )

    for medicao in medicoes:
        for turma in ["INFANTIL", "FUNDAMENTAL"]:
            if medicao == medicao_noite and turma == "INFANTIL":
                continue
            _cria_valores_medicao_emebs_turma(
                dia=dia,
                medicao=medicao,
                turma=turma,
                eh_programas=medicao == medicao_programas_e_projetos,
                categoria_medicao=categoria_medicao,
                categoria_medicao_dieta_a=categoria_medicao_dieta_a,
                categoria_medicao_dieta_b=categoria_medicao_dieta_b,
                categoria_medicao_dieta_a_enteral_aminoacidos=(
                    categoria_medicao_dieta_a_enteral_aminoacidos
                ),
            )


@pytest.fixture
def relatorio_consolidado_xlsx_emebs(
    solicitacao_relatorio_consolidado_grupo_emebs,
    periodo_escolar_manha,
    periodo_escolar_tarde,
    periodo_escolar_integral,
    periodo_escolar_noite,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    categoria_medicao_dieta_b,
    grupo_solicitacoes_alimentacao,
    categoria_medicao_solicitacoes_alimentacao,
    grupo_programas_e_projetos,
):
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emebs,
        periodo_escolar=periodo_escolar_manha,
    )
    medicao_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emebs,
        periodo_escolar=periodo_escolar_tarde,
    )

    medicao_integral = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emebs,
        periodo_escolar=periodo_escolar_integral,
    )

    medicao_noite = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emebs,
        periodo_escolar=periodo_escolar_noite,
    )

    medicao_programas_e_projetos = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emebs,
        grupo=grupo_programas_e_projetos,
    )
    solicitacao_alimentacao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emebs,
        grupo=grupo_solicitacoes_alimentacao,
    )

    for dia in ["01", "02", "03", "04", "05"]:
        _cria_valores_medicao_emebs_por_dia(
            dia=dia,
            medicoes=[
                medicao_manha,
                medicao_tarde,
                medicao_integral,
                medicao_noite,
                medicao_programas_e_projetos,
            ],
            medicao_noite=medicao_noite,
            medicao_programas_e_projetos=medicao_programas_e_projetos,
            solicitacao_alimentacao=solicitacao_alimentacao,
            categoria_medicao=categoria_medicao,
            categoria_medicao_dieta_a=categoria_medicao_dieta_a,
            categoria_medicao_dieta_a_enteral_aminoacidos=(
                categoria_medicao_dieta_a_enteral_aminoacidos
            ),
            categoria_medicao_dieta_b=categoria_medicao_dieta_b,
            categoria_medicao_solicitacoes_alimentacao=(
                categoria_medicao_solicitacoes_alimentacao
            ),
        )

    return solicitacao_relatorio_consolidado_grupo_emebs


@pytest.fixture
def mock_query_params_excel_emebs(solicitacao_relatorio_consolidado_grupo_emebs):
    grupo_escolar = baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_5,
        uuid="172a2ae6-c417-49d3-91d3-a2dae3d8a56b",
        tipos_unidades=[
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEBS.value,
            ),
        ],
    )
    return {
        "dre": solicitacao_relatorio_consolidado_grupo_emebs.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_escolar,
        "mes": solicitacao_relatorio_consolidado_grupo_emebs.mes,
        "ano": solicitacao_relatorio_consolidado_grupo_emebs.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_relatorio_consolidado_grupo_emebs.escola.lote.uuid,
        "lotes": [solicitacao_relatorio_consolidado_grupo_emebs.escola.lote.uuid],
    }


@pytest.fixture
def mock_colunas_emebs():
    colunas = [
        ("", GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO, "lanche_emergencial"),
        ("", GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO, "kit_lanche"),
    ]

    for turma in ["INFANTIL", "FUNDAMENTAL"]:
        for periodo in [
            "MANHA",
            "TARDE",
            "INTEGRAL",
            "NOITE",
            GrupoMedicao.PROGRAMAS_E_PROJETOS,
        ]:
            if turma == "INFANTIL" and periodo == "NOITE":
                continue

            for campo in [
                "lanche",
                "lanche_4h",
                "refeicao",
                "total_refeicoes_pagamento",
                "sobremesa",
                "total_sobremesas_pagamento",
            ]:
                if (
                    periodo == GrupoMedicao.PROGRAMAS_E_PROJETOS
                    and campo == "sobremesa"
                ):
                    continue
                colunas.append((turma, periodo, campo))

        colunas.append((turma, DIETA_ESPECIAL_TIPO_A, "lanche"))
        colunas.append((turma, DIETA_ESPECIAL_TIPO_A, "lanche_4h"))
        colunas.append((turma, DIETA_ESPECIAL_TIPO_A, "refeicao"))
        colunas.append((turma, DIETA_ESPECIAL_TIPO_B, "lanche"))
        colunas.append((turma, DIETA_ESPECIAL_TIPO_B, "lanche_4h"))
    return colunas


@pytest.fixture
def mock_linhas_emebs():
    return [
        [
            constants.TIPOS_UNIDADE_ESCOLAR.EMEBS.value,
            "000329",
            "EMEBS TESTE",
            5.0,
            5.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            350.0,
            40.0,
            40.0,
            20.0,
            20.0,
            20.0,
            350.0,
            350.0,
            350.0,
            350,
            350.0,
            350,
            350.0,
            350.0,
            350.0,
            350,
            350.0,
            350,
            350.0,
            350.0,
            350.0,
            350,
            350.0,
            350,
            350.0,
            350.0,
            350.0,
            350,
            350.0,
            350,
            350.0,
            350.0,
            350.0,
            350,
            350,
            50.0,
            50.0,
            25.0,
            25.0,
            25.0,
        ]
    ]


@pytest.fixture
def informacoes_excel_writer_emebs(
    relatorio_consolidado_xlsx_emebs, mock_colunas_emebs, mock_linhas_emebs
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {relatorio_consolidado_xlsx_emebs.mes}-{ relatorio_consolidado_xlsx_emebs.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)
    df = emebs_insere_tabela(aba, mock_colunas_emebs, mock_linhas_emebs, writer)
    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def solicitacao_sem_lancamento(solicitacao_relatorio_consolidado_grupo_emef, usuario):
    medicao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_grupo_emef,
        periodo_escolar=baker.make("PeriodoEscolar", nome="MANHA"),
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_SEM_LANCAMENTOS,
        grupo=None,
    )
    kwargs = {"justificativa": "Não houve aula no período"}
    solicitacao_relatorio_consolidado_grupo_emef.salvar_log_transicao(
        LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_CODAE, usuario, **kwargs
    )
    medicao.salvar_log_transicao(
        LogSolicitacoesUsuario.MEDICAO_SEM_LANCAMENTOS, usuario, **kwargs
    )

    return solicitacao_relatorio_consolidado_grupo_emef


@pytest.fixture
def solicitacao_sem_lancamento_com_correcao(solicitacao_sem_lancamento, usuario):
    kwargs = {"justificativa": "Houve alimentação ofertadada nesse período"}
    solicitacao_sem_lancamento.status = (
        SolicitacaoMedicaoInicialWorkflow.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
    )
    solicitacao_sem_lancamento.save()
    solicitacao_sem_lancamento.salvar_log_transicao(
        LogSolicitacoesUsuario.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE,
        usuario,
        **kwargs,
    )
    return solicitacao_sem_lancamento


@pytest.fixture
def medicao_sem_lancamento_com_correcao(
    solicitacao_sem_lancamento_com_correcao, usuario
):
    kwargs = {"justificativa": "Houve alimentação ofertadada nesse período"}
    medicao = solicitacao_sem_lancamento_com_correcao.medicoes.first()
    medicao.status = (
        SolicitacaoMedicaoInicialWorkflow.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
    )
    medicao.save()
    medicao.salvar_log_transicao(
        LogSolicitacoesUsuario.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE,
        usuario,
        **kwargs,
    )

    return solicitacao_sem_lancamento_com_correcao


@pytest.fixture
def mock_exportacao_relatorio_adesao(diretoria_regional, escola):
    lotes = [baker.make("Lote", nome=f"Lote {i:02d}") for i in range(1, 4)]

    resultados = {
        "MANHA": {
            "LANCHE": {
                "total_servido": 140,
                "total_frequencia": 755,
                "total_adesao": 0.1854,
            },
            "SOBREMESA": {
                "total_servido": 140,
                "total_frequencia": 755,
                "total_adesao": 0.1854,
            },
        },
        "TARDE": {
            "LANCHE": {
                "total_servido": 130,
                "total_frequencia": 745,
                "total_adesao": 0.1745,
            },
            "SOBREMESA": {
                "total_servido": 250,
                "total_frequencia": 745,
                "total_adesao": 0.3356,
            },
        },
    }

    query_params = {
        "mes_ano": "03_2025",
        "diretoria_regional": str(diretoria_regional.uuid),
        constants.PayloadVariaveis.LOTES.value: str(lotes[2].uuid),
        "escola": f"{escola.codigo_eol} - {escola.nome} - 3567-2",
        "periodo_lancamento_de": "05/03/2025",
        "periodo_lancamento_ate": "15/03/2025",
        "lotes": [str(lote.uuid) for lote in lotes],
    }
    return resultados, query_params


@pytest.fixture
def mock_exportacao_informacoes_excel_writer():
    arquivo = BytesIO()
    aba = "Relatório de Adesão"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)

    colunas = [
        "Tipo de Alimentação",
        "Total de Alimentações Servidas",
        "Número Total de Frequência",
        "% de Adesão",
    ]
    try:
        yield colunas, aba, writer, workbook, worksheet, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def solicitacao_medicao_informacoes_basicas(escola):
    solicitacao_medicao_inicial = baker.make(
        "SolicitacaoMedicaoInicial",
        uuid="7f7c79ec-bb92-11ee-ad73-5f84fbd2a2f0",
        mes="10",
        ano=2023,
        escola=escola,
    )
    contagem = baker.make("TipoContagemAlimentacao", nome="Catraca")
    responsavel = baker.make(
        MODEL_MEDICAO_RESPONSAVEL, nome="REsponsavel 1", rf="1256387"
    )
    solicitacao_medicao_inicial.tipos_contagem_alimentacao.set([contagem])
    solicitacao_medicao_inicial.responsaveis.set([responsavel])

    return solicitacao_medicao_inicial


@pytest.fixture
def mock_request():
    request = MagicMock()
    request.user = MagicMock()
    request.user.vinculo_atual.perfil.nome = None
    request.user.vinculo_atual.content_type.model = None
    return request


@pytest.fixture
def solicitacao_relatorio_consolidado_escola_cieja(escola_cieja):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_cieja,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )


@pytest.fixture
def relatorio_consolidado_xlsx_cieja(
    solicitacao_relatorio_consolidado_escola_cieja,
    periodo_escolar_manha,
    periodo_escolar_tarde,
    grupo_solicitacoes_alimentacao,
    grupo_programas_e_projetos,
    categoria_medicao,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_b,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    categoria_medicao_solicitacoes_alimentacao,
):
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_escola_cieja,
        periodo_escolar=periodo_escolar_manha,
    )

    medicao_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_escola_cieja,
        periodo_escolar=periodo_escolar_tarde,
    )

    medicao_programas_projetos = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_escola_cieja,
        grupo=grupo_programas_e_projetos,
    )

    medicao_solicitacao_alimentacao = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_relatorio_consolidado_escola_cieja,
        grupo=grupo_solicitacoes_alimentacao,
    )

    categorias_dieta = [
        categoria_medicao_dieta_a,
        categoria_medicao_dieta_b,
        categoria_medicao_dieta_a_enteral_aminoacidos,
    ]

    for dia in ["01", "02", "03", "04", "05"]:
        _criar_valores_medicao_periodos(
            dia,
            [medicao_manha, medicao_tarde],
            categoria_medicao,
            categorias_dieta,
            categoria_medicao_dieta_a_enteral_aminoacidos,
        )

        if dia in ["02", "03"]:
            _criar_valores_programas_projetos(
                dia, medicao_programas_projetos, categoria_medicao
            )

        if dia == "05":
            _criar_valores_solicitacao_alimentacao(
                dia,
                medicao_solicitacao_alimentacao,
                categoria_medicao_solicitacoes_alimentacao,
            )

    return solicitacao_relatorio_consolidado_escola_cieja


def _criar_valores_medicao_periodos(
    dia, medicoes, categoria_medicao, categorias_dieta, categoria_dieta_enteral
):
    for medicao in medicoes:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo="matriculados",
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor="40",
        )

        for campo in ["lanche", "lanche_4h", "refeicao", "sobremesa"]:
            baker.make(
                "ValorMedicao",
                dia=dia,
                nome_campo=campo,
                medicao=medicao,
                categoria_medicao=categoria_medicao,
                valor="30",
            )

            if campo in ["lanche", "lanche_4h"]:
                _criar_valores_dieta(dia, campo, medicao, categorias_dieta)
            elif campo == "refeicao":
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    nome_campo=campo,
                    medicao=medicao,
                    categoria_medicao=categoria_dieta_enteral,
                    valor="4",
                )


def _criar_valores_dieta(dia, campo, medicao, categorias_dieta):
    for categoria in categorias_dieta:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo=campo,
            medicao=medicao,
            categoria_medicao=categoria,
            valor="4",
        )


def _criar_valores_programas_projetos(dia, medicao, categoria_medicao):
    for campo in ["numero_de_alunos", "frequencia", "lanche_4h"]:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo=campo,
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor="10",
        )


def _criar_valores_solicitacao_alimentacao(dia, medicao, categoria_medicao):
    for campo in ["kit_lanche", "lanche_emergencial"]:
        baker.make(
            "ValorMedicao",
            dia=dia,
            nome_campo=campo,
            medicao=medicao,
            categoria_medicao=categoria_medicao,
            valor="5",
        )


@pytest.fixture
def mock_query_params_excel_cieja_cmct(solicitacao_relatorio_consolidado_escola_cieja):

    grupo_escolar = baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_6,
        uuid="ee9abe61-e1c4-48fb-8b53-ffd2cef00458",
        tipos_unidades=[
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CIEJA.value,
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CMCT.value,
            ),
        ],
    )
    return {
        "dre": solicitacao_relatorio_consolidado_escola_cieja.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_escolar,
        "mes": solicitacao_relatorio_consolidado_escola_cieja.mes,
        "ano": solicitacao_relatorio_consolidado_escola_cieja.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_relatorio_consolidado_escola_cieja.escola.lote.uuid,
        "lotes": [solicitacao_relatorio_consolidado_escola_cieja.escola.lote.uuid],
    }


@pytest.fixture
def mock_colunas_cieja():

    colunas = [
        (GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO, "kit_lanche"),
        (GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO, "lanche_emergencial"),
    ]
    for periodo in [
        "MANHA",
        "TARDE",
    ]:
        for campo in [
            "lanche",
            "lanche_4h",
            "refeicao",
            "total_refeicoes_pagamento",
            "sobremesa",
            "total_sobremesas_pagamento",
        ]:
            colunas.append((periodo, campo))

    colunas.append((PROGRAMAS_E_PROOJETOS, "lanche_4h"))
    colunas.append((PROGRAMAS_E_PROOJETOS, "total_refeicoes_pagamento"))
    colunas.append((PROGRAMAS_E_PROOJETOS, "total_sobremesas_pagamento"))
    colunas.append((DIETA_ESPECIAL_TIPO_A, "lanche"))
    colunas.append((DIETA_ESPECIAL_TIPO_A, "lanche_4h"))
    colunas.append((DIETA_ESPECIAL_TIPO_A, "refeicao"))
    colunas.append((DIETA_ESPECIAL_TIPO_B, "lanche"))
    colunas.append((DIETA_ESPECIAL_TIPO_B, "lanche_4h"))

    return colunas


@pytest.fixture
def mock_linhas_cieja():
    return [
        [
            constants.TIPOS_UNIDADE_ESCOLAR.CIEJA.value,
            "111329",
            "CIEJA TESTE",
            5,
            5,
            150,
            150,
            150,
            150,
            150,
            150,
            150,
            150,
            150,
            150,
            150,
            150,
            20,
            0,
            0,
            80,
            80,
            40,
            40,
            40,
        ]
    ]


@pytest.fixture
def informacoes_excel_writer_cieja_cmct(
    relatorio_consolidado_xlsx_cieja, mock_colunas_cieja, mock_linhas_cieja
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {relatorio_consolidado_xlsx_cieja.mes}-{ relatorio_consolidado_xlsx_cieja.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)
    df = cieja_cmct_insere_tabela(aba, mock_colunas_cieja, mock_linhas_cieja, writer)
    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def payload_create_parametrizacao_financeira_cei(
    edital,
    escola_ceu_gestao,
    faixas_etarias_ativas,
    tipo_unidade_escolar_cei,
    tipo_unidade_escolar_cci,
    tipo_unidade_escolar_cei_ceu,
    periodo_escolar_integral,
    periodo_escolar_parcial,
):
    grupo_escolar_cei = baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_1,
        uuid="5bd9ad5c-e0ab-4812-b2b6-336fc8988960",
        tipos_unidades=[
            tipo_unidade_escolar_cei,
            tipo_unidade_escolar_cci,
            tipo_unidade_escolar_cei_ceu,
        ],
    )

    return {
        "edital": edital.uuid,
        "legenda": "Legenda teste",
        "lote": escola_ceu_gestao.lote.uuid,
        "grupo_unidade_escolar": grupo_escolar_cei.uuid,
        "data_inicial": "2025-10-01",
        "data_final": "2025-10-30",
        "tabelas": [
            {
                "nome": StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
                "valores": [
                    {
                        "faixa_etaria": faixa.uuid,
                        "nome_campo": str(faixa).lower().replace(" ", "_"),
                        "tipo_valor": tipo,
                        "valor": 1,
                    }
                    for faixa in faixas_etarias_ativas
                    for tipo in ["REAJUSTE", "UNITARIO"]
                ],
                "periodo_escolar": periodo_escolar_integral.nome,
            },
            {
                "nome": StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
                "valores": [
                    {
                        "faixa_etaria": faixa.uuid,
                        "nome_campo": str(faixa).lower().replace(" ", "_"),
                        "tipo_valor": tipo,
                        "valor": 1,
                    }
                    for faixa in faixas_etarias_ativas
                    for tipo in ["REAJUSTE", "UNITARIO"]
                ],
                "periodo_escolar": periodo_escolar_parcial.nome,
            },
            {
                "nome": StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
                "valores": [
                    {
                        "faixa_etaria": faixa.uuid,
                        "nome_campo": str(faixa).lower().replace(" ", "_"),
                        "tipo_valor": tipo,
                        "valor": 1,
                    }
                    for faixa in faixas_etarias_ativas
                    for tipo in ["REAJUSTE", "UNITARIO"]
                ],
                "periodo_escolar": periodo_escolar_integral.nome,
            },
            {
                "nome": StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
                "valores": [
                    {
                        "faixa_etaria": faixa.uuid,
                        "nome_campo": str(faixa).lower().replace(" ", "_"),
                        "tipo_valor": tipo,
                        "valor": 1,
                    }
                    for faixa in faixas_etarias_ativas
                    for tipo in ["REAJUSTE", "UNITARIO"]
                ],
                "periodo_escolar": periodo_escolar_parcial.nome,
            },
            {
                "nome": StringsParametrizacaoFinanceiraTabela.DIETA_B.value,
                "valores": [
                    {
                        "faixa_etaria": faixa.uuid,
                        "nome_campo": str(faixa).lower().replace(" ", "_"),
                        "tipo_valor": tipo,
                        "valor": 1,
                    }
                    for faixa in faixas_etarias_ativas
                    for tipo in ["REAJUSTE", "UNITARIO"]
                ],
                "periodo_escolar": periodo_escolar_integral.nome,
            },
            {
                "nome": StringsParametrizacaoFinanceiraTabela.DIETA_B.value,
                "valores": [
                    {
                        "faixa_etaria": faixa.uuid,
                        "nome_campo": str(faixa).lower().replace(" ", "_"),
                        "tipo_valor": tipo,
                        "valor": 1,
                    }
                    for faixa in faixas_etarias_ativas
                    for tipo in ["REAJUSTE", "UNITARIO"]
                ],
                "periodo_escolar": periodo_escolar_parcial.nome,
            },
        ],
    }


@pytest.fixture
def solicitacoes_cei_relatorio_unificado(
    escola_cci,
    escola_cei,
    periodo_escolar_manha,
    categoria_medicao,
    faixas_etarias_ativas,
):
    solicitacao_cci = baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_cci,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )
    medicao_cci = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_cci,
        periodo_escolar=periodo_escolar_manha,
        grupo=None,
    )
    solicitacao_cei = baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola_cei,
        mes="04",
        ano="2025",
        status=SolicitacaoMedicaoInicialWorkflow.MEDICAO_APROVADA_PELA_CODAE,
    )
    medicao_cei = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_cei,
        periodo_escolar=periodo_escolar_manha,
        grupo=None,
    )
    for dia in range(1, 31):
        for faixa in faixas_etarias_ativas:
            for campo in ["frequencia", "matriculados"]:
                baker.make(
                    "ValorMedicao",
                    dia=f"{dia:02d}",
                    nome_campo=campo,
                    medicao=medicao_cei,
                    categoria_medicao=categoria_medicao,
                    valor=10,
                    faixa_etaria=faixa,
                )
                baker.make(
                    "ValorMedicao",
                    dia=f"{dia:02d}",
                    nome_campo=campo,
                    medicao=medicao_cci,
                    categoria_medicao=categoria_medicao,
                    valor=10,
                    faixa_etaria=faixa,
                )

    return [solicitacao_cci, solicitacao_cei]


@pytest.fixture
def pdf_real_monkeypatch(monkeypatch):
    """Substitui os módulos reais por um gerador de PDF válido para testes."""
    from io import BytesIO

    from pypdf import PdfWriter

    def gerar_pdf_fake(_):
        buffer = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(buffer)
        return buffer.getvalue()

    monkeypatch.setattr(
        "src.relatorios.relatorios.relatorio_solicitacao_medicao_por_escola",
        gerar_pdf_fake,
    )
    monkeypatch.setattr(
        "src.relatorios.relatorios.relatorio_solicitacao_medicao_por_escola_cei",
        gerar_pdf_fake,
    )


@pytest.fixture
def usuario_admin(django_user_model):
    return django_user_model.objects.create_user(
        username="system@admin.com",
        password="password",
        email="system@admin.com",
        registro_funcional="147852",
    )


@pytest.fixture
def solicitacao_log_medicao_usuario_system(usuario_admin, escola):
    solicitacao = baker.make(
        SolicitacaoMedicaoInicial, mes="03", ano="2024", escola=escola
    )
    baker.make(
        LogSolicitacoesUsuario,
        usuario=usuario_admin,
        uuid_original=solicitacao.uuid,
        criado_em=datetime.datetime(2024, 3, 1, 0, 0, 45),
    )
    contagem = baker.make("TipoContagemAlimentacao", nome="Catraca")
    responsavel = baker.make(
        MODEL_MEDICAO_RESPONSAVEL, nome="REsponsavel 1", rf="1256387"
    )
    solicitacao.tipos_contagem_alimentacao.set([contagem])
    solicitacao.responsaveis.set([responsavel])
    return solicitacao


@pytest.fixture
def solicitacao_logs_medicao_outro_usuario(usuario_diretoria_regional):
    usuario, _ = usuario_diretoria_regional
    solicitacao = baker.make(SolicitacaoMedicaoInicial)
    baker.make(
        LogSolicitacoesUsuario,
        usuario=usuario,
        uuid_original=solicitacao.uuid,
        criado_em=datetime.datetime(2024, 3, 10, 20, 50, 12),
    )
    return solicitacao


@pytest.fixture
def solicitacao_dias_letivos_escola(
    escola, periodo_escolar_noite, periodo_escolar_integral
):
    solicitacao = baker.make(
        SolicitacaoMedicaoInicial, mes="11", ano="2025", escola=escola
    )
    for dia in range(1, 31):
        baker.make(
            "DiaCalendario",
            escola=escola,
            periodo_escolar=None,
            data=datetime.date(2025, 11, dia),
            dia_letivo=True,
        )
        dia_letivo = False if dia in [11, 12] else True
        baker.make(
            "DiaCalendario",
            escola=escola,
            periodo_escolar=periodo_escolar_noite,
            data=datetime.date(2025, 11, dia),
            dia_letivo=dia_letivo,
        )
        log = baker.make(
            "LogAlunosMatriculadosPeriodoEscola",
            escola=escola,
            periodo_escolar=periodo_escolar_noite,
            tipo_turma=TipoTurma.REGULAR.name,
            quantidade_alunos=25,
        )
        log.criado_em = datetime.datetime(2025, 11, dia, 12, 0)
        log.save()
        baker.make(
            "DiaCalendario",
            escola=escola,
            periodo_escolar=periodo_escolar_integral,
            data=datetime.date(2025, 11, dia),
            dia_letivo=True,
        )
        log_integral = baker.make(
            "LogAlunosMatriculadosPeriodoEscola",
            escola=escola,
            periodo_escolar=periodo_escolar_integral,
            tipo_turma=TipoTurma.REGULAR.name,
            quantidade_alunos=25,
        )
        log_integral.criado_em = datetime.datetime(2025, 11, dia, 12, 0)
        log_integral.save()
    return solicitacao


@pytest.fixture
def vinculo_alimentacao_noturno(escola, periodo_escolar_noite):
    baker.make(
        "VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar",
        tipo_unidade_escolar=escola.tipo_unidade,
        periodo_escolar=periodo_escolar_noite,
        ativo=True,
    )


@pytest.fixture
def vinculo_alimentacao_integral(escola, periodo_escolar_integral):
    baker.make(
        "VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar",
        tipo_unidade_escolar=escola.tipo_unidade,
        periodo_escolar=periodo_escolar_integral,
        ativo=True,
    )


@pytest.fixture
def recreio_nas_ferias():
    return baker.make(
        "RecreioNasFerias",
        titulo="Recreio nas Férias - DEZ/2025",
        data_inicio=datetime.date(2025, 12, 10),
        data_fim=datetime.date(2025, 12, 30),
    )


@pytest.fixture
def solicitacao_recreio_nas_ferias(escola, recreio_nas_ferias):
    return baker.make(
        SolicitacaoMedicaoInicial,
        mes="12",
        ano="2025",
        escola=escola,
        recreio_nas_ferias=recreio_nas_ferias,
    )


@pytest.fixture
def solicitacao_recreio_incorreto(escola):
    return baker.make(
        SolicitacaoMedicaoInicial,
        mes="12",
        ano="2025",
        escola=escola,
        recreio_nas_ferias=baker.make(
            "RecreioNasFerias",
            titulo="Recreio nas Férias - DEZ/2025",
            data_inicio=datetime.date(2025, 12, 10),
            data_fim=datetime.date(2026, 1, 30),
        ),
    )


@pytest.fixture
def client_autenticado_vinculo_nutrimanifestacao(client, django_user_model):
    email = "nutri_manifestacao@test.com"
    password = constants.DJANGO_ADMIN_PASSWORD
    user = django_user_model.objects.create_user(
        username=email, password=password, email=email, registro_funcional="8888885"
    )
    perfil_nutrimanifestacao = baker.make(
        "Perfil",
        nome=constants.COORDENADOR_SUPERVISAO_NUTRICAO_MANIFESTACAO,
        ativo=True,
        uuid="106f5a1a-627f-4b69-bf0b-6a44f6fa08bb",
    )
    codae = baker.make(
        "Codae", nome="CODAE", uuid="78907a88-dca9-413b-a08f-aeefaedf2acc"
    )

    baker.make(
        "Vinculo",
        usuario=user,
        instituicao=codae,
        perfil=perfil_nutrimanifestacao,
        data_inicial=datetime.date.today(),
        ativo=True,
    )
    client.login(username=email, password=password)
    return client, user


@pytest.fixture
def solicitacao_medicao_inicial_valores_emef(
    escola,
    categoria_medicao,
    categoria_medicao_dieta_a,
    tipo_alimentacao_refeicao,
):
    tipo_contagem = baker.make("TipoContagemAlimentacao", nome="Fichas")
    periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
    periodo_noturno = baker.make("PeriodoEscolar", nome="NOITE")

    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=4,
        ano=2025,
        escola=escola,
        status="MEDICAO_APROVADA_PELA_CODAE",
    )
    solicitacao_medicao.tipos_contagem_alimentacao.set([tipo_contagem])

    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_manha,
    )
    medicao_noturno = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_noturno,
    )

    baker.make("Aluno", periodo_escolar=periodo_manha, escola=escola)

    categorias = [categoria_medicao, categoria_medicao_dieta_a]
    dias = ["01", "04"]

    for medicao in [medicao_manha, medicao_noturno]:
        for categoria in categorias:
            for dia in dias:
                baker.make(
                    "ValorMedicao",
                    dia=dia,
                    semana="1",
                    nome_campo="refeicao",
                    tipo_alimentacao=tipo_alimentacao_refeicao,
                    medicao=medicao,
                    categoria_medicao=categoria,
                    valor="05",
                )

    return solicitacao_medicao


@pytest.fixture
def medicoes_frequencia_zerada_emef(
    periodo_escolar_manha,
    periodo_escolar_tarde,
    escola,
    categoria_medicao,
    categoria_medicao_dieta_a,
    classificacao_dieta_tipo_a,
):
    escola.tipo_unidade.tem_somente_integral_e_parcial = False
    escola.save()

    ano = 2023
    mes = 4
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial", mes=mes, ano=ano, escola=escola
    )
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_escolar_manha,
    )
    medicao_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_escolar_tarde,
    )

    # log para os períodos escolares
    for periodo_escolar in [periodo_escolar_manha, periodo_escolar_tarde]:
        log = baker.make(
            "LogAlunosMatriculadosPeriodoEscola",
            escola=escola,
            periodo_escolar=periodo_escolar,
            quantidade_alunos=100,
            tipo_turma="REGULAR",
        )
        log.criado_em = datetime.date(ano, mes, 5)
        log.save()

        logq = baker.make(
            "AlunosMatriculadosPeriodoEscola",
            escola=escola,
            periodo_escolar=periodo_escolar,
            quantidade_alunos=100,
            tipo_turma="REGULAR",
        )
        logq.criado_em = datetime.date(ano, mes, 5)
        logq.save()

    # Categoria Alimentacao
    for medicao in [medicao_manha, medicao_tarde]:
        baker.make(
            "ValorMedicao",
            medicao=medicao,
            dia="05",
            nome_campo="frequencia",
            categoria_medicao=categoria_medicao,
            valor="0",
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao,
            dia="13",
            nome_campo="frequencia",
            categoria_medicao=categoria_medicao,
            valor="0",
        )
    baker.make(
        "ValorMedicao",
        medicao=medicao_manha,
        dia="20",
        nome_campo="frequencia",
        categoria_medicao=categoria_medicao,
        valor="0",
    )

    # Categoria Dieta A
    for periodo_escolar in [periodo_escolar_manha, periodo_escolar_tarde]:
        log_cinco = baker.make(
            "LogQuantidadeDietasAutorizadas",
            escola=escola,
            periodo_escolar=periodo_escolar,
            quantidade=2,
            classificacao=classificacao_dieta_tipo_a,
            data=datetime.date(ano, mes, 5),
        )
        log_cinco.criado_em = datetime.date(ano, mes, 5)
        log_cinco.save()

        log_treze = baker.make(
            "LogQuantidadeDietasAutorizadas",
            escola=escola,
            periodo_escolar=periodo_escolar,
            quantidade=2,
            classificacao=classificacao_dieta_tipo_a,
            data=datetime.date(ano, mes, 13),
        )
        log_treze.criado_em = datetime.date(ano, mes, 13)
        log_treze.save()

    for medicao in [medicao_manha, medicao_tarde]:
        baker.make(
            "ValorMedicao",
            medicao=medicao,
            dia="05",
            nome_campo="frequencia",
            categoria_medicao=categoria_medicao_dieta_a,
            valor="0",
        )
    baker.make(
        "ValorMedicao",
        medicao=medicao_tarde,
        dia="13",
        nome_campo="frequencia",
        categoria_medicao=categoria_medicao_dieta_a,
        valor="0",
    )

    return solicitacao_medicao


def _cria_logs_matriculados_frequencia_zerada(escola, periodo_escolares, ano, mes):
    for periodo_escolar in periodo_escolares:
        for tipo in ("INFANTIL", "FUNDAMENTAL"):
            log = baker.make(
                "LogAlunosMatriculadosPeriodoEscola",
                escola=escola,
                periodo_escolar=periodo_escolar,
                quantidade_alunos=100,
                tipo_turma="REGULAR",
                infantil_ou_fundamental=tipo,
            )
            log.criado_em = datetime.date(ano, mes, 5)
            log.save()
        logq = baker.make(
            "AlunosMatriculadosPeriodoEscola",
            escola=escola,
            periodo_escolar=periodo_escolar,
            quantidade_alunos=100,
            tipo_turma="REGULAR",
        )
        logq.criado_em = datetime.date(ano, mes, 5)
        logq.save()


def _cria_valores_frequencia_zerada(medicoes, categoria_medicao, tipos):
    for medicao in medicoes:
        for tipo in tipos:
            baker.make(
                "ValorMedicao",
                medicao=medicao,
                dia="10",
                nome_campo="frequencia",
                categoria_medicao=categoria_medicao,
                infantil_ou_fundamental=tipo,
                valor="0",
            )
            if tipo == "INFANTIL":
                baker.make(
                    "ValorMedicao",
                    medicao=medicao,
                    dia="13",
                    nome_campo="frequencia",
                    categoria_medicao=categoria_medicao,
                    infantil_ou_fundamental=tipo,
                    valor="0",
                )
    baker.make(
        "ValorMedicao",
        medicao=medicao,
        dia="24",
        nome_campo="frequencia",
        categoria_medicao=categoria_medicao,
        infantil_ou_fundamental="INFANTIL",
        valor="0",
    )
    baker.make(
        "ValorMedicao",
        medicao=medicao,
        dia="24",
        nome_campo="frequencia",
        categoria_medicao=categoria_medicao,
        infantil_ou_fundamental="FUNDAMENTAL",
        valor="0",
    )


def _cria_logs_dietas_frequencia_zerada(
    escola, periodo_escolares, classificacao_dieta_tipo_a, ano, mes
):
    for tipo in ("INFANTIL", "FUNDAMENTAL"):
        for periodo_escolar in periodo_escolares:
            log_cinco = baker.make(
                "LogQuantidadeDietasAutorizadas",
                escola=escola,
                periodo_escolar=periodo_escolar,
                quantidade=2,
                classificacao=classificacao_dieta_tipo_a,
                infantil_ou_fundamental=tipo,
                data=datetime.date(ano, mes, 10),
            )
            log_cinco.criado_em = datetime.date(ano, mes, 10)
            log_cinco.save()
            if tipo == "INFANTIL":
                log_treze = baker.make(
                    "LogQuantidadeDietasAutorizadas",
                    escola=escola,
                    periodo_escolar=periodo_escolar,
                    quantidade=2,
                    classificacao=classificacao_dieta_tipo_a,
                    infantil_ou_fundamental=tipo,
                    data=datetime.date(ano, mes, 24),
                )
                log_treze.criado_em = datetime.date(ano, mes, 24)
                log_treze.save()


def _cria_valores_dieta_frequencia_zerada(medicoes, categoria_medicao_dieta_a):
    for medicao in medicoes:
        for tipo in ("INFANTIL", "FUNDAMENTAL"):
            baker.make(
                "ValorMedicao",
                medicao=medicao,
                dia="10",
                nome_campo="frequencia",
                categoria_medicao=categoria_medicao_dieta_a,
                valor="0",
                infantil_ou_fundamental=tipo,
            )
    baker.make(
        "ValorMedicao",
        medicao=medicoes[-1],
        dia="24",
        nome_campo="frequencia",
        categoria_medicao=categoria_medicao_dieta_a,
        valor="0",
        infantil_ou_fundamental="INFANTIL",
    )


@pytest.fixture()
def medicoes_frequencia_zerada_emebs(
    periodo_escolar_manha,
    periodo_escolar_tarde,
    escola,
    categoria_medicao,
    categoria_medicao_dieta_a,
    classificacao_dieta_tipo_a,
):
    tipo_unidade = baker.make(
        "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEBS.value
    )
    escola.tipo_unidade = tipo_unidade
    escola.save()

    ano = 2023
    mes = 4
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes=mes,
        ano=ano,
        escola=escola,
    )
    medicao_manha = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_escolar_manha,
    )
    medicao_tarde = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_medicao,
        periodo_escolar=periodo_escolar_tarde,
    )

    # log para os períodos escolares
    _cria_logs_matriculados_frequencia_zerada(
        escola, [periodo_escolar_manha, periodo_escolar_tarde], ano, mes
    )

    # Categoria Alimentacao
    _cria_valores_frequencia_zerada(
        [medicao_manha, medicao_tarde], categoria_medicao, ("INFANTIL", "FUNDAMENTAL")
    )

    # Categoria Dieta A
    _cria_logs_dietas_frequencia_zerada(
        escola,
        [periodo_escolar_manha, periodo_escolar_tarde],
        classificacao_dieta_tipo_a,
        ano,
        mes,
    )
    _cria_valores_dieta_frequencia_zerada(
        [medicao_manha, medicao_tarde], categoria_medicao_dieta_a
    )

    return solicitacao_medicao


def build_solicitacao(
    *,
    escola,
    categoria_medicao,
    grupo_programas,
    motivo,
    periodo_manha=None,
    periodo_tarde=None,
    grupo_manha=None,
    grupo_tarde=None,
    emebs=False,
):
    solicitacao = baker.make(
        "SolicitacaoMedicaoInicial",
        uuid="bed4d779-2d57-4c5f-bf9c-9b93ddac54d9",
        mes="01",
        ano=2026,
        escola=escola,
    )

    medicoes = []

    # escolar padrão / emebs
    if periodo_manha and periodo_tarde:
        medicoes.append(
            baker.make(
                "Medicao",
                solicitacao_medicao_inicial=solicitacao,
                periodo_escolar=periodo_manha,
            )
        )
        medicoes.append(
            baker.make(
                "Medicao",
                solicitacao_medicao_inicial=solicitacao,
                periodo_escolar=periodo_tarde,
            )
        )

    # cemei
    if grupo_manha and grupo_tarde:
        medicoes.append(
            baker.make(
                "Medicao",
                solicitacao_medicao_inicial=solicitacao,
                grupo=grupo_manha,
            )
        )
        medicoes.append(
            baker.make(
                "Medicao",
                solicitacao_medicao_inicial=solicitacao,
                grupo=grupo_tarde,
            )
        )

    medicao_programas = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        grupo=grupo_programas,
    )

    # valores zerados
    for medicao in medicoes:
        if emebs:
            for tipo in ["FUNDAMENTAL", "INFANTIL"]:
                baker.make(
                    "ValorMedicao",
                    medicao=medicao,
                    nome_campo="frequencia",
                    dia="14",
                    categoria_medicao=categoria_medicao,
                    valor="0",
                    infantil_ou_fundamental=tipo,
                )
        else:
            baker.make(
                "ValorMedicao",
                medicao=medicao,
                nome_campo="frequencia",
                dia="14",
                categoria_medicao=categoria_medicao,
                valor="0",
            )

    # programas
    if emebs:
        baker.make(
            "ValorMedicao",
            medicao=medicao_programas,
            nome_campo="frequencia",
            dia="14",
            categoria_medicao=categoria_medicao,
            valor="10",
            infantil_ou_fundamental="FUNDAMENTAL",
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao_programas,
            nome_campo="frequencia",
            dia="14",
            categoria_medicao=categoria_medicao,
            valor="0",
            infantil_ou_fundamental="INFANTIL",
        )
    else:
        baker.make(
            "ValorMedicao",
            medicao=medicao_programas,
            nome_campo="frequencia",
            dia="14",
            categoria_medicao=categoria_medicao,
            valor="10",
        )

    baker.make(
        "InclusaoAlimentacaoContinua",
        escola=escola,
        rastro_escola=escola,
        data_inicial=datetime.date(2026, 1, 14),
        data_final=datetime.date(2026, 1, 14),
        motivo=motivo,
        status="CODAE_AUTORIZADO",
    )

    return solicitacao


def apply_dieta(
    solicitacao,
    categoria_base,
    categoria_dieta,
    emebs=False,
    is_cemei=False,
):
    for medicao in solicitacao.medicoes.all():
        filtros = {
            "nome_campo": "frequencia",
            "dia": "14",
            "categoria_medicao": categoria_base,
        }

        if emebs:
            filtros["infantil_ou_fundamental"] = "FUNDAMENTAL"

        valor = medicao.valores_medicao.get(**filtros)

        if is_cemei:
            is_programa = medicao.grupo.nome == GrupoMedicao.PROGRAMAS_E_PROJETOS
        else:
            is_programa = bool(medicao.grupo)

        valor.valor = "10" if is_programa else "20"
        valor.save()

        baker.make(
            "ValorMedicao",
            medicao=medicao,
            nome_campo="frequencia",
            dia="14",
            categoria_medicao=categoria_dieta,
            valor="3" if is_programa else "0",
            **({"infantil_ou_fundamental": "FUNDAMENTAL"} if emebs else {}),
        )

    return solicitacao


@pytest.fixture
def solicitacao_medicao_finaliza_programas_projetos_zerados_alimentacao(
    escola,
    periodo_escolar_manha,
    periodo_escolar_tarde,
    categoria_medicao,
    grupo_programas_e_projetos,
    motivo_inclusao_continua_programas_projetos,
):
    return build_solicitacao(
        escola=escola,
        categoria_medicao=categoria_medicao,
        grupo_programas=grupo_programas_e_projetos,
        motivo=motivo_inclusao_continua_programas_projetos,
        periodo_manha=periodo_escolar_manha,
        periodo_tarde=periodo_escolar_tarde,
    )


@pytest.fixture
def solicitacao_medicao_finaliza_programas_projetos_zerados_dietas(
    solicitacao_medicao_finaliza_programas_projetos_zerados_alimentacao,
    categoria_medicao,
    categoria_medicao_dieta_a,
):
    return apply_dieta(
        solicitacao_medicao_finaliza_programas_projetos_zerados_alimentacao,
        categoria_medicao,
        categoria_medicao_dieta_a,
    )


@pytest.fixture
def solicitacao_medicao_finaliza_programas_projetos_zerados_emebs_alimentacao(
    escola_emebs,
    periodo_escolar_manha,
    periodo_escolar_tarde,
    categoria_medicao,
    grupo_programas_e_projetos,
    motivo_inclusao_continua_programas_projetos,
):
    return build_solicitacao(
        escola=escola_emebs,
        categoria_medicao=categoria_medicao,
        grupo_programas=grupo_programas_e_projetos,
        motivo=motivo_inclusao_continua_programas_projetos,
        periodo_manha=periodo_escolar_manha,
        periodo_tarde=periodo_escolar_tarde,
        emebs=True,
    )


@pytest.fixture
def solicitacao_medicao_finaliza_programas_projetos_zerados_emebs_dietas(
    solicitacao_medicao_finaliza_programas_projetos_zerados_emebs_alimentacao,
    categoria_medicao,
    categoria_medicao_dieta_a,
):
    return apply_dieta(
        solicitacao_medicao_finaliza_programas_projetos_zerados_emebs_alimentacao,
        categoria_medicao,
        categoria_medicao_dieta_a,
        emebs=True,
    )


@pytest.fixture
def solicitacao_medicao_finaliza_programas_projetos_zerados_cemei_alimentacao(
    escola_cemei,
    grupo_infantil_manha,
    grupo_infantil_tarde,
    categoria_medicao,
    grupo_programas_e_projetos,
    motivo_inclusao_continua_programas_projetos,
):
    return build_solicitacao(
        escola=escola_cemei,
        categoria_medicao=categoria_medicao,
        grupo_programas=grupo_programas_e_projetos,
        motivo=motivo_inclusao_continua_programas_projetos,
        grupo_manha=grupo_infantil_manha,
        grupo_tarde=grupo_infantil_tarde,
    )


@pytest.fixture
def solicitacao_medicao_finaliza_programas_projetos_cemei_zerados_dietas(
    solicitacao_medicao_finaliza_programas_projetos_zerados_cemei_alimentacao,
    categoria_medicao,
    categoria_medicao_dieta_a,
):
    return apply_dieta(
        solicitacao_medicao_finaliza_programas_projetos_zerados_cemei_alimentacao,
        categoria_medicao,
        categoria_medicao_dieta_a,
        is_cemei=True,
    )


@pytest.fixture
def solicitacao_com_historico_correcao(django_user_model, escola):
    hist = [
        {
            "usuario": {
                "uuid": "a4f08910-44e1-4828-99f4-d008cb79753c",
                "nome": "DRE ADMIN",
                "username": "26755818011",
                "email": "dre@admin.com",
            },
            "criado_em": "06/04/2026 11:00:10",
            "acao": "MEDICAO_CORRECAO_SOLICITADA",
            "alteracoes": [
                {
                    "periodo_escolar": "MANHA",
                    "justificativa": "<p>Favor, conferir o número de <strong>Lanche 4h </strong>lançados</p>",
                    "tabelas_lancamentos": [
                        {
                            "categoria_medicao": CategoriaMedicao.ALIMENTACAO,
                            "semanas": [{"semana": "3", "dias": ["12"]}],
                        }
                    ],
                }
            ],
        },
        {
            "usuario": {
                "uuid": "f5d31a72-1a8a-4519-8eca-47f1ba756449",
                "nome": "ESCOLA CIEJA ADMIN",
                "username": "61927274222",
                "email": "escolacieja@admin.com",
            },
            "criado_em": "07/04/2026 08:11:35",
            "acao": "MEDICAO_CORRIGIDA_PELA_UE",
            "alteracoes": [
                {
                    "periodo_escolar": "MANHA",
                    "tabelas_lancamentos": [
                        {
                            "categoria_medicao": CategoriaMedicao.ALIMENTACAO,
                            "semanas": [
                                {
                                    "semana": "3",
                                    "dias": [
                                        {
                                            "dia": "12",
                                            "campos": [
                                                {
                                                    "campo_nome": "lanche_4h",
                                                    "de": "9",
                                                    "para": "10",
                                                },
                                                {
                                                    "campo_nome": "refeicao",
                                                    "de": "9",
                                                    "para": "20",
                                                },
                                                {
                                                    "campo_nome": "repeticao_refeicao",
                                                    "de": "9",
                                                    "para": "12",
                                                },
                                            ],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                },
            ],
        },
        {
            "usuario": {
                "uuid": "a4f08910-44e1-4828-99f4-d008cb79753c",
                "nome": "DRE ADMIN",
                "username": "26755818011",
                "email": "dre@admin.com",
            },
            "criado_em": "07/04/2026 09:07:11",
            "acao": "MEDICAO_APROVADA_PELA_DRE",
            "alteracoes": [
                {"periodo_escolar": "MANHA"},
            ],
        },
        {
            "usuario": {
                "uuid": "420251b2-b93e-4122-90db-095a51cd567b",
                "nome": "USUARIO MEDICAO",
                "username": "73710035007",
                "email": "medicao@admin.com",
            },
            "criado_em": "07/04/2026 09:22:26",
            "acao": "MEDICAO_CORRECAO_SOLICITADA_CODAE",
            "alteracoes": [
                {
                    "periodo_escolar": "MANHA",
                    "justificativa": "<p>Verifique a frequencia, deveria ser 80</p>",
                    "tabelas_lancamentos": [
                        {
                            "categoria_medicao": CategoriaMedicao.ALIMENTACAO,
                            "semanas": [
                                {"semana": "3", "dias": ["10", "11", "12", "13", "14"]}
                            ],
                        }
                    ],
                }
            ],
        },
        {
            "usuario": {
                "uuid": "f5d31a72-1a8a-4519-8eca-47f1ba756449",
                "nome": "ESCOLA CIEJA ADMIN",
                "username": "61927274222",
                "email": "escolacieja@admin.com",
            },
            "criado_em": "07/04/2026 09:45:01",
            "acao": "MEDICAO_CORRIGIDA_PARA_CODAE",
            "alteracoes": [
                {
                    "periodo_escolar": "MANHA",
                    "tabelas_lancamentos": [
                        {
                            "categoria_medicao": CategoriaMedicao.ALIMENTACAO,
                            "semanas": [
                                {
                                    "semana": "3",
                                    "dias": [
                                        {
                                            "dia": "10",
                                            "campos": [
                                                {
                                                    "campo_nome": "frequencia",
                                                    "de": "100",
                                                    "para": "80",
                                                }
                                            ],
                                        },
                                        {
                                            "dia": "11",
                                            "campos": [
                                                {
                                                    "campo_nome": "frequencia",
                                                    "de": "100",
                                                    "para": "80",
                                                }
                                            ],
                                        },
                                        {
                                            "dia": "12",
                                            "campos": [
                                                {
                                                    "campo_nome": "frequencia",
                                                    "de": "100",
                                                    "para": "80",
                                                }
                                            ],
                                        },
                                        {
                                            "dia": "13",
                                            "campos": [
                                                {
                                                    "campo_nome": "frequencia",
                                                    "de": "100",
                                                    "para": "80",
                                                }
                                            ],
                                        },
                                        {
                                            "dia": "14",
                                            "campos": [
                                                {
                                                    "campo_nome": "frequencia",
                                                    "de": "100",
                                                    "para": "80",
                                                }
                                            ],
                                        },
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ],
        },
        {
            "usuario": {
                "uuid": "420251b2-b93e-4122-90db-095a51cd567b",
                "nome": "USUARIO MEDICAO",
                "username": "73710035007",
                "email": "medicao@admin.com",
            },
            "criado_em": "07/04/2026 10:27:14",
            "acao": "MEDICAO_APROVADA_PELA_CODAE",
            "alteracoes": [{"periodo_escolar": "MANHA"}],
        },
    ]
    solicitacao_medicao = baker.make(
        "SolicitacaoMedicaoInicial",
        mes="04",
        ano="2025",
        escola=escola,
        rastro_lote=escola.lote,
        historico=json.dumps(hist),
    )
    usuario = django_user_model.objects.create_user(
        nome="Usuário TESTE",
        username="medicao_teste",
        password=DJANGO_ADMIN_PASSWORD,
        email="medicao@escola.com",
        registro_funcional="9173586",
    )

    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao_medicao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_ENVIADA_PELA_UE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        criado_em=datetime.datetime(2026, 4, 6, 10, 0, 0, tzinfo=datetime.timezone.utc),
        usuario=usuario,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao_medicao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_CORRECAO_SOLICITADA,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        criado_em=datetime.datetime(2026, 4, 6, 11, 0, 0, tzinfo=datetime.timezone.utc),
        usuario=usuario,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao_medicao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_CORRIGIDA_PELA_UE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        criado_em=datetime.datetime(2026, 4, 6, 12, 0, 0, tzinfo=datetime.timezone.utc),
        usuario=usuario,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao_medicao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_DRE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        criado_em=datetime.datetime(2026, 4, 6, 13, 0, 0, tzinfo=datetime.timezone.utc),
        usuario=usuario,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao_medicao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_CORRECAO_SOLICITADA_CODAE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        criado_em=datetime.datetime(2026, 4, 6, 14, 0, 0, tzinfo=datetime.timezone.utc),
        usuario=usuario,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao_medicao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_CORRIGIDA_PARA_CODAE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        criado_em=datetime.datetime(2026, 4, 6, 16, 0, 0, tzinfo=datetime.timezone.utc),
        usuario=usuario,
    )
    baker.make(
        "LogSolicitacoesUsuario",
        uuid_original=solicitacao_medicao.uuid,
        status_evento=LogSolicitacoesUsuario.MEDICAO_APROVADA_PELA_CODAE,
        solicitacao_tipo=LogSolicitacoesUsuario.MEDICAO_INICIAL,
        criado_em=datetime.datetime(2026, 4, 6, 17, 0, 0, tzinfo=datetime.timezone.utc),
        usuario=usuario,
    )

    return solicitacao_medicao


@pytest.fixture
def grupo_unidade_escolar_cei(
    tipo_unidade_escolar_cei,
    tipo_unidade_escolar_cei_diret,
    tipo_unidade_escolar_cci,
    tipo_unidade_escolar_cei_ceu,
):
    return baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_1,
        uuid="5bd9ad5c-e0ab-4812-b2b6-336fc8988960",
        tipos_unidades=[
            tipo_unidade_escolar_cei,
            tipo_unidade_escolar_cci,
            tipo_unidade_escolar_cei_ceu,
            tipo_unidade_escolar_cei_diret,
        ],
    )


@pytest.fixture
def parametrizacao_financeira_cei(
    edital,
    escola_ceu_gestao,
    faixas_etarias_ativas,
    grupo_unidade_escolar_cei,
    periodo_escolar_integral,
    periodo_escolar_parcial,
):
    parametrizacao_financeira = baker.make(
        "ParametrizacaoFinanceira",
        edital=edital,
        lote=escola_ceu_gestao.lote,
        grupo_unidade_escolar=grupo_unidade_escolar_cei,
        data_inicial="2025-10-01",
        data_final="2025-10-30",
        legenda="Legenda teste",
    )

    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="UNITARIO")
    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="REAJUSTE")
    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="ACRESCIMO")

    tipo_unitario = TipoValorParametrizacaoFinanceira.objects.get(nome="UNITARIO")
    tipo_reajuste = TipoValorParametrizacaoFinanceira.objects.get(nome="REAJUSTE")
    tipo_acrescimo = TipoValorParametrizacaoFinanceira.objects.get(nome="ACRESCIMO")

    tabelas_config = [
        (
            StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
            periodo_escolar_integral,
            [tipo_unitario, tipo_reajuste],
        ),
        (
            StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
            periodo_escolar_parcial,
            [tipo_unitario, tipo_reajuste],
        ),
        (
            StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
            periodo_escolar_integral,
            [tipo_unitario, tipo_acrescimo],
        ),
        (
            StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
            periodo_escolar_parcial,
            [tipo_unitario, tipo_acrescimo],
        ),
        (
            StringsParametrizacaoFinanceiraTabela.DIETA_B.value,
            periodo_escolar_integral,
            [tipo_unitario, tipo_acrescimo],
        ),
        (
            StringsParametrizacaoFinanceiraTabela.DIETA_B.value,
            periodo_escolar_parcial,
            [tipo_unitario, tipo_acrescimo],
        ),
    ]

    for nome_tabela, periodo, tipos_valor in tabelas_config:
        tabela = baker.make(
            "ParametrizacaoFinanceiraTabela",
            nome=nome_tabela,
            periodo_escolar=periodo,
            parametrizacao_financeira=parametrizacao_financeira,
        )

        for faixa in faixas_etarias_ativas:
            for tipo_valor in tipos_valor:
                baker.make(
                    "ParametrizacaoFinanceiraTabelaValor",
                    tabela=tabela,
                    faixa_etaria=faixa,
                    nome_campo=str(faixa).lower().replace(" ", "_"),
                    tipo_valor=tipo_valor,
                    valor="1.00",
                )

    return parametrizacao_financeira


@pytest.fixture
def relatorio_financeiro_cei(
    escola_ceu_gestao,
    grupo_unidade_escolar_cei,
):
    return baker.make(
        "RelatorioFinanceiro",
        grupo_unidade_escolar=grupo_unidade_escolar_cei,
        lote=escola_ceu_gestao.lote,
        mes="10",
        ano="2025",
    )


@pytest.fixture
def grupo_unidade_escolar_emei(
    tipo_unidade_escolar_ceu_emei,
    tipo_unidade_escolar_emei,
):
    return baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_3,
        tipos_unidades=[
            tipo_unidade_escolar_ceu_emei,
            tipo_unidade_escolar_emei,
        ],
    )


@pytest.fixture
def vinculo_alimentacao_emei(
    tipo_unidade_escolar_emei,
    tipo_alimentacao_lanche,
    tipo_alimentacao_lanche_4h,
    tipo_alimentacao_refeicao,
):
    vinculo_alimentacao = baker.make(
        "VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar",
        tipo_unidade_escolar=tipo_unidade_escolar_emei,
    )
    for tipo in (
        tipo_alimentacao_refeicao,
        tipo_alimentacao_lanche,
        tipo_alimentacao_lanche_4h,
    ):
        vinculo_alimentacao.tipos_alimentacao.add(tipo)
    vinculo_alimentacao.save()


@pytest.fixture
def relatorio_financeiro_emei(
    escola_emei,
    grupo_unidade_escolar_emei,
):
    return baker.make(
        "RelatorioFinanceiro",
        grupo_unidade_escolar=grupo_unidade_escolar_emei,
        lote=escola_emei.lote,
        mes="11",
        ano="2025",
    )


@pytest.fixture
def parametrizacao_financeira_emei(
    edital,
    escola_emei,
    tipo_alimentacao_lanche,
    tipo_alimentacao_lanche_4h,
    tipo_alimentacao_refeicao,
    grupo_unidade_escolar_emei,
):
    parametrizacao_financeira = baker.make(
        "ParametrizacaoFinanceira",
        edital=edital,
        lote=escola_emei.lote,
        grupo_unidade_escolar=grupo_unidade_escolar_emei,
        data_inicial="2025-11-01",
        data_final="2025-11-30",
        legenda="Parametrização Financeira: Teste Grupo 3 - EMEI",
    )

    tabela_alimentacoes = baker.make(
        "ParametrizacaoFinanceiraTabela",
        nome=StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
        periodo_escolar=None,
        parametrizacao_financeira=parametrizacao_financeira,
    )

    tabela_dieta_a = baker.make(
        "ParametrizacaoFinanceiraTabela",
        nome=StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
        periodo_escolar=None,
        parametrizacao_financeira=parametrizacao_financeira,
    )

    tabela_dieta_b = baker.make(
        "ParametrizacaoFinanceiraTabela",
        nome=StringsParametrizacaoFinanceiraTabela.DIETA_B.value,
        periodo_escolar=None,
        parametrizacao_financeira=parametrizacao_financeira,
    )

    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="UNITARIO")
    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="REAJUSTE")
    TipoValorParametrizacaoFinanceira.objects.get_or_create(nome="ACRESCIMO")
    tipo_unitario = TipoValorParametrizacaoFinanceira.objects.get(nome="UNITARIO")
    tipo_reajuste = TipoValorParametrizacaoFinanceira.objects.get(nome="REAJUSTE")
    tipo_acrescimo = TipoValorParametrizacaoFinanceira.objects.get(nome="ACRESCIMO")

    for tipo_valor in [tipo_unitario, tipo_reajuste]:
        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_alimentacoes,
            nome_campo="refeicao",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_refeicao,
            tipo_valor=tipo_valor,
            valor="21.00",
        )

        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_alimentacoes,
            nome_campo="lanche",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_lanche,
            tipo_valor=tipo_valor,
            valor="10.50",
        )

        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_alimentacoes,
            nome_campo="lanche_4h",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_lanche_4h,
            tipo_valor=tipo_valor,
            valor="5.25",
        )

    for tipo_valor in [tipo_unitario, tipo_acrescimo]:
        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_dieta_a,
            nome_campo="lanche",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_lanche,
            tipo_valor=tipo_valor,
            valor="12.00",
        )

    for tipo_valor in [tipo_unitario, tipo_acrescimo]:
        baker.make(
            "ParametrizacaoFinanceiraTabelaValor",
            tabela=tabela_dieta_b,
            nome_campo="lanche",
            faixa_etaria=None,
            tipo_alimentacao=tipo_alimentacao_lanche,
            tipo_valor=tipo_valor,
            valor="10.00",
        )

    return parametrizacao_financeira


@pytest.fixture
def grupo_unidade_escolar_cieja(
    tipo_unidade_escolar_cieja,
    tipo_unidade_escolar_cmct,
):
    return baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_6,
        uuid="550e8400-e29b-41d4-a716-446655440000",
        tipos_unidades=[
            tipo_unidade_escolar_cieja,
            tipo_unidade_escolar_cmct,
        ],
    )


@pytest.fixture
def vinculo_alimentacao_cieja(
    tipo_unidade_escolar_cieja,
    tipo_alimentacao_lanche_4h,
    tipo_alimentacao_refeicao,
):
    vinculo_alimentacao = baker.make(
        "VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar",
        tipo_unidade_escolar=tipo_unidade_escolar_cieja,
    )
    for tipo in [tipo_alimentacao_refeicao, tipo_alimentacao_lanche_4h]:
        vinculo_alimentacao.tipos_alimentacao.add(tipo)
    vinculo_alimentacao.save()


@pytest.fixture
def relatorio_financeiro_cieja(
    escola_cieja,
    grupo_unidade_escolar_cieja,
):
    return baker.make(
        "RelatorioFinanceiro",
        grupo_unidade_escolar=grupo_unidade_escolar_cieja,
        lote=escola_cieja.lote,
        mes="03",
        ano="2026",
    )


def _cria_valores_parametrizacao(tabelas, tipos_valor, valores_config):
    for tabela, tipos, valores in valores_config:
        for tipo in tipos:
            for nome_campo, tipo_alimentacao, valor in valores:
                baker.make(
                    "ParametrizacaoFinanceiraTabelaValor",
                    tabela=tabela,
                    nome_campo=nome_campo,
                    faixa_etaria=None,
                    tipo_alimentacao=tipo_alimentacao,
                    tipo_valor=tipos_valor[tipo],
                    valor=valor,
                )


@pytest.fixture
def parametrizacao_financeira_cieja(
    edital,
    escola_cieja,
    tipo_alimentacao_refeicao,
    tipo_alimentacao_lanche_4h,
    grupo_unidade_escolar_cieja,
):
    parametrizacao_financeira = baker.make(
        "ParametrizacaoFinanceira",
        edital=edital,
        lote=escola_cieja.lote,
        grupo_unidade_escolar=grupo_unidade_escolar_cieja,
        data_inicial="2026-03-01",
        data_final="2026-03-30",
        legenda="Parametrização Financeira: Teste Grupo 6 - CIEJA",
    )

    tabelas = {
        StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value: baker.make(
            "ParametrizacaoFinanceiraTabela",
            nome=StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
            periodo_escolar=None,
            parametrizacao_financeira=parametrizacao_financeira,
        ),
        StringsParametrizacaoFinanceiraTabela.DIETA_A.value: baker.make(
            "ParametrizacaoFinanceiraTabela",
            nome=StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
            periodo_escolar=None,
            parametrizacao_financeira=parametrizacao_financeira,
        ),
        StringsParametrizacaoFinanceiraTabela.DIETA_B.value: baker.make(
            "ParametrizacaoFinanceiraTabela",
            nome=StringsParametrizacaoFinanceiraTabela.DIETA_B.value,
            periodo_escolar=None,
            parametrizacao_financeira=parametrizacao_financeira,
        ),
    }

    tipos_valor = {
        nome: TipoValorParametrizacaoFinanceira.objects.get_or_create(nome=nome)[0]
        for nome in ["UNITARIO", "REAJUSTE", "ACRESCIMO"]
    }

    valores_config = [
        (
            tabelas[StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value],
            ["UNITARIO", "REAJUSTE"],
            [
                ("refeicao", tipo_alimentacao_refeicao, "10.00"),
                ("lanche_4h", tipo_alimentacao_lanche_4h, "6.25"),
                ("kit_lanche", None, "6.88"),
            ],
        ),
        (
            tabelas[StringsParametrizacaoFinanceiraTabela.DIETA_A.value],
            ["UNITARIO", "ACRESCIMO"],
            [
                ("refeicao", tipo_alimentacao_refeicao, "11.22"),
                ("lanche_4h", tipo_alimentacao_lanche_4h, "9.00"),
            ],
        ),
        (
            tabelas[StringsParametrizacaoFinanceiraTabela.DIETA_B.value],
            ["UNITARIO", "ACRESCIMO"],
            [
                ("lanche_4h", tipo_alimentacao_lanche_4h, "8.00"),
            ],
        ),
    ]

    _cria_valores_parametrizacao(tabelas, tipos_valor, valores_config)

    return parametrizacao_financeira


@pytest.fixture
def grupo_unidade_escolar_cemei(
    tipo_unidade_escolar_cemei,
    tipo_unidade_escolar_ceu_cemei,
):
    return baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_2,
        tipos_unidades=[
            tipo_unidade_escolar_cemei,
            tipo_unidade_escolar_ceu_cemei,
        ],
    )


@pytest.fixture
def vinculo_alimentacao_cemei(
    tipo_unidade_escolar_cemei,
    tipo_alimentacao_lanche,
    tipo_alimentacao_lanche_4h,
    tipo_alimentacao_refeicao,
):
    vinculo_alimentacao = baker.make(
        "VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar",
        tipo_unidade_escolar=tipo_unidade_escolar_cemei,
    )
    for tipo in [
        tipo_alimentacao_refeicao,
        tipo_alimentacao_lanche,
        tipo_alimentacao_lanche_4h,
    ]:
        vinculo_alimentacao.tipos_alimentacao.add(tipo)
    vinculo_alimentacao.save()


@pytest.fixture
def relatorio_financeiro_cemei(
    escola_cemei,
    grupo_unidade_escolar_cemei,
):
    return baker.make(
        "RelatorioFinanceiro",
        grupo_unidade_escolar=grupo_unidade_escolar_cemei,
        lote=escola_cemei.lote,
        mes="04",
        ano="2026",
    )


def _cria_tabela_parametrizacao(nome, periodo, parametrizacao_financeira):
    return baker.make(
        "ParametrizacaoFinanceiraTabela",
        nome=nome,
        periodo_escolar=periodo,
        parametrizacao_financeira=parametrizacao_financeira,
    )


def _cria_valores_tabela_por_faixa(tabela, faixas_etarias, tipos, tipos_valor):
    for faixa in faixas_etarias:
        for tipo in tipos:
            baker.make(
                "ParametrizacaoFinanceiraTabelaValor",
                tabela=tabela,
                faixa_etaria=faixa,
                nome_campo=str(faixa).lower().replace(" ", "_"),
                tipo_valor=tipos_valor[tipo],
                valor="1.00",
            )


def _cria_tabelas_com_valores_por_faixa(
    tabelas_config, faixas_etarias, parametrizacao_financeira, tipos_valor
):
    for nome_tabela, periodos, tipos in tabelas_config:
        for periodo in periodos:
            tabela = _cria_tabela_parametrizacao(
                nome_tabela, periodo, parametrizacao_financeira
            )
            _cria_valores_tabela_por_faixa(tabela, faixas_etarias, tipos, tipos_valor)


def _cria_valores_tabela_por_tipo(valores_config, tipos_valor):
    for tabela, tipos, valores in valores_config:
        for tipo in tipos:
            for nome_campo, tipo_alimentacao, valor in valores:
                baker.make(
                    "ParametrizacaoFinanceiraTabelaValor",
                    tabela=tabela,
                    nome_campo=nome_campo,
                    faixa_etaria=None,
                    tipo_alimentacao=tipo_alimentacao,
                    tipo_valor=tipos_valor[tipo],
                    valor=valor,
                )


@pytest.fixture
def parametrizacao_financeira_cemei(
    edital,
    escola_cemei,
    tipo_alimentacao_refeicao,
    tipo_alimentacao_lanche_4h,
    grupo_unidade_escolar_cemei,
    periodo_escolar_integral,
    periodo_escolar_parcial,
    faixas_etarias_ativas,
):
    parametrizacao_financeira = baker.make(
        "ParametrizacaoFinanceira",
        edital=edital,
        lote=escola_cemei.lote,
        grupo_unidade_escolar=grupo_unidade_escolar_cemei,
        data_inicial="2026-04-01",
        data_final="2026-04-30",
        legenda="Parametrização Financeira: Teste Grupo 2 - CEMEI",
    )

    tabelas = {
        StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value: baker.make(
            "ParametrizacaoFinanceiraTabela",
            nome=StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
            periodo_escolar=None,
            parametrizacao_financeira=parametrizacao_financeira,
        ),
        StringsParametrizacaoFinanceiraTabela.DIETA_A.value: baker.make(
            "ParametrizacaoFinanceiraTabela",
            nome=StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
            periodo_escolar=None,
            parametrizacao_financeira=parametrizacao_financeira,
        ),
        StringsParametrizacaoFinanceiraTabela.DIETA_B.value: baker.make(
            "ParametrizacaoFinanceiraTabela",
            nome=StringsParametrizacaoFinanceiraTabela.DIETA_B.value,
            periodo_escolar=None,
            parametrizacao_financeira=parametrizacao_financeira,
        ),
    }

    tipos_valor = {
        nome: TipoValorParametrizacaoFinanceira.objects.get_or_create(nome=nome)[0]
        for nome in ["UNITARIO", "REAJUSTE", "ACRESCIMO"]
    }

    tabelas_config = [
        (
            StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
            [periodo_escolar_integral, periodo_escolar_parcial],
            ["UNITARIO", "REAJUSTE"],
        ),
        (
            StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
            [periodo_escolar_integral, periodo_escolar_parcial],
            ["UNITARIO", "ACRESCIMO"],
        ),
        (
            StringsParametrizacaoFinanceiraTabela.DIETA_B.value,
            [periodo_escolar_integral, periodo_escolar_parcial],
            ["UNITARIO", "ACRESCIMO"],
        ),
    ]

    _cria_tabelas_com_valores_por_faixa(
        tabelas_config, faixas_etarias_ativas, parametrizacao_financeira, tipos_valor
    )

    valores_config = [
        (
            tabelas[StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value],
            ["UNITARIO", "REAJUSTE"],
            [
                ("refeicao", tipo_alimentacao_refeicao, "10.00"),
                ("lanche_4h", tipo_alimentacao_lanche_4h, "6.25"),
                ("kit_lanche", None, "6.88"),
            ],
        ),
        (
            tabelas[StringsParametrizacaoFinanceiraTabela.DIETA_A.value],
            ["UNITARIO", "ACRESCIMO"],
            [
                ("refeicao", tipo_alimentacao_refeicao, "11.22"),
                ("lanche_4h", tipo_alimentacao_lanche_4h, "9.00"),
            ],
        ),
        (
            tabelas[StringsParametrizacaoFinanceiraTabela.DIETA_B.value],
            ["UNITARIO", "ACRESCIMO"],
            [
                ("lanche_4h", tipo_alimentacao_lanche_4h, "8.00"),
            ],
        ),
    ]

    _cria_valores_tabela_por_tipo(valores_config, tipos_valor)

    return parametrizacao_financeira


@pytest.fixture
def categoria_inscritos_recreio():
    return baker.make("CategoriaAlimentacao", nome="Inscritos")


@pytest.fixture
def categoria_colaboradores_recreio():
    return baker.make("CategoriaAlimentacao", nome="Colaboradores")


@pytest.fixture
def categoria_infantil_recreio():
    return baker.make("CategoriaAlimentacao", nome="Infantil")


@pytest.fixture
def solicitacao_recreio_emef(
    solicitacao_recreio_nas_ferias,
    recreio_nas_ferias,
    tipo_alimentacao_refeicao,
    tipo_alimentacao_sobremesa,
    grupo_recreio_nas_ferias,
    grupo_colaboradores,
    categoria_medicao,
    classificacao_dieta_tipo_a_enteral,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    categoria_inscritos_recreio,
    categoria_colaboradores_recreio,
    categoria_medicao_dieta_a,
):

    solicitacao_recreio_nas_ferias.status = (
        SolicitacaoMedicaoInicial.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE
    )
    solicitacao_recreio_nas_ferias.save()

    participante = baker.make(
        "RecreioNasFeriasUnidadeParticipante",
        recreio_nas_ferias=recreio_nas_ferias,
        unidade_educacional=solicitacao_recreio_nas_ferias.escola,
        lote=solicitacao_recreio_nas_ferias.escola.lote,
        num_inscritos=100,
        num_colaboradores=20,
    )
    baker.make(
        "RecreioNasFeriasUnidadeTipoAlimentacao",
        recreio_ferias_unidade=participante,
        categoria=categoria_inscritos_recreio,
        tipo_alimentacao=tipo_alimentacao_refeicao,
    )
    baker.make(
        "RecreioNasFeriasUnidadeTipoAlimentacao",
        recreio_ferias_unidade=participante,
        categoria=categoria_inscritos_recreio,
        tipo_alimentacao=tipo_alimentacao_sobremesa,
    )
    baker.make(
        "RecreioNasFeriasUnidadeTipoAlimentacao",
        recreio_ferias_unidade=participante,
        categoria=categoria_colaboradores_recreio,
        tipo_alimentacao=tipo_alimentacao_refeicao,
    )
    baker.make(
        "RecreioNasFeriasUnidadeTipoAlimentacao",
        recreio_ferias_unidade=participante,
        categoria=categoria_colaboradores_recreio,
        tipo_alimentacao=tipo_alimentacao_sobremesa,
    )

    medicao_recreio_nas_ferias = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_recreio_nas_ferias,
        grupo=grupo_recreio_nas_ferias,
    )

    medicao_colaboradores = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_recreio_nas_ferias,
        grupo=grupo_colaboradores,
    )
    for offset in range(
        (recreio_nas_ferias.data_fim - recreio_nas_ferias.data_inicio).days + 1
    ):
        data = recreio_nas_ferias.data_inicio + datetime.timedelta(days=offset)
        dia = f"{data.day:02d}"
        baker.make(
            "ValorMedicao",
            medicao=medicao_recreio_nas_ferias,
            categoria_medicao=categoria_medicao,
            nome_campo="participantes",
            dia=dia,
            valor=str(participante.num_inscritos),
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao_colaboradores,
            categoria_medicao=categoria_medicao,
            nome_campo="participantes",
            dia=dia,
            valor=str(participante.num_colaboradores),
        )
        dieta = baker.make(
            "LogQuantidadeDietasAutorizadasRecreioNasFerias",
            escola=solicitacao_recreio_nas_ferias.escola,
            data=data,
            classificacao=classificacao_dieta_tipo_a_enteral,
            quantidade=3,
        )
        if dia not in [
            "13",
            "14",
            "20",
            "21",
            "25",
            "27",
            "28",
        ]:  # Sabado, Domingo e Feriado
            baker.make(
                "ValorMedicao",
                medicao=medicao_recreio_nas_ferias,
                categoria_medicao=categoria_medicao_dieta_a_enteral_aminoacidos,
                nome_campo="dietas_autorizadas",
                dia=dia,
                valor=dieta.quantidade,
            )
            for campo in [
                "frequencia",
                "refeicao",
                "repeticao_refeicao",
                "sobremesa",
                "repeticao_sobremesa",
            ]:
                baker.make(
                    "ValorMedicao",
                    medicao=medicao_recreio_nas_ferias,
                    categoria_medicao=categoria_medicao,
                    nome_campo=campo,
                    dia=dia,
                    valor="90",
                )
                baker.make(
                    "ValorMedicao",
                    medicao=medicao_colaboradores,
                    categoria_medicao=categoria_medicao,
                    nome_campo=campo,
                    dia=dia,
                    valor="20",
                )
                if campo in ["frequencia", "refeicao"]:
                    baker.make(
                        "ValorMedicao",
                        medicao=medicao_recreio_nas_ferias,
                        categoria_medicao=categoria_medicao_dieta_a_enteral_aminoacidos,
                        nome_campo=campo,
                        dia=dia,
                        valor=1,
                    )

    return solicitacao_recreio_nas_ferias


@pytest.fixture
def vinculo_alimentacao_emef(
    tipo_unidade_escolar_emefm,
    tipo_alimentacao_lanche,
    tipo_alimentacao_lanche_4h,
    tipo_alimentacao_refeicao,
):
    vinculo_alimentacao = baker.make(
        "VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar",
        tipo_unidade_escolar=tipo_unidade_escolar_emefm,
    )
    for tipo in [
        tipo_alimentacao_refeicao,
        tipo_alimentacao_lanche,
        tipo_alimentacao_lanche_4h,
    ]:
        vinculo_alimentacao.tipos_alimentacao.add(tipo)
    vinculo_alimentacao.save()


@pytest.fixture
def relatorio_financeiro_emef(
    escola_emefm,
    grupo_unidade_escolar_emef,
):
    return baker.make(
        "RelatorioFinanceiro",
        grupo_unidade_escolar=grupo_unidade_escolar_emef,
        lote=escola_emefm.lote,
        mes="10",
        ano="2025",
    )


@pytest.fixture
def grupo_unidade_escolar_emebs(
    tipo_unidade_escolar_emebs,
):
    return baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_5,
        tipos_unidades=[
            tipo_unidade_escolar_emebs,
        ],
    )


@pytest.fixture
def vinculo_alimentacao_emebs(
    tipo_unidade_escolar_emebs,
    tipo_alimentacao_lanche,
    tipo_alimentacao_lanche_4h,
    tipo_alimentacao_refeicao,
):
    vinculo_alimentacao = baker.make(
        "VinculoTipoAlimentacaoComPeriodoEscolarETipoUnidadeEscolar",
        tipo_unidade_escolar=tipo_unidade_escolar_emebs,
    )
    for tipo in [
        tipo_alimentacao_refeicao,
        tipo_alimentacao_lanche,
        tipo_alimentacao_lanche_4h,
    ]:
        vinculo_alimentacao.tipos_alimentacao.add(tipo)
    vinculo_alimentacao.save()


@pytest.fixture
def relatorio_financeiro_emebs(
    escola_emebs,
    grupo_unidade_escolar_emebs,
):
    return baker.make(
        "RelatorioFinanceiro",
        grupo_unidade_escolar=grupo_unidade_escolar_emebs,
        lote=escola_emebs.lote,
        mes="05",
        ano="2025",
    )


@pytest.fixture
def parametrizacao_financeira_emebs(
    edital,
    escola_emebs,
    tipo_alimentacao_refeicao,
    tipo_alimentacao_lanche_4h,
    tipo_alimentacao_lanche,
    grupo_unidade_escolar_emebs,
):
    parametrizacao_financeira = baker.make(
        "ParametrizacaoFinanceira",
        edital=edital,
        lote=escola_emebs.lote,
        grupo_unidade_escolar=grupo_unidade_escolar_emebs,
        data_inicial="2025-05-01",
        data_final="2025-05-31",
        legenda="Parametrização Financeira: Teste Grupo 5 - EMEBS",
    )

    SUFIXOS = [
        "EMEBS Infantil",
        "EMEBS Fundamental",
    ]

    tipos_valor = {
        nome: TipoValorParametrizacaoFinanceira.objects.get_or_create(nome=nome)[0]
        for nome in ["UNITARIO", "REAJUSTE", "ACRESCIMO"]
    }

    valores_config = [
        (
            StringsParametrizacaoFinanceiraTabela.ALIMENTACOES.value,
            ["UNITARIO", "REAJUSTE"],
            [
                ("refeicao", tipo_alimentacao_refeicao, "10.00"),
                ("lanche", tipo_alimentacao_lanche, "10.50"),
                ("lanche_4h", tipo_alimentacao_lanche_4h, "6.25"),
                ("kit_lanche", None, "6.88"),
            ],
        ),
        (
            StringsParametrizacaoFinanceiraTabela.DIETA_A.value,
            ["UNITARIO", "ACRESCIMO"],
            [
                ("refeicao", tipo_alimentacao_refeicao, "11.22"),
                ("lanche", tipo_alimentacao_lanche, "12.00"),
                ("lanche_4h", tipo_alimentacao_lanche_4h, "9.00"),
            ],
        ),
        (
            StringsParametrizacaoFinanceiraTabela.DIETA_B.value,
            ["UNITARIO", "ACRESCIMO"],
            [
                ("lanche", tipo_alimentacao_lanche, "10.00"),
                ("lanche_4h", tipo_alimentacao_lanche_4h, "8.00"),
            ],
        ),
    ]

    for sufixo in SUFIXOS:
        for nome_tabela, tipos, valores in valores_config:
            tabela = baker.make(
                "ParametrizacaoFinanceiraTabela",
                nome=f"{nome_tabela} - {sufixo}",
                periodo_escolar=None,
                parametrizacao_financeira=parametrizacao_financeira,
            )

            for tipo in tipos:
                for nome_campo, tipo_alimentacao, valor in valores:
                    baker.make(
                        "ParametrizacaoFinanceiraTabelaValor",
                        tabela=tabela,
                        nome_campo=nome_campo,
                        faixa_etaria=None,
                        tipo_alimentacao=tipo_alimentacao,
                        tipo_valor=tipos_valor[tipo],
                        valor=valor,
                    )

    return parametrizacao_financeira


def _cria_valores_recreio_por_dia(
    dia,
    data,
    medicao_recreio_nas_ferias,
    medicao_colaboradores,
    categoria_medicao,
    categoria_medicao_dieta_a,
    classificacao_dieta_tipo_a_enteral,
    solicitacao_recreio_nas_ferias,
    participante,
    quantidade_dieta_autorizada,
    frequencia_por_faixa,
    faixas_etarias_ativas,
):
    if dia in ["13", "14", "20", "21", "25", "27", "28"]:
        return
    baker.make(
        "ValorMedicao",
        medicao=medicao_recreio_nas_ferias,
        categoria_medicao=categoria_medicao,
        nome_campo="participantes",
        dia=dia,
        valor=str(participante.num_inscritos - quantidade_dieta_autorizada),
    )
    baker.make(
        "ValorMedicao",
        medicao=medicao_colaboradores,
        categoria_medicao=categoria_medicao,
        nome_campo="participantes",
        dia=dia,
        valor=str(participante.num_colaboradores),
    )
    for campo in [
        "frequencia",
        "refeicao",
        "repeticao_refeicao",
        "sobremesa",
        "repeticao_sobremesa",
    ]:
        baker.make(
            "ValorMedicao",
            medicao=medicao_colaboradores,
            categoria_medicao=categoria_medicao,
            nome_campo=campo,
            dia=dia,
            valor="20",
        )
    for faixa in faixas_etarias_ativas:
        dieta = baker.make(
            "LogQuantidadeDietasAutorizadasRecreioNasFeriasCEI",
            escola=solicitacao_recreio_nas_ferias.escola,
            data=data,
            classificacao=classificacao_dieta_tipo_a_enteral,
            quantidade=quantidade_dieta_autorizada,
            faixa_etaria=faixa,
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao_recreio_nas_ferias,
            categoria_medicao=categoria_medicao_dieta_a,
            nome_campo="dietas_autorizadas",
            dia=dia,
            valor=dieta.quantidade,
            faixa_etaria=faixa,
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao_recreio_nas_ferias,
            categoria_medicao=categoria_medicao,
            nome_campo="frequencia",
            dia=dia,
            valor=str(frequencia_por_faixa),
            faixa_etaria=faixa,
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao_recreio_nas_ferias,
            categoria_medicao=categoria_medicao_dieta_a,
            nome_campo="frequencia",
            dia=dia,
            valor=dieta.quantidade - 1,
            faixa_etaria=faixa,
        )


@pytest.fixture
def tipos_alimentacao_recreio_cei(
    tipo_alimentacao_refeicao,
    tipo_alimentacao_sobremesa,
    tipo_alimentacao_lanche,
    tipo_alimentacao_lanche_4h,
    tipo_alimentacao_almoco,
):
    return {
        "refeicao": tipo_alimentacao_refeicao,
        "sobremesa": tipo_alimentacao_sobremesa,
        "lanche": tipo_alimentacao_lanche,
        "lanche_4h": tipo_alimentacao_lanche_4h,
        "almoco": tipo_alimentacao_almoco,
    }


@pytest.fixture
def solicitacao_recreio_cei(
    escola_cei,
    recreio_nas_ferias,
    tipos_alimentacao_recreio_cei,
    grupo_recreio_nas_ferias,
    grupo_colaboradores,
    categoria_medicao,
    classificacao_dieta_tipo_a_enteral,
    categoria_medicao_dieta_a,
    faixas_etarias_ativas,
    categoria_inscritos_recreio,
    categoria_colaboradores_recreio,
):
    solicitacao_recreio_nas_ferias = baker.make(
        SolicitacaoMedicaoInicial,
        mes="12",
        ano="2025",
        escola=escola_cei,
        recreio_nas_ferias=recreio_nas_ferias,
        status=SolicitacaoMedicaoInicial.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE,
    )

    participante = baker.make(
        "RecreioNasFeriasUnidadeParticipante",
        recreio_nas_ferias=recreio_nas_ferias,
        unidade_educacional=solicitacao_recreio_nas_ferias.escola,
        lote=solicitacao_recreio_nas_ferias.escola.lote,
        num_inscritos=100,
        num_colaboradores=20,
    )

    for alimentacao in [
        tipos_alimentacao_recreio_cei["refeicao"],
        tipos_alimentacao_recreio_cei["lanche"],
        tipos_alimentacao_recreio_cei["lanche_4h"],
        tipos_alimentacao_recreio_cei["sobremesa"],
        tipos_alimentacao_recreio_cei["almoco"],
    ]:
        baker.make(
            "RecreioNasFeriasUnidadeTipoAlimentacao",
            recreio_ferias_unidade=participante,
            categoria=categoria_inscritos_recreio,
            tipo_alimentacao=alimentacao,
        )

    baker.make(
        "RecreioNasFeriasUnidadeTipoAlimentacao",
        recreio_ferias_unidade=participante,
        categoria=categoria_colaboradores_recreio,
        tipo_alimentacao=tipos_alimentacao_recreio_cei["refeicao"],
    )
    baker.make(
        "RecreioNasFeriasUnidadeTipoAlimentacao",
        recreio_ferias_unidade=participante,
        categoria=categoria_colaboradores_recreio,
        tipo_alimentacao=tipos_alimentacao_recreio_cei["sobremesa"],
    )

    medicao_recreio_nas_ferias = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_recreio_nas_ferias,
        grupo=grupo_recreio_nas_ferias,
    )

    medicao_colaboradores = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_recreio_nas_ferias,
        grupo=grupo_colaboradores,
    )
    quantidade_dieta_autorizada = 3
    frequencia_por_faixa = int(participante.num_inscritos / len(faixas_etarias_ativas))
    for offset in range(
        (recreio_nas_ferias.data_fim - recreio_nas_ferias.data_inicio).days + 1
    ):
        data = recreio_nas_ferias.data_inicio + datetime.timedelta(days=offset)
        dia = f"{data.day:02d}"
        _cria_valores_recreio_por_dia(
            dia=dia,
            data=data,
            medicao_recreio_nas_ferias=medicao_recreio_nas_ferias,
            medicao_colaboradores=medicao_colaboradores,
            categoria_medicao=categoria_medicao,
            categoria_medicao_dieta_a=categoria_medicao_dieta_a,
            classificacao_dieta_tipo_a_enteral=classificacao_dieta_tipo_a_enteral,
            solicitacao_recreio_nas_ferias=solicitacao_recreio_nas_ferias,
            participante=participante,
            quantidade_dieta_autorizada=quantidade_dieta_autorizada,
            frequencia_por_faixa=frequencia_por_faixa,
            faixas_etarias_ativas=faixas_etarias_ativas,
        )

    return solicitacao_recreio_nas_ferias


DIAS_NAO_LETIVOS_RECREIO = ["13", "14", "20", "21", "25", "27", "28"]


def _cria_valores_campos_recreio_cemei(
    dia,
    medicao_4_a_14,
    medicao_colaboradores,
    categoria_medicao,
    categoria_dieta_aminoacidos,
):
    for campo in [
        "frequencia",
        "refeicao",
        "repeticao_refeicao",
        "sobremesa",
        "repeticao_sobremesa",
    ]:
        baker.make(
            "ValorMedicao",
            medicao=medicao_4_a_14,
            categoria_medicao=categoria_medicao,
            nome_campo=campo,
            dia=dia,
            valor="90",
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao_colaboradores,
            categoria_medicao=categoria_medicao,
            nome_campo=campo,
            dia=dia,
            valor="15",
        )
        if campo in ["frequencia", "refeicao"]:
            baker.make(
                "ValorMedicao",
                medicao=medicao_4_a_14,
                categoria_medicao=categoria_dieta_aminoacidos,
                nome_campo=campo,
                dia=dia,
                valor=1,
            )


def _cria_valores_faixas_recreio_cemei(
    dia,
    data,
    medicao_0_a_3,
    categoria_medicao,
    categoria_dieta_a,
    escola,
    classificacao_dieta,
    quantidade_dieta_autorizada,
    frequencia_por_faixa,
    faixas_etarias_ativas,
):
    for faixa in faixas_etarias_ativas:
        dieta = baker.make(
            "LogQuantidadeDietasAutorizadasRecreioNasFeriasCEI",
            escola=escola,
            data=data,
            classificacao=classificacao_dieta,
            quantidade=quantidade_dieta_autorizada,
            faixa_etaria=faixa,
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao_0_a_3,
            categoria_medicao=categoria_dieta_a,
            nome_campo="dietas_autorizadas",
            dia=dia,
            valor=dieta.quantidade,
            faixa_etaria=faixa,
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao_0_a_3,
            categoria_medicao=categoria_medicao,
            nome_campo="frequencia",
            dia=dia,
            valor=str(frequencia_por_faixa),
            faixa_etaria=faixa,
        )
        baker.make(
            "ValorMedicao",
            medicao=medicao_0_a_3,
            categoria_medicao=categoria_dieta_a,
            nome_campo="frequencia",
            dia=dia,
            valor=dieta.quantidade - 1,
            faixa_etaria=faixa,
        )


def _cria_valores_recreio_cemei_por_dia(
    dia,
    data,
    medicoes,
    categorias,
    classificacao_dieta,
    solicitacao_recreio_nas_ferias,
    participante_cei,
    participante_emei,
    quantidade_dieta_autorizada,
    frequencia_por_faixa,
    faixas_etarias_ativas,
):
    medicao_4_a_14, medicao_0_a_3, medicao_colaboradores = medicoes
    categoria_medicao, categoria_dieta_a, categoria_dieta_aminoacidos = categorias
    baker.make(
        "ValorMedicao",
        medicao=medicao_4_a_14,
        categoria_medicao=categoria_medicao,
        nome_campo="participantes",
        dia=dia,
        valor=str(participante_emei.num_inscritos),
    )
    baker.make(
        "ValorMedicao",
        medicao=medicao_0_a_3,
        categoria_medicao=categoria_medicao,
        nome_campo="participantes",
        dia=dia,
        valor=str(participante_cei.num_inscritos - quantidade_dieta_autorizada),
    )
    baker.make(
        "ValorMedicao",
        medicao=medicao_colaboradores,
        categoria_medicao=categoria_medicao,
        nome_campo="participantes",
        dia=dia,
        valor=str(
            participante_emei.num_colaboradores + participante_cei.num_colaboradores
        ),
    )
    dieta = baker.make(
        "LogQuantidadeDietasAutorizadasRecreioNasFerias",
        escola=solicitacao_recreio_nas_ferias.escola,
        data=data,
        classificacao=classificacao_dieta,
        quantidade=3,
    )
    if dia in DIAS_NAO_LETIVOS_RECREIO:
        return
    baker.make(
        "ValorMedicao",
        medicao=medicao_4_a_14,
        categoria_medicao=categoria_dieta_aminoacidos,
        nome_campo="dietas_autorizadas",
        dia=dia,
        valor=dieta.quantidade,
    )
    _cria_valores_campos_recreio_cemei(
        dia,
        medicao_4_a_14,
        medicao_colaboradores,
        categoria_medicao,
        categoria_dieta_aminoacidos,
    )
    _cria_valores_faixas_recreio_cemei(
        dia,
        data,
        medicao_0_a_3,
        categoria_medicao,
        categoria_dieta_a,
        solicitacao_recreio_nas_ferias.escola,
        classificacao_dieta,
        quantidade_dieta_autorizada,
        frequencia_por_faixa,
        faixas_etarias_ativas,
    )


@pytest.fixture
def categorias_recreio_cemei(
    categoria_inscritos_recreio,
    categoria_colaboradores_recreio,
    categoria_infantil_recreio,
):
    return {
        "inscritos": categoria_inscritos_recreio,
        "colaboradores": categoria_colaboradores_recreio,
        "infantil": categoria_infantil_recreio,
    }


@pytest.fixture
def solicitacao_recreio_cemei(
    escola_cemei,
    recreio_nas_ferias,
    tipos_alimentacao_recreio_cei,
    grupo_recreio_nas_ferias_0_a_3_anos_e_11_meses,
    grupo_recreio_nas_ferias_4_a_14_anos,
    grupo_colaboradores,
    categoria_medicao,
    classificacao_dieta_tipo_a_enteral,
    categoria_medicao_dieta_a,
    categoria_medicao_dieta_a_enteral_aminoacidos,
    faixas_etarias_ativas,
    categorias_recreio_cemei,
):
    tipo_alimentacao_refeicao = tipos_alimentacao_recreio_cei["refeicao"]
    tipo_alimentacao_sobremesa = tipos_alimentacao_recreio_cei["sobremesa"]
    tipo_alimentacao_lanche = tipos_alimentacao_recreio_cei["lanche"]
    tipo_alimentacao_almoco = tipos_alimentacao_recreio_cei["almoco"]
    categoria_inscritos_recreio = categorias_recreio_cemei["inscritos"]
    categoria_colaboradores_recreio = categorias_recreio_cemei["colaboradores"]
    categoria_infantil_recreio = categorias_recreio_cemei["infantil"]
    solicitacao_recreio_nas_ferias = baker.make(
        SolicitacaoMedicaoInicial,
        mes="12",
        ano="2025",
        escola=escola_cemei,
        recreio_nas_ferias=recreio_nas_ferias,
        status=SolicitacaoMedicaoInicial.workflow_class.MEDICAO_EM_ABERTO_PARA_PREENCHIMENTO_UE,
    )
    participante_cei = baker.make(
        "RecreioNasFeriasUnidadeParticipante",
        recreio_nas_ferias=recreio_nas_ferias,
        unidade_educacional=solicitacao_recreio_nas_ferias.escola,
        lote=solicitacao_recreio_nas_ferias.escola.lote,
        num_inscritos=90,
        num_colaboradores=9,
        cei_ou_emei=constants.TIPOS_UNIDADE_ESCOLAR.CEI.value,
    )
    participante_emei = baker.make(
        "RecreioNasFeriasUnidadeParticipante",
        recreio_nas_ferias=recreio_nas_ferias,
        unidade_educacional=solicitacao_recreio_nas_ferias.escola,
        lote=solicitacao_recreio_nas_ferias.escola.lote,
        num_inscritos=100,
        num_colaboradores=10,
        cei_ou_emei=constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value,
    )

    for alimentacao in [
        tipo_alimentacao_refeicao,
        tipo_alimentacao_sobremesa,
        tipo_alimentacao_lanche,
        tipo_alimentacao_almoco,
    ]:
        baker.make(
            "RecreioNasFeriasUnidadeTipoAlimentacao",
            recreio_ferias_unidade=participante_cei,
            categoria=categoria_inscritos_recreio,
            tipo_alimentacao=alimentacao,
        )

        if alimentacao in [tipo_alimentacao_refeicao, tipo_alimentacao_sobremesa]:
            baker.make(
                "RecreioNasFeriasUnidadeTipoAlimentacao",
                recreio_ferias_unidade=participante_emei,
                categoria=categoria_infantil_recreio,
                tipo_alimentacao=alimentacao,
            )
            baker.make(
                "RecreioNasFeriasUnidadeTipoAlimentacao",
                recreio_ferias_unidade=participante_cei,
                categoria=categoria_colaboradores_recreio,
                tipo_alimentacao=alimentacao,
            )
            baker.make(
                "RecreioNasFeriasUnidadeTipoAlimentacao",
                recreio_ferias_unidade=participante_emei,
                categoria=categoria_colaboradores_recreio,
                tipo_alimentacao=alimentacao,
            )

    medicao_recreio_nas_ferias_0_a_3_anos = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_recreio_nas_ferias,
        grupo=grupo_recreio_nas_ferias_0_a_3_anos_e_11_meses,
    )

    medicao_recreio_nas_ferias_4_a_14_anos = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_recreio_nas_ferias,
        grupo=grupo_recreio_nas_ferias_4_a_14_anos,
    )

    medicao_colaboradores = baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao_recreio_nas_ferias,
        grupo=grupo_colaboradores,
    )
    quantidade_dieta_autorizada = 3
    frequencia_por_faixa = int(
        participante_cei.num_inscritos / len(faixas_etarias_ativas)
    )
    for offset in range(
        (recreio_nas_ferias.data_fim - recreio_nas_ferias.data_inicio).days + 1
    ):
        data = recreio_nas_ferias.data_inicio + datetime.timedelta(days=offset)
        dia = f"{data.day:02d}"
        _cria_valores_recreio_cemei_por_dia(
            dia=dia,
            data=data,
            medicoes=(
                medicao_recreio_nas_ferias_4_a_14_anos,
                medicao_recreio_nas_ferias_0_a_3_anos,
                medicao_colaboradores,
            ),
            categorias=(
                categoria_medicao,
                categoria_medicao_dieta_a,
                categoria_medicao_dieta_a_enteral_aminoacidos,
            ),
            classificacao_dieta=classificacao_dieta_tipo_a_enteral,
            solicitacao_recreio_nas_ferias=solicitacao_recreio_nas_ferias,
            participante_cei=participante_cei,
            participante_emei=participante_emei,
            quantidade_dieta_autorizada=quantidade_dieta_autorizada,
            frequencia_por_faixa=frequencia_por_faixa,
            faixas_etarias_ativas=faixas_etarias_ativas,
        )

    return solicitacao_recreio_nas_ferias


@pytest.fixture
def solicitacao_recreio_emei(
    solicitacao_recreio_emef, escola_emei, categoria_medicao_dieta_a
):
    solicitacao_recreio_emef.escola = escola_emei
    solicitacao_recreio_emef.save()
    return solicitacao_recreio_emef


@pytest.fixture
def mock_colunas_recreio_emei():
    return [
        (GrupoMedicao.RECREIO_NAS_FERIAS, "refeicao"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "repeticao_refeicao"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "total_refeicoes_pagamento"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "sobremesa"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "repeticao_sobremesa"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "total_sobremesas_pagamento"),
        (DIETA_ESPECIAL_TIPO_A, "refeicao"),
        ("Colaboradores", "refeicao"),
        ("Colaboradores", "repeticao_refeicao"),
        ("Colaboradores", "total_refeicoes_pagamento"),
        ("Colaboradores", "sobremesa"),
        ("Colaboradores", "repeticao_sobremesa"),
        ("Colaboradores", "total_sobremesas_pagamento"),
    ]


@pytest.fixture
def mock_linhas_recreio_emei():
    return [
        [
            constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value,
            "987654",
            constants.NomesParaTesteEscola.EMEI_TESTE.value,
            1260.0,
            1260.0,
            1260.0,
            1260.0,
            1260.0,
            1260.0,
            14.0,
            280.0,
            280.0,
            560.0,
            280.0,
            280.0,
            560.0,
        ]
    ]


@pytest.fixture
def informacoes_excel_writer_recreio_emei(
    solicitacao_recreio_emei, mock_colunas_recreio_emei, mock_linhas_recreio_emei
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {solicitacao_recreio_emei.mes}-{ solicitacao_recreio_emei.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)
    df = recreio_emei_emef_insere_tabela(
        aba, mock_colunas_recreio_emei, mock_linhas_recreio_emei, writer
    )
    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def mock_query_params_excel_recreio_emei(solicitacao_recreio_emei):
    grupo_escolar = baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_3,
        uuid="f573268f-e94b-4d4d-a92e-5ed5453b82e6",
        tipos_unidades=[
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value,
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_EMEI.value,
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.EMEI_P_FOM.value,
            ),
        ],
    )
    return {
        "dre": solicitacao_recreio_emei.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_escolar,
        "mes": solicitacao_recreio_emei.mes,
        "ano": solicitacao_recreio_emei.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_recreio_emei.escola.lote.uuid,
        "lotes": [solicitacao_recreio_emei.escola.lote.uuid],
    }


@pytest.fixture
def mock_colunas_recreio_cei(faixas_etarias_ativas):

    faixas = [faixa.id for faixa in faixas_etarias_ativas]
    colunas = []
    colunas.extend((GrupoMedicao.RECREIO_NAS_FERIAS, faixa) for faixa in faixas)
    colunas.extend((DIETA_ESPECIAL_TIPO_A, faixa) for faixa in faixas)
    for campo in [
        "refeicao",
        "repeticao_refeicao",
        "total_refeicoes_pagamento",
        "sobremesa",
        "repeticao_sobremesa",
        "total_sobremesas_pagamento",
    ]:
        colunas.append(("Colaboradores", campo))
    return colunas


@pytest.fixture
def mock_linhas_recreio_cei():
    return [
        [
            constants.TIPO_UNIDADE_CEI_DIRET,
            "765432",
            constants.NomesParaTesteEscola.CEI_DIRET_TESTE.value,
            168.0,
            168.0,
            168.0,
            168.0,
            168.0,
            168.0,
            168.0,
            168.0,
            28.0,
            28.0,
            28.0,
            28.0,
            28.0,
            28.0,
            28.0,
            28.0,
            280.0,
            280.0,
            560.0,
            280.0,
            280.0,
            560.0,
        ]
    ]


@pytest.fixture
def informacoes_excel_writer_recreio_cei(
    solicitacao_recreio_cei, mock_colunas_recreio_cei, mock_linhas_recreio_cei
):
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {solicitacao_recreio_cei.mes}-{ solicitacao_recreio_cei.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)
    df = recreio_cei_insere_tabela(
        aba, mock_colunas_recreio_cei, mock_linhas_recreio_cei, writer
    )
    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def mock_query_params_excel_recreio_cei(solicitacao_recreio_cei):
    grupo_escolar = baker.make(
        "GrupoUnidadeEscolar",
        nome=GrupoUnidadeEscolar.GRUPO_1,
        uuid="782d1da2-bec0-4afb-b560-d63332a719f6",
        tipos_unidades=[
            baker.make("TipoUnidadeEscolar", iniciais=constants.TIPO_UNIDADE_CEI_DIRET),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEU_CEI.value,
            ),
            baker.make(
                "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEI.value
            ),
            baker.make(
                "TipoUnidadeEscolar", iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CCI.value
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CCI_CIPS.value,
            ),
            baker.make(
                "TipoUnidadeEscolar",
                iniciais=constants.TIPOS_UNIDADE_ESCOLAR.CEI_CEU.value,
            ),
        ],
    )
    return {
        "dre": solicitacao_recreio_cei.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_escolar,
        "mes": solicitacao_recreio_cei.mes,
        "ano": solicitacao_recreio_cei.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_recreio_cei.escola.lote.uuid,
        "lotes": [solicitacao_recreio_cei.escola.lote.uuid],
    }


@pytest.fixture
def mock_colunas_recreio_emef():
    return [
        (GrupoMedicao.RECREIO_NAS_FERIAS, "refeicao"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "repeticao_refeicao"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "total_refeicoes_pagamento"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "sobremesa"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "repeticao_sobremesa"),
        (GrupoMedicao.RECREIO_NAS_FERIAS, "total_sobremesas_pagamento"),
        (DIETA_ESPECIAL_TIPO_A, "refeicao"),
        ("Colaboradores", "refeicao"),
        ("Colaboradores", "repeticao_refeicao"),
        ("Colaboradores", "total_refeicoes_pagamento"),
        ("Colaboradores", "sobremesa"),
        ("Colaboradores", "repeticao_sobremesa"),
        ("Colaboradores", "total_sobremesas_pagamento"),
    ]


@pytest.fixture
def mock_linhas_recreio_emef():
    return [
        [
            constants.TIPOS_UNIDADE_ESCOLAR.EMEF.value,
            "123456",
            constants.NomesParaTesteEscola.EMEF_TESTE.value,
            1260.0,
            1260.0,
            1400,
            1260.0,
            1260.0,
            1400,
            14.0,
            280.0,
            280.0,
            560.0,
            280.0,
            280.0,
            560.0,
        ]
    ]


@pytest.fixture
def mock_query_params_excel_recreio_emef(solicitacao_recreio_emef, grupo_escolar):
    return {
        "dre": solicitacao_recreio_emef.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_escolar,
        "mes": solicitacao_recreio_emef.mes,
        "ano": solicitacao_recreio_emef.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_recreio_emef.escola.lote.uuid,
        "lotes": [solicitacao_recreio_emef.escola.lote.uuid],
    }


@pytest.fixture
def mock_colunas_recreio_cemei(faixas_etarias_ativas):
    return (
        [
            (
                GrupoMedicao.RECREIO_NAS_FERIAS_0_A_3,
                faixa.id,
            )
            for faixa in faixas_etarias_ativas
        ]
        + [
            (
                "DIETA ESPECIAL - TIPO A - RECREIO NAS FÉRIAS - DE 0 A 3 ANOS E 11 MESES",
                faixa.id,
            )
            for faixa in faixas_etarias_ativas
        ]
        + [
            (
                GrupoMedicao.RECREIO_NAS_FERIAS_4_A_14,
                "refeicao",
            ),
            (
                GrupoMedicao.RECREIO_NAS_FERIAS_4_A_14,
                "sobremesa",
            ),
            (
                GrupoMedicao.RECREIO_NAS_FERIAS_4_A_14,
                "total_refeicoes_pagamento",
            ),
            (
                GrupoMedicao.RECREIO_NAS_FERIAS_4_A_14,
                "total_sobremesas_pagamento",
            ),
            (
                "DIETA ESPECIAL - TIPO A - RECREIO NAS FÉRIAS - 4 A 14 ANOS",
                "refeicao",
            ),
            (
                "DIETA ESPECIAL - TIPO A - RECREIO NAS FÉRIAS - 4 A 14 ANOS",
                "frequencia",
            ),
            (
                "Colaboradores",
                "refeicao",
            ),
            (
                "Colaboradores",
                "sobremesa",
            ),
            (
                "Colaboradores",
                "total_refeicoes_pagamento",
            ),
            (
                "Colaboradores",
                "total_sobremesas_pagamento",
            ),
        ]
    )


@pytest.fixture
def mock_linhas_recreio_cemei():
    return [
        [
            constants.TIPOS_UNIDADE_ESCOLAR.CEMEI.value,
            "765432",
            constants.NomesParaTesteEscola.CEMEI_TESTE.value,
            220.0,
            220.0,
            220.0,
            220.0,
            220.0,
            220.0,
            220.0,
            220.0,
            40.0,
            40.0,
            40.0,
            40.0,
            40.0,
            40.0,
            40.0,
            40.0,
            1800.0,
            1800.0,
            180.0,
            180.0,
            20.0,
            20.0,
            300.0,
            300.0,
            600.0,
            300.0,
        ]
    ]


@pytest.fixture
def informacoes_excel_writer_recreio_cemei(
    solicitacao_recreio_cemei,
    mock_colunas_recreio_cemei,
    mock_linhas_recreio_cemei,
):
    arquivo = BytesIO()
    aba = (
        f"Relatório Consolidado "
        f"{solicitacao_recreio_cemei.mes}-{solicitacao_recreio_cemei.ano}"
    )

    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)

    df = recreio_cemei_insere_tabela(
        aba,
        mock_colunas_recreio_cemei,
        mock_linhas_recreio_cemei,
        writer,
    )

    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def mock_query_params_excel_recreio_cemei(
    solicitacao_recreio_cemei,
    grupo_unidade_escolar_cemei,
):
    return {
        "dre": solicitacao_recreio_cemei.escola.diretoria_regional.uuid,
        "status": "MEDICAO_APROVADA_PELA_CODAE",
        "grupo_escolar": grupo_unidade_escolar_cemei,
        "mes": solicitacao_recreio_cemei.mes,
        "ano": solicitacao_recreio_cemei.ano,
        constants.PayloadVariaveis.LOTES.value: solicitacao_recreio_cemei.escola.lote.uuid,
        "lotes": [
            solicitacao_recreio_cemei.escola.lote.uuid,
        ],
    }


@pytest.fixture
def informacoes_excel_writer_sem_lancamentos(solicitacao_sem_lancamento):
    colunas = [
        ("MANHA", "total_refeicoes_pagamento"),
        ("MANHA", "total_sobremesas_pagamento"),
    ]
    linhas = [
        [
            constants.TIPOS_UNIDADE_ESCOLAR.EMEF.value,
            "123456",
            constants.NomesParaTesteEscola.EMEF_TESTE.value,
            "SL",
            "SL",
        ]
    ]
    arquivo = BytesIO()
    aba = f"Relatório Consolidado {solicitacao_sem_lancamento.mes}-{ solicitacao_sem_lancamento.ano}"
    writer = pd.ExcelWriter(arquivo, engine="xlsxwriter")
    workbook = writer.book
    worksheet = workbook.add_worksheet(aba)
    worksheet.set_default_row(20)
    df = emei_emef_insere_tabela(aba, colunas, linhas, writer)
    try:
        yield aba, writer, workbook, worksheet, df, arquivo
    finally:
        workbook.close()
        writer.close()


@pytest.fixture
def pdf_com_estilos(monkeypatch):
    """Gera o PDF com o CSS real, que não é compilado nem resolvido em teste."""
    diretorio_css = Path("src/relatorios/static/css")
    folhas = [
        CSS(
            string=sass.compile(
                filename=str(diretorio_css / nome),
                include_paths=[str(diretorio_css)],
            )
        )
        for nome in (
            "relatorio_ateste_financeiro.scss",
            "relatorio_folha_medicao_final.scss",
        )
    ]

    def gerar_pdf(html_string, _nome_arquivo, is_async=False):
        return HTML(string=html_string).write_pdf(stylesheets=folhas)

    monkeypatch.setattr("src.relatorios.relatorios.html_to_pdf_file", gerar_pdf)


RELATORIO_GRUPOS = {
    "grupo_1_cei": {
        "relatorio": "relatorio_financeiro_cei",
        "parametrizacao": "parametrizacao_financeira_cei",
        "consumo": "relatorio_consolidado_xlsx_cei",
        "tipo_calculo": "faixa_etaria",
        "fixtures_extras": ["faixas_etarias_ativas"],
    },
    "grupo_2_cemei": {
        "relatorio": "relatorio_financeiro_cemei",
        "parametrizacao": "parametrizacao_financeira_cemei",
        "consumo": "relatorio_consolidado_xlsx_cemei",
        "tipo_calculo": None,
        "fixtures_extras": ["faixas_etarias_ativas", "vinculo_alimentacao_cemei"],
    },
    "grupo_3_emei": {
        "relatorio": "relatorio_financeiro_emei",
        "parametrizacao": "parametrizacao_financeira_emei",
        "consumo": "relatorio_consolidado_xlsx_emei",
        "tipo_calculo": "tipo_alimentacao",
        "fixtures_extras": ["vinculo_alimentacao_emei"],
    },
    "grupo_4_emef": {
        "relatorio": "relatorio_financeiro_emef",
        "parametrizacao": "parametrizacao_financeira_emef",
        "consumo": "relatorio_consolidado_xlsx_emef",
        "tipo_calculo": "tipo_alimentacao",
        "fixtures_extras": ["vinculo_alimentacao_emef"],
    },
    "grupo_5_emebs": {
        "relatorio": "relatorio_financeiro_emebs",
        "parametrizacao": "parametrizacao_financeira_emebs",
        "consumo": "relatorio_consolidado_xlsx_emebs",
        "tipo_calculo": "tipo_alimentacao",
        "fixtures_extras": ["vinculo_alimentacao_emebs"],
    },
    "grupo_6_cieja_cmct": {
        "relatorio": "relatorio_financeiro_cieja",
        "parametrizacao": "parametrizacao_financeira_cieja",
        "consumo": "relatorio_consolidado_xlsx_cieja",
        "tipo_calculo": "tipo_alimentacao",
        "fixtures_extras": ["vinculo_alimentacao_cieja"],
    },
}


def _alinha_relatorio_a_solicitacao(relatorio, parametrizacao, solicitacao):
    relatorio.mes = solicitacao.mes
    relatorio.ano = solicitacao.ano

    escola = solicitacao.escola
    if escola.lote.diretoria_regional_id is None:
        escola.lote = relatorio.lote
    tipos_do_grupo = relatorio.grupo_unidade_escolar.tipos_unidades
    if not tipos_do_grupo.filter(pk=escola.tipo_unidade_id).exists():
        escola.tipo_unidade = tipos_do_grupo.get(iniciais=escola.tipo_unidade.iniciais)
    escola.save()

    relatorio.lote = escola.lote
    relatorio.save()

    ano = int(solicitacao.ano)
    mes = int(solicitacao.mes)
    parametrizacao.lote = solicitacao.escola.lote
    parametrizacao.data_inicial = datetime.date(ano, mes, 1)
    parametrizacao.data_final = datetime.date(
        ano, mes, calendar.monthrange(ano, mes)[1]
    )
    parametrizacao.save()


@pytest.fixture(params=list(RELATORIO_GRUPOS))
def contexto_grupo_relatorio(request):
    spec = RELATORIO_GRUPOS[request.param]
    for nome_fixture in spec["fixtures_extras"]:
        request.getfixturevalue(nome_fixture)

    relatorio = request.getfixturevalue(spec["relatorio"])
    parametrizacao = request.getfixturevalue(spec["parametrizacao"])
    solicitacao = request.getfixturevalue(spec["consumo"])
    _alinha_relatorio_a_solicitacao(relatorio, parametrizacao, solicitacao)

    return {
        "nome": request.param,
        "spec": spec,
        "relatorio": relatorio,
        "parametrizacao": parametrizacao,
    }
