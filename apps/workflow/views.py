"""
Etapas e tarefas: abas "Fluxo" e "Tarefas" da composição e a tela "Minhas tarefas".

A lista de tarefas é um painel trocado por HTMX. Toda ação bem-sucedida responde com o
evento `tasksChanged`; o painel que estiver na tela se recarrega sozinho ao ouvi-lo, com
os filtros atuais. Assim as mesmas rotas servem às duas telas.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from django.views.decorators.vary import vary_on_headers
from django_htmx.http import trigger_client_event

from apps.compositions.models import Composition
from apps.core.forms import post_data
from apps.core.pagination import paginate
from apps.projects.comment_views import comments_panel
from apps.projects.models import Comment
from apps.projects.permissions import Action, can, require

from . import services
from .forms import TaskFilterForm, TaskForm
from .models import Task
from .selectors import (
    boards,
    composition_tasks,
    durations_from,
    list_order,
    my_tasks,
    with_permissions,
)
from .stages import Stage

CHANGED_EVENT = "tasksChanged"


def _composition(request, pk, action=Action.VIEW) -> Composition:
    composition = get_object_or_404(Composition.objects.visible_to(request.user), pk=pk)
    require(request.user, action, composition)
    return composition


def _task(request, pk, action=Action.VIEW) -> Task:
    tasks = Task.objects.visible_to(request.user)
    task = get_object_or_404(tasks.select_related("composition", "assignee__profile"), pk=pk)
    require(request.user, action, task.composition)
    return task


def _changed():
    """204: nada é trocado no lugar; quem atualiza a tela é o evento."""
    return trigger_client_event(HttpResponse(status=204), CHANGED_EVENT)


# --- Etapas ----------------------------------------------------------------------------


def flow_context(request, composition) -> dict:
    """Aba "Fluxo": histórico (mais recente primeiro) e tempo em cada etapa."""
    changes = list(composition.stage_changes.select_related("changed_by__profile"))
    return {
        "changes": changes[::-1],
        "durations": [
            {
                "stage": stage,
                "duration": duration,
                "is_current": stage == composition.current_stage,
            }
            for stage, duration in durations_from(changes, composition).items()
        ],
    }


@require_POST
@login_required
def stage_change(request, pk):
    composition = _composition(request, pk, Action.CHANGE_STAGE)
    stage = request.POST.get("stage", "")
    try:
        services.change_stage(composition, stage, request.user, note=request.POST.get("note", ""))
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request, _("A composição está em “%(stage)s”.") % {"stage": Stage(stage).label}
        )
    return redirect("compositions:tab", pk=pk, tab_slug="fluxo")


# --- Painel de tarefas -----------------------------------------------------------------


def _panel(request, tasks, *, panel_url, by_person) -> dict:
    """Contexto comum às duas telas: filtros, lista paginada e quadros."""
    form = TaskFilterForm(request.GET, tasks=tasks, by_person=by_person)
    found = with_permissions(request.user, form.filtered())
    return {
        "filter_form": form,
        "task_total": len(found),
        "boards": boards(found),
        "panel_url": panel_url,
        "status_choices": Task.Status.choices,
        "found": found,
    }


def _task_to_open(request, tasks) -> int | None:
    """`?tarefa=` das notificações e do calendário: a tarefa que já chega aberta."""
    pk = request.GET.get("tarefa", "")
    if not (pk.isascii() and pk.isdigit() and len(pk) < 19):
        return None
    return tasks.filter(pk=pk).values_list("pk", flat=True).first()


def tasks_context(request, composition) -> dict:
    """Aba "Tarefas" da composição."""
    tasks = composition_tasks(composition)
    context = _panel(
        request,
        tasks,
        panel_url=reverse("workflow:composition_tasks", args=[composition.pk]),
        by_person=True,
    )
    found = sorted(context.pop("found"), key=list_order)
    can_manage = can(request.user, Action.MANAGE_TASKS, composition)
    if can_manage:
        opened = {title.lower() for title in tasks.open().values_list("title", flat=True)}
        context["quick_tasks"] = [
            {"key": key, "title": title, "exists": str(title).lower() in opened}
            for key, (title, _stage) in services.QUICK_TASKS.items()
        ]
    return {
        **context,
        "composition": composition,
        "can_manage_tasks": can_manage,
        "page_obj": paginate(request, found),
        "open_task": _task_to_open(request, tasks),
    }


@require_GET
@login_required
def composition_tasks_panel(request, pk):
    context = tasks_context(request, _composition(request, pk))
    return render(request, "workflow/partials/panel.html", context)


@require_GET
@login_required
@vary_on_headers("HX-Request")
def task_list(request):
    """Minhas tarefas, agrupadas por composição; por HTMX devolve só o painel."""
    context = _panel(
        request,
        my_tasks(request.user).order_by("composition__title", "composition_id", "position"),
        panel_url=reverse("workflow:task_list"),
        by_person=False,
    )
    found = sorted(
        context.pop("found"),
        key=lambda task: (task.composition.title.lower(), task.composition_id, *list_order(task)),
    )
    context |= {"page_obj": paginate(request, found), "show_composition": True}
    partial = request.htmx and not request.htmx.history_restore_request
    template = "workflow/partials/panel.html" if partial else "workflow/task_list.html"
    return render(request, template, context)


# --- Tarefa (modal) --------------------------------------------------------------------


def _render_modal(request, composition, *, task=None, form=None):
    can_manage = can(request.user, Action.MANAGE_TASKS, composition)
    if can_manage and form is None:
        form = TaskForm(instance=task, composition=composition)
    context = {"composition": composition, "task": task, "form": form if can_manage else None}
    if task:
        context |= comments_panel(request.user, composition, Comment.TargetType.TASK, task.pk)
    return render(request, "workflow/partials/task_modal.html", context)


@require_http_methods(["GET", "POST"])
@login_required
def task_create(request, pk):
    composition = _composition(request, pk, Action.MANAGE_TASKS)
    if request.method == "GET":
        return _render_modal(request, composition)
    form = TaskForm(**post_data(request), composition=composition)
    if form.is_valid():
        try:
            services.create_task(composition, by=request.user, **form.cleaned_data)
            return _changed()
        except services.WorkflowError as exc:
            form.add_error("assignee", str(exc))
    return _render_modal(request, composition, form=form)


@require_http_methods(["GET", "POST"])
@login_required
def task_detail(request, pk):
    """GET mostra a tarefa e os comentários (formulário só para quem gerencia); POST salva."""
    if request.method == "GET":
        task = _task(request, pk)
        return _render_modal(request, task.composition, task=task)
    task = _task(request, pk, Action.MANAGE_TASKS)
    form = TaskForm(**post_data(request), instance=task, composition=task.composition)
    if form.is_valid():
        try:
            services.update_task(task, by=request.user, **form.cleaned_data)
            return _changed()
        except services.WorkflowError as exc:
            form.add_error("assignee", str(exc))
    return _render_modal(request, task.composition, task=task, form=form)


@require_POST
@login_required
def task_trash(request, pk):
    services.trash_task(_task(request, pk, Action.MANAGE_TASKS), by=request.user)
    return _changed()


@require_POST
@login_required
def task_status(request, pk):
    task = _task(request, pk)
    try:
        services.set_task_status(task, request.POST.get("status", ""), by=request.user)
    except services.WorkflowError as exc:
        return HttpResponseBadRequest(str(exc))
    return _changed()


@require_POST
@login_required
def task_move(request, pk):
    """Recebe `status` e `order` repetido (order=3&order=1), a coluna como ficou na tela."""
    task = _task(request, pk)
    try:
        order = [int(value) for value in request.POST.getlist("order")]
        services.move_task(task, request.POST.get("status", ""), order, by=request.user)
    except ValueError:
        return HttpResponseBadRequest(_("Ordem inválida."))
    except services.WorkflowError as exc:
        return HttpResponseBadRequest(str(exc))
    return _changed()


@require_POST
@login_required
def task_quick_add(request, pk):
    composition = _composition(request, pk, Action.MANAGE_TASKS)
    try:
        services.add_quick_task(composition, request.POST.get("key", ""), by=request.user)
    except services.WorkflowError as exc:
        return HttpResponseBadRequest(str(exc))
    return _changed()
