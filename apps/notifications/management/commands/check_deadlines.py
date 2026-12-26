"""
Avisa os responsáveis por tarefas que vencem em até 2 dias ou que já venceram.

    python manage.py check_deadlines
    python manage.py check_deadlines --dry-run  # só mostra quantos avisos seriam criados

Pode rodar quantas vezes for preciso: um aviso já enviado não se repete. Como agendar:
docs/agendamento.md.
"""

from collections import Counter

from django.core.management.base import BaseCommand

from apps.notifications.deadlines import deadline_notifications
from apps.notifications.models import Notification
from apps.notifications.services import send, unsent

Kind = Notification.Kind


class Command(BaseCommand):
    help = "Cria os avisos de prazo próximo e de tarefa vencida (sem repetir os já enviados)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="Apenas conta os avisos, sem criar nenhum."
        )

    def handle(self, *args, dry_run, **options):
        new = unsent(deadline_notifications())
        # `send`, e não `notify`: aqui uma falha precisa aparecer para quem agendou.
        if not dry_run:
            send(new)
        kinds = Counter(item.kind for item in new)
        prefix = "[simulação] " if dry_run else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefix}{kinds[Kind.TASK_DUE_SOON]} aviso(s) de prazo próximo e "
                f"{kinds[Kind.TASK_OVERDUE]} de tarefa vencida."
            )
        )
