api
===

.. automodule:: src.recebimento.documento_pagamento.api
   :members:
   :show-inheritance:

A API do submódulo expõe o endpoint ``/documentos-de-pagamento/`` (basename
``documentos-de-pagamento``), restrito a usuários fornecedores
(``UsuarioEhFornecedor`` — perfis ``ADMINISTRADOR_EMPRESA`` e
``USUARIO_EMPRESA`` vinculados a empresa fornecedora):

- ``POST /documentos-de-pagamento/`` — cadastra um novo documento de
  pagamento com suas notas fiscais (PDF até 10 MB) e documentos
  complementares (PDF, PNG, JPG ou JPEG até 10 MB).
- ``GET /documentos-de-pagamento/cronogramas/`` — lista todos os cronogramas
  vinculados à empresa do usuário fornecedor autenticado.
- ``GET /documentos-de-pagamento/opcoes-cronograma/?cronograma_uuid={uuid}``
  — retorna as etapas/partes (cronograma terminado em ``A``) ou cronogramas
  semanais exceto ``RASCUNHO`` (cronograma terminado em ``P``), além do nome
  do produto vinculado.

viewsets
--------

.. automodule:: src.recebimento.documento_pagamento.api.viewsets
   :members:
   :show-inheritance:

helpers
-------

.. automodule:: src.recebimento.documento_pagamento.api.helpers
   :members:
   :show-inheritance:

serializers
-----------

.. automodule:: src.recebimento.documento_pagamento.api.serializers.serializers
   :members:
   :show-inheritance:

serializer\_create
------------------

.. automodule:: src.recebimento.documento_pagamento.api.serializers.serializer_create
   :members:
   :show-inheritance:
