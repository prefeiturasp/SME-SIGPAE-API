import unicodedata

from src.imr.models import TipoOcorrencia


def normalizar_titulo(titulo: str) -> str:
    titulo = unicodedata.normalize("NFKD", titulo)
    return "".join(
        caractere for caractere in titulo if not unicodedata.combining(caractere)
    ).strip().rstrip(":").strip().lower()


def identificar_campos_quantidades(
    tipo_ocorrencia: TipoOcorrencia,
) -> tuple[str, str] | None:
    titulo = normalizar_titulo(tipo_ocorrencia.titulo)
    if not titulo.startswith("quantidade/qualidade de utensilios de mesa"):
        return None

    campos = {
        normalizar_titulo(campo.titulo): str(campo.uuid)
        for campo in tipo_ocorrencia.parametrizacoes.select_related("tipo_pergunta")
        if campo.tipo_pergunta.nome == "Campo Numérico"
    }
    servivel = campos.get("quantidade estimada servivel do item")
    reposicao = campos.get("quantidade para reposicao/adequacao")

    if servivel is None or reposicao is None:
        return None

    return servivel, reposicao


def agrupar_quantidades(respostas: list[dict], campos: tuple[str, str]) -> dict:
    grupos = {}
    for resposta in respostas:
        campo = str(resposta.get("parametrizacao"))
        if campo not in campos:
            continue

        grupo = resposta.get("grupo", 1)
        grupos.setdefault(grupo, {})[campo] = resposta.get("resposta")

    return grupos


def soma_excede_frequencia(valores: dict, campos: tuple[str, str], frequencia: int) -> bool:
    servivel = valores.get(campos[0])
    reposicao = valores.get(campos[1])
    if servivel is None or reposicao is None:
        return False

    try:
        return float(servivel) + float(reposicao) > frequencia
    except (TypeError, ValueError):
        return False


def validar_soma_quantidades(
    tipo_ocorrencia: TipoOcorrencia,
    respostas: list[dict],
    maior_frequencia: int | None,
) -> list[dict]:
    if maior_frequencia is None:
        return []

    campos = identificar_campos_quantidades(tipo_ocorrencia)
    if campos is None:
        return []

    grupos = agrupar_quantidades(respostas, campos)
    return [
        {
            "parametrizacao": campos[1],
            "grupo": grupo,
            "erro": (
                "A soma da quantidade servível e da quantidade para "
                "reposição/adequação não pode ultrapassar a maior "
                "frequência registrada no período."
            ),
        }
        for grupo, valores in grupos.items()
        if soma_excede_frequencia(valores, campos, maior_frequencia)
    ]
