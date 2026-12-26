"""Formulários de despesa e orçamento, e os filtros das telas."""

from django import forms
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.compositions.models import Composition
from apps.compositions.uploads import RECEIPT_ACCEPT, validate_receipt
from apps.core.forms import BootstrapFormMixin
from apps.profiles.models import Participant
from apps.profiles.permissions import participants_for
from apps.projects.models import Project
from apps.projects.permissions import Action, project_action_q
from apps.rights.forms import PeriodFilterForm

from .models import Expense, ExpenseCategory
from .permissions import releases_to_edit
from .reports import Period
from .scopes import PERSONAL, choices
from .services import ExpenseData


class ExpenseForm(BootstrapFormMixin, forms.ModelForm):
    """As opções são só o que a pessoa pode usar; as regras entre campos ficam no serviço."""

    receipt = forms.FileField(
        label=_("Comprovante"),
        required=False,
        validators=[validate_receipt],
        help_text=_("Opcional: PDF, PNG ou JPG de até 10 MB."),
        widget=forms.FileInput(attrs={"accept": RECEIPT_ACCEPT}),
    )
    remove_receipt = forms.BooleanField(label=_("Remover o comprovante atual"), required=False)

    class Meta:
        model = Expense
        fields = (*ExpenseData._fields, "receipt")
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "amount": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.has_receipt = bool(self.instance.receipt)
        if not self.instance.pk:
            self.fields["date"].initial = timezone.localdate()
        if not self.has_receipt:
            del self.fields["remove_receipt"]
        # O que já está gravado continua na lista, mesmo cadastrado por outra pessoa.
        kept = self.instance
        self.fields["release"].queryset = releases_to_edit(user).order_by("title", "pk")
        self.fields["project"].queryset = Project.objects.filter(
            project_action_q(user, Action.EDIT_FINANCE)
        ).order_by("name", "pk")
        self.fields["composition"].queryset = (
            Composition.objects.visible_to(user)
            | Composition.objects.filter(pk=kept.composition_id)
        ).order_by("title", "pk")
        self.fields["paid_to"].queryset = Participant.objects.filter(
            Q(pk__in=participants_for(user).values("pk")) | Q(pk=kept.paid_to_id)
        ).order_by("name", "pk")
        # O e-mail só aparece para quem cadastrou o participante (DA-053).
        self.fields["paid_to"].label_from_instance = lambda person: person.name
        self.fields["composition"].help_text = _("Opcional.")
        self.fields["scope"].choices = Expense.Scope.choices
        self.fields["category"].choices = [("", _("Escolha…")), *ExpenseCategory.choices]

    def clean(self):
        data = super().clean()
        # Um alvo escolhido antes de trocar o escopo fica escondido na tela: não vale.
        for name in ("release", "project"):
            if data.get("scope") != name:
                data[name] = None
        return data

    def expense_data(self) -> ExpenseData:
        return ExpenseData(**{name: self.cleaned_data[name] for name in ExpenseData._fields})


class ExpenseFilterForm(PeriodFilterForm):
    q = forms.CharField(label=_("Descrição"), required=False, max_length=100)
    categoria = forms.ChoiceField(
        label=_("Categoria"),
        required=False,
        choices=[("", _("Todas")), *ExpenseCategory.choices],
    )
    tipo = forms.ChoiceField(
        label=_("Escopo"), required=False, choices=[("", _("Todos")), *Expense.Scope.choices]
    )

    def filters(self) -> dict:
        data = self.cleaned_data
        return {
            "q": data["q"],
            "category": data["categoria"],
            "scope": data["tipo"],
            "period": Period(data["de"], data["ate"]),
        }


class OverviewForm(PeriodFilterForm):
    escopo = forms.ChoiceField(label=_("Escopo"))
    field_order = ("escopo", "de", "ate")

    def __init__(self, data, *args, user, **kwargs):
        # Padrão nos dados, e não em `initial`: o formulário vem sempre da URL.
        data = data.copy()
        data.setdefault("escopo", PERSONAL)
        super().__init__(data, *args, **kwargs)
        self.fields["escopo"].choices = choices(user)

    def period(self) -> Period:
        return Period(self.cleaned_data["de"], self.cleaned_data["ate"])


class BudgetForm(BootstrapFormMixin, forms.Form):
    """Um valor previsto por categoria; em branco = sem previsão."""

    def __init__(self, *args, planned, **kwargs):
        super().__init__(*args, **kwargs)
        for value, label in ExpenseCategory.choices:
            self.fields[value] = forms.DecimalField(
                label=label,
                required=False,
                min_value=0,
                max_digits=14,
                decimal_places=2,
                initial=planned.get(value),
                widget=forms.NumberInput(attrs={"step": "0.01"}),
            )
        self._add_bootstrap()

    def _add_bootstrap(self):
        # Os campos nascem depois do `__init__` do mixin.
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control form-control-sm text-end"
