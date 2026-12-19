"""
Cria `Profile` para os usuários que já existiam antes da fase 03.

Daqui em diante o sinal `post_save` de `User` cria o perfil de cada conta nova; esta
migration cobre as contas antigas (ex.: o superusuário criado na fase 00).
"""

from django.db import migrations


def backfill(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Profile = apps.get_model("profiles", "Profile")
    missing = User.objects.filter(profile__isnull=True)
    Profile.objects.bulk_create(
        [Profile(user=user, display_name=user.full_name) for user in missing]
    )


class Migration(migrations.Migration):
    dependencies = [
        ("profiles", "0002_seed_genres"),
        ("accounts", "0001_initial"),
    ]

    # Desfazer não apaga perfis: a tabela inteira some ao desfazer a 0001.
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
