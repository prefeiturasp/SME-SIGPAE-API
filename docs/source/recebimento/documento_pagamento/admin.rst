admin
=====

.. automodule:: src.recebimento.documento_pagamento.admin
   :members:
   :show-inheritance:

Configurações de administração do submódulo de documentos de pagamento:

- ``DocumentoDePagamentoAdmin`` (``NestedModelAdmin``): exibe cronograma,
  produto, etapa do cronograma, cronograma semanal e data de criação, com
  inlines de notas fiscais (``NotaFiscalDocumentoDePagamentoInline``) e tipos
  de documentos complementares (``TipoDeDocumentoDePagamentoInline`` contendo
  ``ArquivoDoTipoDeDocumentoDePagamentoInline``).
