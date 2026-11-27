import uuid

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models

from src.dados_comuns.validators import validate_file_size_10mb
from src.pos_recebimento.regras_memorando_ocorrencia import (
    MOTIVOS_POR_CATEGORIA_E_TIPO,
)

MOTIVO_CHOICES = [
    (
        "ALTERACAO_TEXTURA",
        "ALTERAÇÃO TEXTURA (OU CONSISTÊNCIA), ODOR, SABOR, APARÊNCIA, ETC...",
    ),
    (
        "AUSENCIA_INFORMACAO_EMBALAGEM",
        "AUSÊNCIA DE INFORMAÇÃO NA EMBALAGEM (DATA DE FABRICAÇÃO, VALIDADE E OU LOTE)",
    ),
    ("CONTAMINACAO", "CONTAMINAÇÃO (RATOS, FORMIGAS, BARATAS, POMBOS, MOSQUITOS)"),
    ("EMBALAGEM_LACRADA_FALTA_PRODUTOS", "EMBALAGEM LACRADA COM FALTA DE PRODUTOS"),
    ("PRESENCA_BOLOR", "PRESENÇA DE BOLOR"),
    ("PRESENCA_CARUNCHOS", "PRESENÇA DE CARUNCHOS OU OUTROS INSETOS"),
    ("PRESENCA_LARVAS", "PRESENÇA DE LARVAS"),
    ("PRESENCA_OBJETOS_ESTRANHOS", "PRESENÇA DE OBJETOS ESTRANHOS"),
    (
        "PROBLEMA_EMBALAGEM",
        "PROBLEMA NA EMBALAGEM (ESTUFADA, RASGADA, PROBLEMA NA VEDAÇÃO, ETC...)",
    ),
    ("NAO_POSSUI_CRIANCA_FAIXA_ETARIA", "NÃO POSSUI MAIS CRIANÇA NESSA FAIXA ETÁRIA"),
    (
        "NAO_CONSEGUIRA_UTILIZAR",
        "NÃO CONSEGUIRÁ UTILIZAR O PRODUTO ATÉ A DATA DE VALIDADE",
    ),
    ("TERMINO_PARCERIA", "TÉRMINO DA PARCERIA"),
    (
        "CARACTERISTICAS_ALTERADAS",
        "COM CARACTERÍSTICAS ALTERADAS - ESPECIFICAR NO CAMPO ABAIXO",
    ),
    ("OUTROS", "OUTROS - ESPECIFICAR NO CAMPO ABAIXO"),
]


def preenche_motivo_para_registros_antigos(apps, schema_editor):
    Memorando = apps.get_model("pos_recebimento", "MemorandoOcorrencia")

    for memorando_id, categoria, tipo in Memorando.objects.filter(
        motivo__isnull=True
    ).values_list("id", "categoria", "tipo_ocorrencia"):
        motivos = MOTIVOS_POR_CATEGORIA_E_TIPO.get((categoria, tipo))
        if not motivos:
            raise RuntimeError(
                f"Memorando {memorando_id} tem combinação ({categoria!r}, "
                f"{tipo!r}) sem motivos em regras_memorando_ocorrencia."
            )
        Memorando.objects.filter(id=memorando_id).update(motivo=motivos[0])


class Migration(migrations.Migration):

    dependencies = [
        ("pos_recebimento", "0012_memorandoocorrencia_unidade_medida"),
    ]

    operations = [
        migrations.AddField(
            model_name="memorandoocorrencia",
            name="motivo",
            field=models.CharField(
                max_length=40,
                null=True,
                choices=MOTIVO_CHOICES,
                verbose_name="Motivo / Justificativa",
            ),
        ),
        migrations.AddField(
            model_name="memorandoocorrencia",
            name="descricao_detalhada",
            field=models.TextField(
                blank=True,
                verbose_name="Descrição Detalhada do Motivo / Justificativa",
            ),
        ),
        migrations.RunPython(
            preenche_motivo_para_registros_antigos,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="memorandoocorrencia",
            name="motivo",
            field=models.CharField(
                max_length=40,
                choices=MOTIVO_CHOICES,
                verbose_name="Motivo / Justificativa",
            ),
        ),
        migrations.CreateModel(
            name="AnexoMemorandoOcorrencia",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "criado_em",
                    models.DateTimeField(auto_now_add=True, verbose_name="Criado em"),
                ),
                (
                    "alterado_em",
                    models.DateTimeField(auto_now=True, verbose_name="Alterado em"),
                ),
                (
                    "uuid",
                    models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
                ),
                (
                    "nome",
                    models.CharField(max_length=200, verbose_name="Nome do Arquivo"),
                ),
                (
                    "arquivo",
                    models.FileField(
                        upload_to="memorando_ocorrencia",
                        validators=[
                            django.core.validators.FileExtensionValidator(
                                allowed_extensions=["pdf", "png", "jpg", "jpeg"]
                            ),
                            validate_file_size_10mb,
                        ],
                        verbose_name="Arquivo",
                    ),
                ),
                (
                    "memorando",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="anexos",
                        to="pos_recebimento.memorandoocorrencia",
                    ),
                ),
            ],
            options={
                "verbose_name": "Anexo do Memorando de Ocorrência",
                "verbose_name_plural": "Anexos do Memorando de Ocorrência",
            },
        ),
    ]
