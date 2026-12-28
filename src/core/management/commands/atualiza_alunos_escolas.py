import datetime
import json
import logging
import timeit

import environ
import httpx
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from psycopg2 import sql
from psycopg2.extras import execute_values
from rest_framework import status
from sme_sidecar_sdk import CircuitOpenError

from src.core.models import (
    Aluno,
    Escola,
    HistoricoMatriculaAluno,
    LogAtualizaDadosAluno,
    LogRotinaDiariaAlunos,
    PeriodoEscolar,
)
from src.dados_comuns.constants import (
    DJANGO_EOL_SGP_API_TOKEN,
    DJANGO_EOL_SGP_API_URL,
    TIPOS_UNIDADE_ESCOLAR,
)
from src.dados_comuns.http_client import EOL_SGP_CLIENT, executar_chamada
from src.dados_comuns.utils import bulk_create_safe, bulk_update_safe

env = environ.Env()

logger = logging.getLogger("sigpae.cmd_atualiza_alunos_escolas")

TAMANHO_LOTE = 2000

TABELA_TEMPORARIA_MATRICULAS = "tmp_sigpae_atualiza_alunos_matriculas"
TABELA_TEMPORARIA_VENCEDORES = "tmp_sigpae_atualiza_alunos_vencedores"
TABELA_TEMPORARIA_HISTORICOS = "tmp_sigpae_atualiza_alunos_historicos"

TABELAS_TEMPORARIAS = (
    TABELA_TEMPORARIA_HISTORICOS,
    TABELA_TEMPORARIA_VENCEDORES,
    TABELA_TEMPORARIA_MATRICULAS,
)

# Nomes reais das tabelas (a app de core tem o label ``escola``).
TABELA_ALUNO = Aluno._meta.db_table
TABELA_HISTORICO_MATRICULA = HistoricoMatriculaAluno._meta.db_table

# Colunas gravadas na tabela temporária de matrículas, na ordem em que os valores
# são montados por ``_monta_linha_temporaria``.
COLUNAS_TABELA_MATRICULAS = (
    "codigo_aluno",
    "codigo_eol_escola",
    "escola_id",
    "ano_letivo",
    "data_situacao",
    "codigo_situacao",
    "codigo_tipo_turma",
    "situacao",
    "nome_aluno",
    "data_nascimento",
    "turma_nome",
    "tipo_turno",
    "etapa",
    "ciclo",
    "desc_etapa",
    "desc_ciclo",
)


class Command(BaseCommand):
    help = "Atualiza os dados de alunos das Escolas baseados na api do SGP"
    headers = {"x-api-eol-key": f"{DJANGO_EOL_SGP_API_TOKEN}"}
    timeout = 10
    contador_alunos = 0
    total_alunos = 0
    status_matricula_ativa = [1, 6, 10, 13]  # status para matrículas ativas
    codigo_turma_regular = 1  # código da turma para matrículas do tipo REGULAR

    def __init__(self):
        """Atualiza os dados de alunos das Escolas baseados na api do SGP."""
        super().__init__()
        lista_tipo_turnos = list(
            PeriodoEscolar.objects.filter(tipo_turno__isnull=False).values_list(
                "tipo_turno", flat=True
            )
        )
        dict_periodos_escolares_por_tipo_turno = {}
        for tipo_turno in lista_tipo_turnos:
            dict_periodos_escolares_por_tipo_turno[tipo_turno] = (
                PeriodoEscolar.objects.get(tipo_turno=tipo_turno)
            )
        self.dict_periodos_escolares_por_tipo_turno = (
            dict_periodos_escolares_por_tipo_turno
        )

    def handle(self, *args, **options):
        try:
            tic = timeit.default_timer()

            quantidade_alunos_antes = Aluno.objects.all().count()

            hoje = datetime.date.today()
            ano = hoje.year
            ultimo_dia_setembro = datetime.date(ano, 10, 1) - datetime.timedelta(days=1)

            if hoje > ultimo_dia_setembro:
                self._atualiza_todas_as_escolas_d_menos_2()
            else:
                self._atualiza_todas_as_escolas_d_menos_1()

            quantidade_alunos_atual = Aluno.objects.all().count()

            LogRotinaDiariaAlunos.objects.create(
                quantidade_alunos_antes=quantidade_alunos_antes,
                quantidade_alunos_atual=quantidade_alunos_atual,
            )

            self._sanitiza_dados_alunos()

            toc = timeit.default_timer()
            result = round(toc - tic, 2)
            if result > 60:
                logger.debug(f"Total time: {round(result // 60, 2)} min")
            else:
                logger.debug(f"Total time: {round(result, 2)} s")

        except MaxRetriesExceeded as e:
            logger.error(str(e))
            self.stdout.write(
                self.style.ERROR("Execution stopped due to repeated failures.")
            )

    def _sanitiza_dados_alunos(self):
        if env("DJANGO_ENV") != "testes":
            return
        if env("DJANGO_ENV") == "production":
            return
        if not self._existe_funcao_sanitizar_dados():
            self.stdout.write(
                self.style.WARNING(
                    "Função public.sanitizar_dados não encontrada no banco."
                )
            )
            return
        with connection.cursor() as cursor:
            cursor.execute("CALL public.sanitizar_dados(FALSE)")
        self.stdout.write(
            self.style.SUCCESS("Sanitização de dados concluída com sucesso.")
        )

    def _existe_funcao_sanitizar_dados(self):
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 1
                FROM pg_proc
                JOIN pg_namespace ns ON ns.oid = pg_proc.pronamespace
                WHERE proname = 'sanitizar_dados' AND ns.nspname = 'public'
                """)
            return cursor.fetchone() is not None

    def _salva_logs_requisicao(self, response, cod_eol_escola):
        if not response.status_code == status.HTTP_404_NOT_FOUND:
            msg_erro = "" if response.status_code == 200 else response.text
            log_erro = LogAtualizaDadosAluno(
                status=response.status_code,
                codigo_eol=cod_eol_escola,
                criado_em=datetime.date.today(),
                msg_erro=msg_erro,
            )
            log_erro.save()

    def get_response_alunos_por_escola(self, cod_eol_escola, ano_param=None):
        ano = datetime.date.today().year
        return executar_chamada(
            EOL_SGP_CLIENT,
            "get",
            f"{DJANGO_EOL_SGP_API_URL}/alunos/ues/{cod_eol_escola}/anosLetivos/{ano_param or ano}",
            headers=self.headers,
            timeout=10,
        )

    def _obtem_alunos_escola(self, cod_eol_escola, ano_param=None):
        tentativas = 0
        max_tentativas = 10

        while tentativas < max_tentativas:
            try:
                response = self.get_response_alunos_por_escola(
                    cod_eol_escola, ano_param
                )
                self._salva_logs_requisicao(response, cod_eol_escola)

                if response.status_code == status.HTTP_200_OK:
                    return response.json()
                elif response.status_code == status.HTTP_404_NOT_FOUND:
                    return []

                tentativas += 1
                logger.warning(
                    f"Tentativa {tentativas}/{max_tentativas} for escola {cod_eol_escola}: Status {response.status_code}"
                )

            except (httpx.TransportError, CircuitOpenError) as e:
                tentativas += 1
                msg = f"Erro de conexão na API do EOL para escola {cod_eol_escola}: {e}"
                log_erro = LogAtualizaDadosAluno(
                    status=502,
                    codigo_eol=cod_eol_escola,
                    criado_em=datetime.date.today(),
                    msg_erro=msg,
                )
                log_erro.save()
                logger.error(msg)
                self.stdout.write(self.style.ERROR(msg))

        raise MaxRetriesExceeded(
            f"Máximo de tentativas alcançada para a escola {cod_eol_escola}. Abortado."
        )

    def _monta_obj_aluno(self, registro, escola, data_nascimento):
        obj_aluno = Aluno(
            nome=registro["nomeAluno"].strip(),
            codigo_eol=registro["codigoAluno"],
            data_nascimento=data_nascimento,
            escola=escola,
            serie=registro["turmaNome"],
            periodo_escolar=self.dict_periodos_escolares_por_tipo_turno[
                registro["tipoTurno"]
            ],
            etapa=registro.get("etapaEnsino", None),
            ciclo=registro.get("cicloEnsino", None),
            desc_etapa=registro.get("descEtapaEnsino", ""),
            desc_ciclo=registro.get("descCicloEnsino", ""),
        )
        return obj_aluno

    def _atualiza_aluno(self, aluno, registro, data_nascimento, escola):
        aluno.nome = registro["nomeAluno"].strip()
        aluno.codigo_eol = registro["codigoAluno"]
        aluno.data_nascimento = data_nascimento
        aluno.escola = escola
        aluno.nao_matriculado = False
        aluno.serie = registro["turmaNome"]
        aluno.periodo_escolar = self.dict_periodos_escolares_por_tipo_turno[
            registro["tipoTurno"]
        ]
        aluno.etapa = registro.get("etapaEnsino", None)
        aluno.ciclo = registro.get("cicloEnsino", None)
        aluno.desc_etapa = registro.get("descEtapaEnsino", "")
        aluno.desc_ciclo = registro.get("descCicloEnsino", "")

    def _fetch_dados_escola(self, codigo_eol, proximo_ano, index, total):
        """Busca os dados da escola na API e adiciona o código EOL."""
        logger.debug(f"{index + 1}/{total} - Escola EOL {codigo_eol}")

        dados = self._obtem_alunos_escola(codigo_eol)
        dados_prox = self._obtem_alunos_escola(codigo_eol, proximo_ano)

        registros = []
        for d in dados or []:
            d["codigoEolEscola"] = codigo_eol
            registros.append(d)
        for d in dados_prox or []:
            d["codigoEolEscola"] = codigo_eol
            registros.append(d)

        return registros

    def _obtem_mapa_escolas(self):
        return {
            escola.codigo_eol: escola
            for escola in Escola.objects.exclude(
                tipo_unidade__iniciais=TIPOS_UNIDADE_ESCOLAR.ESC_PART.value
            )
        }

    def _coleta_dados_sequencial(self, escolas, proximo_ano):
        """Coleta os dados das escolas uma a uma, gravando na tabela temporária.

        A tabela temporária substitui a lista que antes acumulava todas as
        matrículas em memória: o consumo passa a ser o lote da escola que está
        sendo processada.
        """
        total = len(escolas)
        mapa_escolas = self._obtem_mapa_escolas()
        logger.debug(f"Iniciando coleta de dados de {total} escolas...")

        for index, codigo_eol in enumerate(escolas):
            registros = self._fetch_dados_escola(codigo_eol, proximo_ano, index, total)
            self._insere_registros_na_tabela_temporaria(registros, mapa_escolas)
            if (index + 1) % 10 == 0:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"{index + 1} DE UM TOTAL DE {total} ESCOLAS COLETADAS"
                    )
                )

        logger.debug(f"Finalizada coleta: {self.total_alunos} registros obtidos.")

    def _coleta_dados_na_tabela_temporaria(self):
        """Cria a tabela temporária e coleta os registros de todas as escolas."""
        escolas = list(
            Escola.objects.exclude(
                tipo_unidade__iniciais=TIPOS_UNIDADE_ESCOLAR.ESC_PART.value
            ).values_list("codigo_eol", flat=True)
        )
        proximo_ano = datetime.date.today().year + 1

        self._cria_tabela_temporaria_matriculas()
        self._coleta_dados_sequencial(escolas, proximo_ano)

    def _cria_tabela_temporaria_matriculas(self):
        with connection.cursor() as cursor:
            for tabela in TABELAS_TEMPORARIAS:
                cursor.execute(f"DROP TABLE IF EXISTS {tabela}")
            cursor.execute(f"""
                CREATE TEMP TABLE {TABELA_TEMPORARIA_MATRICULAS} (
                    codigo_aluno text NOT NULL,
                    codigo_eol_escola varchar(7) NOT NULL,
                    escola_id integer,
                    ano_letivo integer,
                    data_situacao text,
                    codigo_situacao integer NOT NULL,
                    codigo_tipo_turma integer NOT NULL,
                    situacao text,
                    nome_aluno text,
                    data_nascimento text,
                    turma_nome text,
                    tipo_turno integer,
                    etapa integer,
                    ciclo integer,
                    desc_etapa text,
                    desc_ciclo text
                )
            """)

    def _insere_registros_na_tabela_temporaria(self, registros, mapa_escolas):
        if not registros:
            return
        linhas = [
            self._monta_linha_temporaria(registro, mapa_escolas)
            for registro in registros
        ]
        comando = sql.SQL("INSERT INTO {} ({}) VALUES %s").format(
            sql.Identifier(TABELA_TEMPORARIA_MATRICULAS),
            sql.SQL(", ").join(
                sql.Identifier(coluna) for coluna in COLUNAS_TABELA_MATRICULAS
            ),
        )
        with connection.cursor() as cursor:
            # ``execute_values`` precisa do cursor nativo: ``as_string`` do
            # psycopg2 não aceita o ``CursorWrapper`` do Django.
            execute_values(cursor.cursor, comando, linhas, page_size=1000)
        self.total_alunos += len(linhas)

    def _monta_linha_temporaria(self, registro, mapa_escolas):
        escola = mapa_escolas.get(registro["codigoEolEscola"])
        return (
            str(registro["codigoAluno"]),
            registro["codigoEolEscola"],
            escola.id if escola else None,
            registro.get("anoLetivo"),
            registro.get("dataSituacao"),
            registro["codigoSituacaoMatricula"],
            registro["codigoTipoTurma"],
            registro.get("situacaoMatricula") or "",
            (registro.get("nomeAluno") or "").strip(),
            registro.get("dataNascimento"),
            registro.get("turmaNome"),
            registro.get("tipoTurno"),
            registro.get("etapaEnsino"),
            registro.get("cicloEnsino"),
            registro.get("descEtapaEnsino"),
            registro.get("descCicloEnsino"),
        )

    def _atualiza_todas_as_escolas_d_menos_2(self):
        self._coleta_dados_na_tabela_temporaria()
        self.stdout.write(
            self.style.SUCCESS(f"{self.total_alunos} MATRICULAS COLETADAS")
        )
        self._cria_tabelas_temporarias_de_apoio()

        self.stdout.write(
            self.style.SUCCESS("Atualizando histórico de matrículas... aguarde...")
        )
        self._atualiza_historicos_matriculas()

        self.stdout.write(
            self.style.SUCCESS("desmatriculando alunos sem escola... aguarde...")
        )
        self._atualiza_alunos_nao_matriculados()

        self.stdout.write(self.style.SUCCESS("atualizando alunos... aguarde..."))
        self._atualiza_alunos_vencedores()

        self.stdout.write(self.style.SUCCESS("criando alunos... aguarde..."))
        self._cria_alunos_novos()

        self._remove_tabelas_temporarias()

    def _cria_tabelas_temporarias_de_apoio(self):
        """Materializa no banco os vencedores e o estado final dos históricos.

        O "vencedor" de cada aluno é a primeira matrícula regular ativa na ordem
        (ano letivo, data da situação, código EOL da escola): a mesma ordem que
        antes era aplicada em memória pela lista de matrículas.
        """
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE INDEX ON {TABELA_TEMPORARIA_MATRICULAS} (codigo_aluno)"
            )
            cursor.execute(
                f"CREATE INDEX ON {TABELA_TEMPORARIA_MATRICULAS} "
                "(codigo_aluno, ano_letivo, data_situacao, codigo_eol_escola)"
            )
            cursor.execute(
                f"CREATE TEMP TABLE {TABELA_TEMPORARIA_VENCEDORES} "
                f"(LIKE {TABELA_TEMPORARIA_MATRICULAS})"
            )
            cursor.execute(
                sql.SQL("""
                    INSERT INTO {vencedores}
                    SELECT DISTINCT ON (codigo_aluno) *
                    FROM {matriculas}
                    WHERE codigo_tipo_turma = %s
                      AND codigo_situacao = ANY(%s::int[])
                      AND escola_id IS NOT NULL
                    ORDER BY codigo_aluno, ano_letivo, data_situacao, codigo_eol_escola
                    """).format(
                    vencedores=sql.Identifier(TABELA_TEMPORARIA_VENCEDORES),
                    matriculas=sql.Identifier(TABELA_TEMPORARIA_MATRICULAS),
                ),
                [self.codigo_turma_regular, self.status_matricula_ativa],
            )
            cursor.execute(f"""
                CREATE TEMP TABLE {TABELA_TEMPORARIA_HISTORICOS} (
                    codigo_aluno text NOT NULL,
                    escola_id integer NOT NULL,
                    codigo_situacao integer NOT NULL,
                    situacao text,
                    ativo boolean NOT NULL,
                    tinha_aberto boolean NOT NULL,
                    tinha_fechado boolean NOT NULL,
                    num_ilhas integer NOT NULL
                )
                """)
            cursor.execute(
                sql.SQL("INSERT INTO {} ").format(
                    sql.Identifier(TABELA_TEMPORARIA_HISTORICOS)
                )
                + self._sql_historicos_finais(),
                [self.status_matricula_ativa],
            )
            cursor.execute(
                f"CREATE INDEX ON {TABELA_TEMPORARIA_HISTORICOS} "
                "(codigo_aluno, escola_id)"
            )

    def _sql_historicos_finais(self):
        """Reduz cada par (aluno, escola) ao estado final do seu histórico.

        Reproduz a sequência aplicada registro a registro: cada mudança entre
        situação ativa e não ativa abre ou encerra o histórico da escola. O
        estado final é o primeiro registro do último bloco de mesma situação.

        ``tinha_aberto``/``tinha_fechado`` descrevem o histórico que já existia
        antes da execução e ``num_ilhas`` indica se houve alguma mudança de
        situação entre os registros: sem mudança e já no estado final, o
        histórico não é reescrito.
        """
        return sql.SQL("""
            WITH base AS (
                SELECT
                    codigo_aluno,
                    escola_id,
                    codigo_situacao,
                    situacao,
                    ano_letivo,
                    data_situacao,
                    codigo_eol_escola,
                    (codigo_situacao = ANY(%s::int[])) AS ativo
                FROM {matriculas}
                WHERE escola_id IS NOT NULL
            ),
            marcado AS (
                SELECT
                    base.*,
                    CASE
                        WHEN ativo IS DISTINCT FROM lag(ativo) OVER (
                            PARTITION BY codigo_aluno, escola_id
                            ORDER BY ano_letivo, data_situacao, codigo_eol_escola
                        ) THEN 1
                        ELSE 0
                    END AS inicio_ilha
                FROM base
            ),
            ilhas AS (
                SELECT
                    marcado.*,
                    sum(inicio_ilha) OVER (
                        PARTITION BY codigo_aluno, escola_id
                        ORDER BY ano_letivo, data_situacao, codigo_eol_escola
                        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                    ) AS ilha
                FROM marcado
            ),
            final AS (
                SELECT DISTINCT ON (codigo_aluno, escola_id)
                    codigo_aluno,
                    escola_id,
                    codigo_situacao,
                    situacao,
                    ativo,
                    ilha AS num_ilhas
                FROM ilhas
                ORDER BY
                    codigo_aluno,
                    escola_id,
                    ilha DESC,
                    ano_letivo,
                    data_situacao,
                    codigo_eol_escola
            ),
            historico_atual AS (
                SELECT
                    final.codigo_aluno,
                    final.escola_id,
                    bool_or(h.data_fim IS NULL) AS tinha_aberto,
                    bool_or(h.data_fim IS NOT NULL) AS tinha_fechado
                FROM final
                JOIN {aluno} a ON a.codigo_eol = final.codigo_aluno
                JOIN {historico} h
                    ON h.aluno_id = a.id AND h.escola_id = final.escola_id
                GROUP BY final.codigo_aluno, final.escola_id
            )
            SELECT
                final.codigo_aluno,
                final.escola_id,
                final.codigo_situacao,
                final.situacao,
                final.ativo,
                coalesce(historico_atual.tinha_aberto, false) AS tinha_aberto,
                coalesce(historico_atual.tinha_fechado, false) AS tinha_fechado,
                final.num_ilhas
            FROM final
            LEFT JOIN historico_atual USING (codigo_aluno, escola_id)
            """).format(
            matriculas=sql.Identifier(TABELA_TEMPORARIA_MATRICULAS),
            aluno=sql.Identifier(TABELA_ALUNO),
            historico=sql.Identifier(TABELA_HISTORICO_MATRICULA),
        )

    def _atualiza_historicos_matriculas(self):
        hoje = datetime.date.today()
        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("""
                    UPDATE {historico} h
                    SET data_fim = CASE WHEN f.ativo THEN NULL ELSE %s::date END,
                        codigo_situacao = f.codigo_situacao,
                        situacao = f.situacao
                    FROM {temporaria} f
                    JOIN {aluno} a ON a.codigo_eol = f.codigo_aluno
                    WHERE h.aluno_id = a.id
                      AND h.escola_id = f.escola_id
                      AND (
                          f.num_ilhas > 1
                          OR f.ativo IS DISTINCT FROM f.tinha_aberto
                          OR (f.tinha_aberto AND f.tinha_fechado)
                      )
                    """).format(
                    historico=sql.Identifier(TABELA_HISTORICO_MATRICULA),
                    temporaria=sql.Identifier(TABELA_TEMPORARIA_HISTORICOS),
                    aluno=sql.Identifier(TABELA_ALUNO),
                ),
                [hoje],
            )
        self._cria_historicos_faltantes()

    def _cria_historicos_faltantes(self):
        hoje = datetime.date.today()
        consulta = sql.SQL("""
            SELECT
                a.id,
                f.escola_id,
                f.codigo_situacao,
                f.situacao,
                f.ativo
            FROM {temporaria} f
            JOIN {aluno} a ON a.codigo_eol = f.codigo_aluno
            WHERE NOT f.tinha_aberto
              AND NOT f.tinha_fechado
            ORDER BY a.id
            """).format(
            temporaria=sql.Identifier(TABELA_TEMPORARIA_HISTORICOS),
            aluno=sql.Identifier(TABELA_ALUNO),
        )
        with transaction.atomic(), connection.create_cursor(
            "cursor_historicos_faltantes"
        ) as cursor:
            cursor.execute(consulta)
            for lote in self._itera_lotes(cursor):
                bulk_create_safe(
                    HistoricoMatriculaAluno,
                    [
                        HistoricoMatriculaAluno(
                            aluno_id=aluno_id,
                            escola_id=escola_id,
                            data_inicio=hoje,
                            data_fim=None if ativo else hoje,
                            codigo_situacao=codigo_situacao,
                            situacao=situacao or "",
                        )
                        for aluno_id, escola_id, codigo_situacao, situacao, ativo in lote
                    ],
                )

    def _atualiza_alunos_nao_matriculados(self):
        """Desvincula os alunos que aparecem na coleta sem matrícula ativa."""
        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("""
                    UPDATE {aluno} a
                    SET nao_matriculado = true,
                        escola_id = NULL
                    WHERE (NOT a.nao_matriculado OR a.escola_id IS NOT NULL)
                      AND EXISTS (
                            SELECT 1
                            FROM {matriculas} m
                            WHERE m.codigo_aluno = a.codigo_eol
                        )
                      AND NOT EXISTS (
                            SELECT 1
                            FROM {matriculas} m
                            WHERE m.codigo_aluno = a.codigo_eol
                              AND m.codigo_tipo_turma = %s
                              AND m.codigo_situacao = ANY(%s::int[])
                              AND m.escola_id IS NOT NULL
                        )
                    """).format(
                    aluno=sql.Identifier(TABELA_ALUNO),
                    matriculas=sql.Identifier(TABELA_TEMPORARIA_MATRICULAS),
                ),
                [self.codigo_turma_regular, self.status_matricula_ativa],
            )

    def _atualiza_dietas_periodo_escolar_vencedores(self):
        """Atualiza o período das dietas dos alunos ainda na mesma escola."""
        from src.dieta_especial.solicitacao_dieta_especial.models import (
            SolicitacaoDietaEspecial,
        )

        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("""
                    UPDATE {dieta} d
                    SET rastro_periodo_escolar_id = a.periodo_escolar_id
                    FROM {aluno} a
                    WHERE d.aluno_id = a.id
                      AND d.rastro_escola_id = a.escola_id
                      AND a.escola_id IS NOT NULL
                      AND a.periodo_escolar_id IS NOT NULL
                      AND d.rastro_periodo_escolar_id
                          IS DISTINCT FROM a.periodo_escolar_id
                    """).format(
                    dieta=sql.Identifier(SolicitacaoDietaEspecial._meta.db_table),
                    aluno=sql.Identifier(TABELA_ALUNO),
                )
            )

    def _atualiza_dietas_periodo_escolar(self, alunos: list[Aluno]):
        """Atualiza o período das dietas dos alunos ainda na mesma escola."""
        from src.dieta_especial.solicitacao_dieta_especial.models import (
            SolicitacaoDietaEspecial,
        )

        alunos_por_id = self._alunos_com_escola_e_periodo(alunos)
        if not alunos_por_id:
            return
        dietas = SolicitacaoDietaEspecial.objects.filter(
            aluno_id__in=alunos_por_id,
            rastro_escola_id__in={aluno.escola_id for aluno in alunos_por_id.values()},
        )
        atualizadas = self._aplica_periodo_nas_dietas(dietas, alunos_por_id)
        if atualizadas:
            bulk_update_safe(
                SolicitacaoDietaEspecial,
                atualizadas,
                fields=["rastro_periodo_escolar"],
            )

    @staticmethod
    def _alunos_com_escola_e_periodo(alunos: list[Aluno]) -> dict:
        return {
            aluno.id: aluno
            for aluno in alunos
            if aluno.id and aluno.escola_id and aluno.periodo_escolar_id
        }

    @staticmethod
    def _aplica_periodo_nas_dietas(dietas, alunos_por_id: dict) -> list:
        atualizadas = []
        for dieta in dietas:
            aluno = alunos_por_id[dieta.aluno_id]
            if dieta.rastro_escola_id != aluno.escola_id:
                continue
            if dieta.rastro_periodo_escolar_id == aluno.periodo_escolar_id:
                continue
            dieta.rastro_periodo_escolar_id = aluno.periodo_escolar_id
            atualizadas.append(dieta)
        return atualizadas

    def _atualiza_alunos_vencedores(self):
        mapa_periodos = json.dumps(
            {
                str(tipo_turno): periodo.id
                for tipo_turno, periodo in (
                    self.dict_periodos_escolares_por_tipo_turno.items()
                )
            }
        )
        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("""
                    UPDATE {aluno} a
                    SET nome = v.nome_aluno,
                        data_nascimento = left(v.data_nascimento, 10)::date,
                        escola_id = v.escola_id,
                        serie = v.turma_nome,
                        periodo_escolar_id =
                            (%(periodos)s::jsonb ->> v.tipo_turno::text)::int,
                        etapa = v.etapa,
                        ciclo = v.ciclo,
                        desc_etapa = coalesce(v.desc_etapa, ''),
                        desc_ciclo = coalesce(v.desc_ciclo, ''),
                        nao_matriculado = false
                    FROM {vencedores} v
                    WHERE a.codigo_eol = v.codigo_aluno
                    """).format(
                    aluno=sql.Identifier(TABELA_ALUNO),
                    vencedores=sql.Identifier(TABELA_TEMPORARIA_VENCEDORES),
                ),
                {"periodos": mapa_periodos},
            )
        self._atualiza_dietas_periodo_escolar_vencedores()

    def _cria_alunos_novos(self):
        consulta = sql.SQL("""
            SELECT
                v.codigo_aluno,
                v.nome_aluno,
                v.data_nascimento,
                v.escola_id,
                v.turma_nome,
                v.tipo_turno,
                v.etapa,
                v.ciclo,
                v.desc_etapa,
                v.desc_ciclo,
                v.codigo_situacao,
                v.situacao
            FROM {vencedores} v
            LEFT JOIN {aluno} a ON a.codigo_eol = v.codigo_aluno
            WHERE a.id IS NULL
            ORDER BY v.codigo_aluno
            """).format(
            vencedores=sql.Identifier(TABELA_TEMPORARIA_VENCEDORES),
            aluno=sql.Identifier(TABELA_ALUNO),
        )
        with transaction.atomic(), connection.create_cursor(
            "cursor_alunos_novos"
        ) as cursor:
            cursor.execute(consulta)
            for lote in self._itera_lotes(cursor):
                self._cria_lote_alunos_novos(lote)

    def _cria_lote_alunos_novos(self, lote):
        alunos = [self._monta_aluno_vencedor(linha) for linha in lote]
        bulk_create_safe(Aluno, alunos)
        bulk_create_safe(
            HistoricoMatriculaAluno,
            [
                HistoricoMatriculaAluno(
                    aluno=aluno,
                    escola_id=aluno.escola_id,
                    data_inicio=datetime.date.today(),
                    data_fim=None,
                    codigo_situacao=linha[10],
                    situacao=linha[11] or "",
                )
                for aluno, linha in zip(alunos, lote)
            ],
        )

    def _monta_aluno_vencedor(self, linha):
        return Aluno(
            codigo_eol=linha[0],
            nome=linha[1],
            data_nascimento=(linha[2] or "")[:10],
            escola_id=linha[3],
            serie=linha[4],
            periodo_escolar_id=self.dict_periodos_escolares_por_tipo_turno[linha[5]].id,
            etapa=linha[6],
            ciclo=linha[7],
            desc_etapa=linha[8] or "",
            desc_ciclo=linha[9] or "",
        )

    @staticmethod
    def _itera_lotes(cursor):
        while True:
            lote = cursor.fetchmany(TAMANHO_LOTE)
            if not lote:
                return
            yield lote

    def _remove_tabelas_temporarias(self):
        with connection.cursor() as cursor:
            for tabela in TABELAS_TEMPORARIAS:
                cursor.execute(f"DROP TABLE IF EXISTS {tabela}")

    def _desvincular_matriculas(self, alunos):
        alunos.update(nao_matriculado=True, escola=None)

    def aluno_matriculado_prox_ano(self, dados, aluno_nome):
        aluno_encontrado = next(
            (aluno for aluno in dados if aluno["nomeAluno"] == aluno_nome), None
        )
        return (
            aluno_encontrado
            and aluno_encontrado["codigoSituacaoMatricula"]
            in self.status_matricula_ativa
        )

    def _trata_alunos_ativos_mais_de_um_resultado(
        self, registro, escola, dados_alunos_escola
    ) -> bool:
        aluno = Aluno.objects.filter(codigo_eol=registro["codigoAluno"]).first()
        if not aluno:
            return False
        registros_aluno = [
            registro_
            for registro_ in dados_alunos_escola
            if registro["codigoAluno"] == registro_["codigoAluno"]
            and registro_["codigoTipoTurma"] == self.codigo_turma_regular
        ]
        if len(registros_aluno) == 1:
            return False
        tem_registro_ativo = [
            registro_
            for registro_ in registros_aluno
            if registro_["codigoSituacaoMatricula"] in self.status_matricula_ativa
            and registro_["codigoTipoTurma"] == self.codigo_turma_regular
        ]
        if not tem_registro_ativo:
            return False
        for registro_ in registros_aluno:
            codigo_situacao = registro_["codigoSituacaoMatricula"]
            situacao = registro_["situacaoMatricula"]
            if not aluno.historico.filter(
                escola=escola, codigo_situacao=codigo_situacao
            ).exists():
                aluno.cria_historico(codigo_situacao, situacao, escola)
        registro_ativo = tem_registro_ativo[-1]
        data_nascimento = registro_ativo["dataNascimento"].split("T")[0]
        self._atualiza_aluno(aluno, registro_ativo, data_nascimento, escola)
        aluno.save()
        self._atualiza_dietas_periodo_escolar([aluno])
        return True

    def _atualiza_alunos_da_escola(
        self, escola, dados_alunos_escola, dados_alunos_escola_prox_ano
    ):
        novos_alunos = {}
        registros_alunos_novos = {}
        self.total_alunos += len(dados_alunos_escola)
        codigos_consultados = []
        alunos_para_atualizar = []
        for registro in dados_alunos_escola:
            self.contador_alunos += 1
            if self.contador_alunos % 10 == 0:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"{self.contador_alunos} DE UM TOTAL DE {self.total_alunos} MATRICULAS"
                    )
                )
            if registro["codigoTipoTurma"] != self.codigo_turma_regular:
                continue
            tem_mais_de_um_registro = self._trata_alunos_ativos_mais_de_um_resultado(
                registro, escola, dados_alunos_escola
            )
            if tem_mais_de_um_registro:
                codigos_consultados.append(registro["codigoAluno"])
                continue
            self._trata_aluno_status_ativo(
                registro,
                escola,
                dados_alunos_escola_prox_ano,
                codigos_consultados,
                alunos_para_atualizar,
                novos_alunos,
                registros_alunos_novos,
            )
            self._trata_alunos_status_NAO_ativo(
                registro, escola, dados_alunos_escola_prox_ano
            )

        alunos_nao_consultados = Aluno.objects.filter(escola=escola).exclude(
            codigo_eol__in=codigos_consultados
        )
        self._desvincular_matriculas(alunos_nao_consultados)
        bulk_create_safe(Aluno, list(novos_alunos.values()))
        self.stdout.write(self.style.SUCCESS("atualizando alunos... aguarde..."))
        self._atualiza_alunos(alunos_para_atualizar)
        self.stdout.write(
            self.style.SUCCESS("Criando histórico de matrículas... aguarde...")
        )
        self._lida_com_matricula_alunos_novos(novos_alunos, registros_alunos_novos)

    def _trata_aluno_status_ativo(
        self,
        registro,
        escola,
        dados_alunos_escola_prox_ano,
        codigos_consultados,
        alunos_para_atualizar,
        novos_alunos,
        registros_alunos_novos,
    ):
        if registro[
            "codigoSituacaoMatricula"
        ] in self.status_matricula_ativa or self.aluno_matriculado_prox_ano(
            dados_alunos_escola_prox_ano, registro["nomeAluno"]
        ):
            codigos_consultados.append(registro["codigoAluno"])
            aluno = Aluno.objects.filter(codigo_eol=registro["codigoAluno"]).first()
            data_nascimento = registro["dataNascimento"].split("T")[0]
            if aluno:
                self._atualiza_aluno(aluno, registro, data_nascimento, escola)
                alunos_para_atualizar.append(aluno)
                self._lida_com_matricula_aluno_existente(aluno, registro)
            else:
                novos_alunos[registro["codigoAluno"]] = self._monta_obj_aluno(
                    registro, escola, data_nascimento
                )
                registros_alunos_novos[registro["codigoAluno"]] = registro

    def _trata_alunos_status_NAO_ativo(
        self, registro, escola, dados_alunos_escola_prox_ano
    ):
        if not (
            registro["codigoSituacaoMatricula"] in self.status_matricula_ativa
            or self.aluno_matriculado_prox_ano(
                dados_alunos_escola_prox_ano, registro["nomeAluno"]
            )
        ):
            aluno = Aluno.objects.filter(codigo_eol=registro["codigoAluno"]).first()
            if aluno:
                self._lida_com_matricula_aluno_existente_outra_escola(
                    aluno, registro, escola
                )

    def _atualiza_todas_as_escolas_d_menos_1(self):
        escolas = Escola.objects.exclude(
            tipo_unidade__iniciais=TIPOS_UNIDADE_ESCOLAR.ESC_PART.value
        ).prefetch_related("aluno_set")
        proximo_ano = datetime.date.today().year + 1

        total = escolas.count()
        for i, escola in enumerate(escolas):
            logger.debug(f"{i + 1}/{total} - {escola}")
            dados_alunos_escola = self._obtem_alunos_escola(escola.codigo_eol)
            dados_alunos_escola_prox_ano = self._obtem_alunos_escola(
                escola.codigo_eol, proximo_ano
            )
            if (
                dados_alunos_escola
                and type(dados_alunos_escola) is list
                and len(dados_alunos_escola) > 0
            ):
                self._atualiza_alunos_da_escola(
                    escola, dados_alunos_escola, dados_alunos_escola_prox_ano
                )

    def _lida_com_matricula_aluno_existente(self, aluno: Aluno, registro: dict):
        codigo_situacao = registro["codigoSituacaoMatricula"]
        situacao = registro["situacaoMatricula"]

        if not aluno.historico.exists():
            aluno.cria_historico(codigo_situacao, situacao)
            return

        if not aluno.historico.filter(escola=aluno.escola).exists():
            aluno.cria_historico(codigo_situacao, situacao)
        elif (
            codigo_situacao in self.status_matricula_ativa
            and not aluno.historico.filter(
                escola=aluno.escola, data_fim__isnull=True
            ).exists()
        ):
            # Histórico existe mas está encerrado (data_fim != None) e o aluno
            # voltou a estar ativo na escola: cria um novo histórico ativo.
            aluno.cria_historico(codigo_situacao, situacao)
            return

        if codigo_situacao not in self.status_matricula_ativa:
            aluno.historico.filter(escola=aluno.escola).update(
                data_fim=datetime.date.today(),
                codigo_situacao=codigo_situacao,
                situacao=situacao,
            )

    def _lida_com_matricula_alunos_novos(
        self, dict_alunos: dict[Aluno], registros_alunos_novos: dict
    ):
        for codigo_eol, aluno in dict_alunos.items():
            codigo_situacao = registros_alunos_novos[aluno.codigo_eol][
                "codigoSituacaoMatricula"
            ]
            situacao = registros_alunos_novos[aluno.codigo_eol]["situacaoMatricula"]
            aluno_obj = Aluno.objects.get(codigo_eol=aluno.codigo_eol)
            aluno_obj.cria_historico(codigo_situacao, situacao)

    def _lida_com_matricula_aluno_existente_outra_escola(
        self, aluno: Aluno, registro: dict, escola: Escola
    ):
        codigo_situacao = registro["codigoSituacaoMatricula"]
        situacao = registro["situacaoMatricula"]

        if not aluno.historico.filter(escola=escola).exists():
            aluno.cria_historico(codigo_situacao, situacao, escola)

        if aluno.historico.filter(escola=escola, data_fim=None).exists():
            aluno.historico.filter(escola=escola).update(
                data_fim=datetime.date.today(),
                codigo_situacao=codigo_situacao,
                situacao=situacao,
            )

    def _atualiza_alunos(self, lista_alunos: list[Aluno]):
        fields_to_update = [
            "nome",
            "codigo_eol",
            "data_nascimento",
            "escola",
            "periodo_escolar",
            "cpf",
            "nao_matriculado",
            "serie",
            "etapa",
            "ciclo",
            "desc_etapa",
            "desc_ciclo",
        ]
        bulk_update_safe(Aluno, lista_alunos, fields=fields_to_update)
        self._atualiza_dietas_periodo_escolar(lista_alunos)


class MaxRetriesExceeded(Exception):
    pass
