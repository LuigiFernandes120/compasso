"""
Regras que gravam etapas e tarefas.

Todas conferem a permissão e travam antes a linha da **composição**: a etapa atual e as
posições do Kanban são calculadas a partir do que já existe, e duas mudanças simultâneas
precisam acontecer uma depois da outra.
"""

from collections.abc import Iterable

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.compositions.models import Composition
from apps.notifications import events
from apps.projects.models import ActivityLog
from apps.projects.permissions import Action, allowed_actions, can, require
from apps.projects.services import log_activity, person_name

from .models import StageChange, Task
from .stages import Stage

Verb = ActivityLog.Verb


class WorkflowError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


def _lock(composition_id: int) -> Composition:
    """Trava e relê a composição, mesmo na lixeira: quem barra esse caso é `require`."""
    return Composition.all_objects.select_for_update().get(pk=composition_id)


# --- Etapas ----------------------------------------------------------------------------


def start_stage_history(composition: Composition, *, by) -> StageChange:
    """Primeira entrada do histórico, gravada junto com a composição."""
    return StageChange.objects.create(
        composition=composition,
        to_stage=composition.current_stage,
        changed_by=by,
        changed_at=composition.created_at,
    )


@transaction.atomic
def change_stage(composition: Composition, to_stage: str, user, note: str = "") -> StageChange:
    """Leva a composição a qualquer outra etapa: pular e voltar são permitidos (D-030)."""
    locked = _lock(composition.pk)
    require(user, Action.CHANGE_STAGE, locked)
    if to_stage not in Stage.values:
        raise WorkflowError(_("Etapa inválida."))
    if locked.current_stage == to_stage:
        raise WorkflowError(
            _("A composição já está em “%(stage)s”.") % {"stage": Stage(to_stage).label}
        )
    note = note.strip()
    if len(note) > StageChange._meta.get_field("note").max_length:
        raise WorkflowError(_("A nota é longa demais."))
    change = StageChange.objects.create(
        composition=locked,
        from_stage=locked.current_stage,
        to_stage=to_stage,
        changed_by=user,
        note=note,
    )
    locked.current_stage = to_stage
    locked.save(update_fields=["current_stage", "updated_at"])
    # Quem chamou continua com a instância dela em mãos.
    composition.current_stage, composition.updated_at = to_stage, locked.updated_at
    log_activity(
        user,
        Verb.STAGE_CHANGED,
        _("mudou a etapa de “%(old)s” para “%(new)s”")
        % {"old": change.get_from_stage_display(), "new": change.get_to_stage_display()},
        composition=locked,
        data={"from": change.from_stage, "to": change.to_stage},
    )
    events.stage_changed(change, by=user)
    return change


# --- Tarefas: posição e status ---------------------------------------------------------


def _column(composition_id: int, status: str, *, without: Task) -> list[Task]:
    tasks = Task.objects.filter(composition_id=composition_id, status=status)
    return list(tasks.exclude(pk=without.pk).order_by("position", "pk"))


def _renumber(tasks: list[Task]) -> None:
    """Deixa as posições contínuas (1, 2, 3...), gravando só as que mudaram."""
    moved = []
    for position, task in enumerate(tasks, start=1):
        if task.position != position:
            task.position = position
            moved.append(task)
    Task.objects.bulk_update(moved, ["position"])


def _place(task: Task, status: str, index: int | None, *, by) -> Task:
    """Põe a tarefa em `index` da coluna `status` (`None` = fim). Exige a trava."""
    previous = task.status
    column = _column(task.composition_id, status, without=task)
    column.insert(len(column) if index is None else index, task)
    if status != previous:
        task.status = status
        task.completed_at = timezone.now() if task.is_done else None
        task.save(update_fields=["status", "completed_at", "updated_at"])
        _renumber(_column(task.composition_id, previous, without=task))
    _renumber(column)
    if task.is_done and previous != status:
        log_activity(
            by,
            Verb.TASK_COMPLETED,
            _("concluiu a tarefa “%(title)s”") % {"title": task.title},
            composition=task.composition,
            data={"task": task.pk},
        )
        events.task_completed(task, by=by)
    return task


def can_update_status(user, task: Task, actions) -> bool:
    """`actions`: o que `user` pode na composição da tarefa (`allowed_actions`)."""
    if Action.MANAGE_TASKS in actions:
        return True
    return Action.UPDATE_OWN_TASK in actions and task.assignee_id == user.pk


def _locked_task(task: Task) -> Task:
    """Trava a composição e relê a tarefa: a instância recebida pode estar velha."""
    composition = _lock(task.composition_id)
    fresh = Task.objects.filter(pk=task.pk).first()
    if fresh is None:
        raise WorkflowError(_("Esta tarefa não existe mais."))
    fresh.composition = composition
    return fresh


def _require_status(by, task: Task) -> None:
    require(by, Action.VIEW, task.composition)
    if not can_update_status(by, task, allowed_actions(by, task.composition)):
        raise PermissionDenied


@transaction.atomic
def set_task_status(task: Task, status: str, *, by) -> Task:
    """Muda o status e leva a tarefa ao fim da nova coluna."""
    task = _locked_task(task)
    _require_status(by, task)
    if status not in Task.Status.values:
        raise WorkflowError(_("Status inválido."))
    if status == task.status:
        return task
    return _place(task, status, None, by=by)


@transaction.atomic
def move_task(task: Task, status: str, order: Iterable[int], *, by) -> Task:
    """
    Aplica o arraste no Kanban: `order` é a coluna de destino como ficou na tela, com a
    própria tarefa.

    A tela pode estar filtrada, então `order` pode ter só parte da coluna: a tarefa vai
    para logo depois da que ficou acima dela (ou antes da que ficou abaixo), e as que não
    apareciam mantêm o lugar. Um id que não está na coluna recusa tudo: a tela está velha
    ou o pedido foi adulterado.
    """
    task = _locked_task(task)
    _require_status(by, task)
    if status not in Task.Status.values:
        raise WorkflowError(_("Status inválido."))
    order = list(order)
    column = [item.pk for item in _column(task.composition_id, status, without=task)]
    if (
        order.count(task.pk) != 1
        or len(set(order)) != len(order)
        or not set(order) <= {*column, task.pk}
    ):
        raise WorkflowError(_("As tarefas mudaram em outro lugar. Recarregue a página."))
    place = order.index(task.pk)
    if place > 0:
        index = column.index(order[place - 1]) + 1
    elif len(order) > 1:
        index = column.index(order[1])
    else:
        index = None
    return _place(task, status, index, by=by)


# --- Tarefas: criação e edição ---------------------------------------------------------


def _check_assignee(composition: Composition, assignee) -> None:
    """O responsável precisa poder concluir a própria tarefa: comentarista ou acima."""
    if not assignee.is_active or not can(assignee, Action.UPDATE_OWN_TASK, composition):
        raise WorkflowError(
            _("%(name)s precisa ter acesso de comentarista ou superior nesta composição.")
            % {"name": person_name(assignee)}
        )


def _set_assignee(task: Task, assignee, *, by) -> None:
    """Valida, atribui e registra. Quem chama grava a tarefa."""
    if assignee is not None:
        _check_assignee(task.composition, assignee)
    task.assignee = assignee
    if assignee is not None:
        log_activity(
            by,
            Verb.TASK_ASSIGNED,
            _("atribuiu a tarefa “%(title)s” a %(name)s")
            % {"title": task.title, "name": person_name(assignee)},
            composition=task.composition,
            data={"task": task.pk, "user": assignee.pk},
        )
        events.task_assigned(task, by=by)


@transaction.atomic
def create_task(
    composition: Composition,
    *,
    by,
    title: str,
    description: str = "",
    assignee=None,
    due_date=None,
    priority: str = Task.Priority.MEDIUM,
    stage: str = "",
) -> Task:
    """Cria a tarefa no fim da coluna "A fazer"."""
    composition = _lock(composition.pk)
    require(by, Action.MANAGE_TASKS, composition)
    column = Task.objects.filter(composition=composition, status=Task.Status.TODO)
    task = Task(
        composition=composition,
        title=title,
        description=description,
        due_date=due_date,
        priority=priority,
        stage=stage,
        position=(column.aggregate(last=Max("position"))["last"] or 0) + 1,
        created_by=by,
    )
    task.full_clean(exclude=["composition", "created_by"])
    task.save()
    log_activity(
        by,
        Verb.TASK_CREATED,
        _("criou a tarefa “%(title)s”") % {"title": title},
        composition=composition,
        data={"task": task.pk},
    )
    if assignee is not None:
        _set_assignee(task, assignee, by=by)
        task.save(update_fields=["assignee", "updated_at"])
    return task


@transaction.atomic
def update_task(
    task: Task, *, by, title: str, description: str, assignee, due_date, priority: str, stage: str
) -> Task:
    """Altera os dados; o status muda por `set_task_status` e `move_task`."""
    task = _locked_task(task)
    require(by, Action.MANAGE_TASKS, task.composition)
    task.title, task.description, task.due_date = title, description, due_date
    task.priority, task.stage = priority, stage
    # Só valida o responsável quando ele muda: quem perdeu o acesso não pode impedir a
    # correção do título.
    if (assignee.pk if assignee else None) != task.assignee_id:
        _set_assignee(task, assignee, by=by)
    task.full_clean(exclude=["composition", "created_by", "assignee"])
    task.save()
    return task


@transaction.atomic
def assign_task(task: Task, assignee, *, by) -> Task:
    """Troca o responsável; `None` deixa a tarefa sem ninguém."""
    task = _locked_task(task)
    require(by, Action.MANAGE_TASKS, task.composition)
    if (assignee.pk if assignee else None) != task.assignee_id:
        _set_assignee(task, assignee, by=by)
        task.save(update_fields=["assignee", "updated_at"])
    return task


@transaction.atomic
def trash_task(task: Task, *, by) -> None:
    task = _locked_task(task)
    require(by, Action.MANAGE_TASKS, task.composition)
    task.soft_delete()
    _renumber(_column(task.composition_id, task.status, without=task))


@transaction.atomic
def restore_task(task: Task, *, by) -> None:
    """Volta ao fim da coluna em que estava."""
    composition = _lock(task.composition_id)
    require(by, Action.RESTORE, composition)
    column = _column(composition.pk, task.status, without=task)
    task.restore()
    _renumber([*column, task])


# --- Sugestões rápidas -----------------------------------------------------------------

# Chave (vai no formulário) → título e etapa relacionada.
QUICK_TASKS = {
    "vocals": (gettext_lazy("Gravar vocal principal"), Stage.RECORDING),
    "instrumental": (gettext_lazy("Finalizar instrumental"), Stage.RECORDING),
    "lyrics": (gettext_lazy("Revisar letra"), Stage.COMPOSITION),
    "mixing": (gettext_lazy("Realizar mixagem"), Stage.MIXING),
    "mastering": (gettext_lazy("Aprovar masterização"), Stage.MASTERING),
}


@transaction.atomic
def add_quick_task(composition: Composition, key: str, *, by) -> tuple[Task, bool]:
    """
    Cria uma das sugestões e devolve `(tarefa, criada)`.

    Se já existe uma tarefa aberta com o mesmo título, devolve a existente: dois cliques
    seguidos não duplicam. A trava vem antes da busca justamente por isso.
    """
    if key not in QUICK_TASKS:
        raise WorkflowError(_("Sugestão inválida."))
    composition = _lock(composition.pk)
    require(by, Action.MANAGE_TASKS, composition)
    # `str`: o título é traduzível "preguiçoso", que o driver do banco não aceita.
    title, stage = str(QUICK_TASKS[key][0]), QUICK_TASKS[key][1]
    existing = Task.objects.open().filter(composition=composition, title__iexact=title).first()
    if existing:
        return existing, False
    return create_task(composition, by=by, title=title, stage=stage), True
