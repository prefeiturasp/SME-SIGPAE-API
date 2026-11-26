import calendar
import datetime

from django.core.management import BaseCommand, CommandError
from django.utils.dateparse import parse_date

from src.core.logs.models import (
    LogAlunosMatriculadosFaixaEtariaDia,
    LogAlunosMatriculadosPeriodoEscola,
)
from src.core.models import Escola
from src.dieta_especial.logs_models.models import (
    LogQuantidadeDietasAutorizadas,
    LogQuantidadeDietasAutorizadasCEI,
)


def _parse_data(valor):
    data = parse_date(valor)
    if data is None:
        raise CommandError(f"Data inválida: {valor}. Utilize o formato AAAA-MM-DD.")
    return data


class Command(BaseCommand):
    help = (
        "Duplica os logs de alunos matriculados e de dietas autorizadas de um dia "
        "base para todos os dias seguintes do mês ou para o intervalo informado, "
        "independentemente de serem dias letivos."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dia-base",
            required=True,
            type=_parse_data,
            help="Dia usado como base para a duplicação (AAAA-MM-DD).",
        )
        parser.add_argument(
            "--data-inicial",
            type=_parse_data,
            help="Primeiro dia a receber os logs (AAAA-MM-DD).",
        )
        parser.add_argument(
            "--data-final",
            type=_parse_data,
            help="Último dia a receber os logs (AAAA-MM-DD).",
        )

    def handle(self, *args, **options):
        dia_base = self._normaliza_data(options["dia_base"])
        data_inicial, data_final = self._obter_intervalo(
            dia_base,
            self._normaliza_data(options.get("data_inicial")),
            self._normaliza_data(options.get("data_final")),
        )

        escolas = list(self._obter_escolas_com_logs(dia_base))
        if not escolas:
            self.stdout.write(
                self.style.WARNING(
                    f"Nenhum log encontrado no dia base {dia_base:%d/%m/%Y}."
                )
            )
            return

        dias = self._obter_dias_destino(data_inicial, data_final)
        if not dias:
            self.stdout.write(
                self.style.WARNING("Nenhum dia para duplicação no intervalo informado.")
            )
            return

        self.stdout.write(
            self.style.WARNING(
                f"Iniciando duplicação de {dia_base:%d/%m/%Y} para "
                f"{data_inicial:%d/%m/%Y} a {data_final:%d/%m/%Y}. "
                f"Total de escolas: {len(escolas)}."
            )
        )

        total = 0
        intervalo_progresso = 1 if options.get("verbosity", 1) >= 2 else 10
        for indice, escola in enumerate(escolas, start=1):
            total_escola = self._replicar_logs(escola, dia_base, dias)
            total += total_escola

            if (
                indice == 1
                or indice % intervalo_progresso == 0
                or indice == len(escolas)
            ):
                self.stdout.write(
                    f"[{indice}/{len(escolas)}] {escola.nome}: "
                    f"{total_escola} log(s) nesta escola | "
                    f"{total} log(s) no total."
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Duplicação concluída: {total} log(s) replicado(s) "
                f"para {len(escolas)} escola(s)."
            )
        )

    @staticmethod
    def _normaliza_data(valor):
        if isinstance(valor, str):
            return _parse_data(valor)
        return valor

    @staticmethod
    def _obter_intervalo(dia_base, data_inicial, data_final):
        if bool(data_inicial) != bool(data_final):
            raise CommandError(
                "Informe --data-inicial e --data-final juntos ou não informe nenhum."
            )

        if data_inicial and data_final:
            if data_inicial <= dia_base:
                raise CommandError("--data-inicial deve ser posterior ao --dia-base.")
            if data_final < data_inicial:
                raise CommandError(
                    "--data-final deve ser maior ou igual a --data-inicial."
                )
            return data_inicial, data_final

        ultimo_dia_mes = datetime.date(
            dia_base.year,
            dia_base.month,
            calendar.monthrange(dia_base.year, dia_base.month)[1],
        )
        return dia_base + datetime.timedelta(days=1), ultimo_dia_mes

    @staticmethod
    def _obter_escolas_com_logs(dia_base):
        modelos_filtros = (
            (
                LogAlunosMatriculadosPeriodoEscola,
                {"criado_em__date": dia_base},
            ),
            (
                LogAlunosMatriculadosFaixaEtariaDia,
                {"data": dia_base},
            ),
            (
                LogQuantidadeDietasAutorizadas,
                {"data": dia_base},
            ),
            (
                LogQuantidadeDietasAutorizadasCEI,
                {"data": dia_base},
            ),
        )
        escolas_ids = set()
        for modelo, filtro in modelos_filtros:
            escolas_ids.update(
                modelo.objects.filter(**filtro).values_list("escola_id", flat=True)
            )

        return Escola.objects.filter(id__in=escolas_ids).order_by("nome")

    @staticmethod
    def _obter_dias_destino(data_inicial, data_final):
        quantidade_dias = (data_final - data_inicial).days
        return [
            data_inicial + datetime.timedelta(days=indice)
            for indice in range(quantidade_dias + 1)
        ]

    def _replicar_logs(self, escola, dia_base, dias):
        return (
            self._replicar_matriculados_por_periodo(escola, dia_base, dias)
            + self._replicar_matriculados_por_faixa(escola, dia_base, dias)
            + self._replicar_dietas_autorizadas(escola, dia_base, dias)
            + self._replicar_dietas_autorizadas_cei(escola, dia_base, dias)
        )

    @staticmethod
    def _replicar_matriculados_por_periodo(escola, dia_base, dias):
        modelo = LogAlunosMatriculadosPeriodoEscola
        logs_base = list(modelo.objects.filter(escola=escola, criado_em__date=dia_base))
        if not logs_base:
            return 0

        existentes = {
            (
                log.criado_em.date(),
                log.periodo_escolar_id,
                log.tipo_turma,
                log.cei_ou_emei,
                log.infantil_ou_fundamental,
            ): log
            for log in modelo.objects.filter(escola=escola, criado_em__date__in=dias)
        }

        novos, atualizar = Command._preparar_logs_regular(
            escola, logs_base, existentes, dias
        )
        criados = modelo.objects.bulk_create(novos)
        Command._atualizar_criado_em(criados)
        if atualizar:
            modelo.objects.bulk_update(atualizar, ["quantidade_alunos", "observacao"])
        return len(novos) + len(atualizar)

    @staticmethod
    def _preparar_logs_regular(escola, logs_base, existentes, dias):
        novos = []
        atualizar = []
        for dia in dias:
            for log in logs_base:
                chave = (
                    dia,
                    log.periodo_escolar_id,
                    log.tipo_turma,
                    log.cei_ou_emei,
                    log.infantil_ou_fundamental,
                )
                if chave in existentes:
                    log_replicado = existentes[chave]
                    log_replicado.quantidade_alunos = log.quantidade_alunos
                    log_replicado.observacao = log.observacao
                    atualizar.append(log_replicado)
                else:
                    novo = LogAlunosMatriculadosPeriodoEscola(
                        escola=escola,
                        periodo_escolar_id=log.periodo_escolar_id,
                        quantidade_alunos=log.quantidade_alunos,
                        tipo_turma=log.tipo_turma,
                        cei_ou_emei=log.cei_ou_emei,
                        infantil_ou_fundamental=log.infantil_ou_fundamental,
                        observacao=log.observacao,
                    )
                    novo._dia_destino = dia
                    novos.append(novo)
        return novos, atualizar

    @staticmethod
    def _atualizar_criado_em(logs):
        for log in logs:
            log.criado_em = datetime.datetime.combine(
                log._dia_destino, datetime.time.min
            )
        if logs:
            LogAlunosMatriculadosPeriodoEscola.objects.bulk_update(logs, ["criado_em"])

    @staticmethod
    def _replicar_matriculados_por_faixa(escola, dia_base, dias):
        modelo = LogAlunosMatriculadosFaixaEtariaDia
        logs_base = list(modelo.objects.filter(escola=escola, data=dia_base))
        if not logs_base:
            return 0

        existentes = {
            (log.data, log.periodo_escolar_id, log.faixa_etaria_id): log
            for log in modelo.objects.filter(escola=escola, data__in=dias)
        }

        novos = []
        atualizar = []
        for dia in dias:
            for log in logs_base:
                chave = (dia, log.periodo_escolar_id, log.faixa_etaria_id)
                if chave in existentes:
                    log_replicado = existentes[chave]
                    log_replicado.quantidade = log.quantidade
                    atualizar.append(log_replicado)
                else:
                    novos.append(
                        modelo(
                            escola=escola,
                            data=dia,
                            periodo_escolar_id=log.periodo_escolar_id,
                            faixa_etaria_id=log.faixa_etaria_id,
                            quantidade=log.quantidade,
                        )
                    )

        modelo.objects.bulk_create(novos)
        if atualizar:
            modelo.objects.bulk_update(atualizar, ["quantidade"])
        return len(novos) + len(atualizar)

    @staticmethod
    def _replicar_dietas_autorizadas(escola, dia_base, dias):
        modelo = LogQuantidadeDietasAutorizadas
        logs_base = list(modelo.objects.filter(escola=escola, data=dia_base))
        if not logs_base:
            return 0

        existentes = {
            (
                log.data,
                log.periodo_escolar_id,
                log.classificacao_id,
                log.cei_ou_emei,
                log.infantil_ou_fundamental,
            ): log
            for log in modelo.objects.filter(escola=escola, data__in=dias)
        }

        novos = []
        atualizar = []
        for dia in dias:
            for log in logs_base:
                chave = (
                    dia,
                    log.periodo_escolar_id,
                    log.classificacao_id,
                    log.cei_ou_emei,
                    log.infantil_ou_fundamental,
                )
                if chave in existentes:
                    log_replicado = existentes[chave]
                    log_replicado.quantidade = log.quantidade
                    atualizar.append(log_replicado)
                else:
                    novos.append(
                        modelo(
                            escola=escola,
                            data=dia,
                            periodo_escolar_id=log.periodo_escolar_id,
                            classificacao_id=log.classificacao_id,
                            quantidade=log.quantidade,
                            cei_ou_emei=log.cei_ou_emei,
                            infantil_ou_fundamental=log.infantil_ou_fundamental,
                        )
                    )

        modelo.objects.bulk_create(novos)
        if atualizar:
            modelo.objects.bulk_update(atualizar, ["quantidade"])
        return len(novos) + len(atualizar)

    @staticmethod
    def _replicar_dietas_autorizadas_cei(escola, dia_base, dias):
        modelo = LogQuantidadeDietasAutorizadasCEI
        logs_base = list(modelo.objects.filter(escola=escola, data=dia_base))
        if not logs_base:
            return 0

        existentes = {
            (
                log.data,
                log.periodo_escolar_id,
                log.faixa_etaria_id,
                log.classificacao_id,
            ): log
            for log in modelo.objects.filter(escola=escola, data__in=dias)
        }

        novos = []
        atualizar = []
        for dia in dias:
            for log in logs_base:
                chave = (
                    dia,
                    log.periodo_escolar_id,
                    log.faixa_etaria_id,
                    log.classificacao_id,
                )
                if chave in existentes:
                    log_replicado = existentes[chave]
                    log_replicado.quantidade = log.quantidade
                    atualizar.append(log_replicado)
                else:
                    novos.append(
                        modelo(
                            escola=escola,
                            data=dia,
                            periodo_escolar_id=log.periodo_escolar_id,
                            faixa_etaria_id=log.faixa_etaria_id,
                            classificacao_id=log.classificacao_id,
                            quantidade=log.quantidade,
                        )
                    )

        modelo.objects.bulk_create(novos)
        if atualizar:
            modelo.objects.bulk_update(atualizar, ["quantidade"])
        return len(novos) + len(atualizar)
