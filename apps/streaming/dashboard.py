"""
Consultas do painel (`/painel/`).

Tudo parte de `entries_visible_to(user)`: nenhum número de item que a pessoa não vê entra
numa soma. As somas são feitas no banco; o Python só arruma linhas já agregadas. Um período
sem registro nunca vira zero nem é estimado (D-043).
"""

from dataclasses import dataclass, field
from datetime import date
from itertools import groupby
from typing import NamedTuple

from django.db.models import Max, Min, Q, QuerySet, Sum

from apps.compositions.models import Composition
from apps.profiles.models import ArtistProfile
from apps.releases.models import Release, ReleaseTrack

from .models import ARTIST_METRICS, TRACK_METRICS, MetricType, Platform
from .periods import Granularity
from .selectors import entries_visible_to

MAX_TRACKS = 5
MAX_RELEASES = 10


@dataclass(frozen=True)
class DashboardFilters:
    """Filtros já validados (`DashboardFilterForm.to_filters`)."""

    user: object
    start: date
    end: date
    granularity: str = Granularity.MONTH
    metric: str = ""  # vazio = todas
    platforms: list[Platform] = field(default_factory=list)
    tracks: list[Composition] = field(default_factory=list)
    release: Release | None = None
    artist: ArtistProfile | None = None

    @property
    def track_metric(self) -> str:
        """Métrica dos gráficos de músicas: streams, a menos que outra **de música** seja pedida."""
        return self.metric if self.metric in TRACK_METRICS else MetricType.STREAMS.value


class TrackTotal(NamedTuple):
    pk: int
    title: str
    total: int


class Growth(NamedTuple):
    artist: ArtistProfile
    first: int
    last: int
    first_period: date
    last_period: date

    @property
    def absolute(self) -> int:
        return self.last - self.first

    @property
    def percent(self) -> int | None:
        """Inteiro arredondado; `None` se partiu de zero (não há porcentagem possível)."""
        return round(self.absolute * 100 / self.first) if self.first else None


# --- Bases -----------------------------------------------------------------------------


def _in_scope(filters: DashboardFilters) -> QuerySet:
    entries = entries_visible_to(filters.user).filter(
        granularity=filters.granularity, period_start__range=(filters.start, filters.end)
    )
    if filters.platforms:
        entries = entries.filter(platform__in=filters.platforms)
    return entries


def track_entries(filters: DashboardFilters) -> QuerySet:
    """Métricas de músicas dentro dos filtros."""
    entries = _in_scope(filters).filter(composition__isnull=False)
    if filters.tracks:
        entries = entries.filter(composition__in=filters.tracks)
    # Subconsultas, e não JOINs: uma música com dois artistas seria somada duas vezes.
    if filters.release:
        songs = ReleaseTrack.objects.filter(release=filters.release)
        entries = entries.filter(composition__in=songs.values("composition"))
    if filters.artist:
        songs = Composition.objects.filter(artist_profiles=filters.artist)
        entries = entries.filter(composition__in=songs.values("pk"))
    return entries


def artist_entries(filters: DashboardFilters) -> QuerySet:
    """
    Métricas de artistas. Os filtros de música e lançamento não se aplicam: ouvintes e
    seguidores não são de uma música.
    """
    entries = _in_scope(filters).filter(artist_profile__isnull=False)
    return entries.filter(artist_profile=filters.artist) if filters.artist else entries


def export_entries(filters: DashboardFilters) -> QuerySet:
    """
    Linhas do CSV: exatamente as dos filtros. Escolher uma música ou um lançamento deixa as
    métricas de artistas de fora.
    """
    chosen = Q(pk__in=track_entries(filters).values("pk"))
    if not (filters.tracks or filters.release):
        chosen |= Q(pk__in=artist_entries(filters).values("pk"))
    entries = entries_visible_to(filters.user).filter(chosen)
    if filters.metric:
        entries = entries.filter(metric=filters.metric)
    return entries.select_related("composition", "artist_profile", "platform").order_by(
        "period_start",
        "composition__title",
        "artist_profile__stage_name",
        "platform__name",
        "metric",
    )


def _sum_by_period(entries: QuerySet) -> list[tuple[date, int]]:
    return list(
        entries.order_by("period_start")
        .values("period_start")
        .annotate(total=Sum("value"))
        .values_list("period_start", "total")
    )


# --- Músicas ---------------------------------------------------------------------------


def top_tracks(filters: DashboardFilters, metric: str, limit: int) -> list[TrackTotal]:
    rows = (
        track_entries(filters)
        .filter(metric=metric)
        .order_by()
        .values("composition", "composition__title")
        .annotate(total=Sum("value"))
        .order_by("-total", "composition__title", "composition")[:limit]
    )
    return [TrackTotal(row["composition"], row["composition__title"], row["total"]) for row in rows]


def top_track(filters: DashboardFilters) -> TrackTotal | None:
    """Música mais reproduzida (sempre por streams, seja qual for a métrica escolhida)."""
    return next(iter(top_tracks(filters, MetricType.STREAMS, 1)), None)


def total_streams(filters: DashboardFilters) -> int | None:
    """`None` sem nenhum registro, que é diferente de zero streams."""
    return track_entries(filters).filter(metric=MetricType.STREAMS).aggregate(t=Sum("value"))["t"]


def streams_evolution(filters: DashboardFilters) -> list[tuple[date, int]]:
    return _sum_by_period(track_entries(filters).filter(metric=filters.track_metric))


def by_platform(filters: DashboardFilters) -> list[tuple[str, str, int]]:
    """`(plataforma, métrica, total)` das métricas de música, da maior para a menor."""
    return list(
        track_entries(filters)
        .order_by()
        .values("platform__name", "metric")
        .annotate(total=Sum("value"))
        .order_by("metric", "-total", "platform__name")
        .values_list("platform__name", "metric", "total")
    )


def compare_releases(filters: DashboardFilters) -> list[tuple[str, int]]:
    """
    Total das faixas por lançamento visível (os 10 maiores). Uma música em dois discos conta
    nos dois; as faixas que a pessoa não vê ficam de fora.
    """
    releases = Release.objects.visible_to(filters.user)
    if filters.release:
        releases = releases.filter(pk=filters.release.pk)
    entries = track_entries(filters).filter(metric=filters.track_metric)
    rows = (
        releases.filter(tracks__composition__metrics__in=entries)
        .order_by()
        .values("pk", "title")
        .annotate(total=Sum("tracks__composition__metrics__value"))
        .order_by("-total", "title", "pk")[:MAX_RELEASES]
    )
    return [(row["title"], row["total"]) for row in rows]


def compare_tracks(
    filters: DashboardFilters, track_ids: list[int]
) -> list[tuple[str, list[tuple[date, int]]]]:
    """`[(título, série)]`, em ordem de título, de até 5 músicas."""
    if len(track_ids) > MAX_TRACKS:
        raise ValueError(f"Compare no máximo {MAX_TRACKS} músicas.")
    rows = (
        track_entries(filters)
        .filter(metric=filters.track_metric, composition__in=track_ids)
        .order_by()
        .values("composition", "composition__title", "period_start")
        .annotate(total=Sum("value"))
        .order_by("composition__title", "composition", "period_start")
    )
    return [
        (title, [(row["period_start"], row["total"]) for row in group])
        for (_pk, title), group in groupby(
            rows, key=lambda row: (row["composition"], row["composition__title"])
        )
    ]


# --- Artista ---------------------------------------------------------------------------


def focus_artist(filters: DashboardFilters) -> ArtistProfile | None:
    """
    Artista do cartão e do gráfico: o filtrado ou, sem filtro, o primeiro (por nome) com
    registros. Somar artistas diferentes contaria duas vezes quem ouve os dois.
    """
    if filters.artist:
        return filters.artist
    found = artist_entries(filters).order_by("artist_profile__stage_name", "artist_profile")
    entry = found.select_related("artist_profile").first()
    return entry.artist_profile if entry else None


def listeners_growth(
    filters: DashboardFilters, artist: ArtistProfile | None = None
) -> Growth | None:
    """
    Variação dos ouvintes mensais entre o primeiro e o último ponto; `None` com menos de dois.

    Só entram as plataformas com registro nas duas pontas: começar a registrar o Deezer no
    meio do intervalo não é crescimento.
    """
    artist = artist or focus_artist(filters)
    if artist is None:
        return None
    entries = artist_entries(filters).filter(
        artist_profile=artist, metric=MetricType.MONTHLY_LISTENERS
    )
    ends = entries.aggregate(first=Min("period_start"), last=Max("period_start"))
    if ends["first"] == ends["last"]:
        return None
    comparable = (
        entries.order_by()
        .values("platform")
        .annotate(
            first=Sum("value", filter=Q(period_start=ends["first"])),
            last=Sum("value", filter=Q(period_start=ends["last"])),
        )
        .filter(first__isnull=False, last__isnull=False)
        .aggregate(total_first=Sum("first"), total_last=Sum("last"))
    )
    if comparable["total_first"] is None:
        return None
    return Growth(
        artist,
        int(comparable["total_first"]),
        int(comparable["total_last"]),
        ends["first"],
        ends["last"],
    )


def artist_evolution(
    filters: DashboardFilters, artist: ArtistProfile
) -> dict[str, list[tuple[date, int]]]:
    """Série de cada métrica de artista com registros (ou só da escolhida no filtro)."""
    wanted = [filters.metric] if filters.metric in ARTIST_METRICS else list(ARTIST_METRICS)
    entries = artist_entries(filters).filter(artist_profile=artist)
    found = {str(metric): _sum_by_period(entries.filter(metric=metric)) for metric in wanted}
    return {metric: points for metric, points in found.items() if points}


# --- Página inicial --------------------------------------------------------------------


def home_summary(user) -> dict | None:
    """Streams do último mês com registro e a variação sobre o mês imediatamente anterior."""
    rows = (
        entries_visible_to(user)
        .filter(metric=MetricType.STREAMS, granularity=Granularity.MONTH)
        .order_by("-period_start")
        .values("period_start")
        .annotate(total=Sum("value"))
        .values_list("period_start", "total")[:2]
    )
    if not rows:
        return None
    (month, total), *before = rows
    summary = {"month": month, "total": total, "change": None, "percent": None}
    # O registro anterior pode ser de meses atrás: aí não há "mês anterior" para comparar.
    if before and _is_next_month(before[0][0], month):
        previous = before[0][1]
        summary["change"] = total - previous
        summary["percent"] = round((total - previous) * 100 / previous) if previous else None
    return summary


def _is_next_month(earlier: date, later: date) -> bool:
    return (later.year - earlier.year) * 12 + later.month - earlier.month == 1
