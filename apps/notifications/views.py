"""Sino, lista de notificações e calendário."""

from datetime import date
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.vary import vary_on_headers

from apps.core.pagination import paginate

from . import agenda, services
from .selectors import notifications_of, recent_notifications, unread_count

# O HTMX para de repetir um pedido periódico ao receber este código.
STOP_POLLING = 286

# --- Notificações ----------------------------------------------------------------------


@never_cache
@require_GET
def badge(request):
    """
    Contador do sino, pedido a cada 60 s.

    Sem `login_required`: com a sessão expirada, o HTMX seguiria o redirecionamento e
    encaixaria a tela de login dentro do sino.
    """
    if not request.user.is_authenticated:
        return HttpResponse(status=STOP_POLLING)
    count = unread_count(request.user)
    return render(request, "notifications/partials/badge.html", {"count": count})


@never_cache
@require_GET
@login_required
def menu(request):
    context = {"notifications": recent_notifications(request.user)}
    return render(request, "notifications/partials/menu.html", context)


@require_GET
@login_required
def notification_list(request):
    found = notifications_of(request.user)
    unread = unread_count(request.user)
    status = request.GET.get("situacao", "")
    if status == "nao-lidas":
        found = found.unread()
    elif status == "lidas":
        found = found.read()
    else:
        status = ""
    context = {
        "page_obj": paginate(request, found),
        "status": status,
        "unread": unread,
        "filters": [("", _("Todas")), ("nao-lidas", _("Não lidas")), ("lidas", _("Lidas"))],
    }
    return render(request, "notifications/list.html", context)


@require_GET
@login_required
def open_notification(request, pk):
    """
    Marca como lida e leva ao item.

    Um GET que grava, de propósito: assim é um link comum, que abre em outra aba e funciona
    pelo teclado. O pior que um pedido forjado consegue é marcar um aviso como lido.
    """
    notification = get_object_or_404(notifications_of(request.user), pk=pk)
    services.mark_read(notification)
    # `url` só tem caminhos internos; a conferência evita que um erro futuro vire um
    # redirecionamento para fora.
    if notification.url and url_has_allowed_host_and_scheme(notification.url, allowed_hosts=None):
        return redirect(notification.url)
    return redirect("notifications:list")


@require_POST
@login_required
def mark_all_read(request):
    services.mark_all_read(request.user)
    messages.success(request, _("Todas as notificações foram marcadas como lidas."))
    return redirect("notifications:list")


# --- Calendário ------------------------------------------------------------------------


def _shows_all(request) -> bool:
    return request.GET.get("tarefas") == "todas"


def _month_query(first: date | None, all_tasks: bool) -> str:
    """`?mes=2026-12&tarefas=todas`; sem mês = o atual."""
    query = {"mes": f"{first:%Y-%m}"} if first else {}
    if all_tasks:
        query["tarefas"] = "todas"
    return "?" + urlencode(query)


@require_GET
@login_required
@vary_on_headers("HX-Request")
def calendar(request):
    """Grade do mês; por HTMX devolve só ela."""
    first = agenda.parse_month(request.GET.get("mes", ""))
    all_tasks = _shows_all(request)
    previous, following = agenda.neighbors(first)
    context = {
        "month": first,
        "weeks": agenda.month_weeks(request.user, first, all_tasks=all_tasks),
        "states": agenda.STATES,
        "all_tasks": all_tasks,
        "previous": previous and _month_query(previous, all_tasks),
        "following": following and _month_query(following, all_tasks),
        "today": _month_query(None, all_tasks),
        "only_mine": _month_query(first, False),
        "everyone": _month_query(first, True),
    }
    partial = request.htmx and not request.htmx.history_restore_request
    template = "notifications/partials/month.html" if partial else "notifications/calendar.html"
    return render(request, template, context)


@require_GET
@login_required
def calendar_day(request):
    """Conteúdo do modal: todos os itens de um dia, com links."""
    try:
        day = date.fromisoformat(request.GET.get("dia", ""))
    except ValueError as exc:
        raise Http404 from exc
    items = agenda.items_between(request.user, day, day, all_tasks=_shows_all(request))
    context = {"day": day, "items": items.get(day, [])}
    return render(request, "notifications/partials/day.html", context)
