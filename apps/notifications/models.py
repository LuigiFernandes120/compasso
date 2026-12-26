"""Avisos dentro do sistema (D-032). Só `services.py` grava aqui."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class NotificationQuerySet(models.QuerySet):
    def unread(self):
        return self.filter(read_at__isnull=True)

    def read(self):
        return self.filter(read_at__isnull=False)


class Notification(models.Model):
    class Kind(models.TextChoices):
        TASK_ASSIGNED = "task_assigned", _("Tarefa atribuída")
        TASK_DUE_SOON = "task_due_soon", _("Prazo próximo")
        TASK_OVERDUE = "task_overdue", _("Tarefa vencida")
        TASK_DONE = "task_done", _("Tarefa concluída")
        INVITATION = "invitation", _("Convite")
        COMMENT = "comment", _("Comentário")
        STAGE_CHANGED = "stage_changed", _("Mudança de etapa")
        MANAGER_INVITED = "manager_invited", _("Pedido de vínculo")
        MANAGER_ANSWERED = "manager_answered", _("Resposta ao vínculo")
        RIGHTS_REQUESTED = "rights_requested", _("Aceite de direitos")
        RIGHTS_ANSWERED = "rights_answered", _("Resposta sobre direitos")
        PAYMENT = "payment", _("Pagamento")
        MODERATION = "moderation", _("Moderação")

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="notifications",
        verbose_name=_("destinatário"),
    )
    # Quem causou o aviso. O título cita o nome da pessoa, que precisa sair se ela excluir a
    # conta (accounts.deletion).
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("causada por"),
    )
    kind = models.CharField(_("tipo"), max_length=20, choices=Kind.choices)
    title = models.CharField(_("título"), max_length=255)
    body = models.CharField(_("texto"), max_length=500, blank=True)
    # Caminho interno, sempre vindo de `reverse`. Vazio = não há aonde levar.
    url = models.CharField(_("endereço"), max_length=500, blank=True)
    read_at = models.DateTimeField(_("lida em"), null=True, blank=True)
    created_at = models.DateTimeField(_("criada em"), default=timezone.now)
    # Preenchida nos avisos que não podem se repetir (os de prazo).
    dedupe_key = models.CharField(_("chave de repetição"), max_length=100, blank=True)

    objects = NotificationQuerySet.as_manager()

    class Meta:
        verbose_name = _("notificação")
        verbose_name_plural = _("notificações")
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["recipient", "read_at", "created_at"], name="notifications_inbox")
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "dedupe_key"],
                condition=~Q(dedupe_key=""),
                name="notifications_unique_dedupe_key",
            )
        ]

    def __str__(self):
        # Sem o título, que é particular: o Admin mostra este texto (docs/permissoes.md §1).
        return f"{self.get_kind_display()} #{self.pk}"
