import datetime

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from model_bakery import baker

from src.core.logs.models import (
    LogAlunosMatriculadosFaixaEtariaDia,
    LogAlunosMatriculadosPeriodoEscola,
)
from src.core.models import FaixaEtaria, PeriodoEscolar
from src.dieta_especial.logs_models.models import (
    LogQuantidadeDietasAutorizadas,
    LogQuantidadeDietasAutorizadasCEI,
)
from src.dieta_especial.solicitacao_dieta_especial.models import ClassificacaoDieta

pytestmark = pytest.mark.django_db

DIA_BASE = datetime.date(2026, 12, 14)


def _cria_logs_base(escola):
    periodo = baker.make(PeriodoEscolar, nome="MANHA")
    faixa = baker.make(FaixaEtaria, inicio=1, fim=4)
    classificacao = baker.make(ClassificacaoDieta, nome="Tipo A")

    log_periodo = baker.make(
        LogAlunosMatriculadosPeriodoEscola,
        escola=escola,
        periodo_escolar=periodo,
        quantidade_alunos=100,
        tipo_turma="REGULAR",
        cei_ou_emei="N/A",
        infantil_ou_fundamental="N/A",
        observacao="teste",
    )
    LogAlunosMatriculadosPeriodoEscola.objects.filter(pk=log_periodo.pk).update(
        criado_em=datetime.datetime(2026, 12, 14, 12, 0)
    )

    baker.make(
        LogAlunosMatriculadosFaixaEtariaDia,
        escola=escola,
        data=DIA_BASE,
        periodo_escolar=periodo,
        faixa_etaria=faixa,
        quantidade=10,
    )
    baker.make(
        LogQuantidadeDietasAutorizadas,
        escola=escola,
        data=DIA_BASE,
        periodo_escolar=periodo,
        classificacao=classificacao,
        quantidade=2,
        cei_ou_emei="N/A",
        infantil_ou_fundamental="N/A",
    )
    baker.make(
        LogQuantidadeDietasAutorizadasCEI,
        escola=escola,
        data=DIA_BASE,
        periodo_escolar=periodo,
        faixa_etaria=faixa,
        classificacao=classificacao,
        quantidade=1,
    )


def _dias(dias):
    return [datetime.date(2026, 12, dia) for dia in dias]


def test_duplica_logs_para_todos_os_dias_do_mes():
    escola = baker.make("Escola")
    _cria_logs_base(escola)

    call_command("duplicar_logs_medicao", dia_base=DIA_BASE)

    dias = _dias(list(range(15, 32)))

    logs_periodo = LogAlunosMatriculadosPeriodoEscola.objects.filter(
        escola=escola, criado_em__date__in=dias
    )
    assert logs_periodo.count() == 17
    assert set(logs_periodo.values_list("quantidade_alunos", flat=True)) == {100}
    assert set(logs_periodo.values_list("observacao", flat=True)) == {"teste"}
    assert LogAlunosMatriculadosPeriodoEscola.objects.filter(
        escola=escola, criado_em__date=datetime.date(2026, 12, 18)
    ).exists()

    logs_faixa = LogAlunosMatriculadosFaixaEtariaDia.objects.filter(
        escola=escola, data__in=dias
    )
    assert logs_faixa.count() == 17
    assert set(logs_faixa.values_list("quantidade", flat=True)) == {10}

    dietas = LogQuantidadeDietasAutorizadas.objects.filter(escola=escola, data__in=dias)
    assert dietas.count() == 17
    assert set(dietas.values_list("quantidade", flat=True)) == {2}

    dietas_cei = LogQuantidadeDietasAutorizadasCEI.objects.filter(
        escola=escola, data__in=dias
    )
    assert dietas_cei.count() == 17
    assert set(dietas_cei.values_list("quantidade", flat=True)) == {1}


def test_duplica_apenas_para_o_intervalo_informado():
    escola = baker.make("Escola")
    _cria_logs_base(escola)

    call_command(
        "duplicar_logs_medicao",
        dia_base=DIA_BASE,
        data_inicial=datetime.date(2026, 12, 16),
        data_final=datetime.date(2026, 12, 17),
    )

    dias = _dias([16, 17])
    assert (
        LogAlunosMatriculadosPeriodoEscola.objects.filter(
            escola=escola, criado_em__date__in=dias
        ).count()
        == 2
    )
    assert (
        LogAlunosMatriculadosFaixaEtariaDia.objects.filter(
            escola=escola, data__in=dias
        ).count()
        == 2
    )
    assert (
        LogQuantidadeDietasAutorizadas.objects.filter(
            escola=escola, data__in=dias
        ).count()
        == 2
    )
    assert (
        LogQuantidadeDietasAutorizadasCEI.objects.filter(
            escola=escola, data__in=dias
        ).count()
        == 2
    )
    assert not LogAlunosMatriculadosPeriodoEscola.objects.filter(
        escola=escola, criado_em__date__in=_dias([15, 18])
    ).exists()


def test_nao_duplica_logs_repetidos_ao_rodar_novamente():
    escola = baker.make("Escola")
    _cria_logs_base(escola)

    intervalo = {
        "data_inicial": datetime.date(2026, 12, 15),
        "data_final": datetime.date(2026, 12, 16),
    }
    call_command("duplicar_logs_medicao", dia_base=DIA_BASE, **intervalo)
    call_command("duplicar_logs_medicao", dia_base=DIA_BASE, **intervalo)

    dias = _dias([15, 16])
    assert (
        LogAlunosMatriculadosPeriodoEscola.objects.filter(
            escola=escola, criado_em__date__in=dias
        ).count()
        == 2
    )
    assert (
        LogAlunosMatriculadosFaixaEtariaDia.objects.filter(
            escola=escola, data__in=dias
        ).count()
        == 2
    )
    assert (
        LogQuantidadeDietasAutorizadas.objects.filter(
            escola=escola, data__in=dias
        ).count()
        == 2
    )
    assert (
        LogQuantidadeDietasAutorizadasCEI.objects.filter(
            escola=escola, data__in=dias
        ).count()
        == 2
    )


def test_exige_data_inicial_e_data_final_juntas():
    with pytest.raises(CommandError):
        call_command(
            "duplicar_logs_medicao",
            dia_base=DIA_BASE,
            data_inicial=datetime.date(2026, 12, 15),
        )
