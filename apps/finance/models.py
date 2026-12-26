"""Despesas e orçamento (D-055). As receitas ficam em `apps.rights`."""

import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.core.models import SoftDeleteModel, TimeStampedModel

CENT = Decimal("0.01")


def upload_receipt(instance, filename):
    # Nome aleatório no disco; o original fica em `receipt_name`.
    return f"finance/receipts/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class ExpenseCategory(models.TextChoices):
    STUDIO = "studio", _("Estúdio")
    PRODUCER = "producer", _("Produtor(a)")
    MARKETING = "marketing", _("Divulgação")
    VIDEO = "video", _("Videoclipe")
    EQUIPMENT = "equipment", _("Equipamento")
    OTHER = "other", _("Outros")


class Expense(TimeStampedModel, SoftDeleteModel):
    class Scope(models.TextChoices):
        PERSONAL = "personal", _("Pessoal")
        RELEASE = "release", _("Lançamento")
        PROJECT = "project", _("Projeto")

    # Quem registrou; numa despesa pessoal, é também a única pessoa que a altera.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="expenses",
        verbose_name=_("registrada por"),
    )
    scope = models.CharField(_("escopo"), max_length=10, choices=Scope.choices)
    # Apagar de vez o lançamento ou o projeto leva as despesas: ninguém mais as veria.
    release = models.ForeignKey(
        "releases.Release",
        on_delete=models.CASCADE,
        related_name="expenses",
        verbose_name=_("lançamento"),
        null=True,
        blank=True,
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="expenses",
        verbose_name=_("projeto"),
        null=True,
        blank=True,
    )
    # Só uma referência: o gasto continua existindo sem a música.
    composition = models.ForeignKey(
        "compositions.Composition",
        on_delete=models.SET_NULL,
        related_name="expenses",
        verbose_name=_("música"),
        null=True,
        blank=True,
    )
    category = models.CharField(_("categoria"), max_length=10, choices=ExpenseCategory.choices)
    description = models.CharField(_("descrição"), max_length=200)
    amount = models.DecimalField(
        _("valor"), max_digits=14, decimal_places=2, validators=[MinValueValidator(CENT)]
    )
    date = models.DateField(_("data"))
    paid_to = models.ForeignKey(
        "profiles.Participant",
        on_delete=models.PROTECT,
        related_name="expenses",
        verbose_name=_("pago a"),
        null=True,
        blank=True,
    )
    receipt = models.FileField(_("comprovante"), upload_to=upload_receipt, blank=True)
    receipt_name = models.CharField(_("nome do comprovante"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("despesa")
        verbose_name_plural = _("despesas")
        ordering = ["-date", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(scope="personal", release__isnull=True, project__isnull=True)
                | Q(scope="release", release__isnull=False, project__isnull=True)
                | Q(scope="project", release__isnull=True, project__isnull=False),
                name="finance_expense_scope",
                violation_error_message=_("O escopo não combina com o lançamento ou o projeto."),
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="finance_expense_amount"),
        ]

    def __str__(self):
        return self.description

    def clean(self):
        super().clean()
        targets = {self.Scope.RELEASE: self.release_id, self.Scope.PROJECT: self.project_id}
        if self.scope in targets and not targets[self.scope]:
            label = self.Scope(self.scope).label.lower()
            raise ValidationError({self.scope: _("Escolha o %(scope)s.") % {"scope": label}})
        if any(target for scope, target in targets.items() if scope != self.scope):
            raise ValidationError(_("O escopo não combina com o lançamento ou o projeto."))

    @property
    def target(self):
        """Lançamento ou projeto da despesa; `None` se for pessoal."""
        return self.release or self.project


class Budget(TimeStampedModel):
    """Valor previsto de uma categoria num lançamento. Sem registro = sem previsão."""

    release = models.ForeignKey(
        "releases.Release",
        on_delete=models.CASCADE,
        related_name="budgets",
        verbose_name=_("lançamento"),
    )
    category = models.CharField(_("categoria"), max_length=10, choices=ExpenseCategory.choices)
    planned_amount = models.DecimalField(
        _("previsto"), max_digits=14, decimal_places=2, validators=[MinValueValidator(0)]
    )

    class Meta:
        verbose_name = _("orçamento")
        verbose_name_plural = _("orçamentos")
        constraints = [
            models.UniqueConstraint(
                fields=["release", "category"], name="finance_budget_unique_category"
            ),
            models.CheckConstraint(
                condition=Q(planned_amount__gte=0), name="finance_budget_not_negative"
            ),
        ]

    def __str__(self):
        return f"{self.release} · {self.get_category_display()}"
