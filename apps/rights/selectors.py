"""Consultas de direitos."""

from collections import defaultdict

from django.db.models import Case, IntegerField, QuerySet, Value, When

from apps.projects.models import RIGHTS_VERBS, ActivityLog

from .models import RightsShare, RightsSplit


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
