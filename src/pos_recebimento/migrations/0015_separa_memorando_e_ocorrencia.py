"""Separa o modelo pai MemorandoOcorrencia do modelo filho OcorrenciaMemorando."""

import uuid

import django.db.models.deletion
from django.db import migrations, models

CATEGORIA_CHOICES = [
    ("NAO_PERECIVEIS", "Não Perecíveis"),
    (
        "PERECIVEIS_RESFRIADOS_CONGELADOS",
        "Perecíveis - Resfriados e Congelados",
    ),
    ("FLV", "FLV"),
    ("LEVE_LEITE", "Leve Leite"),
]

TIPO_OCORRENCIA_CHOICES = [
    ("RECLAMACAO_QUALIDADE", "Reclamação de Qualidade"),
    (
        "RETIRADA_ALIMENTO_IMPROPRIO",
        "Retirada de Alimento Impróprio para o Consumo",
    ),
    (
        "DEVOLUCAO_ALIMENTO_PROPRIO",
        "Devolução de Alimento Próprio para o Consumo",
    ),
]

MOTIVO_CHOICES = [
    (
        "ALTERACAO_TEXTURA",
        "ALTERAÇÃO TEXTURA (OU CONSISTÊNCIA), ODOR, SABOR, APARÊNCIA, ETC...",
    ),
    (
        "AUSENCIA_INFORMACAO_EMBALAGEM",
        "AUSÊNCIA DE INFORMAÇÃO NA EMBALAGEM "
        "(DATA DE FABRICAÇÃO, VALIDADE E OU LOTE)",
    ),
    (
        "CONTAMINACAO",
        "CONTAMINAÇÃO (RATOS, FORMIGAS, BARATAS, POMBOS, MOSQUITOS)",
    ),
    (
        "EMBALAGEM_LACRADA_FALTA_PRODUTOS",
        "EMBALAGEM LACRADA COM FALTA DE PRODUTOS",
    ),
    ("PRESENCA_BOLOR", "PRESENÇA DE BOLOR"),
    ("PRESENCA_CARUNCHOS", "PRESENÇA DE CARUNCHOS OU OUTROS INSETOS"),
    ("PRESENCA_LARVAS", "PRESENÇA DE LARVAS"),
    ("PRESENCA_OBJETOS_ESTRANHOS", "PRESENÇA DE OBJETOS ESTRANHOS"),
    (
        "PROBLEMA_EMBALAGEM",
        "PROBLEMA NA EMBALAGEM (ESTUFADA, RASGADA, PROBLEMA NA VEDAÇÃO, ETC...)",
    ),
    (
        "NAO_POSSUI_CRIANCA_FAIXA_ETARIA",
        "NÃO POSSUI MAIS CRIANÇA NESSA FAIXA ETÁRIA",
    ),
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


def migrar_memorandos_para_ocorrencias(apps, schema_editor):
    MemorandoOcorrencia = apps.get_model("pos_recebimento", "MemorandoOcorrencia")
    OcorrenciaMemorando = apps.get_model("pos_recebimento", "OcorrenciaMemorando")
    LoteOcorrenciaMemorando = apps.get_model(
        "pos_recebimento", "LoteOcorrenciaMemorando"
    )
    AnexoOcorrenciaMemorando = apps.get_model(
        "pos_recebimento", "AnexoOcorrenciaMemorando"
    )

    for memorando in MemorandoOcorrencia.objects.all().iterator():
        ocorrencia = OcorrenciaMemorando.objects.create(
            memorando_id=memorando.id,
            categoria=memorando.categoria,
            produto=memorando.produto,
            tipo_ocorrencia=memorando.tipo_ocorrencia,
            motivo=memorando.motivo,
            descricao_detalhada=memorando.descricao_detalhada,
            unidade_medida_id=memorando.unidade_medida_id,
            ordem=1,
        )
        LoteOcorrenciaMemorando.objects.filter(memorando_id=memorando.id).update(
            ocorrencia_id=ocorrencia.id
        )
        AnexoOcorrenciaMemorando.objects.filter(memorando_id=memorando.id).update(
            ocorrencia_id=ocorrencia.id
        )


class Migration(migrations.Migration):

    dependencies = [
        ("pos_recebimento", "0014_alter_lotememorandoocorrencia_campos_opcionais_flv"),
        (
            "pre_recebimento",
            "0092_documentoderecebimento_justificativa_reprovacao_and_more",
        ),
    ]

    operations = [
        migrations.CreateModel(
            name="OcorrenciaMemorando",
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
                    "categoria",
                    models.CharField(
                        choices=CATEGORIA_CHOICES,
                        max_length=40,
                        verbose_name="Categoria",
                    ),
                ),
                ("produto", models.CharField(max_length=255, verbose_name="Produto")),
                (
                    "tipo_ocorrencia",
                    models.CharField(
                        choices=TIPO_OCORRENCIA_CHOICES,
                        max_length=40,
                        verbose_name="Tipo de Ocorrência",
                    ),
                ),
                (
                    "motivo",
                    models.CharField(
                        choices=MOTIVO_CHOICES,
                        max_length=40,
                        verbose_name="Motivo / Justificativa",
                    ),
                ),
                (
                    "descricao_detalhada",
                    models.TextField(
                        blank=True,
                        verbose_name="Descrição Detalhada do Motivo / Justificativa",
                    ),
                ),
                ("ordem", models.PositiveIntegerField(default=1, verbose_name="Ordem")),
                (
                    "memorando",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ocorrencias",
                        to="pos_recebimento.memorandoocorrencia",
                        verbose_name="Memorando de Ocorrência",
                    ),
                ),
                (
                    "unidade_medida",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="ocorrencias_memorando",
                        to="pre_recebimento.unidademedida",
                        verbose_name="Unidade de Medida",
                    ),
                ),
            ],
            options={
                "verbose_name": "Ocorrência do Memorando",
                "verbose_name_plural": "Ocorrências do Memorando",
                "ordering": ["ordem", "id"],
            },
        ),
        migrations.RenameModel(
            old_name="LoteMemorandoOcorrencia",
            new_name="LoteOcorrenciaMemorando",
        ),
        migrations.RenameModel(
            old_name="AnexoMemorandoOcorrencia",
            new_name="AnexoOcorrenciaMemorando",
        ),
        migrations.AlterModelOptions(
            name="loteocorrenciamemorando",
            options={
                "ordering": ["ordem", "id"],
                "verbose_name": "Lote da Ocorrência do Memorando",
                "verbose_name_plural": "Lotes da Ocorrência do Memorando",
            },
        ),
        migrations.AlterModelOptions(
            name="anexoocorrenciamemorando",
            options={
                "verbose_name": "Anexo da Ocorrência do Memorando",
                "verbose_name_plural": "Anexos da Ocorrência do Memorando",
            },
        ),
        migrations.AddField(
            model_name="loteocorrenciamemorando",
            name="ocorrencia",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="lotes",
                to="pos_recebimento.ocorrenciamemorando",
                verbose_name="Ocorrência do Memorando",
            ),
        ),
        migrations.AddField(
            model_name="anexoocorrenciamemorando",
            name="ocorrencia",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="anexos",
                to="pos_recebimento.ocorrenciamemorando",
                verbose_name="Ocorrência do Memorando",
            ),
        ),
        migrations.RunPython(
            migrar_memorandos_para_ocorrencias,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.RemoveField(
            model_name="loteocorrenciamemorando",
            name="memorando",
        ),
        migrations.RemoveField(
            model_name="anexoocorrenciamemorando",
            name="memorando",
        ),
        migrations.AlterField(
            model_name="loteocorrenciamemorando",
            name="ocorrencia",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="lotes",
                to="pos_recebimento.ocorrenciamemorando",
                verbose_name="Ocorrência do Memorando",
            ),
        ),
        migrations.AlterField(
            model_name="anexoocorrenciamemorando",
            name="ocorrencia",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="anexos",
                to="pos_recebimento.ocorrenciamemorando",
                verbose_name="Ocorrência do Memorando",
            ),
        ),
        migrations.RemoveField(
            model_name="memorandoocorrencia",
            name="categoria",
        ),
        migrations.RemoveField(
            model_name="memorandoocorrencia",
            name="descricao_detalhada",
        ),
        migrations.RemoveField(
            model_name="memorandoocorrencia",
            name="motivo",
        ),
        migrations.RemoveField(
            model_name="memorandoocorrencia",
            name="produto",
        ),
        migrations.RemoveField(
            model_name="memorandoocorrencia",
            name="tipo_ocorrencia",
        ),
        migrations.RemoveField(
            model_name="memorandoocorrencia",
            name="unidade_medida",
        ),
    ]
