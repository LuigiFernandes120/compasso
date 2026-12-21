"""Consultas de leitura de etapas e tarefas."""

from datetime import date, timedelta

from django.db.models import F, QuerySet
from django.utils import timezone

from apps.compositions.models import Composition
from apps.projects.permissions import Action, action_q

from .models import StageChange, Task
from .services import can_update_status
from .stages import Stage

# --- Etapas ----------------------------------------------------------------------------


def durations_from(changes: list[StageChange], composition) -> dict[Stage, timedelta]:
    """`stage_durations` para um histórico já carregado, em ordem cronológica."""
    if not changes:
        return {Stage(composition.current_stage): timezone.now() - composition.created_at}
    durations: dict[Stage, timedelta] = {}
    ends = [change.changed_at for change in changes[1:]] + [timezone.now()]
    for change, end in zip(changes, ends, strict=True):
        stage = Stage(change.to_stage)
        durations[stage] = durations.get(stage, timedelta()) + (end - change.changed_at)
    # Na ordem da produção, e não na das visitas.
    return {stage: durations[stage] for stage in Stage if stage in durations}


def stage_durations(composition) -> dict[Stage, timedelta]:
    """
    Tempo passado em cada etapa visitada.

    A etapa atual conta até agora, e as visitas a uma mesma etapa se somam.
    """
    return durations_from(list(composition.stage_changes.all()), composition)


# --- Tarefas ---------------------------------------------------------------------------


def task_comment_target(pk: int) -> tuple:
    """Alvo de comentário (registrado em WorkflowConfig.ready): tarefa e composição vivas."""
    task = Task.objects.select_related("composition").get(
        pk=pk, composition__deleted_at__isnull=True
    )
    return task, task.composition


def composition_tasks(composition) -> QuerySet:
    return Task.objects.filter(composition=composition).select_related(
        "assignee__profile", "composition"
    )


def my_tasks(user) -> QuerySet:
    """Tarefas atribuídas a `user`, só nas composições que ele ainda vê."""
    return (
        Task.objects.visible_to(user)
        .filter(assignee=user)
        .select_related("assignee__profile", "composition")
    )


def my_pending_tasks(user, limit: int = 5) -> QuerySet:
    """Cartão "Minhas tarefas pendentes": as sem prazo ficam no fim."""
    return my_tasks(user).open().order_by(F("due_date").asc(nulls_last=True), "pk")[:limit]


def upcoming_deadlines(user, days: int = 7, limit: int = 10) -> QuerySet:
    """Cartão "Próximos prazos": tarefas abertas, de qualquer responsável, até `days` dias."""
    today = timezone.localdate()
    return (
        Task.objects.visible_to(user)
        .open()
        .filter(due_date__range=(today, today + timedelta(days=days)))
        .select_related("composition")
        .order_by("due_date", "pk")[:limit]
    )


def with_permissions(user, tasks) -> list[Task]:
    """
    Anota em cada tarefa `can_manage` e `can_move`.

    São duas consultas para a lista inteira, e não uma por composição.
    """
    tasks = list(tasks)
    involved = Composition.objects.filter(pk__in={task.composition_id for task in tasks})
    allowed = {
        action: set(involved.filter(action_q(user, action)).values_list("pk", flat=True))
        for action in (Action.MANAGE_TASKS, Action.UPDATE_OWN_TASK)
    }
    for task in tasks:
        actions = {action for action, ids in allowed.items() if task.composition_id in ids}
        task.can_manage = Action.MANAGE_TASKS in actions
        task.can_move = can_update_status(user, task, actions)
    return tasks


_STATUS_ORDER = {status: index for index, status in enumerate(Task.Status.values)}


def list_order(task: Task) -> tuple:
    """Ordem da visão em lista: abertas primeiro, depois prazo (sem prazo no fim)."""
    return (task.is_done, task.due_date or date.max, _STATUS_ORDER[task.status], task.position)


def boards(tasks: list[Task]) -> list[dict]:
    """Um quadro por composição, com as três colunas na ordem do Kanban."""
    found: dict[int, dict] = {}
    for task in tasks:
        board = found.setdefault(
            task.composition_id,
            {
                "composition": task.composition,
                "columns": [
                    {"status": value, "label": label, "tasks": []}
                    for value, label in Task.Status.choices
                ],
            },
        )
        board["columns"][_STATUS_ORDER[task.status]]["tasks"].append(task)
    for board in found.values():
        for column in board["columns"]:
            column["tasks"].sort(key=lambda task: (task.position, task.pk))
    return list(found.values())
