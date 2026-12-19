"""
Ativa a extensão `unaccent` do PostgreSQL (busca insensível a acentos, D-035).

Escrita à mão porque o Django não gera migrations de extensão sozinho. Exige que o
usuário do banco possa criar extensões: no contêiner do projeto ele é o dono do banco
(POSTGRES_USER), então pode.
"""

from django.contrib.postgres.operations import UnaccentExtension
from django.db import migrations


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [UnaccentExtension()]
