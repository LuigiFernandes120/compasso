"""Atalhos dos testes de direitos."""

from datetime import date
from decimal import Decimal

from apps.profiles.models import Participant
from apps.rights import services

TODAY = date(2026, 3, 1)


def person(by, name="Rui", user=None, email=""):
    return Participant.objects.create(created_by=by, name=name, user=user, email=email)


def rows(*items):
    """`rows((participante, "lyricist", "50"), ...)` com percentuais em texto."""
    return [services.ShareData(who, role, Decimal(value)) for who, role, value in items]


def draft(song, by, *items, kind="authorship", start=TODAY):
    return services.create_draft(song, kind, start, rows(*items), by)


def active(song, by, kind="authorship", start=TODAY):
    """Divisão já ativa: 100% de alguém sem conta."""
    split = draft(song, by, (person(by), "other", "100"), kind=kind, start=start)
    return services.submit_split(split, by)


def data(gross="1000", fee="0", taxes="0", **changes):
    values = {
        "revenue_type": "publishing",
        "platform": None,
        "period_start": TODAY,
        "period_end": date(2026, 3, 31),
        "gross": Decimal(gross),
        "distributor_fee": Decimal(fee),
        "taxes": Decimal(taxes),
    }
    return services.RevenueData(**(values | changes))


def revenue(song, by, **changes):
    """Receita lançada numa música que já tem divisão ativa."""
    return services.register_revenue(song, data(**changes), user=by)
