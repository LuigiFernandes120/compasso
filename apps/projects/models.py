"""
Colaboração e acesso (docs/permissoes.md, D-012, D-013 e D-019).

- `Project`: coleção opcional de composições que compartilha membros com todas elas.
- `Membership`: papel de uma pessoa em **uma** composição ou em **um** projeto.
- `Invitation`: convite por e-mail que vira `Membership` quando aceito.
- `Comment`: comentário numa composição, arquivo ou (fase 09) tarefa.
- `ActivityLog`: quem fez o quê; só `services.log_activity` grava.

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

from .permissions import ROLE_LABELS, Action, Role, action_q, project_action_q, project_visible_q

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


class Comment(TimeStampedModel):
    """
    Alvo genérico por (`target_type`, `target_id`), validado em `services.resolve_target`.

    Sem chave estrangeira, o banco não apaga comentários em cascata: quem faz isso, quando
    o alvo é excluído definitivamente, é o sinal em `signals.py`.
    """

    class TargetType(models.TextChoices):
        COMPOSITION = "composition", _("Composição")
        TASK = "task", _("Tarefa")
        ATTACHMENT = "attachment", _("Arquivo")

    target_type = models.CharField(_("tipo do alvo"), max_length=12, choices=TargetType.choices)
    target_id = models.PositiveBigIntegerField(_("id do alvo"))
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="comments",
        verbose_name=_("autor"),
    )
    # Texto simples; o HTML é gerado (e escapado) só ao exibir, em `comment_html`.
    body = models.TextField(_("texto"), max_length=2000)
    edited_at = models.DateTimeField(_("editado em"), null=True, blank=True)

    class Meta:
        verbose_name = _("comentário")
        verbose_name_plural = _("comentários")
        ordering = ["created_at", "pk"]
        indexes = [
            models.Index(
                fields=["target_type", "target_id", "created_at"], name="projects_comment_target"
            )
        ]

    def __str__(self):
        return f"{self.author} em {self.get_target_type_display()} {self.target_id}"


class ActivityLogQuerySet(models.QuerySet):
    def visible_to(self, user):
        """
        Eventos que `user` pode ler: ele precisa ver **todos** os alvos do evento.

        "Colocou a música X no projeto Y" cita os dois; quem só vê a música não deve
        descobrir o projeto por aqui, nem o contrário.
        """
        from apps.compositions.models import Composition

        rights = Composition.objects.filter(action_q(user, Action.VIEW_RIGHTS))
        finance = Project.objects.filter(project_action_q(user, Action.VIEW_FINANCE))
        return self.filter(
            # A divisão de direitos é só de editor para cima; a existência dela também.
            ~Q(verb__in=RIGHTS_VERBS) | Q(composition__in=rights),
            # Despesas de projeto: só quem vê o financeiro dele.
            ~Q(verb__in=EXPENSE_VERBS) | Q(project__in=finance),
            Q(composition__isnull=True) | Q(composition__in=Composition.objects.visible_to(user)),
            Q(project__isnull=True) | Q(project__in=Project.objects.visible_to(user)),
        )


class ActivityLog(models.Model):
    class Verb(models.TextChoices):
        CREATED = "created", _("Criação")
        UPDATED = "updated", _("Edição")
        DELETED = "deleted", _("Exclusão")
        RESTORED = "restored", _("Restauração")
        LYRICS_UPDATED = "lyrics_updated", _("Letra alterada")
        CREDIT_ADDED = "credit_added", _("Crédito adicionado")
        CREDIT_REMOVED = "credit_removed", _("Crédito removido")
        FILE_UPLOADED = "file_uploaded", _("Arquivo enviado")
        FILE_UPDATED = "file_updated", _("Nova versão de arquivo")
        FILE_DELETED = "file_deleted", _("Arquivo excluído")
        FILE_RESTORED = "file_restored", _("Arquivo restaurado")
        VERSION_CREATED = "version_created", _("Versão salva")
        VERSION_RESTORED = "version_restored", _("Versão restaurada")
        MEMBER_ADDED = "member_added", _("Entrada de membro")
        MEMBER_REMOVED = "member_removed", _("Saída de membro")
        ROLE_CHANGED = "role_changed", _("Papel alterado")
        OWNER_CHANGED = "owner_changed", _("Propriedade transferida")
        COMPOSITION_ADDED = "composition_added", _("Composição no projeto")
        COMPOSITION_REMOVED = "composition_removed", _("Composição fora do projeto")
        COMMENTED = "commented", _("Comentário")
        STAGE_CHANGED = "stage_changed", _("Mudança de etapa")
        TASK_CREATED = "task_created", _("Tarefa criada")
        TASK_ASSIGNED = "task_assigned", _("Tarefa atribuída")
        TASK_COMPLETED = "task_completed", _("Tarefa concluída")
        RIGHTS_CREATED = "rights_created", _("Divisão de direitos criada")
        RIGHTS_UPDATED = "rights_updated", _("Divisão de direitos alterada")
        RIGHTS_DELETED = "rights_deleted", _("Divisão de direitos excluída")
        RIGHTS_SUBMITTED = "rights_submitted", _("Divisão de direitos enviada")
        RIGHTS_WITHDRAWN = "rights_withdrawn", _("Envio da divisão retirado")
        RIGHTS_ACCEPTED = "rights_accepted", _("Participação aceita")
        RIGHTS_DECLINED = "rights_declined", _("Participação recusada")
        RIGHTS_ACTIVATED = "rights_activated", _("Divisão de direitos ativa")
        EXPENSE_ADDED = "expense_added", _("Despesa registrada")
        EXPENSE_UPDATED = "expense_updated", _("Despesa alterada")
        EXPENSE_TRASHED = "expense_trashed", _("Despesa excluída")
        EXPENSE_RESTORED = "expense_restored", _("Despesa restaurada")

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="activities",
        verbose_name=_("quem fez"),
    )
    verb = models.CharField(_("evento"), max_length=20, choices=Verb.choices)
    # Um evento pode citar os dois (uma composição que entrou num projeto).
    composition = models.ForeignKey(
        "compositions.Composition",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="activities",
        verbose_name=_("composição"),
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="activities",
        verbose_name=_("projeto"),
    )
    summary = models.CharField(_("resumo"), max_length=255)
    data = models.JSONField(_("detalhes"), default=dict, blank=True)
    created_at = models.DateTimeField(_("quando"), default=timezone.now)

    objects = ActivityLogQuerySet.as_manager()

    class Meta:
        verbose_name = _("atividade")
        verbose_name_plural = _("atividades")
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(composition__isnull=False) | Q(project__isnull=False),
                name="projects_activity_has_target",
            )
        ]
        indexes = [
            models.Index(fields=["composition", "-created_at"], name="projects_activity_comp"),
            models.Index(fields=["project", "-created_at"], name="projects_activity_proj"),
            # Página inicial: os últimos eventos de qualquer composição (docs/desempenho.md).
            models.Index(fields=["-created_at", "-id"], name="projects_activity_recent"),
        ]

    def __str__(self):
        return self.summary


# Eventos que só quem tem `VIEW_RIGHTS` na composição pode ler.
RIGHTS_VERBS = tuple(verb for verb in ActivityLog.Verb if verb.name.startswith("RIGHTS_"))
# Eventos que só quem vê o financeiro do projeto pode ler.
EXPENSE_VERBS = tuple(verb for verb in ActivityLog.Verb if verb.name.startswith("EXPENSE_"))
