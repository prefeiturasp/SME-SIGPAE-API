import os

from django.core.validators import FileExtensionValidator
from django.db import models

from src.dados_comuns.behaviors import (
    ModeloBase,
    TemChaveExterna,
    TemIdentificadorExternoAmigavel,
)
from src.dados_comuns.constants import StringsVerboseNameModels
from src.dados_comuns.validators import validate_file_size_10mb
from src.pre_recebimento.cronograma_entrega.models import (
    Cronograma,
    EtapasDoCronograma,
)
from src.pre_recebimento.cronograma_semanal.models import CronogramaSemanal

DOCUMENTO_DE_PAGAMENTO = "Documento de Pagamento"


class DocumentoDePagamento(ModeloBase, TemIdentificadorExternoAmigavel):
    """Conjunto de documentos de pagamento enviados pelo fornecedor.

    Vincula um cronograma (e sua respectiva etapa/parte para cronogramas
    terminados em ``A``, ou cronograma semanal para cronogramas terminados
    em ``P``) às notas fiscais e aos demais documentos comprobatórios
    necessários ao processo de pagamento.
    """

    cronograma = models.ForeignKey(
        Cronograma,
        on_delete=models.PROTECT,
        related_name="documentos_de_pagamento",
        verbose_name="Cronograma",
    )
    etapa_cronograma = models.ForeignKey(
        EtapasDoCronograma,
        on_delete=models.PROTECT,
        related_name="documentos_de_pagamento",
        verbose_name="Etapa do Cronograma",
        blank=True,
        null=True,
    )
    cronograma_semanal = models.ForeignKey(
        CronogramaSemanal,
        on_delete=models.PROTECT,
        related_name="documentos_de_pagamento",
        verbose_name="Cronograma Semanal",
        blank=True,
        null=True,
    )

    def __str__(self):
        """Retorna o número do cronograma e o identificador amigável."""
        numero = self.cronograma.numero if self.cronograma_id else "-"
        return f"{numero} - {self.id_externo}"

    class Meta:
        verbose_name = DOCUMENTO_DE_PAGAMENTO
        verbose_name_plural = "Documentos de Pagamento"


class NotaFiscalDocumentoDePagamento(TemChaveExterna):
    """Nota fiscal vinculada a um documento de pagamento.

    Cada nota fiscal possui número único dentro do mesmo documento de
    pagamento e um único arquivo PDF comprobatório (até 10 MB).
    """

    documento_pagamento = models.ForeignKey(
        DocumentoDePagamento,
        on_delete=models.CASCADE,
        related_name="notas_fiscais",
        verbose_name=DOCUMENTO_DE_PAGAMENTO,
    )
    numero = models.CharField("Nº da Nota Fiscal", max_length=100)
    arquivo = models.FileField(
        upload_to="documentos_de_pagamento/notas_fiscais",
        validators=[
            FileExtensionValidator(allowed_extensions=["PDF"]),
            validate_file_size_10mb,
        ],
    )
    nome_arquivo = models.CharField(max_length=255, blank=True)

    def __str__(self):
        """Retorna o número do cronograma e o número da nota fiscal."""
        if self.documento_pagamento_id:
            return f"{self.documento_pagamento.cronograma.numero} - NF {self.numero}"
        return self.numero

    def delete(self, *args, **kwargs):
        """Remove o arquivo físico do disco antes de excluir o registro."""
        if self.arquivo and os.path.isfile(self.arquivo.path):
            os.remove(self.arquivo.path)
        super().delete(*args, **kwargs)

    class Meta:
        verbose_name = "Nota Fiscal do Documento de Pagamento"
        verbose_name_plural = "Notas Fiscais dos Documentos de Pagamento"
        unique_together = ["documento_pagamento", "numero"]


class TipoDeDocumentoDePagamento(TemChaveExterna):
    """Tipo de documento complementar enviado no cadastro de pagamento.

    Cada tipo pode aparecer no máximo uma vez por documento de pagamento
    (``unique_together``) e possui um ou mais arquivos anexados. Quando o
    tipo é ``OUTROS``, o campo ``descricao_documento`` é obrigatório.
    """

    TIPO_DOC_DECLARACAO_ISENCAO_IR = "DECLARACAO_ISENCAO_IMPOSTO_RENDA"
    TIPO_DOC_SOLICITACAO_PAGAMENTO = "SOLICITACAO_PAGAMENTO"
    TIPO_DOC_TERMO_RESPONSABILIDADE = "TERMO_RESPONSABILIDADE"
    TIPO_DOC_CARTA_CREDITO = "CARTA_CREDITO"
    TIPO_DOC_CARTA_JUSTIFICATIVA_NF_APOS_ENTREGA = "CARTA_JUSTIFICATIVA_NF_APOS_ENTREGA"
    TIPO_DOC_OUTROS = "OUTROS"

    TIPO_DOC_CHOICES = (
        (
            TIPO_DOC_DECLARACAO_ISENCAO_IR,
            "Declaração de Isenção de Imposto de Renda",
        ),
        (TIPO_DOC_SOLICITACAO_PAGAMENTO, "Solicitação de Pagamento"),
        (TIPO_DOC_TERMO_RESPONSABILIDADE, "Termo de Responsabilidade"),
        (TIPO_DOC_CARTA_CREDITO, "Carta de Crédito"),
        (
            TIPO_DOC_CARTA_JUSTIFICATIVA_NF_APOS_ENTREGA,
            "Carta de Justificativa da Emissão da Nota Fiscal Após Entrega",
        ),
        (TIPO_DOC_OUTROS, "Outros"),
    )

    documento_pagamento = models.ForeignKey(
        DocumentoDePagamento,
        on_delete=models.CASCADE,
        related_name="tipos_de_documentos",
        verbose_name=DOCUMENTO_DE_PAGAMENTO,
    )
    tipo_documento = models.CharField(
        choices=TIPO_DOC_CHOICES,
        max_length=50,
    )
    descricao_documento = models.TextField(
        StringsVerboseNameModels.DESCRICAO_DO_DOCUMENTO.value,
        blank=True,
    )

    def __str__(self):
        """Retorna o cronograma e o tipo do documento complementar."""
        if self.documento_pagamento_id:
            return (
                f"{self.documento_pagamento.cronograma.numero} - {self.tipo_documento}"
            )
        return str(self.id)

    class Meta:
        verbose_name = "Tipo de Documento de Pagamento"
        verbose_name_plural = "Tipos de Documentos de Pagamento"
        unique_together = ["documento_pagamento", "tipo_documento"]


class ArquivoDoTipoDeDocumentoDePagamento(TemChaveExterna):
    """Arquivo anexado a um tipo de documento complementar de pagamento.

    Aceita arquivos ``PDF``, ``PNG``, ``JPG`` e ``JPEG`` com tamanho máximo
    de 10 MB.
    """

    tipo_de_documento = models.ForeignKey(
        TipoDeDocumentoDePagamento,
        on_delete=models.CASCADE,
        related_name="arquivos",
        verbose_name="Tipo de Documento",
    )
    arquivo = models.FileField(
        upload_to="documentos_de_pagamento/outros_documentos",
        validators=[
            FileExtensionValidator(allowed_extensions=["PDF", "PNG", "JPG", "JPEG"]),
            validate_file_size_10mb,
        ],
    )
    nome = models.CharField(max_length=255, blank=True)

    def __str__(self):
        """Retorna o tipo do documento e o nome do arquivo."""
        if self.tipo_de_documento_id:
            return f"{self.tipo_de_documento.tipo_documento} - {self.nome}"
        return str(self.id)

    def delete(self, *args, **kwargs):
        """Remove o arquivo físico do disco antes de excluir o registro."""
        if self.arquivo and os.path.isfile(self.arquivo.path):
            os.remove(self.arquivo.path)
        super().delete(*args, **kwargs)

    class Meta:
        verbose_name = "Arquivo do Tipo de Documento de Pagamento"
        verbose_name_plural = "Arquivos dos Tipos de Documentos de Pagamento"
