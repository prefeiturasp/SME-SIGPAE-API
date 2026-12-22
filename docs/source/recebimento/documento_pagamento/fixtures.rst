fixtures
========

factories
---------

.. automodule:: src.recebimento.documento_pagamento.fixtures.factories
   :members:
   :show-inheritance:

.. automodule:: src.recebimento.documento_pagamento.fixtures.factories.documento_pagamento_factory
   :members:
   :show-inheritance:

Factories utilizadas nos testes:

- ``DocumentoDePagamentoFactory``: cria um ``DocumentoDePagamento`` vinculado
  a um cronograma e etapa.
- ``NotaFiscalDocumentoDePagamentoFactory``: cria uma nota fiscal com PDF de
  teste.
- ``TipoDeDocumentoDePagamentoFactory``: cria um tipo de documento
  complementar vinculado a um documento de pagamento.
- ``ArquivoDoTipoDeDocumentoDePagamentoFactory``: cria um anexo vinculado a
  um tipo de documento complementar.
