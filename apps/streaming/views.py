"""
Telas de métricas: aba da composição, aba do perfil artístico, grade e exclusão.

O alvo vem na URL (`/metricas/composicao/1/...` ou `/metricas/artista/1/...`), como no
compartilhamento. Toda tela passa por `_target`: 404 para quem não vê, 403 para quem só lê.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.compositions.models import Composition
from apps.core.pagination import paginate
from apps.profiles.models import ArtistProfile
from apps.profiles.permissions import ArtistAction, get_membership_or_404
from apps.projects.permissions import Action, can, require

from . import services
from .forms import HistoryFilterForm, MetricGridForm, last_month
from .models import MetricEntry
from .periods import Granularity
from .selectors import grid_values, history
from .services import WriteStatus, metrics_for

KINDS = {"composicao": Composition, "artista": ArtistProfile}
ACTIONS = {
    "composicao": (Action.VIEW, Action.EDIT),
    "artista": (ArtistAction.VIEW_METRICS, ArtistAction.EDIT_METRICS),
}
# Parâmetros do histórico que sobrevivem a uma exclusão (o resto é descartado).
FILTER_KEYS = ("plataforma", "de", "ate", "page")


def _target(request, kind, pk, *, edit=False):
    if kind not in KINDS:
        raise Http404
    queryset = (
        Composition.objects.visible_to(request.user)
        if kind == "composicao"
        else ArtistProfile.objects.all()
    )
    target = get_object_or_404(queryset, pk=pk)
    require(request.user, ACTIONS[kind][edit], target)
    return target


def _kind(target) -> str:
    return "composicao" if isinstance(target, Composition) else "artista"


def tab_url(target) -> str:
    if isinstance(target, Composition):
        return reverse("compositions:tab", args=[target.pk, "metricas"])
    return reverse("streaming:artist", args=[target.pk])


def _grid_form(target, selection=None) -> MetricGridForm:
    """
    Grade preenchida com o que já está gravado no período escolhido.

    `selection` (querystring) escolhe plataforma e período. O que faltar vem do padrão
    (primeira plataforma da lista, último mês fechado, hoje): trocar para "semana" sem
    data ainda mostra a semana atual. Seleção inválida volta inteira ao padrão.
    """
    metrics = metrics_for(target)
    reload_url = reverse("streaming:grid", args=[_kind(target), target.pk])
    defaults = {
        "platform": MetricGridForm.base_fields["platform"].queryset.first().pk,
        "granularity": Granularity.MONTH,
        "month": last_month().strftime("%Y-%m"),
        "day": timezone.localdate().isoformat(),
    }
    chosen = defaults | {
        name: (selection or {}).get(name)
        for name in MetricGridForm.PERIOD_FIELDS
        if (selection or {}).get(name)
    }
    form = MetricGridForm(chosen, metrics=metrics)
    if not form.is_valid():
        form = MetricGridForm(defaults, metrics=metrics)
        form.is_valid()
    data = form.cleaned_data
    initial = {name: data[name] for name in MetricGridForm.PERIOD_FIELDS}
    initial.update(grid_values(target, data["platform"], data["granularity"], data["period_start"]))
    return MetricGridForm(initial=initial, metrics=metrics, reload_url=reload_url)


def metrics_panel(request, target, form=None) -> dict:
    """Contexto de `streaming/partials/metrics_panel.html`."""
    kind = _kind(target)
    filter_form = HistoryFilterForm(request.GET)
    can_edit = can(request.user, ACTIONS[kind][True], target)
    return {
        "metrics_target": target,
        "metrics_kind": kind,
        "metrics_tab_url": tab_url(target),
        "metrics_can_edit": can_edit,
        "grid_form": (form or _grid_form(target)) if can_edit else None,
        "filter_form": filter_form,
        "page_obj": paginate(request, history(target, **filter_form.filters())),
        "metric_query": request.GET.urlencode(),
    }


def composition_metrics_context(request, composition) -> dict:
    return metrics_panel(request, composition)


@require_GET
@login_required
def artist_metrics(request, pk):
    """Aba "Métricas" do perfil artístico (só membros; o empresário lê pelo painel)."""
    membership = get_membership_or_404(request.user, pk)
    artist = membership.artist_profile
    require(request.user, ArtistAction.VIEW_METRICS, artist)
    return render(
        request,
        "streaming/artist.html",
        {"artist": artist, "is_owner": membership.is_owner, **metrics_panel(request, artist)},
    )


def _render_grid(request, target, form):
    return render(
        request,
        "streaming/partials/grid.html",
        {"grid_form": form, "metrics_target": target, "metrics_kind": _kind(target)},
    )


def _back(request, target):
    """Volta à aba, mantendo filtros e página do histórico."""
    query = QueryDict(request.POST.get("query", ""))
    kept = QueryDict(mutable=True)
    for key in FILTER_KEYS:
        if query.get(key):
            kept[key] = query[key]
    url = tab_url(target) + (f"?{kept.urlencode()}" if kept else "")
    if request.htmx:
        # Página inteira: o histórico, a paginação e a mensagem precisam ser refeitos.
        response = HttpResponse(status=204)
        response["HX-Redirect"] = url
        return response
    return redirect(url)


@login_required
def grid(request, kind, pk):
    """GET: grade de um período (para trocar plataforma/período). POST: grava a grade."""
    target = _target(request, kind, pk, edit=True)
    if request.method == "GET":
        return _render_grid(request, target, _grid_form(target, request.GET))
    reload_url = reverse("streaming:grid", args=[kind, target.pk])
    form = MetricGridForm(request.POST, metrics=metrics_for(target), reload_url=reload_url)
    if form.is_valid():
        data = form.cleaned_data
        try:
            results = services.set_metrics_bulk(
                target,
                data["platform"],
                data["granularity"],
                data["period_start"],
                form.values(),
                request.user,
            )
        except services.MetricError as exc:
            form.add_error(None, str(exc))
        else:
            statuses = [result.status for result in results.values()]
            messages.success(
                request,
                _("Métricas salvas: %(created)s novas, %(updated)s alteradas, %(same)s iguais.")
                % {
                    "created": statuses.count(WriteStatus.CREATED),
                    "updated": statuses.count(WriteStatus.UPDATED),
                    "same": statuses.count(WriteStatus.UNCHANGED),
                },
            )
            return _back(request, target)
    return _render_grid(request, target, form)


@require_POST
@login_required
def entry_delete(request, pk):
    entry = get_object_or_404(MetricEntry, pk=pk)
    target = _target(request, _kind(entry.target), entry.target.pk, edit=True)
    services.delete_metric(entry, by=request.user)
    messages.success(request, _("Registro excluído."))
    return _back(request, target)
