import datetime
import json

import pytest
from freezegun import freeze_time
from rest_framework import status

from src.core.fixtures.factories.escola_factory import (
    AlunosMatriculadosPeriodoEscolaFactory,
    LogAlunosMatriculadosPeriodoEscolaFactory,
    PeriodoEscolarFactory,
)
from src.inclusao_alimentacao.fixtures.factories.base_factory import (
    GrupoInclusaoAlimentacaoNormalFactory,
    InclusaoAlimentacaoNormalFactory,
    MotivoInclusaoNormalFactory,
    QuantidadePorPeriodoFactory,
)
from src.kit_lanche.fixtures.factories.base_factory import (
    SolicitacaoKitLancheAvulsaFactory,
)
from src.medicao_inicial.fixtures.factories.solicitacao_medicao_inicial_base_factory import (
    SolicitacaoMedicaoInicialFactory,
)
from src.medicao_inicial.models import GrupoMedicao
from src.medicao_inicial.recreio_nas_ferias.fixtures.factories.base_factory import (
    RecreioNasFeriasFactory,
    RecreioNasFeriasUnidadeParticipanteFactory,
)
from src.perfil.fixtures.factories.perfil_base_factories import (
    UsuarioFactory,
)

pytestmark = pytest.mark.django_db

ERRO_SOLICITACOES_NO_PERIODO = (
    "Existem solicitações de alimentações no período. "
    "Não é possível finalizar sem lançamentos."
)


@freeze_time("2025-05-09")
@pytest.mark.usefixtures("client_autenticado_da_escola", "escola")
class TestFinalizaMedicaoSemLancamentosRecreioNasFerias:
    def _setup_base(self, escola):
        self.usuario = UsuarioFactory.create(email="system@admin.com")
        self.periodo = PeriodoEscolarFactory.create(nome="MANHA")
        LogAlunosMatriculadosPeriodoEscolaFactory.create(
            escola=escola,
            periodo_escolar=self.periodo,
            quantidade_alunos=100,
            tipo_turma="REGULAR",
        )
        AlunosMatriculadosPeriodoEscolaFactory.create(
            escola=escola,
            periodo_escolar=self.periodo,
            quantidade_alunos=100,
            tipo_turma="REGULAR",
        )
        self.solicitacao = SolicitacaoMedicaoInicialFactory.create(
            escola=escola, mes="05", ano="2025"
        )

    def _cria_recreio(self, escola, liberar_medicao=True):
        recreio = RecreioNasFeriasFactory.create(
            data_inicio=datetime.date(2025, 5, 10),
            data_fim=datetime.date(2025, 5, 20),
        )
        RecreioNasFeriasUnidadeParticipanteFactory.create(
            recreio_nas_ferias=recreio,
            unidade_educacional=escola,
            lote=escola.lote,
            liberar_medicao=liberar_medicao,
        )
        return recreio

    def _cria_kit_lanche(self, escola, data):
        return SolicitacaoKitLancheAvulsaFactory.create(
            solicitacao_kit_lanche__data=data,
            escola=escola,
            rastro_escola=escola,
            rastro_lote=escola.lote,
            rastro_dre=escola.lote.diretoria_regional,
            rastro_terceirizada=escola.lote.terceirizada,
            quantidade_alunos=100,
            status="CODAE_AUTORIZADO",
        )

    def _cria_inclusao_normal(self, escola, data):
        grupo = GrupoInclusaoAlimentacaoNormalFactory.create(
            escola=escola,
            rastro_escola=escola,
            rastro_lote=escola.lote,
            rastro_dre=escola.lote.diretoria_regional,
            rastro_terceirizada=escola.lote.terceirizada,
            status="CODAE_AUTORIZADO",
        )
        QuantidadePorPeriodoFactory.create(
            grupo_inclusao_normal=grupo,
            inclusao_alimentacao_continua=None,
            periodo_escolar=self.periodo,
            cancelado=False,
        )
        InclusaoAlimentacaoNormalFactory.create(
            grupo_inclusao=grupo,
            motivo=MotivoInclusaoNormalFactory.create(),
            data=data,
            cancelado=False,
        )

    def _envia_finalizacao_sem_lancamentos(self, client, escola):
        data_update = {
            "escola": str(escola.uuid),
            "com_ocorrencias": False,
            "finaliza_medicao": True,
            "justificativa_sem_lancamentos": "sem aula nesse mês.",
        }
        return client.patch(
            f"/medicao-inicial/solicitacao-medicao-inicial/{self.solicitacao.uuid}/",
            content_type="application/json",
            data=json.dumps(data_update),
        )

    def test_permite_finalizar_com_kit_lanche_dentro_do_recreio(
        self, client_autenticado_da_escola, escola
    ):
        self._setup_base(escola)
        self._cria_recreio(escola)
        self._cria_kit_lanche(escola, datetime.date(2025, 5, 15))

        response = self._envia_finalizacao_sem_lancamentos(
            client_autenticado_da_escola, escola
        )

        assert response.status_code == status.HTTP_200_OK
        self.solicitacao.refresh_from_db()
        assert self.solicitacao.sem_lancamentos is True

    def test_nao_permite_finalizar_com_kit_lanche_no_recreio_sem_liberar_medicao(
        self, client_autenticado_da_escola, escola
    ):
        self._setup_base(escola)
        self._cria_recreio(escola, liberar_medicao=False)
        self._cria_kit_lanche(escola, datetime.date(2025, 5, 15))

        response = self._envia_finalizacao_sem_lancamentos(
            client_autenticado_da_escola, escola
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == [
            {
                "periodo_escolar": GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
                "erro": ERRO_SOLICITACOES_NO_PERIODO,
            }
        ]

    def test_nao_permite_finalizar_com_kit_lanche_fora_do_recreio(
        self, client_autenticado_da_escola, escola
    ):
        self._setup_base(escola)
        self._cria_recreio(escola)
        self._cria_kit_lanche(escola, datetime.date(2025, 5, 25))

        response = self._envia_finalizacao_sem_lancamentos(
            client_autenticado_da_escola, escola
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == [
            {
                "periodo_escolar": GrupoMedicao.SOLICITACOES_DE_ALIMENTACAO,
                "erro": ERRO_SOLICITACOES_NO_PERIODO,
            }
        ]

    def test_permite_finalizar_com_inclusao_normal_dentro_do_recreio(
        self, client_autenticado_da_escola, escola
    ):
        self._setup_base(escola)
        self._cria_recreio(escola)
        self._cria_inclusao_normal(escola, datetime.date(2025, 5, 15))

        response = self._envia_finalizacao_sem_lancamentos(
            client_autenticado_da_escola, escola
        )

        assert response.status_code == status.HTTP_200_OK
        self.solicitacao.refresh_from_db()
        assert self.solicitacao.sem_lancamentos is True

    def test_nao_permite_finalizar_com_inclusao_normal_fora_do_recreio(
        self, client_autenticado_da_escola, escola
    ):
        self._setup_base(escola)
        self._cria_recreio(escola)
        self._cria_inclusao_normal(escola, datetime.date(2025, 5, 25))

        response = self._envia_finalizacao_sem_lancamentos(
            client_autenticado_da_escola, escola
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == [
            {
                "periodo_escolar": "MANHA",
                "erro": ERRO_SOLICITACOES_NO_PERIODO,
            }
        ]
