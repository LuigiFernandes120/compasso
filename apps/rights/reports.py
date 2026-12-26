"""
Relatórios de receita: somas do **líquido** por música, plataforma e mês.

O total em reais soma o `amount_brl` das partes, o mesmo que os titulares recebem, e não
`líquido × cotação`, que poderia diferir em centavos. Uma receita conta no mês em que o
período dela começa.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db.models import Count, F, Q, QuerySet, Sum
from django.db.models.functions import TruncMonth
from django.utils.translation import gettext as _

from apps.compositions.models import Composition
from apps.projects.permissions import Action, action_q
from apps.streaming.periods import Granularity, iter_periods, short_label

from .models import Currency, RevenueDistribution, RevenueEntry

ZERO = Decimal("0.00")
CHART_BARS = 10


@dataclass(frozen=True)
class ReportFilters:
    user: object
    start: date | None = None
    end: date | None = None
    currency: str = ""


@dataclass
class Row:
    key: object
    label: str
    entries: int
    brl: Decimal  # lançado em reais
    usd: Decimal  # lançado em dólar
    total: Decimal  # tudo em reais, pelas cotações informadas


def entries(filters: ReportFilters) -> QuerySet:
    """Receitas das músicas em que a pessoa vê o financeiro."""
    visible = Composition.objects.filter(action_q(filters.user, Action.VIEW_FINANCE))
    found = RevenueEntry.objects.filter(composition__in=visible)
    if filters.start:
        found = found.filter(period_start__gte=filters.start)
    if filters.end:
        found = found.filter(period_start__lte=filters.end)
    if filters.currency:
        found = found.filter(currency=filters.currency)
    return found


def _sums():
    return {
        "entries": Count("pk"),
        "brl": Sum("net", filter=Q(currency=Currency.BRL), default=ZERO),
        "usd": Sum("net", filter=Q(currency=Currency.USD), default=ZERO),
    }


def _grouped(filters: ReportFilters, key, label=None) -> list[Row]:
    """`key` e `label` são expressões sobre a receita; duas consultas, juntadas pela chave."""
    found = entries(filters).order_by()
    # Separada: somar o líquido e as partes na mesma consulta repetiria o líquido por parte.
    totals = dict(
        found.annotate(key=key)
        .values("key")
        .annotate(total=Sum("distributions__amount_brl", default=ZERO))
        .values_list("key", "total")
    )
    groups = found.annotate(key=key, label=label or key).values("key", "label").annotate(**_sums())
    return [Row(**group, total=totals[group["key"]]) for group in groups]


def _by_total(rows: list[Row]) -> list[Row]:
    return sorted(rows, key=lambda row: (-row.total, row.label))


def by_track(filters: ReportFilters) -> list[Row]:
    return _by_total(_grouped(filters, F("composition_id"), F("composition__title")))


def by_platform(filters: ReportFilters) -> list[Row]:
    rows = _grouped(filters, F("platform_id"), F("platform__name"))
    for row in rows:
        row.label = row.label or _("Sem plataforma")
    return _by_total(rows)


def by_month(filters: ReportFilters) -> list[Row]:
    rows = _grouped(filters, TruncMonth("period_start"))
    for row in rows:
        row.label = short_label(row.key, Granularity.MONTH)
    return sorted(rows, key=lambda row: row.key)


def summary(filters: ReportFilters) -> dict:
    found = entries(filters)
    total = RevenueDistribution.objects.filter(entry__in=found).aggregate(
        total=Sum("amount_brl", default=ZERO)
    )
    return found.aggregate(**_sums()) | total


def export_entries(filters: ReportFilters) -> QuerySet:
    return (
        entries(filters)
        .select_related("composition", "platform")
        .annotate(total_brl=Sum("distributions__amount_brl", default=ZERO))
        .order_by("period_start", "composition__title", "pk")
    )


# --- Gráficos (contrato em apps/streaming/charts.py) -----------------------------------


def _payload(kind: str, title: str, points: list[tuple[str, Decimal | None]]) -> dict:
    # Decimal vai como texto no JSON: nada passa por float no servidor.
    data = [value for _label, value in points]
    return {
        "type": kind,
        "title": title,
        "labels": [label for label, _value in points],
        "datasets": [{"label": _("Líquido em R$"), "data": data}] if points else [],
        "empty": not points,
        "currency": Currency.BRL.value,
    }


def _month_chart(filters):
    totals = {row.key: row.total for row in by_month(filters)}
    # Os meses sem receita entram vazios, para a linha não ligar meses distantes.
    months = iter_periods(min(totals), max(totals), Granularity.MONTH) if totals else ()
    points = [(short_label(month, Granularity.MONTH), totals.get(month)) for month in months]
    return _payload("line", _("Receita por mês"), points)


def _bars(title, rows):
    return _payload("bar", title, [(row.label, row.total) for row in rows[:CHART_BARS]])


CHARTS = {
    "periodo": _month_chart,
    "musicas": lambda filters: _bars(_("Receita por música"), by_track(filters)),
    "plataformas": lambda filters: _bars(_("Receita por plataforma"), by_platform(filters)),
}
