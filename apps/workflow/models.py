"""
Fluxo de produção: histórico de etapas e tarefas (D-030, D-031).

A etapa atual fica em `Composition.current_stage`; aqui fica como se chegou a ela.
Nada deve gravar estes modelos fora de `services.py`.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.compositions.models import Composition
from apps.core.models import (
    AliveManager,
    SoftDeleteModel,
    SoftDeleteQuerySet,
    TimeStampedModel,
)

from .stages import Stage


class StageChange(models.Model):
    """Uma entrada numa etapa. A primeira de cada composição tem `from_stage` vazio."""

    composition = models.ForeignKey(
        Composition,
        on_delete=models.CASCADE,
        related_name="stage_changes",
        verbose_name=_("composição"),
    )
    from_stage = models.CharField(_("de"), max_length=20, choices=Stage.choices, blank=True)
    to_stage = models.CharField(_("para"), max_length=20, choices=Stage.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="stage_changes",
        verbose_name=_("quem mudou"),
    )
    # `default`, e não `auto_now_add`: a migration de dados grava datas do passado.
    changed_at = models.DateTimeField(_("quando"), default=timezone.now)
    note = models.CharField(_("nota"), max_length=500, blank=True)

    class Meta:
        verbose_name = _("mudança de etapa")
        verbose_name_plural = _("mudanças de etapa")
        ordering = ["changed_at", "pk"]
        indexes = [
            models.Index(fields=["composition", "changed_at"], name="workflow_stage_history")
        ]

    def __str__(self):
        return f"{self.composition}: {self.get_to_stage_display()}"


class TaskQuerySet(SoftDeleteQuerySet):
    def visible_to(self, user):
        """Tarefas vivas das composições que o usuário vê."""
        return self.alive().filter(composition__in=Composition.objects.visible_to(user))

    def open(self):
        return self.exclude(status=Task.Status.DONE)


class TaskManager(AliveManager.from_queryset(TaskQuerySet)):
    """Esconde a lixeira e oferece `visible_to` e `open`."""


class Task(TimeStampedModel, SoftDeleteModel):
    class Status(models.TextChoices):
        TODO = "todo", _("A fazer")
        DOING = "doing", _("Em andamento")
        DONE = "done", _("Concluída")

    class Priority(models.TextChoices):
        LOW = "low", _("Baixa")
        MEDIUM = "medium", _("Média")
        HIGH = "high", _("Alta")

    composition = models.ForeignKey(
        Composition,
        on_delete=models.CASCADE,
        related_name="tasks",
        verbose_name=_("composição"),
    )
    title = models.CharField(_("título"), max_length=200)
    description = models.TextField(_("descrição"), max_length=5000, blank=True)
    # Quem perde o acesso à composição continua como responsável até alguém trocar.
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assigned_tasks",
        verbose_name=_("responsável"),
    )
    due_date = models.DateField(_("prazo"), null=True, blank=True)
    priority = models.CharField(
        _("prioridade"), max_length=10, choices=Priority.choices, default=Priority.MEDIUM
    )
    status = models.CharField(
        _("status"), max_length=10, choices=Status.choices, default=Status.TODO
    )
    stage = models.CharField(
        _("etapa relacionada"), max_length=20, choices=Stage.choices, blank=True
    )
    # Ordem na coluna do Kanban: 1, 2, 3... por composição e status.
    position = models.PositiveIntegerField(_("posição"))
    completed_at = models.DateTimeField(_("concluída em"), null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_tasks",
        verbose_name=_("criada por"),
    )

    objects = TaskManager()
    all_objects = TaskQuerySet.as_manager()

    class Meta:
        verbose_name = _("tarefa")
        verbose_name_plural = _("tarefas")
        ordering = ["position", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status="done", completed_at__isnull=False)
                | (~Q(status="done") & Q(completed_at__isnull=True)),
                name="workflow_task_completed_at_iff_done",
            )
        ]
        indexes = [
            models.Index(fields=["composition", "status", "position"], name="workflow_task_column"),
            models.Index(fields=["assignee", "due_date"], name="workflow_task_assignee"),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        """A aba de tarefas da composição, com esta já aberta."""
        tab = reverse("compositions:tab", args=[self.composition_id, "tarefas"])
        return f"{tab}?tarefa={self.pk}"

    @property
    def is_done(self) -> bool:
        return self.status == self.Status.DONE

    @property
    def is_overdue(self) -> bool:
        return bool(self.due_date) and not self.is_done and self.due_date < timezone.localdate()

    @property
    def is_due_today(self) -> bool:
        return not self.is_done and self.due_date == timezone.localdate()
