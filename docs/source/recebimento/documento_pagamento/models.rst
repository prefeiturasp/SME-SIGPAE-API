models
======

.. automodule:: src.recebimento.documento_pagamento.models
   :members:
   :show-inheritance:
   :exclude-members:
      DocumentoDePagamento,
      NotaFiscalDocumentoDePagamento,
      TipoDeDocumentoDePagamento,
      ArquivoDoTipoDeDocumentoDePagamento,
      DoesNotExist,
      MultipleObjectsReturned

DocumentoDePagamento
--------------------

Modelo central do submódulo. Registra o envio dos documentos de pagamento
pelo fornecedor vinculados a um cronograma e à respectiva etapa/parte
(cronograma terminado em ``A``) ou cronograma semanal (cronograma terminado
em ``P``).

Regras de negócio:

- Um mesmo par ``(cronograma, etapa_cronograma)`` ou
  ``(cronograma, cronograma_semanal)`` pode possuir múltiplos cadastros de
  documentos de pagamento.
- O cronograma deve pertencer à empresa do usuário fornecedor autenticado.

.. autoclass:: DocumentoDePagamento
   :members:
   :show-inheritance:
   :exclude-members: DoesNotExist, MultipleObjectsReturned, alterado_em, criado_em, cronograma, cronograma_id, cronograma_semanal, cronograma_semanal_id, etapa_cronograma, etapa_cronograma_id, get_next_by_alterado_em, get_next_by_criado_em, get_previous_by_alterado_em, get_previous_by_criado_em, id, id_externo, notas_fiscais, objects, tipos_de_documentos, uuid

   .. attribute:: id
      :type: int

      **Origem:**
      ``dados_comuns/behaviors.py`` (``ModeloBase``)

      **Descrição:**
      Chave primária inteira criada automaticamente pelo Django.

   .. attribute:: uuid
      :type: uuid.UUID

      **Origem:**
      ``dados_comuns/behaviors.py`` (``TemChaveExterna``)

      **Descrição:**
      Identificador externo único do documento de pagamento.

   .. attribute:: id_externo
      :type: str

      **Origem:**
      ``dados_comuns/behaviors.py`` (``TemIdentificadorExternoAmigavel``)

      **Descrição:**
      Identificador externo amigável composto pelos 5 primeiros caracteres
      maiúsculos do UUID.

   .. attribute:: cronograma
      :type: cronograma_entrega.Cronograma

      **Descrição:**
      Cronograma de entrega vinculado (``on_delete=PROTECT``,
      ``related_name="documentos_de_pagamento"``).

   .. attribute:: etapa_cronograma
      :type: cronograma_entrega.EtapasDoCronograma | None

      **Descrição:**
      Etapa e parte do cronograma, obrigatória quando o número do cronograma
      termina com ``A`` (``on_delete=PROTECT``).

   .. attribute:: cronograma_semanal
      :type: cronograma_semanal.CronogramaSemanal | None

      **Descrição:**
      Cronograma semanal vinculado, obrigatório quando o número do cronograma
      termina com ``P`` (``on_delete=PROTECT``).

   .. attribute:: criado_em
      :type: datetime.datetime

      **Origem:**
      ``dados_comuns/behaviors.py`` (``CriadoEm``)

      **Descrição:**
      Timestamp preenchido automaticamente na criação do registro.

   .. attribute:: alterado_em
      :type: datetime.datetime

      **Origem:**
      ``dados_comuns/behaviors.py`` (``TemAlteradoEm``)

      **Descrição:**
      Timestamp preenchido automaticamente na última alteração do registro.

   .. attribute:: notas_fiscais
      :type: django.db.models.QuerySet[NotaFiscalDocumentoDePagamento]

      **Descrição:**
      Relação reversa 1:N com :class:`NotaFiscalDocumentoDePagamento`
      (``related_name="notas_fiscais"``).

   .. attribute:: tipos_de_documentos
      :type: django.db.models.QuerySet[TipoDeDocumentoDePagamento]

      **Descrição:**
      Relação reversa 1:N com :class:`TipoDeDocumentoDePagamento`
      (``related_name="tipos_de_documentos"``).

NotaFiscalDocumentoDePagamento
------------------------------

Nota fiscal vinculada a um documento de pagamento, com número único dentro do
mesmo documento e um único arquivo PDF de até 10 MB.

Regras de negócio:

- Extensão aceita: ``PDF`` (``FileExtensionValidator``).
- Tamanho máximo de 10 MB (``validate_file_size_10mb``).
- ``unique_together = ["documento_pagamento", "numero"]`` impede repetição do
  número da nota fiscal dentro do mesmo cadastro, sem restringir cadastros
  distintos.
- Ao excluir o registro, o arquivo físico também é removido do disco.

.. autoclass:: NotaFiscalDocumentoDePagamento
   :members:
   :show-inheritance:
   :exclude-members: DoesNotExist, MultipleObjectsReturned, arquivo, delete, documento_pagamento, documento_pagamento_id, id, nome_arquivo, numero, objects, uuid

   .. attribute:: id
      :type: int

      **Descrição:**
      Chave primária inteira criada automaticamente pelo Django.

   .. attribute:: uuid
      :type: uuid.UUID

      **Origem:**
      ``dados_comuns/behaviors.py`` (``TemChaveExterna``)

      **Descrição:**
      Identificador externo único da nota fiscal.

   .. attribute:: documento_pagamento
      :type: DocumentoDePagamento

      **Descrição:**
      Documento de pagamento ao qual a nota fiscal pertence
      (``on_delete=CASCADE``).

   .. attribute:: numero
      :type: str

      **Descrição:**
      Número da nota fiscal informado manualmente (texto livre até 100
      caracteres).

   .. attribute:: arquivo
      :type: django.db.models.fields.files.FieldFile

      **Descrição:**
      Arquivo PDF da nota fiscal
      (``upload_to="documentos_de_pagamento/notas_fiscais"``).

   .. attribute:: nome_arquivo
      :type: str

      **Descrição:**
      Nome original de exibição do arquivo PDF anexado.

TipoDeDocumentoDePagamento
--------------------------

Tipo de documento complementar selecionado pelo fornecedor na seção
**Outros Documentos**, com seus respectivos anexos.

Tipos possíveis:

- ``DECLARACAO_ISENCAO_IMPOSTO_RENDA`` (Declaração de Isenção de Imposto de Renda).
- ``SOLICITACAO_PAGAMENTO`` (Solicitação de Pagamento).
- ``TERMO_RESPONSABILIDADE`` (Termo de Responsabilidade).
- ``CARTA_CREDITO`` (Carta de Crédito).
- ``CARTA_JUSTIFICATIVA_NF_APOS_ENTREGA`` (Carta de Justificativa da Emissão da Nota Fiscal Após Entrega).
- ``OUTROS`` (Outros) — exige ``descricao_documento``.

.. autoclass:: TipoDeDocumentoDePagamento
   :members:
   :show-inheritance:
   :exclude-members: DoesNotExist, MultipleObjectsReturned, TIPO_DOC_CARTA_CREDITO, TIPO_DOC_CARTA_JUSTIFICATIVA_NF_APOS_ENTREGA, TIPO_DOC_CHOICES, TIPO_DOC_DECLARACAO_ISENCAO_IR, TIPO_DOC_OUTROS, TIPO_DOC_SOLICITACAO_PAGAMENTO, TIPO_DOC_TERMO_RESPONSABILIDADE, arquivos, descricao_documento, documento_pagamento, documento_pagamento_id, get_tipo_documento_display, id, objects, tipo_documento, uuid

   .. attribute:: id
      :type: int

      **Descrição:**
      Chave primária inteira criada automaticamente pelo Django.

   .. attribute:: uuid
      :type: uuid.UUID

      **Origem:**
      ``dados_comuns/behaviors.py`` (``TemChaveExterna``)

      **Descrição:**
      Identificador externo único do tipo de documento.

   .. attribute:: documento_pagamento
      :type: DocumentoDePagamento

      **Descrição:**
      Documento de pagamento ao qual o tipo pertence (``on_delete=CASCADE``).

   .. attribute:: tipo_documento
      :type: str

      **Descrição:**
      Código do tipo de documento complementar.

   .. attribute:: descricao_documento
      :type: str

      **Descrição:**
      Descrição manual obrigatória quando ``tipo_documento = OUTROS``.

   .. attribute:: arquivos
      :type: django.db.models.QuerySet[ArquivoDoTipoDeDocumentoDePagamento]

      **Descrição:**
      Relação reversa 1:N com :class:`ArquivoDoTipoDeDocumentoDePagamento`
      (``related_name="arquivos"``).

ArquivoDoTipoDeDocumentoDePagamento
-----------------------------------

Arquivo (PDF ou imagem) anexado a um tipo de documento complementar de
pagamento.

Regras de negócio:

- Extensões aceitas: ``PDF``, ``PNG``, ``JPG`` e ``JPEG``
  (``FileExtensionValidator``).
- Tamanho máximo de 10 MB por arquivo (``validate_file_size_10mb``).
- Ao excluir o registro, o arquivo físico também é removido do disco.

.. autoclass:: ArquivoDoTipoDeDocumentoDePagamento
   :members:
   :show-inheritance:
   :exclude-members: DoesNotExist, MultipleObjectsReturned, arquivo, delete, id, nome, objects, tipo_de_documento, tipo_de_documento_id, uuid

   .. attribute:: id
      :type: int

      **Descrição:**
      Chave primária inteira criada automaticamente pelo Django.

   .. attribute:: uuid
      :type: uuid.UUID

      **Origem:**
      ``dados_comuns/behaviors.py`` (``TemChaveExterna``)

      **Descrição:**
      Identificador externo único do arquivo.

   .. attribute:: tipo_de_documento
      :type: TipoDeDocumentoDePagamento

      **Descrição:**
      Tipo de documento complementar ao qual o arquivo pertence
      (``on_delete=CASCADE``).

   .. attribute:: arquivo
      :type: django.db.models.fields.files.FieldFile

      **Descrição:**
      Arquivo anexado
      (``upload_to="documentos_de_pagamento/outros_documentos"``).

   .. attribute:: nome
      :type: str

      **Descrição:**
      Nome original de exibição do arquivo anexado.
