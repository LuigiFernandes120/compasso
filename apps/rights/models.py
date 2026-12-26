"""
Divisão de direitos de uma composição (D-050, D-051).

São duas divisões independentes, autoral e fonograma, cada uma somando 100%. Uma divisão
vale a partir de `effective_from` até a próxima ativa do mesmo tipo começar; mudar a
divisão é criar outra, e a antiga fica no histórico.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel

MIN_PERCENTAGE = Decimal("0.01")
FULL = Decimal("100.00")


class RightsSplit(TimeStampedModel):
    class Kind(models.TextChoices):
        AUTHORSHIP = "authorship", _("Autoral")
        MASTER = "master", _("Fonograma")

    class Status(models.TextChoices):
        DRAFT = "draft", _("Rascunho")
        PENDING = "pending_acceptance", _("Aguardando aceite")
        ACTIVE = "active", _("Ativa")
        SUPERSEDED = "superseded", _("Substituída")

    composition = models.ForeignKey(
        "compositions.Composition",
        on_delete=models.CASCADE,
        related_name="rights_splits",
        verbose_name=_("composição"),
    )
    kind = models.CharField(_("tipo"), max_length=10, choices=Kind.choices)
    effective_from = models.DateField(_("vale a partir de"))
    # Só muda pelos serviços; fora do rascunho, a divisão é imutável.
    status = models.CharField(
        _("situação"), max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("criada por"),
    )

    class Meta:
        verbose_name = _("divisão de direitos")
        verbose_name_plural = _("divisões de direitos")
        ordering = ["-created_at", "-pk"]
        constraints = [
            # Duas restrições, e não uma para os dois estados: a divisão ativa continua
            # valendo enquanto a substituta, com a mesma data, espera os aceites.
            models.UniqueConstraint(
                fields=["composition", "kind", "effective_from"],
                condition=Q(status="active"),
                name="rights_split_single_active",
            ),
            models.UniqueConstraint(
                fields=["composition", "kind", "effective_from"],
                condition=Q(status="pending_acceptance"),
                name="rights_split_single_pending",
            ),
        ]

    def __str__(self):
        return f"{self.composition} · {self.get_kind_display()} ({self.effective_from})"

    @property
    def is_draft(self) -> bool:
        return self.status == self.Status.DRAFT

    @property
    def total(self) -> Decimal:
        # Em Python para aproveitar o prefetch da lista de divisões.
        return sum((share.percentage for share in self.shares.all()), Decimal("0.00"))


class RightsShare(TimeStampedModel):
    class Role(models.TextChoices):
        LYRICIST = "lyricist", _("Letrista")
        MELODIST = "melodist", _("Melodista")
        ARRANGER = "arranger", _("Arranjador(a)")
        PERFORMER = "performer", _("Intérprete")
        PRODUCER = "producer", _("Produtor(a)")
        LABEL = "label", _("Selo")
        OTHER = "other", _("Outro")

    class Acceptance(models.TextChoices):
        PENDING = "pending", _("Aguardando")
        ACCEPTED = "accepted", _("Aceita")
        DECLINED = "declined", _("Recusada")
        NOT_APPLICABLE = "not_applicable", _("Sem conta")

    split = models.ForeignKey(
        RightsSplit, on_delete=models.CASCADE, related_name="shares", verbose_name=_("divisão")
    )
    # PROTECT: apagar um participante não pode sumir com a parte dele.
    participant = models.ForeignKey(
        "profiles.Participant",
        on_delete=models.PROTECT,
        related_name="rights_shares",
        verbose_name=_("participante"),
    )
    role = models.CharField(_("papel"), max_length=10, choices=Role.choices)
    percentage = models.DecimalField(
        _("percentual"),
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(MIN_PERCENTAGE), MaxValueValidator(FULL)],
    )
    # Num rascunho só tem sentido com `responded_at`: é a resposta do envio anterior.
    acceptance = models.CharField(
        _("aceite"), max_length=15, choices=Acceptance.choices, default=Acceptance.PENDING
    )
    responded_at = models.DateTimeField(_("respondida em"), null=True, blank=True)

    class Meta:
        verbose_name = _("participação")
        verbose_name_plural = _("participações")
        ordering = ["-percentage", "pk"]
        constraints = [
            # A mesma pessoa pode ter dois papéis, cada um com sua parte.
            models.UniqueConstraint(
                fields=["split", "participant", "role"], name="rights_share_unique_role"
            ),
            models.CheckConstraint(
                condition=Q(percentage__gte=MIN_PERCENTAGE, percentage__lte=FULL),
                name="rights_share_percentage_range",
            ),
        ]

    def __str__(self):
        return f"{self.participant.name}: {self.percentage}%"


# Papéis sugeridos por tipo; os demais continuam permitidos.
SUGGESTED_ROLES = {
    RightsSplit.Kind.AUTHORSHIP: (
        RightsShare.Role.LYRICIST,
        RightsShare.Role.MELODIST,
        RightsShare.Role.ARRANGER,
    ),
    RightsSplit.Kind.MASTER: (
        RightsShare.Role.PERFORMER,
        RightsShare.Role.PRODUCER,
        RightsShare.Role.LABEL,
        RightsShare.Role.OTHER,
    ),
}
