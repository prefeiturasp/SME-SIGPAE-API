from django.utils import timezone
from rest_framework.exceptions import ValidationError

from src.cardapio.base.models import (
    HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar,
    HistoricoHorarioAlimentacao,
)


def salvar_horarios_alimentacao(escola, dados_horarios, usuario):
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
    houve_mudanca = False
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
        horario, horario_modificado = _salvar_horario(
            escola, dados, horarios_existentes.get(combinacao)
        )
        if horario_modificado:
            houve_mudanca = True
        horarios.append(horario)

    _registrar_primeiro_cadastro(
        escola,
        usuario,
        possui_horarios=bool(horarios_existentes),
    )
    if houve_mudanca and horarios_existentes:
        _registrar_ultima_alteracao(escola, usuario)
    return horarios


def _salvar_horario(escola, dados, horario):
    if horario is None:
        horario = HorarioDoComboDoTipoDeAlimentacaoPorUnidadeEscolar.objects.create(
            escola=escola,
            periodo_escolar=dados["periodo_escolar"],
            tipo_alimentacao=dados.get("tipo_alimentacao"),
            alimentacao_lancamento_especial=dados.get(
                "alimentacao_lancamento_especial"
            ),
            hora_inicial=dados["hora_inicial"],
            hora_final=dados["hora_final"],
        )
        return horario, True
    houve_alteracao = (
        horario.hora_inicial != dados["hora_inicial"]
        or horario.hora_final != dados["hora_final"]
    )
    if houve_alteracao:
        horario.hora_inicial = dados["hora_inicial"]
        horario.hora_final = dados["hora_final"]
        horario.save(update_fields=["hora_inicial", "hora_final"])
    return horario, houve_alteracao


def _registrar_primeiro_cadastro(escola, usuario, possui_horarios):
    dados_cadastro = {
        "nome_escola": escola.nome,
        "data_acao": None,
    }

    if not possui_horarios:
        dados_cadastro.update(
            {
                "usuario": usuario,
                "nome_responsavel": usuario.nome,
                "perfil_responsavel": usuario.vinculo_atual.perfil.nome,
                "registro_funcional_responsavel": usuario.registro_funcional or "",
                "data_acao": timezone.now(),
            }
        )

    HistoricoHorarioAlimentacao.objects.get_or_create(
        escola=escola,
        tipo_acao=HistoricoHorarioAlimentacao.PRIMEIRO_CADASTRO,
        defaults=dados_cadastro,
    )


def _registrar_ultima_alteracao(escola, usuario):
    HistoricoHorarioAlimentacao.objects.update_or_create(
        escola=escola,
        tipo_acao=HistoricoHorarioAlimentacao.ULTIMA_ALTERACAO,
        defaults={
            "usuario": usuario,
            "nome_responsavel": usuario.nome,
            "perfil_responsavel": usuario.vinculo_atual.perfil.nome,
            "registro_funcional_responsavel": usuario.registro_funcional or "",
            "nome_escola": escola.nome,
            "data_acao": timezone.now(),
        },
    )
