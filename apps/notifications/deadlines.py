"""Avisos de prazo das tarefas, usados pelo comando `check_deadlines`."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.templatetags.core_tags import date_br
from apps.workflow.models import Task
from apps.workflow.selectors import my_tasks

from .models import Notification
from .services import build

DAYS_AHEAD = 2


def overdue_key(task_pk: int) -> str:
    """Sem a data: cada tarefa vencida avisa uma vez só, mesmo que o prazo mude depois."""
    return f"overdue:{task_pk}"


def deadline_notifications() -> list[Notification]:
    """
    Um aviso por tarefa aberta que vence até daqui a dois dias ou já venceu, no fuso do
    projeto. Quem perdeu o acesso à composição continua como responsável, mas não é avisado.
    """
    today = timezone.localdate()
    due = {"due_date__lte": today + timedelta(days=DAYS_AHEAD)}
    people = get_user_model().objects.filter(
        is_active=True, pk__in=Task.objects.open().filter(**due).values("assignee")
    )
    found = []
    for person in people:
        for task in my_tasks(person).open().filter(**due).order_by("due_date", "pk"):
            if task.due_date < today:
                kind = Notification.Kind.TASK_OVERDUE
                title, key = _("A tarefa “%(task)s” venceu em %(date)s"), overdue_key(task.pk)
            else:
                kind = Notification.Kind.TASK_DUE_SOON
                title = _("A tarefa “%(task)s” vence em %(date)s")
                # Com a data: um prazo novo merece um aviso novo.
                key = f"due_soon:{task.pk}:{task.due_date.isoformat()}"
            found.append(
                build(
                    person,
                    kind,
                    title % {"task": task.title, "date": date_br(task.due_date)},
                    task.composition.title,
                    task.get_absolute_url(),
                    key,
                )
            )
    return found
