"""Formulários das métricas: grade de um período, filtros do histórico e importação."""

from datetime import timedelta

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.forms import BootstrapFormMixin

from .importing.mapping import FIELDS
from .importing.readers import EXTENSIONS, ReadError, read_table
from .models import MAX_VALUE, Platform
from .periods import Granularity, normalize

MONTH_FORMAT = "%Y-%m"


class MonthField(forms.DateField):
    """`<input type="month">`: o navegador manda "2026-03", que vira o dia 1."""

    input_formats = [MONTH_FORMAT]
    widget = forms.DateInput(attrs={"type": "month"}, format=MONTH_FORMAT)


def last_month():
    """Padrão da grade: o último mês fechado, o que as plataformas já consolidaram."""
    return (timezone.localdate().replace(day=1) - timedelta(days=1)).replace(day=1)


class MetricGridForm(BootstrapFormMixin, forms.Form):
    """Plataforma + período, e um campo por métrica do alvo. Campo vazio não grava."""

    platform = forms.ModelChoiceField(
        label=_("Plataforma"), queryset=Platform.objects.all(), empty_label=None
    )
    month = MonthField(label=_("Mês"), required=False)
    granularity = forms.ChoiceField(
        label=_("Granularidade"), choices=Granularity.choices, initial=Granularity.MONTH
    )
    day = forms.DateField(
        label=_("Data"),
        required=False,
        help_text=_("Na semana, qualquer dia dela: o registro fica na segunda-feira."),
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )

    PERIOD_FIELDS = ("platform", "month", "granularity", "day")

    def __init__(self, *args, metrics, reload_url=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.metrics = metrics
        if reload_url:
            # Trocar plataforma ou período recarrega a grade com o que já está gravado.
            for name in self.PERIOD_FIELDS:
                self.fields[name].widget.attrs.update(
                    {
                        "hx-get": reload_url,
                        "hx-trigger": "change",
                        "hx-include": "closest form",
                        "hx-target": "#metric-grid",
                        "hx-swap": "outerHTML",
                    }
                )
        for metric in metrics:
            self.fields[metric.value] = forms.IntegerField(
                label=metric.label,
                required=False,
                min_value=0,
                max_value=MAX_VALUE,
                # Criados depois do BootstrapFormMixin: a classe vai direto no widget.
                widget=forms.NumberInput(attrs={"class": "form-control", "min": 0, "step": 1}),
            )

    @property
    def value_fields(self):
        return [self[metric.value] for metric in self.metrics]

    def selected_granularity(self) -> str:
        value = self["granularity"].value()
        return value if value in Granularity.values else Granularity.MONTH

    def clean(self):
        data = super().clean()
        granularity = data.get("granularity")
        if not granularity:
            return data
        field = "month" if granularity == Granularity.MONTH else "day"
        if not data.get(field):
            if field not in self.errors:
                self.add_error(field, _("Informe o período."))
            return data
        data["period_start"] = normalize(data[field], granularity)
        return data

    def values(self) -> dict:
        return {metric.value: self.cleaned_data.get(metric.value) for metric in self.metrics}


class HistoryFilterForm(BootstrapFormMixin, forms.Form):
    """Filtros do histórico (querystring); valores inválidos são ignorados."""

    plataforma = forms.ModelChoiceField(
        label=_("Plataforma"),
        required=False,
        queryset=Platform.objects.all(),
        empty_label=_("Todas"),
    )
    de = MonthField(label=_("De"), required=False)
    ate = MonthField(label=_("Até"), required=False)

    def filters(self) -> dict:
        self.is_valid()
        data = self.cleaned_data
        return {"platform": data.get("plataforma"), "start": data.get("de"), "end": data.get("ate")}

    @property
    def has_filters(self) -> bool:
        return any(self.filters().values())


class ImportUploadForm(BootstrapFormMixin, forms.Form):
    """Planilha a importar. Se for válida, `table` já tem o conteúdo lido."""

    file = forms.FileField(
        label=_("Planilha"),
        help_text=_("CSV ou XLSX, até 5 MB e 20.000 linhas."),
        widget=forms.FileInput(attrs={"accept": ",".join(EXTENSIONS)}),
    )

    table = None

    def clean_file(self):
        file = self.cleaned_data["file"]
        try:
            self.table = read_table(file, file.name)
        except ReadError as exc:
            raise forms.ValidationError(str(exc)) from exc
        return file


class ImportMappingForm(BootstrapFormMixin, forms.Form):
    """Um seletor de coluna por campo do sistema."""

    def __init__(self, *args, headers, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [("", _("— não está no arquivo —")), *((name, name) for name in headers)]
        for field in FIELDS:
            self.fields[field.name] = forms.ChoiceField(
                label=field.label,
                required=field.required,
                choices=choices,
                # Criados depois do BootstrapFormMixin: a classe vai direto no widget.
                widget=forms.Select(attrs={"class": "form-select"}),
            )

    def clean(self):
        data = super().clean()
        used: dict[str, str] = {}
        # Cópia: add_error tira o campo de `data` durante o laço.
        for name, header in list(data.items()):
            if header and header in used:
                self.add_error(name, _("Esta coluna já foi escolhida para outro campo."))
            used[header] = name
        return data

    def mapping(self) -> dict[str, str]:
        return {name: header for name, header in self.cleaned_data.items() if header}
