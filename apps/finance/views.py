"""Telas do financeiro: visão geral, despesas e orçamento do lançamento."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST, require_safe
from django_htmx.http import HttpResponseClientRefresh

from apps.core.exports import csv_response
from apps.core.forms import post_data
from apps.core.pagination import paginate
from apps.core.templatetags.core_tags import date_br
from apps.projects.permissions import allowed_actions, can, require
from apps.releases.permissions import ReleaseAction
from apps.rights.receipts import receipt_response

from . import reports, scopes, services
from .forms import BudgetForm, ExpenseFilterForm, ExpenseForm, OverviewForm
from .models import ExpenseCategory
from .permissions import ExpenseAction, releases_with_finance
from .selectors import editable_ids, expense_list, expenses_visible_to


def _today() -> str:
    return timezone.localdate().isoformat()


# --- Visão geral -----------------------------------------------------------------------


@require_GET
@login_required
def overview(request):
    form = OverviewForm(request.GET, user=request.user)
    context = {"form": form, "query": request.GET.urlencode()}
    if form.is_valid():
        scope = scopes.resolve(request.user, form.cleaned_data["escopo"])
        context |= {
            "scope": scope,
            "balance": reports.balance(scope, form.period()),
            "charts": [
                ("categorias", _("Despesas por categoria"), _("Categoria")),
                ("meses", _("Despesas por mês"), _("Mês")),
                ("saldo", _("Saldo acumulado"), _("Mês")),
            ],
        }
    return render(request, "finance/overview.html", context)


@require_GET
@login_required
def chart_data(request, name):
    if name not in reports.CHARTS:
        raise Http404
    form = OverviewForm(request.GET, user=request.user)
    if not form.is_valid():
        return JsonResponse({"errors": form.errors}, status=400)
    scope = scopes.resolve(request.user, form.cleaned_data["escopo"])
    response = JsonResponse({"chart": name, **reports.CHARTS[name](scope, form.period())})
    response["Cache-Control"] = "private, no-store"
    return response


@require_GET
@login_required
def report_export(request):
    """Resumo por mês do escopo e do período escolhidos."""
    form = OverviewForm(request.GET, user=request.user)
    if not form.is_valid():
        return redirect(f"{reverse('finance:overview')}?{request.GET.urlencode()}")
    scope = scopes.resolve(request.user, form.cleaned_data["escopo"])
    header = [_("escopo"), _("mês"), _("receitas"), _("despesas"), _("saldo"), _("acumulado")]
    rows = [
        [scope.label, month.label, month.revenue, month.expenses, month.balance, month.accumulated]
        for month in reports.monthly(scope, form.period())
    ]
    return csv_response(f"financeiro-{_today()}.csv", [header, *rows])


# --- Despesas --------------------------------------------------------------------------


def _with_actions(user, expenses) -> list:
    editable = editable_ids(user, expenses)
    for expense in expenses:
        expense.can_edit = expense.pk in editable
    return expenses


@require_GET
@login_required
def expenses(request):
    form = ExpenseFilterForm(request.GET)
    found = expenses_visible_to(request.user).none()
    if form.is_valid():
        found = expense_list(request.user, **form.filters())
    page_obj = paginate(request, found)
    page_obj.object_list = _with_actions(request.user, list(page_obj.object_list))
    context = {
        "form": form,
        "page_obj": page_obj,
        "total": found.order_by().aggregate(total=Sum("amount"))["total"],
        "query": request.GET.urlencode(),
    }
    return render(request, "finance/expenses.html", context)


@require_GET
@login_required
def expense_export(request):
    form = ExpenseFilterForm(request.GET)
    if not form.is_valid():
        return redirect(f"{reverse('finance:expenses')}?{request.GET.urlencode()}")
    header = [
        _("data"),
        _("descrição"),
        _("categoria"),
        _("escopo"),
        _("lançamento ou projeto"),
        _("música"),
        _("pago a"),
        _("registrada por"),
        _("valor"),
    ]
    rows = [
        [
            date_br(expense.date),
            expense.description,
            expense.get_category_display(),
            expense.get_scope_display(),
            expense.target or "",
            _song_title(expense),
            expense.paid_to.name if expense.paid_to else "",
            expense.owner.profile.name,
            expense.amount,
        ]
        for expense in expense_list(request.user, **form.filters())
    ]
    return csv_response(f"despesas-{_today()}.csv", [header, *rows])


def _song_title(expense) -> str:
    song = expense.composition
    return song.title if song and not song.is_deleted else ""


def _expense(request, pk, action):
    expense = get_object_or_404(expenses_visible_to(request.user), pk=pk)
    require(request.user, action, expense)
    return expense


def _expense_form(request, expense=None):
    """Conteúdo do modal; ao salvar, a página é recarregada com os filtros que tinha."""
    # Outro objeto para o formulário: a validação dele preenche a instância.
    initial = {}
    if not expense:
        initial = {name: request.GET.get(name) for name in ("scope", "release", "project")}
        initial["scope"] = initial["scope"] or "personal"
    form = ExpenseForm(**post_data(request), instance=expense, user=request.user, initial=initial)
    if request.method == "POST" and form.is_valid():
        receipt = form.cleaned_data["receipt"] if request.FILES.get("receipt") else None
        try:
            if expense:
                services.update_expense(
                    expense,
                    form.expense_data(),
                    receipt=receipt,
                    remove_receipt=form.cleaned_data.get("remove_receipt", False),
                    user=request.user,
                )
            else:
                services.add_expense(form.expense_data(), receipt=receipt, user=request.user)
        except services.FinanceError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, _("Despesa salva."))
            return HttpResponseClientRefresh()
    return render(
        request, "finance/partials/expense_modal.html", {"form": form, "expense": expense}
    )


@login_required
def expense_create(request):
    return _expense_form(request)


@login_required
def expense_edit(request, pk):
    return _expense_form(request, _expense(request, pk, ExpenseAction.EDIT))


@require_POST
@login_required
def expense_trash(request, pk):
    services.trash_expense(_expense(request, pk, ExpenseAction.DELETE), user=request.user)
    messages.success(
        request, _("Despesa enviada para a lixeira. Você pode restaurá-la em até 30 dias.")
    )
    return HttpResponseClientRefresh()


@require_safe
@login_required
def receipt(request, pk):
    """Só para quem altera a despesa: o empresário lê os valores, e não os comprovantes."""
    expense = _expense(request, pk, ExpenseAction.EDIT)
    if not expense.receipt:
        raise Http404
    return receipt_response(request, expense.receipt, expense.receipt_name)


# --- Lançamento ------------------------------------------------------------------------


def _release(request, pk, action=ReleaseAction.VIEW_FINANCE):
    """
    404 para quem não vê o financeiro, mesmo que veja o lançamento.

    O 403 sai daqui, e não de `require`: o empresário pode ver só o dinheiro, sem ver o
    lançamento, e para `require` ele não veria nada.
    """
    release = get_object_or_404(
        releases_with_finance(request.user).select_related("artist_profile"), pk=pk
    )
    if not can(request.user, action, release):
        raise PermissionDenied
    return release


@require_GET
@login_required
def release_finance(request, pk):
    return _render_release(request, _release(request, pk))


def _render_release(request, release, form=None):
    actions = allowed_actions(request.user, release)
    scope = scopes.for_release(request.user, release)
    lines, total = reports.budget_vs_actual(release)
    form = form or BudgetForm(planned={line.category: line.planned for line in lines})
    page_obj = paginate(request, expense_list(request.user, release=release))
    page_obj.object_list = _with_actions(request.user, list(page_obj.object_list))
    return render(
        request,
        "finance/release.html",
        {
            "release": release,
            "scope": scope,
            "balance": reports.balance(scope),
            "lines": [(line, form[line.category]) for line in lines],
            "total": total,
            "over": [line.label for line in lines if line.over_budget],
            "page_obj": page_obj,
            "can_edit": ReleaseAction.EDIT_FINANCE in actions,
            "can_view": ReleaseAction.VIEW in actions,
        },
    )


@require_POST
@login_required
def budget_save(request, pk):
    release = _release(request, pk, ReleaseAction.EDIT_FINANCE)
    form = BudgetForm(request.POST, planned={})
    if not form.is_valid():
        return _render_release(request, release, form)
    with transaction.atomic():
        for category in ExpenseCategory.values:
            services.set_budget(release, category, form.cleaned_data[category], user=request.user)
    messages.success(request, _("Orçamento salvo."))
    return redirect("finance:release", release.pk)


@require_GET
@login_required
def budget_export(request, pk):
    release = _release(request, pk)
    lines, total = reports.budget_vs_actual(release)
    header = [
        _("lançamento"),
        _("categoria"),
        _("previsto"),
        _("realizado"),
        _("variação"),
        _("variação %"),
        _("acima do orçamento"),
    ]
    rows = [
        [
            release.title,
            line.label,
            line.planned,
            line.actual,
            line.variation,
            line.variation_percent,
            _("sim") if line.over_budget else _("não"),
        ]
        for line in (*lines, total)
    ]
    return csv_response(f"orcamento-{_today()}.csv", [header, *rows])
