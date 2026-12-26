"""Painel de métricas: página, dados dos gráficos (JSON) e exportação CSV."""

from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.core.exports import csv_response
from apps.core.templatetags.core_tags import date_br

from . import dashboard
from .charts import CHARTS, build
from .forms import DashboardFilterForm


@require_GET
@login_required
def panel(request):
    """Página inteira ou, quando um filtro muda (HTMX), só os resultados."""
    form = DashboardFilterForm(request.GET, user=request.user)
    context = {"form": form, "query": request.GET.urlencode()}
    if form.is_valid():
        filters = form.to_filters()
        context |= {
            "filters": filters,
            "total": dashboard.total_streams(filters),
            "top": dashboard.top_track(filters),
            "growth": dashboard.listeners_growth(filters),
            "charts": [(name, title) for name, (_build, title) in CHARTS.items()],
        }
    partial = "streaming/partials/dashboard_results.html"
    return render(request, partial if request.htmx else "streaming/dashboard.html", context)


@require_GET
@login_required
def chart_data(request, name):
    if name not in CHARTS:
        raise Http404
    form = DashboardFilterForm(request.GET, user=request.user)
    if not form.is_valid():
        return JsonResponse({"errors": form.errors}, status=400)
    response = JsonResponse(build(name, form.to_filters()))
    response["Cache-Control"] = "private, no-store"
    return response


@require_GET
@login_required
def export(request):
    form = DashboardFilterForm(request.GET, user=request.user)
    if not form.is_valid():
        # A página mostra o que há de errado nos filtros.
        return redirect(f"{reverse('streaming:dashboard')}?{request.GET.urlencode()}")
    header = [
        _("alvo"),
        _("tipo"),
        _("plataforma"),
        _("métrica"),
        _("granularidade"),
        _("período"),
        _("valor"),
    ]
    rows = (
        [
            entry.target,
            _("Música") if entry.composition_id else _("Artista"),
            entry.platform.name,
            entry.get_metric_display(),
            entry.get_granularity_display(),
            date_br(entry.period_start),
            entry.value,
        ]
        for entry in dashboard.export_entries(form.to_filters())
    )
    filename = f"metricas-{timezone.localdate().isoformat()}.csv"
    return csv_response(filename, (row for part in ([header], rows) for row in part))
