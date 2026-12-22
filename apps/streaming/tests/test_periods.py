"""Normalização dos períodos (funções puras, sem banco)."""

from datetime import date

import pytest

from apps.streaming.periods import (
    PeriodError,
    check_not_future,
    iter_periods,
    normalize,
    period_end,
)


@pytest.mark.parametrize(
    ("day", "granularity", "start"),
    [
        (date(2026, 3, 17), "month", date(2026, 3, 1)),
        (date(2026, 3, 1), "month", date(2026, 3, 1)),
        (date(2024, 2, 29), "month", date(2024, 2, 1)),
        (date(2026, 3, 18), "week", date(2026, 3, 16)),  # quarta → segunda
        (date(2026, 3, 16), "week", date(2026, 3, 16)),  # já é segunda
        (date(2026, 3, 22), "week", date(2026, 3, 16)),  # domingo fica na semana anterior
        (date(2026, 4, 2), "week", date(2026, 3, 30)),  # virada de mês
        (date(2027, 1, 1), "week", date(2026, 12, 28)),  # virada de ano
        (date(2026, 3, 17), "day", date(2026, 3, 17)),
    ],
)
def test_normalize(day, granularity, start):
    assert normalize(day, granularity) == start


@pytest.mark.parametrize(
    ("start", "granularity", "end"),
    [
        (date(2026, 2, 1), "month", date(2026, 2, 28)),
        (date(2024, 2, 1), "month", date(2024, 2, 29)),
        (date(2026, 12, 1), "month", date(2026, 12, 31)),
        (date(2026, 12, 28), "week", date(2027, 1, 3)),
        (date(2026, 3, 17), "day", date(2026, 3, 17)),
    ],
)
def test_period_end(start, granularity, end):
    assert period_end(start, granularity) == end


def test_unknown_granularity():
    for function in (normalize, period_end):
        with pytest.raises(PeriodError):
            function(date(2026, 1, 1), "year")


def test_iter_periods():
    assert list(iter_periods(date(2026, 11, 20), date(2027, 2, 1), "month")) == [
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2027, 1, 1),
        date(2027, 2, 1),
    ]
    assert list(iter_periods(date(2026, 12, 31), date(2027, 1, 12), "week")) == [
        date(2026, 12, 28),
        date(2027, 1, 4),
        date(2027, 1, 11),
    ]
    assert len(list(iter_periods(date(2026, 2, 27), date(2026, 3, 2), "day"))) == 4
    assert list(iter_periods(date(2026, 3, 2), date(2026, 3, 1), "day")) == []


def test_future_starts_after_the_end_of_the_current_month():
    today = date(2026, 3, 10)

    for allowed in (date(2026, 2, 1), date(2026, 3, 1), date(2026, 3, 31)):
        check_not_future(allowed, today)
    for refused in (date(2026, 4, 1), date(2027, 1, 1)):
        with pytest.raises(PeriodError, match="futuro"):
            check_not_future(refused, today)


def test_future_uses_the_local_date_by_default(settings):
    with pytest.raises(PeriodError):
        check_not_future(date(2999, 1, 1))
