"""
Direitos de uma composição: divisões (D-050, D-051), receitas e pagamentos (D-052 a D-054).

São duas divisões independentes, autoral e fonograma, cada uma somando 100%. Uma divisão
vale a partir de `effective_from` até a próxima ativa do mesmo tipo começar; mudar a
divisão é criar outra, e a antiga fica no histórico.

A receita guarda uma cópia da divisão usada (`RevenueDistribution`): mudar a divisão depois
não altera o que já foi repartido.
"""

import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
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


def upload_receipt(instance, filename):
    # Nome aleatório no disco; o original fica em `receipt_name`.
    return f"rights/receipts/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Currency(models.TextChoices):
    BRL = "BRL", _("Real (R$)")
    USD = "USD", _("Dólar (US$)")


class RevenueEntry(TimeStampedModel):
    """Receita de uma música num período. Valores e divisão só mudam pelos serviços."""

    class Type(models.TextChoices):
        MASTER = "master", _("Fonograma")
        PUBLISHING = "publishing", _("Autoral")

    composition = models.ForeignKey(
        "compositions.Composition",
        on_delete=models.CASCADE,
        related_name="revenues",
        verbose_name=_("composição"),
    )
    revenue_type = models.CharField(_("tipo"), max_length=10, choices=Type.choices)
    platform = models.ForeignKey(
        "streaming.Platform",
        on_delete=models.PROTECT,
        related_name="revenues",
        verbose_name=_("plataforma"),
        null=True,
        blank=True,
    )
    period_start = models.DateField(_("início do período"))
    period_end = models.DateField(_("fim do período"))
    gross = models.DecimalField(_("bruto"), max_digits=14, decimal_places=2)
    distributor_fee = models.DecimalField(
        _("taxa da distribuidora"), max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    taxes = models.DecimalField(
        _("impostos"), max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    net = models.DecimalField(_("líquido"), max_digits=14, decimal_places=2)
    currency = models.CharField(
        _("moeda"), max_length=3, choices=Currency.choices, default=Currency.BRL
    )
    exchange_rate = models.DecimalField(
        _("cotação (R$ por US$ 1)"), max_digits=10, decimal_places=4, null=True, blank=True
    )
    notes = models.TextField(_("notas"), blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("lançada por"),
    )

    class Meta:
        verbose_name = _("receita")
        verbose_name_plural = _("receitas")
        ordering = ["-period_start", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(gross__gte=0, distributor_fee__gte=0, taxes__gte=0, net__gte=0),
                name="rights_revenue_not_negative",
            ),
            models.CheckConstraint(
                condition=Q(net=F("gross") - F("distributor_fee") - F("taxes")),
                name="rights_revenue_net",
            ),
            models.CheckConstraint(
                condition=Q(currency="BRL", exchange_rate__isnull=True)
                # `isnull` explícito: num CHECK, NULL > 0 é "desconhecido" e passaria.
                | Q(currency="USD", exchange_rate__isnull=False, exchange_rate__gt=0),
                name="rights_revenue_exchange_rate",
            ),
            models.CheckConstraint(
                condition=Q(period_end__gte=F("period_start")), name="rights_revenue_period"
            ),
        ]

    def __str__(self):
        return f"{self.composition} · {self.period_start:%m/%Y}"


class RevenueDistribution(TimeStampedModel):
    """Parte de um titular numa receita, com o pagamento dela."""

    class Status(models.TextChoices):
        PENDING = "pending", _("A pagar")
        PAID = "paid", _("Pago")

    entry = models.ForeignKey(
        RevenueEntry,
        on_delete=models.CASCADE,
        related_name="distributions",
        verbose_name=_("receita"),
    )
    participant = models.ForeignKey(
        "profiles.Participant",
        on_delete=models.PROTECT,
        related_name="distributions",
        verbose_name=_("participante"),
    )
    # Cópia da divisão usada; soma dos papéis, se a pessoa tiver mais de um.
    percentage = models.DecimalField(_("percentual"), max_digits=5, decimal_places=2)
    amount = models.DecimalField(_("valor"), max_digits=14, decimal_places=2)
    amount_brl = models.DecimalField(_("valor em reais"), max_digits=14, decimal_places=2)
    status = models.CharField(
        _("situação"), max_length=10, choices=Status.choices, default=Status.PENDING
    )
    paid_at = models.DateField(_("pago em"), null=True, blank=True)
    receipt = models.FileField(_("comprovante"), upload_to=upload_receipt, blank=True)
    receipt_name = models.CharField(_("nome do comprovante"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("parte da receita")
        verbose_name_plural = _("partes da receita")
        ordering = ["-percentage", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["entry", "participant"], name="rights_distribution_unique_participant"
            ),
            models.CheckConstraint(
                condition=Q(amount__gte=0, amount_brl__gte=0),
                name="rights_distribution_not_negative",
            ),
            models.CheckConstraint(
                condition=Q(status="paid", paid_at__isnull=False)
                | Q(status="pending", paid_at__isnull=True),
                name="rights_distribution_paid_at",
            ),
        ]

    def __str__(self):
        return f"{self.participant.name}: {self.amount} {self.entry.currency}"

    @property
    def is_paid(self) -> bool:
        return self.status == self.Status.PAID
