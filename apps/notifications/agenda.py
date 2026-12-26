"""Calendário: a grade do mês e o que aparece em cada dia."""

import calendar
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.releases.models import Release
from apps.workflow.models import Task
from apps.workflow.selectors import my_tasks

MAX_PER_DAY = 3
# Fora desta faixa não há o que mostrar, e nos extremos `date` não tem mês vizinho.
FIRST_YEAR, LAST_YEAR = 2000, 2100

_MONTH = re.compile(r"([0-9]{4})-([0-9]{2})")


@dataclass(frozen=True)
class State:
    """Aparência de um item. O ícone acompanha a cor, que sozinha não basta para todos."""

    key: str
    label: str
    icon: str
    order: int  # os mais urgentes não podem ficar escondidos no "+N"


OVERDUE = State("overdue", _("Tarefa vencida"), "exclamation-circle", 0)
RELEASE = State("release", _("Lançamento"), "vinyl", 1)
OPEN = State("open", _("Tarefa"), "check2-square", 2)
DONE = State("done", _("Tarefa concluída"), "check-circle", 3)
STATES = (RELEASE, OPEN, OVERDUE, DONE)


@dataclass(frozen=True)
class Item:
    day: date
    title: str
    context: str
    url: str
    state: State


def parse_month(text: str) -> date:
    """`2026-12` → 01/12/2026; vazio ou inválido → o mês atual."""
    match = _MONTH.fullmatch(text)
    if match:
        year, month = int(match[1]), int(match[2])
        if FIRST_YEAR <= year <= LAST_YEAR and 1 <= month <= 12:
            return date(year, month, 1)
    return timezone.localdate().replace(day=1)


def neighbors(first: date) -> tuple[date | None, date | None]:
    """Primeiro dia do mês anterior e do seguinte (`None` no limite da faixa)."""
    previous = (first - timedelta(days=1)).replace(day=1)
    following = (first + timedelta(days=31)).replace(day=1)
    return (
        previous if previous.year >= FIRST_YEAR else None,
        following if following.year <= LAST_YEAR else None,
    )


def items_between(user, start: date, end: date, *, all_tasks: bool) -> dict[date, list[Item]]:
    """Itens por dia, só com o que `user` pode ver. São sempre duas consultas."""
    today = timezone.localdate()
    if all_tasks:
        tasks = Task.objects.visible_to(user).select_related("composition")
    else:
        tasks = my_tasks(user)
    found = [
        Item(
            task.due_date,
            task.title,
            task.composition.title,
            task.get_absolute_url(),
            DONE if task.is_done else OVERDUE if task.due_date < today else OPEN,
        )
        for task in tasks.filter(due_date__range=(start, end))
    ]
    releases = Release.objects.visible_to(user).filter(release_date__range=(start, end))
    found += [
        Item(
            release.release_date,
            release.title,
            str(release.artist_profile),
            release.get_absolute_url(),
            RELEASE,
        )
        for release in releases.select_related("artist_profile")
    ]
    days = defaultdict(list)
    for item in sorted(found, key=lambda item: (item.state.order, item.title.lower(), item.url)):
        days[item.day].append(item)
    return dict(days)


def month_weeks(user, first: date, *, all_tasks: bool) -> list[list[dict]]:
    """Semanas de domingo a sábado, com os dias vizinhos que completam a grade."""
    today = timezone.localdate()
    weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(first.year, first.month)
    days = items_between(user, weeks[0][0], weeks[-1][-1], all_tasks=all_tasks)
    return [
        [
            {
                "date": day,
                "in_month": day.month == first.month,
                "is_today": day == today,
                "items": days.get(day, [])[:MAX_PER_DAY],
                "total": len(days.get(day, [])),
                "hidden": max(0, len(days.get(day, [])) - MAX_PER_DAY),
            }
            for day in week
        ]
        for week in weeks
    ]
