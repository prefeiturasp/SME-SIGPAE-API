import importlib

import pytest
from django.apps import apps
from django.db import connection

from src.core.fixtures.factories.escola_factory import (
    AlunoFactory,
    PeriodoEscolarFactory,
)
from src.dieta_especial.fixtures.factories.dieta_especial_base_factory import (
    SolicitacaoDietaEspecialFactory,
)
from src.dieta_especial.solicitacao_dieta_especial.models import (
    SolicitacaoDietaEspecial,
)

pytestmark = pytest.mark.django_db


class _SchemaEditorStub:
    connection = connection


def _executa_migration_preenche_rastro_periodo_escolar():
    migration = importlib.import_module(
        "src.dieta_especial.migrations."
        "0071_solicitacaodietaespecial_rastro_periodo_escolar"
    )
    migration.preenche_rastro_periodo_escolar(apps, _SchemaEditorStub())


def test_preenche_rastro_periodo_escolar_das_dietas_existentes():
    periodo = PeriodoEscolarFactory.create(nome="TARDE")
    aluno_com_periodo = AlunoFactory.create(periodo_escolar=periodo)
    aluno_sem_periodo = AlunoFactory.create(periodo_escolar=None)
    dieta_com_periodo = SolicitacaoDietaEspecialFactory.create(aluno=aluno_com_periodo)
    dieta_sem_periodo = SolicitacaoDietaEspecialFactory.create(aluno=aluno_sem_periodo)
    SolicitacaoDietaEspecial.objects.filter(
        pk__in=[dieta_com_periodo.pk, dieta_sem_periodo.pk]
    ).update(rastro_periodo_escolar=None)

    _executa_migration_preenche_rastro_periodo_escolar()

    dieta_com_periodo.refresh_from_db()
    dieta_sem_periodo.refresh_from_db()
    assert dieta_com_periodo.rastro_periodo_escolar_id == periodo.id
    assert dieta_sem_periodo.rastro_periodo_escolar is None
