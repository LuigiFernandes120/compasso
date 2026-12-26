"""
Consultas de métricas, reaproveitadas pelo painel (fase 13) e pelos royalties (fase 15).

`series`, `totals_by_platform` e `latest_value` **não conferem permissão**: recebem um alvo
que a tela já autorizou. Para listar métricas de vários alvos, parta de `entries_visible_to`.
Nenhuma delas preenche períodos sem registro: um mês sem dado não vira zero (D-043).
"""

from datetime import date

from django.db.models import Max, Q, QuerySet, Sum

from apps.compositions.models import Composition
from apps.profiles.permissions import artists_with_metrics_for

from .models import ImportBatch, MetricEntry, MetricType, Platform
from .periods import Granularity, period_end
from .services import _target_field


def entries_visible_to(user) -> QuerySet:
    """
    Métricas que `user` pode ver: das composições que ele vê e dos artistas de que é
    membro (ou empresário com `can_view_metrics`). Uma consulta só, com subconsultas.
    """
    return MetricEntry.objects.filter(
        Q(composition__in=Composition.objects.visible_to(user))
        | Q(artist_profile__in=artists_with_metrics_for(user))
    )


def _entries(target, metric, platform, granularity, start, end) -> QuerySet:
    qs = MetricEntry.objects.filter(
        **{_target_field(target): target}, metric=metric, granularity=granularity
    )
    if platform:
        qs = qs.filter(platform=platform)
    if start:
        qs = qs.filter(period_start__gte=start)
    if end:
        qs = qs.filter(period_start__lte=end)
    return qs


def series(
    target, metric, platform=None, granularity=Granularity.MONTH, start=None, end=None
) -> list[tuple[date, int]]:
    """`[(início do período, valor)]` em ordem; sem plataforma, soma todas."""
    qs = _entries(target, metric, platform, granularity, start, end)
    return list(
        qs.order_by("period_start")
        .values("period_start")
        .annotate(total=Sum("value"))
        .values_list("period_start", "total")
    )


def totals_by_platform(
    target, metric, granularity=Granularity.MONTH, start=None, end=None
) -> list[tuple[Platform, int]]:
    """Soma do intervalo por plataforma, da maior para a menor."""
    qs = _entries(target, metric, None, granularity, start, end)
    totals = dict(
        qs.order_by()
        .values("platform")
        .annotate(total=Sum("value"))
        .values_list("platform", "total")
    )
    platforms = Platform.objects.in_bulk(totals)
    return sorted(
        ((platforms[pk], total) for pk, total in totals.items()),
        key=lambda item: (-item[1], item[0].name),
    )


def latest_value(
    target, metric, platform=None, granularity=Granularity.MONTH
) -> tuple[date, int] | None:
    """Valor do período mais recente registrado (somando as plataformas, se nenhuma for dada)."""
    found = series(target, metric, platform, granularity)
    return found[-1] if found else None


def history(target, *, platform=None, start=None, end=None) -> QuerySet:
    """Registros do alvo para a tabela da aba Métricas, do mais recente ao mais antigo."""
    qs = MetricEntry.objects.filter(**{_target_field(target): target}).select_related("platform")
    if platform:
        qs = qs.filter(platform=platform)
    if start:
        qs = qs.filter(period_start__gte=start)
    if end:
        qs = qs.filter(period_start__lte=period_end(end, Granularity.MONTH))
    return qs.order_by("-period_start", "granularity", "platform__name", "metric", "pk")


def grid_values(target, platform, granularity, period_start) -> dict[str, int]:
    """Valores já gravados para preencher a grade de um período e plataforma."""
    return dict(
        MetricEntry.objects.filter(
            **{_target_field(target): target},
            platform=platform,
            granularity=granularity,
            period_start=period_start,
        ).values_list("metric", "value")
    )


def release_streams(user, release) -> dict | None:
    """
    Streams das faixas por plataforma no último mês com registro.

    Só entram as composições que `user` vê: somar as outras revelaria os números delas.
    """
    entries = entries_visible_to(user).filter(
        composition__release_tracks__release=release,
        metric=MetricType.STREAMS,
        granularity=Granularity.MONTH,
    )
    month = entries.aggregate(month=Max("period_start"))["month"]
    if month is None:
        return None
    totals = dict(
        entries.filter(period_start=month)
        .order_by()
        .values("platform")
        .annotate(total=Sum("value"))
        .values_list("platform", "total")
    )
    platforms = Platform.objects.in_bulk(totals)
    rows = sorted(
        ((platforms[pk], total) for pk, total in totals.items()),
        key=lambda item: (-item[1], item[0].name),
    )
    return {"month": month, "platforms": rows, "total": sum(totals.values())}


def imports_of(user) -> QuerySet:
    """Importações de `user`: ninguém mais as vê, nem quem edita as mesmas músicas."""
    return ImportBatch.objects.filter(user=user)
