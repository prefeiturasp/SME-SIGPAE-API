import base64
import datetime

import pytest
from faker import Faker
from model_bakery import baker

from src.dados_comuns.constants import (
    ADMINISTRADOR_EMPRESA,
    DILOG_QUALIDADE,
    DJANGO_ADMIN_PASSWORD,
    USUARIO_EMPRESA,
)
from src.dados_comuns.fluxo_status import CronogramaSemanalWorkflow
from src.pre_recebimento.cronograma_entrega.models import (
    Cronograma,
    EtapasDoCronograma,
)
from src.pre_recebimento.cronograma_semanal.models import CronogramaSemanal
from src.pre_recebimento.ficha_tecnica.models import FichaTecnicaDoProduto
from src.recebimento.documento_pagamento.models import TipoDeDocumentoDePagamento
from src.terceirizada.models import Terceirizada

fake = Faker("pt_BR")


def _criar_usuario_vinculo(client, django_user_model, email, instituicao, nome_perfil):
    """Cria usuário, perfil e vínculo ativo e autentica no client."""
    password = DJANGO_ADMIN_PASSWORD
    user = django_user_model.objects.create_user(
        username=email,
        password=password,
        email=email,
        registro_funcional=str(fake.unique.random_int(min=100000, max=999999)),
    )
    perfil = baker.make("Perfil", nome=nome_perfil, ativo=True)
    baker.make(
        "Vinculo",
        usuario=user,
        instituicao=instituicao,
        perfil=perfil,
        data_inicial=datetime.date.today(),
        ativo=True,
    )
    client.login(username=email, password=password)
    return client, user


@pytest.fixture
def empresa_fornecedora():
    return baker.make(
        Terceirizada,
        razao_social="Fornecedora Alfa LTDA",
        nome_fantasia="Fornecedora Alfa",
        tipo_servico=Terceirizada.FORNECEDOR,
    )


@pytest.fixture
def outra_empresa_fornecedora():
    return baker.make(
        Terceirizada,
        razao_social="Fornecedora Beta LTDA",
        nome_fantasia="Fornecedora Beta",
        tipo_servico=Terceirizada.FORNECEDOR,
    )


@pytest.fixture
def empresa_terceirizada_nao_fornecedora():
    return baker.make(
        Terceirizada,
        razao_social="Terceirizada Comum LTDA",
        nome_fantasia="Terceirizada Comum",
        tipo_servico=Terceirizada.TERCEIRIZADA,
    )


@pytest.fixture
def client_admin_fornecedor(client, django_user_model, empresa_fornecedora):
    return _criar_usuario_vinculo(
        client,
        django_user_model,
        "admin.fornecedor@test.com",
        empresa_fornecedora,
        ADMINISTRADOR_EMPRESA,
    )


@pytest.fixture
def client_usuario_fornecedor(client, django_user_model, empresa_fornecedora):
    return _criar_usuario_vinculo(
        client,
        django_user_model,
        "usuario.fornecedor@test.com",
        empresa_fornecedora,
        USUARIO_EMPRESA,
    )


@pytest.fixture
def client_terceirizada_comum(
    client, django_user_model, empresa_terceirizada_nao_fornecedora
):
    return _criar_usuario_vinculo(
        client,
        django_user_model,
        "terceirizada.comum@test.com",
        empresa_terceirizada_nao_fornecedora,
        ADMINISTRADOR_EMPRESA,
    )


@pytest.fixture
def client_dilog_qualidade(client, django_user_model):
    codae = baker.make("Codae")
    return _criar_usuario_vinculo(
        client,
        django_user_model,
        "dilog.qualidade@test.com",
        codae,
        DILOG_QUALIDADE,
    )


@pytest.fixture
def cronograma_armazenavel(empresa_fornecedora):
    produto = baker.make("NomeDeProdutoEdital", nome="LEITE CONDENSADO")
    ficha = baker.make(
        FichaTecnicaDoProduto,
        produto=produto,
        empresa=empresa_fornecedora,
        tipo_entrega="ARMAZENAVEL",
    )
    return baker.make(
        Cronograma,
        numero="196/2026A",
        ficha_tecnica=ficha,
        empresa=empresa_fornecedora,
    )


@pytest.fixture
def cronograma_ponto_a_ponto(empresa_fornecedora):
    produto = baker.make("NomeDeProdutoEdital", nome="BANANA NANICA")
    ficha = baker.make(
        FichaTecnicaDoProduto,
        produto=produto,
        empresa=empresa_fornecedora,
        tipo_entrega="PONTO_A_PONTO",
    )
    return baker.make(
        Cronograma,
        numero="196/2026P",
        ficha_tecnica=ficha,
        empresa=empresa_fornecedora,
    )


@pytest.fixture
def cronograma_outra_empresa(outra_empresa_fornecedora):
    produto = baker.make("NomeDeProdutoEdital", nome="ARROZ TIPO 1")
    ficha = baker.make(
        FichaTecnicaDoProduto,
        produto=produto,
        empresa=outra_empresa_fornecedora,
        tipo_entrega="ARMAZENAVEL",
    )
    return baker.make(
        Cronograma,
        numero="199/2026A",
        ficha_tecnica=ficha,
        empresa=outra_empresa_fornecedora,
    )


@pytest.fixture
def etapa_com_parte(cronograma_armazenavel):
    return baker.make(
        EtapasDoCronograma,
        cronograma=cronograma_armazenavel,
        etapa=1,
        parte=1,
    )


@pytest.fixture
def etapa_sem_parte(cronograma_armazenavel):
    return baker.make(
        EtapasDoCronograma,
        cronograma=cronograma_armazenavel,
        etapa=2,
        parte=None,
    )


@pytest.fixture
def cronograma_semanal_enviado(cronograma_ponto_a_ponto):
    return baker.make(
        CronogramaSemanal,
        cronograma_mensal=cronograma_ponto_a_ponto,
        numero="001/2026",
        status=CronogramaSemanalWorkflow.ENVIADO_AO_FORNECEDOR,
    )


@pytest.fixture
def cronograma_semanal_rascunho(cronograma_ponto_a_ponto):
    return baker.make(
        CronogramaSemanal,
        cronograma_mensal=cronograma_ponto_a_ponto,
        numero="002/2026",
        status=CronogramaSemanalWorkflow.RASCUNHO,
    )


@pytest.fixture
def arquivo_png_base64():
    conteudo = base64.b64encode(b"\x89PNG\r\n\x1a\nconteudo-teste").decode("utf-8")
    return f"data:image/png;base64,{conteudo}"


@pytest.fixture
def arquivo_grande_pdf_base64():
    conteudo = base64.b64encode(b"a" * (10 * 1024 * 1024 + 100)).decode("utf-8")
    return f"data:application/pdf;base64,{conteudo}"


@pytest.fixture
def payload_documento_pagamento_a(
    cronograma_armazenavel,
    etapa_com_parte,
    arquivo_pdf_base64,
):
    return {
        "cronograma": str(cronograma_armazenavel.uuid),
        "etapa_cronograma": str(etapa_com_parte.uuid),
        "notas_fiscais": [
            {
                "numero": "NF-12345",
                "arquivo": arquivo_pdf_base64,
                "nome_arquivo": "nota_fiscal_1.pdf",
            }
        ],
        "tipos_de_documentos": [
            {
                "tipo_documento": TipoDeDocumentoDePagamento.TIPO_DOC_SOLICITACAO_PAGAMENTO,
                "arquivos_do_tipo_de_documento": [
                    {
                        "nome": "solicitacao.pdf",
                        "arquivo": arquivo_pdf_base64,
                    }
                ],
            }
        ],
    }


@pytest.fixture
def payload_documento_pagamento_p(
    cronograma_ponto_a_ponto,
    cronograma_semanal_enviado,
    arquivo_pdf_base64,
    arquivo_png_base64,
):
    return {
        "cronograma": str(cronograma_ponto_a_ponto.uuid),
        "cronograma_semanal": str(cronograma_semanal_enviado.uuid),
        "notas_fiscais": [
            {
                "numero": "98765",
                "arquivo": arquivo_pdf_base64,
                "nome_arquivo": "nf_ponto_ponto.pdf",
            }
        ],
        "tipos_de_documentos": [
            {
                "tipo_documento": TipoDeDocumentoDePagamento.TIPO_DOC_OUTROS,
                "descricao_documento": "Comprovante adicional de entrega",
                "arquivos_do_tipo_de_documento": [
                    {
                        "nome": "comprovante.png",
                        "arquivo": arquivo_png_base64,
                    }
                ],
            }
        ],
    }
