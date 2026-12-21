"""Formulário de tarefa e filtros das listas."""

from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.forms import BootstrapFormMixin
from apps.projects.forms import PersonChoiceField
from apps.projects.permissions import Action, members_who_can

from .models import Task
from .stages import Stage


class TaskForm(BootstrapFormMixin, forms.ModelForm):
    assignee = PersonChoiceField(
        label=_("Responsável"),
        required=False,
        queryset=None,
        empty_label=_("Ninguém"),
        help_text=_("Membros com papel de comentarista ou superior."),
    )

    class Meta:
        model = Task
        fields = ("title", "description", "assignee", "due_date", "priority", "stage")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            # O <input type="date"> só aceita valores no formato ISO.
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, composition, **kwargs):
        super().__init__(*args, **kwargs)
        allowed = Q(pk__in=members_who_can(Action.UPDATE_OWN_TASK, composition).values("pk"))
        # O responsável atual continua na lista mesmo que tenha perdido o acesso; senão,
        # salvar qualquer outro campo o removeria em silêncio.
        if self.instance.assignee_id:
            allowed |= Q(pk=self.instance.assignee_id)
        self.fields["assignee"].queryset = (
            get_user_model()
            .objects.filter(allowed)
            .select_related("profile")
            .order_by("full_name", "pk")
        )


class TaskFilterForm(BootstrapFormMixin, forms.Form):
    """Filtros da querystring; valores inválidos são ignorados, como nas demais listas."""

    status = forms.ChoiceField(
        label=_("Status"), required=False, choices=[("", _("Todos")), *Task.Status.choices]
    )
    responsavel = PersonChoiceField(
        label=_("Responsável"), required=False, queryset=None, empty_label=_("Todos")
    )
    prioridade = forms.ChoiceField(
        label=_("Prioridade"), required=False, choices=[("", _("Todas")), *Task.Priority.choices]
    )
    etapa = forms.ChoiceField(
        label=_("Etapa"), required=False, choices=[("", _("Todas")), *Stage.choices]
    )
    vencidas = forms.BooleanField(label=_("Só vencidas"), required=False)

    def __init__(self, *args, tasks, by_person: bool, **kwargs):
        super().__init__(*args, **kwargs)
        self.tasks = tasks
        if by_person:
            self.fields["responsavel"].queryset = (
                get_user_model()
                .objects.filter(pk__in=tasks.order_by().values("assignee"))
                .select_related("profile")
                .order_by("full_name", "pk")
            )
        else:
            del self.fields["responsavel"]

    def filtered(self):
        self.is_valid()
        data, tasks = self.cleaned_data, self.tasks
        for name, field in (
            ("status", "status"),
            ("responsavel", "assignee"),
            ("prioridade", "priority"),
            ("etapa", "stage"),
        ):
            if data.get(name):
                tasks = tasks.filter(**{field: data[name]})
        if data.get("vencidas"):
            tasks = tasks.open().filter(due_date__lt=timezone.localdate())
        return tasks

    @property
    def has_filters(self) -> bool:
        return any(self.cleaned_data.values())
