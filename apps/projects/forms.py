"""Formulários de projetos e convites."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.compositions.models import Composition
from apps.core.forms import BootstrapFormMixin
from apps.core.images import ProcessedImageField

from .models import Project
from .permissions import ROLE_LABELS
from .selectors import addable_compositions


class ProjectForm(forms.ModelForm):
    cover = ProcessedImageField(label=_("Capa"), required=False)

    class Meta:
        model = Project
        fields = ("name", "description", "cover")
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}


class InviteForm(BootstrapFormMixin, forms.Form):
    email = forms.EmailField(label=_("E-mail"))
    role = forms.ChoiceField(label=_("Papel"))

    def __init__(self, *args, roles, **kwargs):
        super().__init__(*args, **kwargs)
        # Só os papéis que a pessoa pode conceder; o serviço confere de novo.
        self.fields["role"].choices = [(role.value, ROLE_LABELS[role]) for role in roles]


class AddCompositionForm(BootstrapFormMixin, forms.Form):
    composition = forms.ModelChoiceField(
        label=_("Composição"),
        queryset=Composition.objects.none(),
        empty_label=_("Escolha uma composição"),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["composition"].queryset = addable_compositions(user)
