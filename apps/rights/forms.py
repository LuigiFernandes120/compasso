"""Formulários da divisão, das receitas e dos pagamentos, e os filtros das listas."""

from decimal import Decimal

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.compositions.models import Composition
from apps.compositions.uploads import RECEIPT_ACCEPT, validate_receipt
from apps.core.forms import BootstrapFormMixin
from apps.streaming.models import Platform

from .models import (
    FULL,
    MIN_PERCENTAGE,
    SUGGESTED_ROLES,
    Currency,
    RevenueDistribution,
    RevenueEntry,
    RightsShare,
)
from .reports import ReportFilters
from .services import RevenueData, ShareData, allowed_participants

PREFIX = "shares"
MAX_SHARES = 50
OPTIONS_LIMIT = 20


class SplitForm(BootstrapFormMixin, forms.Form):
    effective_from = forms.DateField(
        label=_("Vale a partir de"),
        help_text=_("Receitas de períodos anteriores continuam com a divisão da época."),
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )


class ShareForm(BootstrapFormMixin, forms.Form):
    participant = forms.ModelChoiceField(
        label=_("Participante"),
        queryset=None,
        error_messages={"required": _("Escolha um participante.")},
    )
    role = forms.ChoiceField(label=_("Papel"))
    percentage = forms.DecimalField(
        label=_("Percentual"),
        min_value=MIN_PERCENTAGE,
        max_value=FULL,
        max_digits=5,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "0.01", "data-share-percentage": ""}),
    )

    def __init__(self, *args, user, composition, kind, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["participant"].queryset = allowed_participants(user, composition)
        suggested = SUGGESTED_ROLES[kind]
        others = [role for role in RightsShare.Role if role not in suggested]
        # Vazio por padrão: uma linha intocada não conta como preenchida e é ignorada.
        self.fields["role"].choices = [
            ("", _("Escolha…")),
            (_("Sugeridos"), [(role.value, role.label) for role in suggested]),
            (_("Outros"), [(role.value, role.label) for role in others]),
        ]

    def options(self):
        """Primeiras opções do select e a já escolhida; a busca HTMX troca a lista."""
        queryset = self.fields["participant"].queryset.order_by("name", "pk")
        found = list(queryset[:OPTIONS_LIMIT])
        chosen = str(self["participant"].value() or "")
        if chosen.isdigit() and all(str(item.pk) != chosen for item in found):
            found += list(queryset.filter(pk=chosen))
        for item in found:
            item.is_chosen = str(item.pk) == chosen
            # O e-mail só aparece para quem cadastrou o participante (DA-053).
            item.label = str(item) if item.created_by_id == self.user.pk else item.name
        return found


class BaseShareFormSet(forms.BaseFormSet):
    def initial_form_count(self):
        # Nenhuma linha é "original": as copiadas também podem ser removidas da tela.
        return 0

    def clean(self):
        if len(self.shares()) > MAX_SHARES:
            raise forms.ValidationError(
                _("Use no máximo %(max)d participações."), params={"max": MAX_SHARES}
            )

    def rows(self):
        """Linhas para a tela, sem as que a pessoa tinha removido antes de um erro."""
        if not self.is_bound:
            return self.forms
        return [form for form in self.forms if form.add_prefix("role") in self.data]

    def shares(self) -> list[ShareData]:
        # Uma linha removida deixa um buraco na numeração: vem vazia e é ignorada.
        return [
            ShareData(**form.cleaned_data)
            for form in self.forms
            if form.is_valid() and form.cleaned_data
        ]


# As linhas removidas continuam contando na numeração, então o teto dela é mais folgado.
MAX_ROWS = MAX_SHARES * 2
ShareFormSet = forms.formset_factory(
    ShareForm, formset=BaseShareFormSet, extra=0, max_num=MAX_ROWS, absolute_max=MAX_ROWS
)


def _date_field(label, **kwargs):
    widget = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    return forms.DateField(label=label, widget=widget, **kwargs)


def _money_field(label, **kwargs):
    return forms.DecimalField(
        label=label,
        min_value=0,
        max_digits=14,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "0.01"}),
        **kwargs,
    )


class RevenueForm(BootstrapFormMixin, forms.Form):
    """
    Só o formato dos campos. As regras entre eles (líquido, cotação, período) ficam em
    `services.calculate`, usado também pela prévia.
    """

    revenue_type = forms.ChoiceField(
        label=_("Tipo de receita"),
        choices=RevenueEntry.Type.choices,
        help_text=_("Define a divisão usada: a do fonograma ou a autoral."),
    )
    platform = forms.ModelChoiceField(
        label=_("Plataforma"),
        queryset=Platform.objects.all(),
        required=False,
        empty_label=_("Nenhuma"),
    )
    period_start = _date_field(_("Início do período"))
    period_end = _date_field(_("Fim do período"))
    gross = _money_field(_("Bruto"))
    distributor_fee = _money_field(_("Taxa da distribuidora"), required=False)
    taxes = _money_field(_("Impostos"), required=False)
    currency = forms.ChoiceField(label=_("Moeda"), choices=Currency.choices)
    exchange_rate = forms.DecimalField(
        label=_("Cotação do dólar em reais"),
        required=False,
        min_value=Decimal("0.0001"),
        max_digits=10,
        decimal_places=4,
        help_text=_("Obrigatória para receitas em dólar. Ex.: 5,20."),
        widget=forms.NumberInput(attrs={"step": "0.0001"}),
    )
    notes = forms.CharField(
        label=_("Notas"), required=False, widget=forms.Textarea(attrs={"rows": 2})
    )

    def __init__(self, *args, only_notes=False, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            # `disabled` ignora o que vier no envio e mantém o valor gravado.
            field.disabled = only_notes and name != "notes"

    def revenue_data(self) -> RevenueData:
        data = {name: self.cleaned_data[name] for name in RevenueData._fields}
        for name in ("distributor_fee", "taxes"):
            data[name] = data[name] or Decimal("0.00")
        if data["currency"] == Currency.BRL:
            # Sobra de quem trocou a moeda depois de digitar a cotação.
            data["exchange_rate"] = None
        return RevenueData(**data)


class PaymentForm(BootstrapFormMixin, forms.Form):
    paid_at = _date_field(_("Pago em"))
    receipt = forms.FileField(
        label=_("Comprovante (opcional)"),
        required=False,
        validators=[validate_receipt],
        widget=forms.FileInput(attrs={"accept": RECEIPT_ACCEPT}),
    )


class PeriodFilterForm(BootstrapFormMixin, forms.Form):
    """Filtros lidos da URL; nenhum é obrigatório."""

    de = _date_field(_("Período a partir de"), required=False)
    ate = _date_field(_("Até"), required=False)

    def clean(self):
        data = super().clean()
        if data.get("de") and data.get("ate") and data["de"] > data["ate"]:
            self.add_error("ate", _("A data final não pode vir antes da inicial."))
        return data


class EarningsFilterForm(PeriodFilterForm):
    musica = forms.ModelChoiceField(
        label=_("Composição"), queryset=None, required=False, empty_label=_("Todas")
    )
    situacao = forms.ChoiceField(
        label=_("Situação"),
        required=False,
        choices=[
            ("", _("Todas")),
            (RevenueDistribution.Status.PENDING, _("A receber")),
            (RevenueDistribution.Status.PAID, _("Recebido")),
        ],
    )

    def __init__(self, *args, distributions, **kwargs):
        super().__init__(*args, **kwargs)
        self.distributions = distributions
        self.fields["musica"].queryset = Composition.objects.filter(
            pk__in=distributions.order_by().values("entry__composition")
        ).order_by("title", "pk")

    def results(self):
        if not self.is_valid():
            return self.distributions.none()
        lookups = {
            "entry__period_start__gte": self.cleaned_data["de"],
            "entry__period_start__lte": self.cleaned_data["ate"],
            "entry__composition": self.cleaned_data["musica"],
            "status": self.cleaned_data["situacao"],
        }
        return self.distributions.filter(**{key: val for key, val in lookups.items() if val})


class ReportFilterForm(PeriodFilterForm):
    moeda = forms.ChoiceField(
        label=_("Moeda"), required=False, choices=[("", _("Todas")), *Currency.choices]
    )

    def to_filters(self, user) -> ReportFilters:
        data = self.cleaned_data
        return ReportFilters(user=user, start=data["de"], end=data["ate"], currency=data["moeda"])


def default_payment_form() -> PaymentForm:
    return PaymentForm(initial={"paid_at": timezone.localdate()})
