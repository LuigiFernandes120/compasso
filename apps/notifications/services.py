"""
Criação, leitura e limpeza de notificações.

Este módulo não conhece os outros apps: o que avisar, e a quem, está em `events.py`.
"""

import logging
from collections.abc import Iterable
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Notification

logger = logging.getLogger(__name__)

READ_RETENTION_DAYS = 90


def build(
    recipient, kind: str, title: str, body="", url="", dedupe_key="", actor=None
) -> Notification:
    """Notificação ainda não gravada. Textos longos são cortados, em vez de recusados."""
    return Notification(
        recipient=recipient,
        actor=actor,
        kind=Notification.Kind(kind),
        title=str(title)[:255],
        body=str(body)[:500],
        url=url,
        dedupe_key=dedupe_key,
    )


def unsent(notifications: Iterable[Notification]) -> list[Notification]:
    """Tira as que repetiriam uma `dedupe_key` já enviada à mesma pessoa."""
    notifications = list(notifications)
    keys = {item.dedupe_key for item in notifications if item.dedupe_key}
    if not keys:
        return notifications
    sent = set(
        Notification.objects.filter(dedupe_key__in=keys).values_list("recipient_id", "dedupe_key")
    )
    return [item for item in notifications if (item.recipient_id, item.dedupe_key) not in sent]


def send(notifications: Iterable[Notification]) -> int:
    """
    Grava em lote e devolve quantas eram novas.

    `ignore_conflicts` cobre dois processos avisando ao mesmo tempo: a restrição do banco
    fica com a primeira, e a outra é descartada sem erro.
    """
    new = unsent(notifications)
    Notification.objects.bulk_create(new, ignore_conflicts=True, batch_size=500)
    return len(new)


def notify_many(
    recipients: Iterable, kind: str, title: str, body="", url="", dedupe_key="", actor=None
) -> int:
    """
    Avisa cada pessoa uma vez, menos quem agiu (`actor`) e as contas desativadas.

    Nunca levanta exceção: um aviso que falha não pode desfazer a ação que o gerou. O erro
    vai para o log, e o `atomic` impede que ele estrague a transação de quem chamou.
    """
    try:
        with transaction.atomic():
            people = {
                person.pk: person for person in recipients if person.is_active and person != actor
            }
            return send(
                build(person, kind, title, body, url, dedupe_key, actor)
                for person in people.values()
            )
    except Exception:
        logger.exception("Falha ao notificar (%s).", kind)
        return 0


def notify(recipient, kind: str, title: str, body="", url="", dedupe_key="", actor=None) -> bool:
    """Avisa uma pessoa e diz se a notificação é nova. Regras em `notify_many`."""
    return bool(notify_many([recipient], kind, title, body, url, dedupe_key, actor))


# --- Leitura ---------------------------------------------------------------------------


def mark_read(notification: Notification) -> None:
    """Guarda a primeira leitura; abrir de novo não muda a data."""
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])


def mark_all_read(user) -> int:
    return Notification.objects.filter(recipient=user).unread().update(read_at=timezone.now())


# --- Limpeza ---------------------------------------------------------------------------


def purgeable(days: int = READ_RETENTION_DAYS):
    """
    Lidas há mais de `days` dias, menos o aviso de vencimento de uma tarefa ainda aberta:
    sem ele, o próximo `check_deadlines` avisaria de novo (e o combinado é avisar uma vez).
    """
    from apps.workflow.models import Task

    from .deadlines import overdue_key

    open_keys = [overdue_key(pk) for pk in Task.all_objects.open().values_list("pk", flat=True)]
    limit = timezone.now() - timedelta(days=days)
    return Notification.objects.filter(read_at__lt=limit).exclude(dedupe_key__in=open_keys)
