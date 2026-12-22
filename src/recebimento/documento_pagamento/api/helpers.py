import base64
import binascii
import uuid

from django.core.files.base import ContentFile
from rest_framework import serializers

from src.recebimento.documento_pagamento.models import (
    ArquivoDoTipoDeDocumentoDePagamento,
    NotaFiscalDocumentoDePagamento,
    TipoDeDocumentoDePagamento,
)

LIMITE_TAMANHO_ARQUIVO_BYTES = 10 * 1024 * 1024
EXTENSOES_NOTA_FISCAL = ("PDF",)
EXTENSOES_OUTROS_DOCUMENTOS = ("PDF", "PNG", "JPG", "JPEG")


def extrair_extensao_arquivo(nome_arquivo: str) -> str:
    """Retorna a extensão do arquivo em maiúsculas (sem ponto) ou string vazia."""
    if not nome_arquivo or "." not in nome_arquivo:
        return ""
    return nome_arquivo.rsplit(".", 1)[-1].strip().upper()


def validar_arquivo_base64(
    arquivo_base64: str,
    nome_arquivo: str,
    extensoes_permitidas: tuple,
) -> None:
    """Valida extensão, formato base64 e tamanho máximo de 10 MB de um anexo."""
    if not arquivo_base64 or not nome_arquivo:
        raise serializers.ValidationError("Os campos arquivo e nome são obrigatórios.")

    extensao = extrair_extensao_arquivo(nome_arquivo)
    if extensao not in extensoes_permitidas:
        raise serializers.ValidationError(
            f"Extensão do arquivo não suportada: {extensao or 'DESCONHECIDA'}"
        )

    conteudo_bytes = _decodificar_base64(arquivo_base64)
    if len(conteudo_bytes) > LIMITE_TAMANHO_ARQUIVO_BYTES:
        raise serializers.ValidationError(
            "Arquivo superior a 10MB, não é possível fazer o upload"
        )


def _decodificar_base64(arquivo_base64: str) -> bytes:
    """Decodifica string data URL base64 retornando seus bytes."""
    if ";base64," not in arquivo_base64:
        raise serializers.ValidationError("Formato de arquivo base64 inválido.")

    _, dados_codificados = arquivo_base64.split(";base64,", 1)
    try:
        return base64.b64decode(dados_codificados, validate=True)
    except (ValueError, binascii.Error):
        raise serializers.ValidationError("Conteúdo de arquivo base64 inválido.")


def _converter_base64_com_extensao(arquivo_base64: str, nome_arquivo: str):
    """Converte base64 em ContentFile usando a extensão validada do arquivo original."""
    conteudo_bytes = _decodificar_base64(arquivo_base64)
    extensao = extrair_extensao_arquivo(nome_arquivo).lower()
    nome_gerado = f"{uuid.uuid4()}.{extensao}" if extensao else str(uuid.uuid4())
    return ContentFile(conteudo_bytes, name=nome_gerado)


def cria_notas_fiscais(notas_fiscais, documento_pagamento):
    """Persiste as notas fiscais e seus PDFs vinculados ao documento."""
    for nota in notas_fiscais:
        nome_arquivo = nota.get("nome_arquivo", "").strip()
        conteudo = _converter_base64_com_extensao(nota.get("arquivo"), nome_arquivo)
        NotaFiscalDocumentoDePagamento.objects.create(
            documento_pagamento=documento_pagamento,
            numero=nota["numero"].strip(),
            arquivo=conteudo,
            nome_arquivo=nome_arquivo,
        )


def cria_tipos_de_documentos_pagamento(tipos_de_documentos, documento_pagamento):
    """Persiste os tipos de documentos complementares e seus anexos."""
    for documento in tipos_de_documentos:
        arquivos = documento.pop("arquivos_do_tipo_de_documento", [])
        tipo_de_documento = TipoDeDocumentoDePagamento.objects.create(
            documento_pagamento=documento_pagamento,
            **documento,
        )
        for arq in arquivos:
            nome = arq.get("nome", "").strip()
            conteudo = _converter_base64_com_extensao(arq.get("arquivo"), nome)
            ArquivoDoTipoDeDocumentoDePagamento.objects.create(
                tipo_de_documento=tipo_de_documento,
                arquivo=conteudo,
                nome=nome,
            )


def formatar_label_etapa_parte(etapa) -> str:
    """Formata a exibição da etapa e parte seguindo o padrão da Ficha de Recebimento."""
    if etapa.parte is not None:
        return f"Etapa {etapa.etapa} - Parte {etapa.parte}"
    return f"Etapa {etapa.etapa}"
