import datetime
from unittest.mock import patch

import pytest
from model_bakery import baker

from src.dados_comuns.constants import StringsValidationErrors
from src.inclusao_alimentacao.models import (
    InclusaoDeAlimentacaoCEMEI,
    MotivoInclusaoNormal,
)
from src.medicao_inicial.models import GrupoMedicao
from src.medicao_inicial.validators import (
    _validate_medicao_emei_cemei,
    valida_dietas_solicitacoes_continuas_emei_cemei,
    validate_cemei_evento_especifico_programas,
    validate_medicao_cemei_cei,
    validate_medicao_cemei_emei,
    validate_medicao_cemei_programas_e_projetos,
)

pytestmark = pytest.mark.django_db

MSG_ERRO_PERIODOS_ZERADOS = (
    "Avaliar lançamentos de dias sem frequencia nos demais períodos."
)
MSG_ERRO_DIETAS = StringsValidationErrors.RESTAM_DIAS_A_SEREM_LANCADOS_NAS_DIETAS.value


def _cria_solicitacao(escola):
    return baker.make(
        "SolicitacaoMedicaoInicial",
        escola=escola,
        mes="01",
        ano="2026",
    )


def _cria_medicao_com_grupo(solicitacao, nome_grupo):
    grupo = baker.make("GrupoMedicao", nome=nome_grupo)
    return baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        grupo=grupo,
    )


def _cria_medicao_com_periodo(solicitacao, nome_periodo):
    periodo = baker.make("PeriodoEscolar", nome=nome_periodo)
    return baker.make(
        "Medicao",
        solicitacao_medicao_inicial=solicitacao,
        periodo_escolar=periodo,
    )


class TestValidateMedicaoCemeiCei:

    def test_valida_apenas_periodo_integral_e_parcial(
        self, escola_cemei, categoria_medicao
    ):
        solicitacao = _cria_solicitacao(escola_cemei)
        _cria_medicao_com_periodo(solicitacao, "INTEGRAL")
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.INFANTIL_MANHA)

        with patch(
            "src.medicao_inicial.validators._validate_medicao_cei_cemei",
            return_value=[],
        ) as mock_validate:
            validate_medicao_cemei_cei(solicitacao, [])

        assert mock_validate.call_count == 1

    def test_nao_processa_quando_nao_ha_periodo_integral_ou_parcial(
        self, escola_cemei, categoria_medicao
    ):
        solicitacao = _cria_solicitacao(escola_cemei)
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.INFANTIL_MANHA)
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.INFANTIL_TARDE)

        with patch(
            "src.medicao_inicial.validators._validate_medicao_cei_cemei",
            return_value=[],
        ) as mock_validate:
            validate_medicao_cemei_cei(solicitacao, [])

        assert mock_validate.call_count == 0


class TestValidateMedicaoCemeiProgramasEProjetos:

    def test_valida_apenas_grupo_programas_e_projetos(self, escola_cemei):
        solicitacao = _cria_solicitacao(escola_cemei)
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.PROGRAMAS_E_PROJETOS)
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.INFANTIL_MANHA)

        with patch(
            "src.medicao_inicial.validators._validate_solicitacoes_programas_e_projetos_emei_cemei",
            return_value=[],
        ) as mock_validate:
            validate_medicao_cemei_programas_e_projetos(solicitacao, [])

        assert mock_validate.call_count == 1

    def test_nao_processa_quando_nao_ha_grupo_programas_e_projetos(self, escola_cemei):
        solicitacao = _cria_solicitacao(escola_cemei)
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.INFANTIL_MANHA)

        with patch(
            "src.medicao_inicial.validators._validate_solicitacoes_programas_e_projetos_emei_cemei",
            return_value=[],
        ) as mock_validate:
            validate_medicao_cemei_programas_e_projetos(solicitacao, [])

        assert mock_validate.call_count == 0

    def test_gera_erro_quando_periodos_zerados(
        self,
        solicitacao_medicao_finaliza_programas_projetos_zerados_cemei_alimentacao,
    ):
        lista_erros = validate_medicao_cemei_programas_e_projetos(
            solicitacao_medicao_finaliza_programas_projetos_zerados_cemei_alimentacao,
            [],
        )

        assert any(MSG_ERRO_PERIODOS_ZERADOS in erro["erro"] for erro in lista_erros)


class TestValidateMedicaoCemeiEmei:

    def test_ignora_integral_programas_e_solicitacoes_alimentacao(
        self, escola_cemei, categoria_medicao
    ):
        solicitacao = _cria_solicitacao(escola_cemei)
        _cria_medicao_com_periodo(solicitacao, "INTEGRAL")
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.PROGRAMAS_E_PROJETOS)
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO)
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.INFANTIL_MANHA)

        with patch(
            "src.medicao_inicial.validators._validate_medicao_emei_cemei",
            return_value=[],
        ) as mock_validate:
            validate_medicao_cemei_emei(solicitacao, [])

        assert mock_validate.call_count == 1

    def test_nao_processa_quando_so_ha_grupos_ignorados(
        self, escola_cemei, categoria_medicao
    ):
        solicitacao = _cria_solicitacao(escola_cemei)
        _cria_medicao_com_grupo(solicitacao, GrupoMedicao.PROGRAMAS_E_PROJETOS)

        with patch(
            "src.medicao_inicial.validators._validate_medicao_emei_cemei",
            return_value=[],
        ) as mock_validate:
            validate_medicao_cemei_emei(solicitacao, [])

        assert mock_validate.call_count == 0

    def test_gera_erro_de_dietas_para_infantil_manha_com_log_na(
        self, escola_cemei, categoria_medicao
    ):
        solicitacao = _cria_solicitacao(escola_cemei)
        medicao = _cria_medicao_com_grupo(solicitacao, GrupoMedicao.INFANTIL_MANHA)
        periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
        classificacao = baker.make("ClassificacaoDieta", nome="Tipo A")
        baker.make("CategoriaMedicao", nome="DIETA ESPECIAL - TIPO A")
        baker.make(
            "LogQuantidadeDietasAutorizadas",
            escola=escola_cemei,
            data="2026-12-01",
            periodo_escolar=periodo_manha,
            classificacao=classificacao,
            quantidade=2,
            cei_ou_emei="N/A",
        )

        with patch(
            "src.medicao_inicial.validators."
            "validate_lancamento_alimentacoes_medicao_emei_cemei",
            side_effect=lambda solicitacao, lista_erros, *args: lista_erros,
        ), patch(
            "src.medicao_inicial.validators."
            "validate_lancamento_inclusoes_emei_cemei",
            side_effect=lambda solicitacao, lista_erros, *args: lista_erros,
        ):
            lista_erros = _validate_medicao_emei_cemei(
                [
                    {
                        "periodo_escolar": "INTEGRAL",
                        "erro": "Restam dias a serem lançados nas dietas.",
                    }
                ],
                solicitacao,
                escola_cemei,
                categoria_medicao,
                [1],
                InclusaoDeAlimentacaoCEMEI.objects.none(),
                medicao,
                "12",
                "2026",
                [],
            )

        assert any(
            erro["periodo_escolar"] == GrupoMedicao.INFANTIL_MANHA
            and "dietas" in erro["erro"]
            for erro in lista_erros
        )


class TestValidateCemeiEventoEspecificoProgramas:
    def _cria_cenario(
        self,
        escola_cemei,
        grupo_programas_e_projetos,
        categoria_medicao,
        tipo_alimentacao_refeicao,
        dia_evento=5,
    ):
        solicitacao = baker.make(
            "SolicitacaoMedicaoInicial",
            escola=escola_cemei,
            mes="11",
            ano="2026",
        )
        medicao = baker.make(
            "Medicao",
            solicitacao_medicao_inicial=solicitacao,
            grupo=grupo_programas_e_projetos,
        )
        motivo = baker.make(
            "MotivoInclusaoNormal", nome=MotivoInclusaoNormal.EVENTO_ESPECIFICO
        )
        periodo_manha = baker.make("PeriodoEscolar", nome="MANHA")
        inclusao = baker.make(
            InclusaoDeAlimentacaoCEMEI,
            escola=escola_cemei,
            status="CODAE_AUTORIZADO",
        )
        baker.make(
            "DiasMotivosInclusaoDeAlimentacaoCEMEI",
            inclusao_alimentacao_cemei=inclusao,
            motivo=motivo,
            data=datetime.date(2026, 11, dia_evento),
            cancelado=False,
        )
        quantidade = baker.make(
            "QuantidadeDeAlunosEMEIInclusaoDeAlimentacaoCEMEI",
            inclusao_alimentacao_cemei=inclusao,
            periodo_escolar=periodo_manha,
            quantidade_alunos=10,
        )
        quantidade.tipos_alimentacao.add(tipo_alimentacao_refeicao)
        dia_str = f"{dia_evento:02d}"
        for nome_campo in ("frequencia", "refeicao", "repeticao_refeicao"):
            baker.make(
                "ValorMedicao",
                medicao=medicao,
                categoria_medicao=categoria_medicao,
                dia=dia_str,
                nome_campo=nome_campo,
                valor="10",
            )
        return solicitacao, medicao

    def test_evento_especifico_refeicao_nao_exige_dieta_tipo_b(
        self,
        escola_cemei,
        grupo_programas_e_projetos,
        categoria_medicao,
        categoria_medicao_dieta_b,
        tipo_alimentacao_refeicao,
    ):
        solicitacao, medicao = self._cria_cenario(
            escola_cemei,
            grupo_programas_e_projetos,
            categoria_medicao,
            tipo_alimentacao_refeicao,
        )
        classificacao_b = baker.make("ClassificacaoDieta", nome="Tipo B")
        baker.make(
            "LogQuantidadeDietasAutorizadas",
            escola=escola_cemei,
            data=datetime.date(2026, 11, 5),
            periodo_escolar=None,
            classificacao=classificacao_b,
            quantidade=7,
            cei_ou_emei="N/A",
        )

        lista_erros = validate_cemei_evento_especifico_programas(
            solicitacao, medicao, []
        )

        assert not any(erro["erro"] == MSG_ERRO_DIETAS for erro in lista_erros)


class TestValidaDietasSolicitacoesContinuasEmeiCemei:
    DATA_INCLUSAO = datetime.date(2026, 11, 5)

    def _monta_cenario(
        self,
        escola_cemei,
        grupo_programas_e_projetos,
        periodo_escolar_manha,
        tipo_alimentacao,
    ):
        solicitacao = baker.make(
            "SolicitacaoMedicaoInicial",
            escola=escola_cemei,
            mes="11",
            ano="2026",
        )
        medicao = baker.make(
            "Medicao",
            solicitacao_medicao_inicial=solicitacao,
            grupo=grupo_programas_e_projetos,
        )
        motivo = baker.make(
            "inclusao_alimentacao.MotivoInclusaoContinua",
            nome="Programas/Projetos Contínuos",
        )
        inclusao = baker.make(
            "inclusao_alimentacao.InclusaoAlimentacaoContinua",
            escola=escola_cemei,
            motivo=motivo,
            data_inicial=self.DATA_INCLUSAO,
            data_final=self.DATA_INCLUSAO,
            status="CODAE_AUTORIZADO",
        )
        quantidade = baker.make(
            "inclusao_alimentacao.QuantidadePorPeriodo",
            inclusao_alimentacao_continua=inclusao,
            periodo_escolar=periodo_escolar_manha,
            numero_alunos=10,
            dias_semana=[0, 1, 2, 3, 4, 5, 6],
            cancelado=False,
        )
        quantidade.tipos_alimentacao.add(tipo_alimentacao)
        baker.make(
            "escola.DiaCalendario",
            escola=escola_cemei,
            data=self.DATA_INCLUSAO,
            dia_letivo=True,
        )
        inclusoes = escola_cemei.inclusoes_alimentacao_continua.filter(pk=inclusao.pk)
        return inclusoes, medicao

    def _cria_log(self, escola, classificacao):
        baker.make(
            "LogQuantidadeDietasAutorizadas",
            escola=escola,
            data=self.DATA_INCLUSAO,
            periodo_escolar=None,
            classificacao=classificacao,
            quantidade=5,
            cei_ou_emei="N/A",
        )

    def test_inclusao_continua_refeicao_exige_dieta_tipo_a_enteral(
        self,
        escola_cemei,
        grupo_programas_e_projetos,
        periodo_escolar_manha,
        categoria_medicao_dieta_a,
        categoria_medicao_dieta_a_enteral_aminoacidos,
        categoria_medicao_dieta_b,
        classificacao_dieta_tipo_a_enteral,
        tipo_alimentacao_refeicao,
    ):
        inclusoes, medicao = self._monta_cenario(
            escola_cemei,
            grupo_programas_e_projetos,
            periodo_escolar_manha,
            tipo_alimentacao_refeicao,
        )
        self._cria_log(escola_cemei, classificacao_dieta_tipo_a_enteral)

        periodo_com_erro = valida_dietas_solicitacoes_continuas_emei_cemei(
            escola_cemei,
            "11",
            "2026",
            30,
            inclusoes,
            medicao,
        )

        assert periodo_com_erro is True

    def test_inclusao_continua_refeicao_nao_exige_dieta_tipo_b(
        self,
        escola_cemei,
        grupo_programas_e_projetos,
        periodo_escolar_manha,
        categoria_medicao_dieta_a,
        categoria_medicao_dieta_a_enteral_aminoacidos,
        categoria_medicao_dieta_b,
        tipo_alimentacao_refeicao,
    ):
        inclusoes, medicao = self._monta_cenario(
            escola_cemei,
            grupo_programas_e_projetos,
            periodo_escolar_manha,
            tipo_alimentacao_refeicao,
        )
        classificacao_b = baker.make("ClassificacaoDieta", nome="Tipo B")
        self._cria_log(escola_cemei, classificacao_b)

        periodo_com_erro = valida_dietas_solicitacoes_continuas_emei_cemei(
            escola_cemei,
            "11",
            "2026",
            30,
            inclusoes,
            medicao,
        )

        assert periodo_com_erro is False
