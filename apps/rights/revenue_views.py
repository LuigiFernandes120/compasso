"""Telas de receita: aba da composição, "Meus recebimentos" e relatórios."""

import logging
from datetime import timedelta
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import content_disposition_header
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST, require_safe

from apps.compositions.models import Composition
from apps.compositions.uploads import EXTENSIONS, MIME_TYPES
from apps.core.exports import csv_response
from apps.core.http import ranged_file_response
from apps.core.pagination import paginate
from apps.core.templatetags.core_tags import date_br
from apps.projects.permissions import Action, can, require

from . import reports, services
from .forms import (
    EarningsFilterForm,
    PaymentForm,
    ReportFilterForm,
    RevenueForm,
    default_payment_form,
)
from .models import RevenueDistribution
from .selectors import distributions_of, receipts_visible_to, revenues, totals_by_currency

logger = logging.getLogger(__name__)
TRACK_ROWS = 20


def _composition(request, pk) -> Composition:
    composition = get_object_or_404(Composition.objects.visible_to(request.user), pk=pk)
    require(request.user, Action.EDIT_FINANCE, composition)
    return composition


def _tab(request, composition, opened=None):
    """Volta à aba na mesma página da lista, com a receita `opened` aberta."""
    url = reverse("compositions:tab", args=[composition.pk, "receitas"])
    page = request.POST.get("page", "")
    query = [f"page={page}"] if page.isdecimal() else []
    if opened:
        query.append(f"aberta={opened}")
    return redirect(f"{url}?{'&'.join(query)}" if query else url)


# --- Aba da composição -----------------------------------------------------------------


def tab_context(request, composition) -> dict:
    page_obj = paginate(request, revenues(composition))
    opened = request.GET.get("aberta", "")
    for entry in page_obj.object_list:
        entry.parts = list(entry.distributions.all())
        entry.paid_count = sum(part.is_paid for part in entry.parts)
        entry.is_open = str(entry.pk) == opened
    return {
        "composition": composition,
        "page_obj": page_obj,
        "can_edit": can(request.user, Action.EDIT_FINANCE, composition),
        "payment_form": default_payment_form(),
    }


def _revenue_form(request, composition, entry=None):
    if entry:
        initial = {name: getattr(entry, name) for name in services.RevenueData._fields}
        initial["notes"] = entry.notes
    else:
        # Os relatórios das plataformas saem por mês fechado: sugere o mês passado.
        end = timezone.localdate().replace(day=1) - timedelta(days=1)
        initial = {"period_start": end.replace(day=1), "period_end": end}
    only_notes = bool(entry) and services.has_payments(entry)
    data = request.POST if request.method == "POST" else None
    form = RevenueForm(data, initial=initial, only_notes=only_notes)
    if request.method == "POST" and form.is_valid():
        values, notes = form.revenue_data(), form.cleaned_data["notes"]
        try:
            if entry:
                saved = services.update_revenue(entry, values, notes=notes, user=request.user)
            else:
                saved = services.register_revenue(
                    composition, values, notes=notes, user=request.user
                )
        except services.RightsError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, _("Receita atualizada.") if entry else _("Receita lançada."))
            return _tab(request, composition, saved.pk)
    return render(
        request,
        "rights/revenue_form.html",
        {"composition": composition, "form": form, "entry": entry, "only_notes": only_notes},
    )


@login_required
def revenue_create(request, pk):
    return _revenue_form(request, _composition(request, pk))


@login_required
def revenue_edit(request, pk, entry_pk):
    composition = _composition(request, pk)
    return _revenue_form(request, composition, get_object_or_404(composition.revenues, pk=entry_pk))


@require_GET
@login_required
def revenue_preview(request, pk):
    """Líquido e divisão com o que já foi digitado (HTMX), pela mesma conta do lançamento."""
    composition = _composition(request, pk)
    form = RevenueForm(request.GET)
    context = {}
    if form.is_valid():
        data = form.revenue_data()
        context = {"net": data.net, "currency": data.currency}
        try:
            context["parts"] = services.calculate(composition, data)
        except services.RightsError as exc:
            context["error"] = str(exc)
    return render(request, "rights/partials/revenue_preview.html", context)


@require_POST
@login_required
def revenue_delete(request, pk, entry_pk):
    composition = _composition(request, pk)
    entry = get_object_or_404(composition.revenues, pk=entry_pk)
    try:
        services.delete_revenue(entry, request.user)
    except services.RightsError as exc:
        messages.error(request, str(exc))
        return _tab(request, composition, entry_pk)
    messages.success(request, _("Receita excluída."))
    return _tab(request, composition)


def _part(request, pk, part_pk):
    composition = _composition(request, pk)
    parts = RevenueDistribution.objects.select_related("entry").filter(
        entry__composition=composition
    )
    return composition, get_object_or_404(parts, pk=part_pk)


@require_POST
@login_required
def part_pay(request, pk, part_pk):
    composition, part = _part(request, pk, part_pk)
    form = PaymentForm(request.POST, request.FILES)
    if not form.is_valid():
        for errors in form.errors.values():
            messages.error(request, " ".join(errors))
        return _tab(request, composition, part.entry_id)
    data = form.cleaned_data
    try:
        services.mark_paid(part, data["paid_at"], receipt=data["receipt"], user=request.user)
    except services.RightsError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Pagamento registrado."))
    return _tab(request, composition, part.entry_id)


@require_POST
@login_required
def part_unpay(request, pk, part_pk):
    composition, part = _part(request, pk, part_pk)
    try:
        services.mark_unpaid(part, user=request.user)
    except services.RightsError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Pagamento desfeito."))
    return _tab(request, composition, part.entry_id)


# --- Meus recebimentos -----------------------------------------------------------------


@require_GET
@login_required
def earnings(request):
    form = EarningsFilterForm(request.GET, distributions=distributions_of(request.user))
    found = form.results()
    context = {
        "form": form,
        "totals": totals_by_currency(found),
        "page_obj": paginate(request, found),
    }
    return render(request, "rights/earnings.html", context)


@require_safe
@login_required
def receipt(request, pk):
    """Comprovante, para quem administra as receitas e para quem recebeu; aos demais, 404."""
    part = get_object_or_404(receipts_visible_to(request.user).exclude(receipt=""), pk=pk)
    mime = MIME_TYPES[EXTENSIONS[Path(part.receipt.name).suffix]]
    try:
        response = ranged_file_response(request, part.receipt.path, mime)
    except FileNotFoundError as exc:
        logger.error("Comprovante da parte %s não está no disco.", part.pk)
        raise Http404 from exc
    response["Content-Disposition"] = content_disposition_header(False, part.receipt_name)
    # Mesmos cuidados dos anexos (compositions.views.attachment_file).
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-cache"
    return response


# --- Relatórios ------------------------------------------------------------------------


@require_GET
@login_required
def report(request):
    form = ReportFilterForm(request.GET)
    context = {"form": form, "query": request.GET.urlencode()}
    if form.is_valid():
        filters = form.to_filters(request.user)
        tracks = reports.by_track(filters)
        context |= {
            "summary": reports.summary(filters),
            "sections": [
                ("periodo", _("Receita por mês"), _("Mês"), reports.by_month(filters)),
                ("musicas", _("Receita por música"), _("Música"), tracks[:TRACK_ROWS]),
                (
                    "plataformas",
                    _("Receita por plataforma"),
                    _("Plataforma"),
                    reports.by_platform(filters),
                ),
            ],
            "hidden_tracks": max(len(tracks) - TRACK_ROWS, 0),
        }
    return render(request, "rights/report.html", context)


@require_GET
@login_required
def report_chart(request, name):
    if name not in reports.CHARTS:
        raise Http404
    form = ReportFilterForm(request.GET)
    if not form.is_valid():
        return JsonResponse({"errors": form.errors}, status=400)
    payload = reports.CHARTS[name](form.to_filters(request.user))
    response = JsonResponse({"chart": name, **payload})
    response["Cache-Control"] = "private, no-store"
    return response


def _number(value) -> str:
    """Vírgula decimal, como o Excel em português espera."""
    return "" if value is None else str(value).replace(".", ",")


@require_GET
@login_required
def report_export(request):
    form = ReportFilterForm(request.GET)
    if not form.is_valid():
        return redirect(f"{reverse('rights:report')}?{request.GET.urlencode()}")
    header = [
        _("música"),
        _("tipo"),
        _("plataforma"),
        _("início"),
        _("fim"),
        _("moeda"),
        _("bruto"),
        _("taxa"),
        _("impostos"),
        _("líquido"),
        _("cotação"),
        _("líquido em R$"),
    ]
    rows = [
        [
            entry.composition.title,
            entry.get_revenue_type_display(),
            entry.platform.name if entry.platform else "",
            date_br(entry.period_start),
            date_br(entry.period_end),
            entry.currency,
            *map(
                _number,
                (
                    entry.gross,
                    entry.distributor_fee,
                    entry.taxes,
                    entry.net,
                    entry.exchange_rate,
                    entry.total_brl,
                ),
            ),
        ]
        for entry in reports.export_entries(form.to_filters(request.user))
    ]
    return csv_response(f"receitas-{timezone.localdate().isoformat()}.csv", [header, *rows])
