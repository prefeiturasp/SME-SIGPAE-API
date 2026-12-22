from django.core.files.base import ContentFile
from factory import LazyAttribute, LazyFunction, SubFactory
from factory.django import DjangoModelFactory
from faker import Faker

from src.pre_recebimento.cronograma_entrega.fixtures.factories.cronograma_factory import (
    CronogramaFactory,
    EtapasDoCronogramaFactory,
)
from src.recebimento.documento_pagamento.models import (
    ArquivoDoTipoDeDocumentoDePagamento,
    DocumentoDePagamento,
    NotaFiscalDocumentoDePagamento,
    TipoDeDocumentoDePagamento,
)

fake = Faker("pt_BR")


class DocumentoDePagamentoFactory(DjangoModelFactory):
    """Factory para o modelo ``DocumentoDePagamento``."""

    class Meta:
        model = DocumentoDePagamento

    cronograma = SubFactory(CronogramaFactory)
    etapa_cronograma = LazyAttribute(
        lambda obj: EtapasDoCronogramaFactory(cronograma=obj.cronograma)
    )
    cronograma_semanal = None


class NotaFiscalDocumentoDePagamentoFactory(DjangoModelFactory):
    """Factory para o modelo ``NotaFiscalDocumentoDePagamento``."""

    class Meta:
        model = NotaFiscalDocumentoDePagamento

    documento_pagamento = SubFactory(DocumentoDePagamentoFactory)
    numero = LazyFunction(
        lambda: str(fake.unique.random_int(min=100000, max=999999999))
    )
    nome_arquivo = "nota_fiscal.pdf"
    arquivo = LazyFunction(
        lambda: ContentFile(b"%PDF-1.4\nTeste NF", name="nota_fiscal.pdf")
    )


class TipoDeDocumentoDePagamentoFactory(DjangoModelFactory):
    """Factory para o modelo ``TipoDeDocumentoDePagamento``."""

    class Meta:
        model = TipoDeDocumentoDePagamento

    documento_pagamento = SubFactory(DocumentoDePagamentoFactory)
    tipo_documento = TipoDeDocumentoDePagamento.TIPO_DOC_SOLICITACAO_PAGAMENTO
    descricao_documento = ""


class ArquivoDoTipoDeDocumentoDePagamentoFactory(DjangoModelFactory):
    """Factory para o modelo ``ArquivoDoTipoDeDocumentoDePagamento``."""

    class Meta:
        model = ArquivoDoTipoDeDocumentoDePagamento

    tipo_de_documento = SubFactory(TipoDeDocumentoDePagamentoFactory)
    nome = "documento.pdf"
    arquivo = LazyFunction(
        lambda: ContentFile(b"%PDF-1.4\nTeste documento", name="documento.pdf")
    )
