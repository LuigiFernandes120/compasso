"""
Períodos das métricas (D-043): funções puras, sem banco.

Cada valor registrado vale para um período inteiro, identificado pelo primeiro dia:
`month` → dia 1, `week` → segunda-feira, `day` → a própria data. Normalizar aqui garante
que "12/03" e "31/03" no mês de março caiam no mesmo registro (e na mesma restrição única).
"""

import calendar
from collections.abc import Iterator
from datetime import date, timedelta

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Granularity(models.TextChoices):
    DAY = "day", _("Dia")
    WEEK = "week", _("Semana")
    MONTH = "month", _("Mês")


class PeriodError(ValueError):
    """Período inválido; `str(exc)` é a mensagem para a tela."""


def _month_end(day: date) -> date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def normalize(day: date, granularity: str) -> date:
    """Primeiro dia do período que contém `day`."""
    if granularity == Granularity.MONTH:
        return day.replace(day=1)
    if granularity == Granularity.WEEK:
        # weekday(): segunda = 0. A semana pode começar no mês (ou no ano) anterior.
        return day - timedelta(days=day.weekday())
    if granularity == Granularity.DAY:
        return day
    raise PeriodError(_("Granularidade inválida."))


def period_end(start: date, granularity: str) -> date:
    """Último dia (inclusive) do período que começa em `start`."""
    if granularity == Granularity.MONTH:
        return _month_end(start)
    if granularity == Granularity.WEEK:
        return start + timedelta(days=6)
    if granularity == Granularity.DAY:
        return start
    raise PeriodError(_("Granularidade inválida."))


def short_label(start: date, granularity: str) -> str:
    """Rótulo de eixo: "03/2026" no mês, "02/03/2026" (o início) no dia e na semana."""
    return start.strftime("%m/%Y" if granularity == Granularity.MONTH else "%d/%m/%Y")


def iter_periods(start: date, end: date, granularity: str) -> Iterator[date]:
    """Inícios dos períodos que tocam o intervalo [`start`, `end`], em ordem."""
    current = normalize(start, granularity)
    while current <= end:
        yield current
        current = period_end(current, granularity) + timedelta(days=1)


def check_not_future(start: date, today: date | None = None) -> None:
    """
    Recusa períodos que começam depois do fim do mês atual.

    O mês corrente é aceito (inclusive dias e semanas futuros dentro dele): as plataformas
    mostram números parciais do mês, e o registro pode ser corrigido depois.
    """
    today = today or timezone.localdate()
    if start > _month_end(today):
        raise PeriodError(_("O período não pode estar no futuro."))
