documento\_pagamento
====================

Submódulo de documentos de pagamento do módulo de recebimento. Formaliza o
cadastro, pelo fornecedor, das notas fiscais (com respectivos PDFs) e dos
documentos complementares necessários ao processo de pagamento, vinculados a
um cronograma e à sua etapa/parte (cronogramas terminados em ``A``) ou
cronograma semanal (cronogramas terminados em ``P``).

O submódulo é composto por:

- **Modelos**: :class:`DocumentoDePagamento
  <src.recebimento.documento_pagamento.models.DocumentoDePagamento>`,
  :class:`NotaFiscalDocumentoDePagamento
  <src.recebimento.documento_pagamento.models.NotaFiscalDocumentoDePagamento>`,
  :class:`TipoDeDocumentoDePagamento
  <src.recebimento.documento_pagamento.models.TipoDeDocumentoDePagamento>` e
  :class:`ArquivoDoTipoDeDocumentoDePagamento
  <src.recebimento.documento_pagamento.models.ArquivoDoTipoDeDocumentoDePagamento>`.
- **API**: endpoint ``/documentos-de-pagamento/``, restrito a usuários
  fornecedores (``ADMINISTRADOR_EMPRESA`` e ``USUARIO_EMPRESA``), com ações
  para listagem de cronogramas da empresa, consulta de opções dependentes e
  cadastro completo.
- **Admin**: registro do ``DocumentoDePagamento`` com inlines de notas
  fiscais, tipos de documento complementar e anexos.
- **Fixtures**: factories utilizadas nos testes unitários.

.. automodule:: src.recebimento.documento_pagamento
   :members:
   :show-inheritance:

.. toctree::
   :maxdepth: 4

   documento_pagamento/models
   documento_pagamento/api
   documento_pagamento/admin
   documento_pagamento/fixtures
