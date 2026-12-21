"""
Cada composição criada antes da colaboração ganha o membership de `owner` de quem a criou.

Até a fase 06 o acesso vinha de `created_by`; sem esta migration, ninguém veria as
composições antigas. Inclui as da lixeira: os managers do projeto não existem aqui, e o
manager simples das migrations enxerga tudo.
"""

from django.db import migrations


def create_owners(apps, schema_editor):
    Composition = apps.get_model("compositions", "Composition")
    Membership = apps.get_model("projects", "Membership")
    without_owner = Composition.objects.exclude(memberships__role="owner")
    Membership.objects.bulk_create(
        [
            Membership(composition_id=pk, user_id=user_id, role="owner")
            for pk, user_id in without_owner.values_list("pk", "created_by_id")
        ],
        batch_size=500,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0001_initial"),
        ("compositions", "0004_composition_project"),
    ]

    # Desfazer não apaga nada: a 0001, ao ser desfeita, remove a tabela inteira.
    operations = [migrations.RunPython(create_owners, migrations.RunPython.noop)]
