"""Formulário da divisão: a data e uma linha por participação."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.core.forms import BootstrapFormMixin

from .models import FULL, MIN_PERCENTAGE, SUGGESTED_ROLES, RightsShare
from .services import ShareData, allowed_participants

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
