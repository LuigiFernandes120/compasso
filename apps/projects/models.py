"""
Colaboração e acesso (docs/permissoes.md, D-012, D-013 e D-019).

- `Project`: coleção opcional de composições que compartilha membros com todas elas.
- `Membership`: papel de uma pessoa em **uma** composição ou em **um** projeto.
- `Invitation`: convite por e-mail que vira `Membership` quando aceito.

Quem pode o quê é decidido em `permissions.py`; as gravações ficam em `services.py`.
"""

import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.media import image_url
from apps.core.models import SoftDeleteModel, SoftDeleteQuerySet, TimeStampedModel

from .permissions import ROLE_LABELS, Role, project_visible_q

ROLE_CHOICES = [(role.value, label) for role, label in ROLE_LABELS.items()]
INVITATION_DAYS = 7


def upload_cover(instance, filename):
    # Nome aleatório: o original pode ter dados pessoais (mesma regra dos avatares).
    return f"projects/covers/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


def invitation_deadline():
    return timezone.now() + timedelta(days=INVITATION_DAYS)


class ProjectQuerySet(SoftDeleteQuerySet):
    def visible_to(self, user):
        """Projetos vivos em que o usuário tem algum papel (docs/permissoes.md §6)."""
        return self.alive().filter(project_visible_q(user))


class ProjectManager(models.Manager.from_queryset(ProjectQuerySet)):
    """Como o `AliveManager` do core (esconde a lixeira), mas com `visible_to`."""

    def get_queryset(self):
        return super().get_queryset().alive()


class Project(TimeStampedModel, SoftDeleteModel):
    name = models.CharField(_("nome"), max_length=150)
    description = models.TextField(_("descrição"), blank=True)
    cover = models.ImageField(_("capa"), upload_to=upload_cover, blank=True)

    # `objects` declarado primeiro: continua sendo o manager padrão (sem a lixeira).
    objects = ProjectManager()
    all_objects = ProjectQuerySet.as_manager()

    class Meta:
        verbose_name = _("projeto")
        verbose_name_plural = _("projetos")
        ordering = ["-updated_at", "-pk"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("projects:detail", kwargs={"pk": self.pk})

    @property
    def cover_url(self) -> str:
        return image_url("project", self.pk, self.cover) if self.cover else ""


# Um alvo, e só um: composição **ou** projeto. Vale para memberships e convites.
SINGLE_TARGET = Q(composition__isnull=False, project__isnull=True) | Q(
    composition__isnull=True, project__isnull=False
)


class TargetedModel(TimeStampedModel):
    """Base do que se liga a uma composição ou a um projeto."""

    composition = models.ForeignKey(
        "compositions.Composition",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="%(class)ss",
        verbose_name=_("composição"),
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="%(class)ss",
        verbose_name=_("projeto"),
    )
    role = models.CharField(_("papel"), max_length=10, choices=ROLE_CHOICES)

    class Meta:
        abstract = True

    @property
    def target(self):
        return self.project if self.project_id else self.composition


class Membership(TargetedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="memberships",
        verbose_name=_("usuário"),
    )

    class Meta:
        verbose_name = _("membro")
        verbose_name_plural = _("membros")
        ordering = ["created_at", "pk"]
        constraints = [
            models.CheckConstraint(condition=SINGLE_TARGET, name="projects_member_single_target"),
            # Nulos nunca são iguais entre si no PostgreSQL: cada restrição só age sobre
            # as linhas do seu tipo de alvo.
            models.UniqueConstraint(
                fields=["composition", "user"], name="projects_member_unique_composition_user"
            ),
            models.UniqueConstraint(
                fields=["project", "user"], name="projects_member_unique_project_user"
            ),
            # "No máximo um owner" fica no banco; "pelo menos um", nos serviços (a criação
            # e a transferência gravam o owner na mesma transação).
            models.UniqueConstraint(
                fields=["composition"],
                condition=Q(role=Role.OWNER.value),
                name="projects_member_single_composition_owner",
            ),
            models.UniqueConstraint(
                fields=["project"],
                condition=Q(role=Role.OWNER.value),
                name="projects_member_single_project_owner",
            ),
        ]

    def __str__(self):
        return f"{self.user} @ {self.target} ({self.get_role_display()})"

    @property
    def is_owner(self) -> bool:
        return self.role == Role.OWNER


class Invitation(TargetedModel):
    """
    Convite por e-mail. O token do link é a prova de que a pessoa recebeu a mensagem:
    ele não aparece em nenhuma tela nem no Admin.
    """

    class Status(models.TextChoices):
        PENDING = "pending", _("Pendente")
        ACCEPTED = "accepted", _("Aceito")
        DECLINED = "declined", _("Recusado")
        EXPIRED = "expired", _("Expirado")
        CANCELLED = "cancelled", _("Cancelado")

    # Sempre em minúsculas (services.invite).
    email = models.EmailField(_("e-mail"))
    token = models.UUIDField(_("token"), default=uuid.uuid4, unique=True, editable=False)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_invitations",
        verbose_name=_("convidado por"),
    )
    status = models.CharField(
        _("situação"), max_length=10, choices=Status.choices, default=Status.PENDING
    )
    expires_at = models.DateTimeField(_("válido até"), default=invitation_deadline)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="accepted_invitations",
        verbose_name=_("aceito por"),
    )

    class Meta:
        verbose_name = _("convite")
        verbose_name_plural = _("convites")
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(condition=SINGLE_TARGET, name="projects_invite_single_target"),
            models.CheckConstraint(
                condition=~Q(role=Role.OWNER.value), name="projects_invite_never_owner"
            ),
            models.UniqueConstraint(
                "composition",
                Lower("email"),
                condition=Q(status="pending"),
                name="projects_invite_single_pending_composition",
            ),
            models.UniqueConstraint(
                "project",
                Lower("email"),
                condition=Q(status="pending"),
                name="projects_invite_single_pending_project",
            ),
        ]

    def __str__(self):
        return f"{self.email} → {self.target} ({self.get_status_display()})"

    @property
    def is_open(self) -> bool:
        return self.status == self.Status.PENDING and self.expires_at > timezone.now()

    def is_for(self, user) -> bool:
        """Aceitar exige a conta com o e-mail convidado, sem diferenciar maiúsculas (D-013)."""
        return user.is_authenticated and user.email.lower() == self.email.lower()

    def get_absolute_url(self):
        return reverse("projects:invitation", kwargs={"token": self.token})
