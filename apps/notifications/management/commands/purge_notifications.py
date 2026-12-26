"""
Apaga as notificações lidas há mais de 90 dias.

    python manage.py purge_notifications
    python manage.py purge_notifications --days 30 --dry-run

As não lidas nunca são apagadas.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.notifications.services import READ_RETENTION_DAYS, purgeable


class Command(BaseCommand):
    help = "Remove as notificações lidas há mais de --days dias (padrão 90)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--days", type=int, default=READ_RETENTION_DAYS, help="Dias desde a leitura."
        )
        parser.add_argument("--dry-run", action="store_true", help="Apenas conta, sem apagar nada.")

    def handle(self, *args, days, dry_run, **options):
        if days < 0:
            raise CommandError("--days não pode ser negativo.")
        found = purgeable(days)
        if dry_run:
            self.stdout.write(f"[simulação] {found.count()} notificação(ões) seriam removidas.")
            return
        total, _details = found.delete()
        self.stdout.write(self.style.SUCCESS(f"{total} notificação(ões) removida(s)."))
