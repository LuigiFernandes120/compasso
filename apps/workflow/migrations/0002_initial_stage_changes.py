"""
Primeira entrada do histórico para as composições que já existiam.

Não há registro de mudanças anteriores: supõe-se que cada uma está na etapa atual desde
que foi criada. Inclui as da lixeira, que podem ser restauradas.
"""

from django.db import migrations


def create_initial_changes(apps, schema_editor):
    Composition = apps.get_model("compositions", "Composition")
    StageChange = apps.get_model("workflow", "StageChange")
    without_history = Composition.objects.filter(stage_changes__isnull=True)
    StageChange.objects.bulk_create(
        [
            StageChange(composition_id=pk, to_stage=stage, changed_by_id=user_id, changed_at=when)
            for pk, stage, user_id, when in without_history.values_list(
                "pk", "current_stage", "created_by_id", "created_at"
            )
        ],
        batch_size=500,
    )


class Migration(migrations.Migration):
    dependencies = [("workflow", "0001_initial")]

    # Desfazer não apaga nada: a 0001, ao ser desfeita, remove a tabela inteira.
    operations = [migrations.RunPython(create_initial_changes, migrations.RunPython.noop)]
