"""
Marca como expirados os convites pendentes há mais de 7 dias.

    python manage.py expire_invitations

O prazo já é conferido sempre que um convite é usado; agendar o comando só mantém a
situação correta também nos convites que ninguém abriu.
"""

from django.core.management.base import BaseCommand

from apps.projects.services import expire_invitations


class Command(BaseCommand):
    help = "Marca como expirados os convites pendentes que passaram do prazo."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS(f"{expire_invitations()} convite(s) expirado(s)."))
