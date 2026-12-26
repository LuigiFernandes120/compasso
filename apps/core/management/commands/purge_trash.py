"""
Apaga definitivamente o que está na lixeira há mais de N dias (padrão 30, D-027).

Pensado para rodar agendado (cron/Agendador de Tarefas), sem Celery:

    python manage.py purge_trash            # apaga itens com mais de 30 dias
    python manage.py purge_trash --dry-run  # só mostra quantos seriam apagados
    python manage.py purge_trash --days 7

Só toca nos modelos registrados em `apps.core.trash.registry`.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import ProtectedError, RestrictedError

from apps.core.trash import RETENTION_DAYS as DEFAULT_DAYS
from apps.core.trash import registry
from apps.profiles.services import delete_unused_participants

User = get_user_model()


class Command(BaseCommand):
    help = "Remove definitivamente os itens da lixeira mais antigos que --days (padrão 30)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--days",
            type=int,
            default=DEFAULT_DAYS,
            help="Idade mínima, em dias, de um item na lixeira para ser apagado (padrão 30).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Apenas conta o que seria apagado, sem apagar nada.",
        )

    def handle(self, *args, days, dry_run, **options):
        if days < 0:
            raise CommandError("--days não pode ser negativo.")

        entries = registry.entries()
        if not entries:
            self.stdout.write("Nenhum modelo registrado na lixeira.")
            return

        prefix = "[simulação] " if dry_run else ""
        total = 0
        for entry in entries:
            expired = entry.deleted_queryset().older_than(days)
            count = expired.count()
            if dry_run:
                self.stdout.write(f"{prefix}{entry.label}: {count} item(ns) seriam removidos")
                total += count
                continue
            if count == 0:
                self.stdout.write(f"{entry.label}: nenhum item a remover")
                continue
            try:
                # Uma transação por modelo: se um falhar, os já expurgados continuam
                # expurgados e o erro aparece na saída, sem esconder os demais.
                with transaction.atomic():
                    expired.hard_delete()
            except (ProtectedError, RestrictedError) as exc:
                # Outro registro ainda aponta para estes itens com PROTECT (ex.: dados
                # financeiros). Não apagamos nada deste modelo e avisamos.
                self.stderr.write(
                    f"{entry.label}: nada removido, há registros protegidos ({exc.args[0]})"
                )
                continue
            self.stdout.write(f"{entry.label}: {count} item(ns) removido(s)")
            total += count

        if not dry_run:
            # O que acabou de sair pode ter sido a última citação destes contatos.
            contacts = delete_unused_participants(User.objects.removed())
            if contacts:
                self.stdout.write(f"Contatos de contas excluídas: {contacts} removido(s)")

        verb = "seriam removidos" if dry_run else "removidos"
        self.stdout.write(self.style.SUCCESS(f"{prefix}Total: {total} item(ns) {verb}."))
