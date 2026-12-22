import copy
import uuid

import pytest
from model_bakery import baker

from src.pre_recebimento.cronograma_entrega.models import Cronograma
from src.recebimento.documento_pagamento.api.serializers.serializer_create import (
    DocumentoDePagamentoCreateSerializer,
    obter_tipo_cronograma,
)
from src.recebimento.documento_pagamento.api.serializers.serializers import (
    CronogramaParaDocumentoPagamentoSerializer,
    DocumentoDePagamentoSerializer,
    EtapaCronogramaPagamentoSerializer,
)
from src.recebimento.documento_pagamento.models import (
    DocumentoDePagamento,
    TipoDeDocumentoDePagamento,
)

pytestmark = pytest.mark.django_db


class TestDocumentoDePagamentoSerializers:
    def test_cria_documento_pagamento_cronograma_a_com_multiplas_nfs(
        self, payload_documento_pagamento_a, arquivo_pdf_base64
    ):
        payload = copy.deepcopy(payload_documento_pagamento_a)
        payload["notas_fiscais"].append(
            {
                "numero": "NF-67890",
                "arquivo": arquivo_pdf_base64,
                "nome_arquivo": "nota_fiscal_2.pdf",
            }
        )

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        documento = serializer.save()

        assert DocumentoDePagamento.objects.filter(uuid=documento.uuid).exists()
        assert documento.notas_fiscais.count() == 2
        assert documento.tipos_de_documentos.count() == 1
        assert documento.etapa_cronograma is not None
        assert documento.cronograma_semanal is None

        dados = DocumentoDePagamentoSerializer(documento).data
        assert dados["numero_cronograma"] == "196/2026A"
        assert dados["nome_produto"] == "LEITE CONDENSADO"
        assert dados["etapa_cronograma"]["nome"] == "Etapa 1 - Parte 1"
        assert dados["cronograma_semanal"] is None

    def test_cria_documento_pagamento_cronograma_p_com_outros(
        self, payload_documento_pagamento_p
    ):
        serializer = DocumentoDePagamentoCreateSerializer(
            data=payload_documento_pagamento_p
        )
        assert serializer.is_valid(), serializer.errors
        documento = serializer.save()

        assert documento.etapa_cronograma is None
        assert documento.cronograma_semanal is not None
        tipo_outros = documento.tipos_de_documentos.first()
        assert tipo_outros.tipo_documento == TipoDeDocumentoDePagamento.TIPO_DOC_OUTROS
        assert tipo_outros.descricao_documento == "Comprovante adicional de entrega"
        assert tipo_outros.arquivos.count() == 1

    def test_rejeita_numero_nf_duplicado_no_mesmo_documento(
        self, payload_documento_pagamento_a, arquivo_pdf_base64
    ):
        payload = copy.deepcopy(payload_documento_pagamento_a)
        payload["notas_fiscais"].append(
            {
                "numero": " NF-12345 ",
                "arquivo": arquivo_pdf_base64,
                "nome_arquivo": "nota_duplicada.pdf",
            }
        )

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert not serializer.is_valid()
        assert "notas_fiscais" in serializer.errors

    def test_rejeita_nf_com_extensao_diferente_de_pdf(
        self, payload_documento_pagamento_a, arquivo_png_base64
    ):
        payload = copy.deepcopy(payload_documento_pagamento_a)
        payload["notas_fiscais"][0]["arquivo"] = arquivo_png_base64
        payload["notas_fiscais"][0]["nome_arquivo"] = "nota.png"

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert not serializer.is_valid()
        assert "notas_fiscais" in serializer.errors

    def test_rejeita_nf_maior_que_10mb(
        self, payload_documento_pagamento_a, arquivo_grande_pdf_base64
    ):
        payload = copy.deepcopy(payload_documento_pagamento_a)
        payload["notas_fiscais"][0]["arquivo"] = arquivo_grande_pdf_base64

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert not serializer.is_valid()
        assert "notas_fiscais" in serializer.errors

    def test_rejeita_outros_documentos_vazio(self, payload_documento_pagamento_a):
        payload = copy.deepcopy(payload_documento_pagamento_a)
        payload["tipos_de_documentos"] = []

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert not serializer.is_valid()
        assert "tipos_de_documentos" in serializer.errors

    def test_rejeita_tipo_outros_sem_descricao(self, payload_documento_pagamento_p):
        payload = copy.deepcopy(payload_documento_pagamento_p)
        payload["tipos_de_documentos"][0]["descricao_documento"] = "   "

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert not serializer.is_valid()
        assert "tipos_de_documentos" in serializer.errors

    def test_rejeita_outros_documentos_com_extensao_invalida(
        self, payload_documento_pagamento_a, arquivo_pdf_base64
    ):
        payload = copy.deepcopy(payload_documento_pagamento_a)
        payload["tipos_de_documentos"][0]["arquivos_do_tipo_de_documento"][0][
            "nome"
        ] = "planilha.xlsx"
        payload["tipos_de_documentos"][0]["arquivos_do_tipo_de_documento"][0][
            "arquivo"
        ] = arquivo_pdf_base64

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert not serializer.is_valid()
        assert "tipos_de_documentos" in serializer.errors

    def test_rejeita_cronograma_a_sem_etapa(self, payload_documento_pagamento_a):
        payload = copy.deepcopy(payload_documento_pagamento_a)
        payload.pop("etapa_cronograma")

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert not serializer.is_valid()
        assert "etapa_cronograma" in serializer.errors

    def test_rejeita_cronograma_p_sem_semanal(self, payload_documento_pagamento_p):
        payload = copy.deepcopy(payload_documento_pagamento_p)
        payload.pop("cronograma_semanal")

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert not serializer.is_valid()
        assert "cronograma_semanal" in serializer.errors

    def test_rejeita_cronograma_semanal_em_rascunho(
        self, payload_documento_pagamento_p, cronograma_semanal_rascunho
    ):
        payload = copy.deepcopy(payload_documento_pagamento_p)
        payload["cronograma_semanal"] = str(cronograma_semanal_rascunho.uuid)

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert not serializer.is_valid()
        assert "cronograma_semanal" in serializer.errors

    def test_formatacao_etapa_com_e_sem_parte(self, etapa_com_parte, etapa_sem_parte):
        assert (
            EtapaCronogramaPagamentoSerializer(etapa_com_parte).data["nome"]
            == "Etapa 1 - Parte 1"
        )
        assert (
            EtapaCronogramaPagamentoSerializer(etapa_sem_parte).data["nome"]
            == "Etapa 2"
        )

    def test_preserva_extensao_original_quando_mime_e_octet_stream(
        self, payload_documento_pagamento_a
    ):
        payload = copy.deepcopy(payload_documento_pagamento_a)
        payload["notas_fiscais"][0][
            "arquivo"
        ] = "data:application/octet-stream;base64,JVBERi0xLjQK"
        payload["notas_fiscais"][0]["nome_arquivo"] = "nota_sem_mime.pdf"

        serializer = DocumentoDePagamentoCreateSerializer(data=payload)
        assert serializer.is_valid(), serializer.errors
        documento = serializer.save()

        nota = documento.notas_fiscais.first()
        assert nota.arquivo.name.lower().endswith(".pdf")

    def test_rejeita_arquivo_sem_extensao_e_base64_invalido(
        self, payload_documento_pagamento_a
    ):
        # Arquivo sem extensão
        payload_sem_ext = copy.deepcopy(payload_documento_pagamento_a)
        payload_sem_ext["notas_fiscais"][0]["nome_arquivo"] = "arquivo_sem_extensao"
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_sem_ext)
        assert not serializer.is_valid()
        assert "notas_fiscais" in serializer.errors

        # Base64 sem cabeçalho ;base64,
        payload_sem_cabecalho = copy.deepcopy(payload_documento_pagamento_a)
        payload_sem_cabecalho["notas_fiscais"][0]["arquivo"] = "texto-sem-cabecalho"
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_sem_cabecalho)
        assert not serializer.is_valid()
        assert "notas_fiscais" in serializer.errors

        # Base64 corrompido
        payload_corrompido = copy.deepcopy(payload_documento_pagamento_a)
        payload_corrompido["notas_fiscais"][0][
            "arquivo"
        ] = "data:application/pdf;base64,@@@invalido@@@"
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_corrompido)
        assert not serializer.is_valid()
        assert "notas_fiscais" in serializer.errors

        # Arquivo de outros documentos com nome ou conteúdo vazio
        payload_outro_vazio = copy.deepcopy(payload_documento_pagamento_a)
        payload_outro_vazio["tipos_de_documentos"][0]["arquivos_do_tipo_de_documento"][
            0
        ] = {"nome": "", "arquivo": ""}
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_outro_vazio)
        assert not serializer.is_valid()
        assert "tipos_de_documentos" in serializer.errors

    def test_rejeita_numero_nf_somente_espacos_e_cronograma_inexistente(
        self, payload_documento_pagamento_a
    ):
        payload_espacos = copy.deepcopy(payload_documento_pagamento_a)
        payload_espacos["notas_fiscais"][0]["numero"] = "   "
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_espacos)
        assert not serializer.is_valid()
        assert "notas_fiscais" in serializer.errors

        payload_cron_inexistente = copy.deepcopy(payload_documento_pagamento_a)
        payload_cron_inexistente["cronograma"] = str(uuid.uuid4())
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_cron_inexistente)
        assert not serializer.is_valid()
        assert "cronograma" in serializer.errors

    def test_rejeita_tipos_duplicados_e_combinacoes_invalidas_a_e_p(
        self,
        payload_documento_pagamento_a,
        payload_documento_pagamento_p,
        etapa_com_parte,
        cronograma_semanal_enviado,
    ):
        # Tipo de documento duplicado no mesmo cadastro
        payload_dup = copy.deepcopy(payload_documento_pagamento_a)
        payload_dup["tipos_de_documentos"].append(
            copy.deepcopy(payload_dup["tipos_de_documentos"][0])
        )
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_dup)
        assert not serializer.is_valid()
        assert "tipos_de_documentos" in serializer.errors

        # Cronograma A recebendo cronograma_semanal
        payload_a_com_semanal = copy.deepcopy(payload_documento_pagamento_a)
        payload_a_com_semanal["cronograma_semanal"] = str(
            cronograma_semanal_enviado.uuid
        )
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_a_com_semanal)
        assert not serializer.is_valid()
        assert "cronograma_semanal" in serializer.errors

        # Cronograma A recebendo etapa que não pertence ao cronograma
        payload_etapa_invalida = copy.deepcopy(payload_documento_pagamento_a)
        payload_etapa_invalida["etapa_cronograma"] = str(uuid.uuid4())
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_etapa_invalida)
        assert not serializer.is_valid()
        assert "etapa_cronograma" in serializer.errors

        # Cronograma P recebendo etapa_cronograma
        payload_p_com_etapa = copy.deepcopy(payload_documento_pagamento_p)
        payload_p_com_etapa["etapa_cronograma"] = str(etapa_com_parte.uuid)
        serializer = DocumentoDePagamentoCreateSerializer(data=payload_p_com_etapa)
        assert not serializer.is_valid()
        assert "etapa_cronograma" in serializer.errors

    def test_obter_tipo_cronograma_fallback_e_serializers_sem_ficha_tecnica(
        self, empresa_fornecedora
    ):
        cronograma_sem_sufixo = baker.make(
            Cronograma,
            numero="999/2026",
            empresa=empresa_fornecedora,
            ficha_tecnica=None,
        )
        assert obter_tipo_cronograma(cronograma_sem_sufixo) == "A"

        dados_cron = CronogramaParaDocumentoPagamentoSerializer(
            cronograma_sem_sufixo
        ).data
        assert dados_cron["nome_produto"] is None
        assert dados_cron["programa_leve_leite"] is False

        doc = DocumentoDePagamento.objects.create(cronograma=cronograma_sem_sufixo)
        dados_doc = DocumentoDePagamentoSerializer(doc).data
        assert dados_doc["nome_produto"] is None
