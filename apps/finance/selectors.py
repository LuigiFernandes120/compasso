"""Consultas de despesas."""

from django.db.models import QuerySet

from apps.core.search import icontains_unaccent

from .models import Expense
from .permissions import editable_q, visible_q


def expenses_visible_to(user) -> QuerySet:
    return Expense.objects.filter(visible_q(user))


def expense_list(user, *, q="", period=None, **filters) -> QuerySet:
    found = icontains_unaccent(expenses_visible_to(user), "description", q)
    found = found.filter(**{name: value for name, value in filters.items() if value})
    if period:
        found = period.apply(found, "date")
    return found.select_related("release", "project", "composition", "paid_to", "owner__profile")


def editable_ids(user, expenses) -> set[int]:
    """Quais das despesas (já na página) `user` pode alterar, numa consulta só."""
    keys = [expense.pk for expense in expenses]
    return set(Expense.objects.filter(editable_q(user), pk__in=keys).values_list("pk", flat=True))


def expenses_in_trash(user) -> QuerySet:
    return Expense.all_objects.deleted().filter(editable_q(user))
