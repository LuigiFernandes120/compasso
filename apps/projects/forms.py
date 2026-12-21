"""Formulários de projetos e convites."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.compositions.models import Composition
from apps.core.forms import BootstrapFormMixin
from apps.core.images import ProcessedImageField

from .models import ActivityLog, Project
from .permissions import ROLE_LABELS
from .selectors import activity_actors, addable_compositions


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


class PersonChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, user):
        return user.profile.name


class ActivityFilterForm(BootstrapFormMixin, forms.Form):
    """Filtros da lista de atividades (querystring); valores inválidos são ignorados."""

    tipo = forms.ChoiceField(label=_("Tipo de evento"), required=False)
    pessoa = PersonChoiceField(
        label=_("Pessoa"), required=False, queryset=None, empty_label=_("Todas")
    )

    def __init__(self, *args, events, **kwargs):
        super().__init__(*args, **kwargs)
        # Só oferece o que existe na lista: um filtro sozinho nunca dá em nada.
        used = set(events.order_by().values_list("verb", flat=True).distinct())
        self.fields["tipo"].choices = [
            ("", _("Todos")),
            *(choice for choice in ActivityLog.Verb.choices if choice[0] in used),
        ]
        self.fields["pessoa"].queryset = activity_actors(events)
        self.events = events

    def filtered(self):
        self.is_valid()
        events = self.events
        if verb := self.cleaned_data.get("tipo"):
            events = events.filter(verb=verb)
        if actor := self.cleaned_data.get("pessoa"):
            events = events.filter(actor=actor)
        return events
