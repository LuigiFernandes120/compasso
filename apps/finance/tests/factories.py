"""Atalhos dos testes do financeiro."""

from datetime import date
from decimal import Decimal

from apps.finance import services
from apps.profiles import services as profiles

DAY = date(2026, 3, 10)


def data(amount="100", **changes):
    values = {
        "scope": "personal",
        "category": "studio",
        "description": "Diária de estúdio",
        "amount": Decimal(amount),
        "date": DAY,
    }
    # O escopo acompanha o alvo informado.
    for name in ("release", "project"):
        if changes.get(name):
            values["scope"] = name
    return services.ExpenseData(**(values | changes))


def spend(user, amount="100", receipt=None, **changes):
    return services.add_expense(data(amount, **changes), receipt=receipt, user=user)


def manager_of(artist, owner, manager, **flags):
    link = profiles.invite_manager(artist, email=manager.email, by=owner, **flags)
    return profiles.accept_link(link, by=manager)
