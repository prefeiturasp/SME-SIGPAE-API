import os

import pytest
from django.contrib.admin.sites import AdminSite
from django.db import IntegrityError
from model_bakery import baker

from src.pre_recebimento.cronograma_entrega.models import Cronograma
from src.recebimento.documento_pagamento.admin import DocumentoDePagamentoAdmin
from src.recebimento.documento_pagamento.fixtures.factories.documento_pagamento_factory import (
    ArquivoDoTipoDeDocumentoDePagamentoFactory,
    DocumentoDePagamentoFactory,
    NotaFiscalDocumentoDePagamentoFactory,
    TipoDeDocumentoDePagamentoFactory,
)
from src.recebimento.documento_pagamento.models import (
    ArquivoDoTipoDeDocumentoDePagamento,
    DocumentoDePagamento,
    NotaFiscalDocumentoDePagamento,
    TipoDeDocumentoDePagamento,
)

pytestmark = pytest.mark.django_db


class TestDocumentoDePagamentoModels:
    def test_str_documento_de_pagamento(self):
        doc = DocumentoDePagamentoFactory(cronograma__numero="196/2026A")
        assert str(doc) == f"196/2026A - {doc.id_externo}"

    def test_str_nota_fiscal_e_remocao_arquivo_ao_excluir(self):
        nota = NotaFiscalDocumentoDePagamentoFactory(
            documento_pagamento__cronograma__numero="196/2026A",
            numero="NF-001",
        )
        assert str(nota) == "196/2026A - NF NF-001"
        caminho = nota.arquivo.path
        assert os.path.isfile(caminho)

        nota.delete()
        assert not os.path.isfile(caminho)
        assert not NotaFiscalDocumentoDePagamento.objects.filter(pk=nota.pk).exists()

    def test_nota_fiscal_numero_unico_no_mesmo_documento(self):
        doc = DocumentoDePagamentoFactory()
        NotaFiscalDocumentoDePagamentoFactory(documento_pagamento=doc, numero="12345")

        with pytest.raises(IntegrityError):
            NotaFiscalDocumentoDePagamentoFactory(
                documento_pagamento=doc, numero="12345"
            )

    def test_permite_mesmo_numero_nf_em_documentos_distintos(
        self, cronograma_armazenavel, etapa_com_parte
    ):
        doc1 = DocumentoDePagamento.objects.create(
            cronograma=cronograma_armazenavel, etapa_cronograma=etapa_com_parte
        )
        doc2 = DocumentoDePagamento.objects.create(
            cronograma=cronograma_armazenavel, etapa_cronograma=etapa_com_parte
        )
        nf1 = NotaFiscalDocumentoDePagamentoFactory(
            documento_pagamento=doc1, numero="12345"
        )
        nf2 = NotaFiscalDocumentoDePagamentoFactory(
            documento_pagamento=doc2, numero="12345"
        )
        assert nf1.numero == nf2.numero == "12345"

    def test_tipo_documento_e_remocao_arquivo_ao_excluir(self):
        tipo = TipoDeDocumentoDePagamentoFactory(
            documento_pagamento__cronograma__numero="196/2026A",
            tipo_documento=TipoDeDocumentoDePagamento.TIPO_DOC_CARTA_CREDITO,
        )
        assert str(tipo) == "196/2026A - CARTA_CREDITO"

        arq = ArquivoDoTipoDeDocumentoDePagamentoFactory(
            tipo_de_documento=tipo, nome="carta.pdf"
        )
        assert str(arq) == "CARTA_CREDITO - carta.pdf"
        caminho = arq.arquivo.path
        assert os.path.isfile(caminho)

        arq.delete()
        assert not os.path.isfile(caminho)
        assert not ArquivoDoTipoDeDocumentoDePagamento.objects.filter(
            pk=arq.pk
        ).exists()

    def test_str_modelos_sem_relacionamento_pai(self):
        nota = NotaFiscalDocumentoDePagamento(numero="NF-SOLTA")
        assert str(nota) == "NF-SOLTA"

        tipo = TipoDeDocumentoDePagamento(id=42)
        assert str(tipo) == "42"

        arq = ArquivoDoTipoDeDocumentoDePagamento(id=99)
        assert str(arq) == "99"

    def test_admin_get_cronograma_e_get_produto(
        self, cronograma_armazenavel, etapa_com_parte
    ):
        admin_inst = DocumentoDePagamentoAdmin(DocumentoDePagamento, AdminSite())

        doc_com_produto = DocumentoDePagamento.objects.create(
            cronograma=cronograma_armazenavel,
            etapa_cronograma=etapa_com_parte,
        )
        assert admin_inst.get_cronograma(doc_com_produto) == "196/2026A"
        assert admin_inst.get_produto(doc_com_produto) == "LEITE CONDENSADO"

        cronograma_sem_ficha = baker.make(
            Cronograma, numero="500/2026A", ficha_tecnica=None
        )
        doc_sem_ficha = DocumentoDePagamento.objects.create(
            cronograma=cronograma_sem_ficha
        )
        assert admin_inst.get_produto(doc_sem_ficha) == ""
