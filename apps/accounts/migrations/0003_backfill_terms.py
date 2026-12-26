from django.db import migrations
from django.db.models import F


def backfill(apps, schema_editor):
    """
    Quem já tinha conta recebe a data do cadastro. A versão continua vazia, para não afirmar
    que a pessoa aceitou um texto que ainda não existia.
    """
    users = apps.get_model("accounts", "User").objects
    users.filter(terms_accepted_at__isnull=True).update(terms_accepted_at=F("date_joined"))


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_terms")]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
