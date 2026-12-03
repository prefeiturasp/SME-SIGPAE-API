from rest_framework.exceptions import ValidationError

from src.cardapio.base.models import (
    HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
)


def salvar_horarios_alimentacao(escola, dados_horarios):
    horarios_existentes = {
        (
            horario.periodo_escolar_id,
            horario.tipo_alimentacao_id,
            horario.alimentacao_lancamento_especial_id,
        ): horario
        for horario in (
            HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar.objects.filter(
                escola=escola
            )
        )
    }
    horarios = []
    combinacoes = set()
    for dados in dados_horarios:
        tipo = dados.get("tipo_alimentacao")
        especial = dados.get("alimentacao_lancamento_especial")
        combinacao = (
            dados["periodo_escolar"].pk,
            tipo.pk if tipo else None,
            especial.pk if especial else None,
        )
        if combinacao in combinacoes:
            raise ValidationError("Há alimentações repetidas no mesmo período.")
        combinacoes.add(combinacao)
        horario = _salvar_horario(
            escola, dados, horarios_existentes.get(combinacao)
        )
        horarios.append(horario)
    return horarios


def _salvar_horario(escola, dados, horario):
    if horario is None:
        return HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar.objects.create(
            escola=escola,
            periodo_escolar=dados["periodo_escolar"],
            tipo_alimentacao=dados.get("tipo_alimentacao"),
            alimentacao_lancamento_especial=dados.get(
                "alimentacao_lancamento_especial"
            ),
            hora_inicial=dados["hora_inicial"],
            hora_final=dados["hora_final"],
        )
    houve_alteracao = (
        horario.hora_inicial != dados["hora_inicial"]
        or horario.hora_final != dados["hora_final"]
    )
    if houve_alteracao:
        horario.hora_inicial = dados["hora_inicial"]
        horario.hora_final = dados["hora_final"]
        horario.save(update_fields=["hora_inicial", "hora_final"])
    return horario
