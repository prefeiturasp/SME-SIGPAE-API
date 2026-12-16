import json

from rest_framework import serializers

from src.core.models import Escola


def obter_anexos_ocorrencia(anexos_json: str | None) -> list[dict]:
    anexos = anexos_json

    if not anexos:
        return []

    try:
        anexos = json.loads(anexos)
    except (TypeError, ValueError):
        raise serializers.ValidationError(
            {"anexos": "Formato inválido para os anexos."}
        )

    if not isinstance(anexos, list):
        raise serializers.ValidationError(
            {"anexos": "Os anexos devem ser enviados em uma lista."}
        )

    if any(not isinstance(anexo, dict) for anexo in anexos):
        raise serializers.ValidationError(
            {"anexos": "Formato inválido para os anexos."}
        )

    return anexos


def obter_erros_anexos_ocorrencia(anexos: list[dict]) -> list[dict]:
    extensoes = []

    for anexo in anexos:
        nome = anexo.get("nome")
        conteudo = anexo.get("base64")

        if not isinstance(nome, str) or not conteudo:
            continue

        extensao = nome.rsplit(".", 1)[-1].lower()
        extensoes.append(extensao)

    erros = []

    if "pdf" not in extensoes:
        erros.append(
            {
                "periodo_escolar": "OCORRENCIAS",
                "erro": "Falta anexar o arquivo em PDF",
            }
        )

    if (
        "xls" not in extensoes
        and "xlsx" not in extensoes
        and "xlsm" not in extensoes
    ):
        erros.append(
            {
                "periodo_escolar": "OCORRENCIAS",
                "erro": "Falta anexar o arquivo em Excel",
            }
        )

    if len(anexos) > 2:
        erros.append(
            {
                "periodo_escolar": "OCORRENCIAS",
                "erro": "Anexe somente um arquivo PDF e um arquivo Excel.",
            }
        )

    return erros


def escola_possui_imr(escola: Escola) -> bool:
    if not escola.lote:
        return False

    return escola.lote.contratos_do_lote.filter(
        encerrado=False,
        edital__eh_imr=True,
    ).exists()


def validar_anexos_ocorrencia(anexos_json: str | None) -> None:
    anexos = obter_anexos_ocorrencia(anexos_json)
    erros = obter_erros_anexos_ocorrencia(anexos)

    if erros:
        raise serializers.ValidationError(erros)
