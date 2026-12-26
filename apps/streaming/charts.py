"""
Dados dos gráficos no formato que `static/js/charts.js` espera.

Contrato (o mesmo em todos): `chart`, `type` ("line" ou "bar"), `title`, `labels`,
`datasets` (`label` + `data`, com `null` onde não há registro) e `empty`.
"""

from collections.abc import Callable
from datetime import date

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from . import dashboard
from .dashboard import DashboardFilters
from .models import MetricType
from .periods import iter_periods, short_label


def _payload(kind: str, title: str, labels: list, datasets: list[tuple[str, list]]) -> dict:
    return {
        "type": kind,
        "title": title,
        "labels": labels,
        "datasets": [{"label": label, "data": data} for label, data in datasets] if labels else [],
        "empty": not labels,
    }


def _lines(title: str, series: list[tuple[str, list[tuple[date, int]]]], granularity: str) -> dict:
    """
    Séries no mesmo eixo de períodos. O eixo inclui os períodos sem registro, que ficam
    `null`: a linha se interrompe em vez de ligar pontos distantes.
    """
    starts = [start for _label, points in series for start, _total in points]
    periods = list(iter_periods(min(starts), max(starts), granularity)) if starts else []
    datasets = []
    for label, points in series:
        totals = dict(points)
        datasets.append((label, [totals.get(period) for period in periods]))
    return _payload("line", title, [short_label(p, granularity) for p in periods], datasets)


def _bars(title: str, label: str, rows: list[tuple[str, int]]) -> dict:
    values = [total for _name, total in rows]
    return _payload("bar", title, [name for name, _total in rows], [(label, values)])


def evolution(filters: DashboardFilters) -> dict:
    label = MetricType(filters.track_metric).label
    points = dashboard.streams_evolution(filters)
    title = _("Evolução: %(metric)s") % {"metric": label}
    return _lines(title, [(str(label), points)], filters.granularity)


def platforms(filters: DashboardFilters) -> dict:
    # Uma métrica por vez: milhões de streams e centenas de curtidas não cabem num eixo só.
    label = MetricType(filters.track_metric).label
    rows = [
        (name, total)
        for name, metric, total in dashboard.by_platform(filters)
        if metric == filters.track_metric
    ]
    return _bars(_("Por plataforma: %(metric)s") % {"metric": label}, str(label), rows)


def releases(filters: DashboardFilters) -> dict:
    label = MetricType(filters.track_metric).label
    title = _("Por lançamento: %(metric)s") % {"metric": label}
    return _bars(title, str(label), dashboard.compare_releases(filters))


def tracks(filters: DashboardFilters) -> dict:
    metric = filters.track_metric
    chosen = dashboard.top_tracks(filters, metric, dashboard.MAX_TRACKS)
    series = dashboard.compare_tracks(filters, [track.pk for track in chosen]) if chosen else []
    title = _("Comparação entre músicas: %(metric)s") % {"metric": MetricType(metric).label}
    return _lines(title, series, filters.granularity)


def artist(filters: DashboardFilters) -> dict:
    focus = dashboard.focus_artist(filters)
    if focus is None:
        return _lines(_("Ouvintes mensais e seguidores"), [], filters.granularity)
    found = dashboard.artist_evolution(filters, focus)
    title = _("Ouvintes mensais e seguidores: %(artist)s") % {"artist": focus.stage_name}
    series = [(str(MetricType(metric).label), points) for metric, points in found.items()]
    return _lines(title, series, filters.granularity)


# Nome na URL → (função, título enquanto carrega). A ordem é a da página.
CHARTS: dict[str, tuple[Callable[[DashboardFilters], dict], str]] = {
    "evolucao": (evolution, gettext_lazy("Evolução")),
    "plataformas": (platforms, gettext_lazy("Por plataforma")),
    "lancamentos": (releases, gettext_lazy("Por lançamento")),
    "musicas": (tracks, gettext_lazy("Comparação entre músicas")),
    "artista": (artist, gettext_lazy("Ouvintes mensais e seguidores")),
}


def build(name: str, filters: DashboardFilters) -> dict:
    return {"chart": name, **CHARTS[name][0](filters)}
