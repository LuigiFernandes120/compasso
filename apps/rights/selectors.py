"""Consultas de direitos."""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Case, F, IntegerField, Q, QuerySet, Sum, Value, When

from apps.compositions.models import Composition
from apps.projects.models import RIGHTS_VERBS, ActivityLog
from apps.projects.permissions import Action, action_q

from .models import RevenueDistribution, RightsShare, RightsSplit


def history(composition) -> list[RightsSplit]:
    """Todas as divisões, da mais nova à mais antiga, cada uma com `events` em ordem."""
    splits = list(
        composition.rights_splits.select_related("created_by").prefetch_related(
            "shares__participant"
        )
    )
    events = defaultdict(list)
    logged = ActivityLog.objects.filter(composition=composition, verb__in=RIGHTS_VERBS)
    for event in logged.order_by("created_at", "pk"):
        events[event.data.get("split")].append(event)
    for split in splits:
        split.events = events[split.pk]
    return splits


def shares_of(user) -> QuerySet:
    """
    Participações de `user` ("Meus direitos"): só as dele, sem depender de papel na
    composição. Rascunhos ficam de fora: ainda não foram propostos a ninguém.
    """
    return (
        RightsShare.objects.filter(
            participant__user=user, split__composition__deleted_at__isnull=True
        )
        .exclude(split__status=RightsSplit.Status.DRAFT)
        .select_related("split__composition")
        .order_by(
            # Primeiro o que espera uma resposta.
            Case(
                When(
                    split__status=RightsSplit.Status.PENDING,
                    acceptance=RightsShare.Acceptance.PENDING,
                    then=Value(0),
                ),
                default=Value(1),
                output_field=IntegerField(),
            ),
            "-split__effective_from",
            "-pk",
        )
    )


def revenues(composition) -> QuerySet:
    return composition.revenues.select_related("platform").prefetch_related(
        "distributions__participant"
    )


def distributions_of(user) -> QuerySet:
    """Partes de receita de `user` ("Meus recebimentos"), sem depender de papel na música."""
    return (
        RevenueDistribution.objects.filter(
            participant__user=user, entry__composition__deleted_at__isnull=True
        )
        .select_related("entry__composition", "entry__platform")
        .order_by("-entry__period_start", "-pk")
    )


def totals_by_currency(distributions) -> list[dict]:
    """`[{currency, pending, paid}]`: moedas diferentes não se somam."""
    Status = RevenueDistribution.Status
    return list(
        distributions.order_by("entry__currency")
        .values(currency=F("entry__currency"))
        .annotate(
            pending=Sum("amount", filter=Q(status=Status.PENDING), default=Decimal("0.00")),
            paid=Sum("amount", filter=Q(status=Status.PAID), default=Decimal("0.00")),
        )
    )


def receipts_visible_to(user) -> QuerySet:
    """Partes cujo comprovante `user` pode abrir: as dele e as das músicas que administra."""
    managed = Composition.objects.filter(action_q(user, Action.EDIT_FINANCE))
    alive = RevenueDistribution.objects.filter(entry__composition__deleted_at__isnull=True)
    return alive.filter(Q(participant__user=user) | Q(entry__composition__in=managed))
