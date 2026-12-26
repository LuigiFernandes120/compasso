"""Formulários das métricas: grade de um período, filtros do histórico e do painel, importação."""

from datetime import date, timedelta

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.compositions.models import Composition
from apps.core.forms import BootstrapFormMixin
from apps.profiles.permissions import artists_with_metrics_for
from apps.releases.models import Release

from .dashboard import DashboardFilters
from .importing.mapping import FIELDS
from .importing.readers import EXTENSIONS, ReadError, read_table
from .models import MAX_VALUE, MetricType, Platform
from .periods import Granularity, normalize, period_end
from .selectors import entries_visible_to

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


class DashboardFilterForm(BootstrapFormMixin, forms.Form):
    """
    Filtros do painel, lidos da URL. Nada é obrigatório: sem parâmetros, são os últimos 12
    meses de tudo. As opções são só o que a pessoa vê; um id alheio é uma escolha inválida.
    """

    CUSTOM = "livre"
    DEFAULT_MONTHS = "12"
    MAX_YEARS = 10

    periodo = forms.ChoiceField(
        label=_("Período"),
        required=False,
        choices=[
            ("3", _("Últimos 3 meses")),
            ("6", _("Últimos 6 meses")),
            (DEFAULT_MONTHS, _("Últimos 12 meses")),
            (CUSTOM, _("Escolher datas")),
        ],
    )
    de = forms.DateField(
        label=_("De"),
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    ate = forms.DateField(
        label=_("Até"),
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    granularidade = forms.ChoiceField(label=_("Agrupar por"), required=False)
    metrica = forms.ChoiceField(
        label=_("Métrica"),
        required=False,
        choices=[("", _("Todas")), *MetricType.choices],
    )
    artista = forms.ModelChoiceField(
        label=_("Artista"), required=False, queryset=None, empty_label=_("Todos")
    )
    lancamento = forms.ModelChoiceField(
        label=_("Lançamento"), required=False, queryset=None, empty_label=_("Todos")
    )
    plataforma = forms.ModelMultipleChoiceField(
        label=_("Plataformas"),
        required=False,
        queryset=Platform.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
    )
    musica = forms.ModelMultipleChoiceField(
        label=_("Músicas"),
        required=False,
        queryset=None,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
    )

    def __init__(self, data, *args, user, **kwargs):
        # Os padrões entram nos dados, e não em `initial`: o formulário está sempre
        # preenchido pela URL e ignoraria `initial`.
        data = data.copy()
        data.setdefault("periodo", self.DEFAULT_MONTHS)
        data.setdefault("granularidade", Granularity.MONTH.value)
        super().__init__(data, *args, **kwargs)
        self.user = user
        visible = entries_visible_to(user)
        # Dia e semana só aparecem se houver registros assim.
        used = set(visible.order_by().values_list("granularity", flat=True).distinct())
        self.fields["granularidade"].choices = [
            choice
            for choice in Granularity.choices
            if choice[0] == Granularity.MONTH or choice[0] in used
        ]
        self.fields["artista"].queryset = artists_with_metrics_for(user).order_by("stage_name")
        self.fields["lancamento"].queryset = Release.objects.visible_to(user).order_by("title")
        self.fields["musica"].queryset = Composition.objects.filter(
            pk__in=visible.filter(composition__isnull=False).values("composition")
        ).order_by("title", "pk")

    def clean(self):
        data = super().clean()
        if data.get("periodo") != self.CUSTOM or self.errors:
            return data
        start, end = data.get("de"), data.get("ate")
        if not (start and end):
            self.add_error("de", _("Informe as duas datas."))
        elif start > end:
            self.add_error("ate", _("A data final não pode vir antes da inicial."))
        elif end.year - start.year > self.MAX_YEARS:
            self.add_error("ate", _("Escolha um intervalo de até 10 anos."))
        return data

    def _range(self) -> tuple[date, date]:
        data = self.cleaned_data
        granularity = data["granularidade"] or Granularity.MONTH
        if data["periodo"] == self.CUSTOM:
            # Um período que começou antes da data inicial, mas a contém, também entra.
            return normalize(data["de"], granularity), data["ate"]
        today = timezone.localdate()
        months = int(data["periodo"] or self.DEFAULT_MONTHS)
        index = today.year * 12 + today.month - months
        start = date(index // 12, index % 12 + 1, 1)
        # Até o fim do mês corrente, que já aceita registros (DA-075).
        return start, period_end(today.replace(day=1), Granularity.MONTH)

    def to_filters(self) -> DashboardFilters:
        data = self.cleaned_data
        start, end = self._range()
        return DashboardFilters(
            user=self.user,
            start=start,
            end=end,
            granularity=data["granularidade"] or Granularity.MONTH.value,
            metric=data["metrica"],
            platforms=list(data["plataforma"]),
            tracks=list(data["musica"]),
            release=data["lancamento"],
            artist=data["artista"],
        )
