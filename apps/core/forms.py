"""Base para formulários renderizados sem crispy (ex.: parciais HTMX enxutas)."""

from django import forms
from django.forms.widgets import Input

# Classe CSS do Bootstrap para cada tipo de widget. A ordem importa: subclasses antes
# (CheckboxSelectMultiple antes de Select, por exemplo), pois usamos isinstance.
_WIDGET_CLASSES = (
    (forms.CheckboxInput, "form-check-input"),
    (forms.CheckboxSelectMultiple, ""),  # cada opção é estilizada pelo template
    (forms.RadioSelect, ""),
    (forms.Select, "form-select"),  # cobre SelectMultiple, que herda de Select
    (forms.FileInput, "form-control"),  # cobre ClearableFileInput
    (Input, "form-control"),
    (forms.Textarea, "form-control"),
)


def _add_class(widget, css_class):
    if not css_class:
        return
    classes = widget.attrs.get("class", "").split()
    if css_class not in classes:
        classes.append(css_class)
    widget.attrs["class"] = " ".join(classes)


class BootstrapFormMixin:
    """
    Aplica as classes do Bootstrap 5 aos widgets e marca `is-invalid` nos campos com erro.

    Uso: `class MyForm(BootstrapFormMixin, forms.ModelForm): ...`. Classes já definidas
    no widget são mantidas (só acrescentamos).
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            for widget_type, css_class in _WIDGET_CLASSES:
                if isinstance(field.widget, widget_type):
                    _add_class(field.widget, css_class)
                    break

    def full_clean(self):
        super().full_clean()
        # Depois da validação: só agora sabemos quais campos têm erro.
        for name in self.errors:
            if name in self.fields:
                _add_class(self.fields[name].widget, "is-invalid")


def post_data(request) -> dict:
    """
    Argumentos `data`/`files` para um formulário: preenchidos só em POST.

    Evita o padrão `Form(request.POST or None)`, que trata um POST **vazio** (ex.: nenhum
    checkbox marcado) como GET: o formulário ficaria sem dados e não mostraria erros.
    Uso: `MyForm(**post_data(request), instance=obj)`.
    """
    if request.method == "POST":
        return {"data": request.POST, "files": request.FILES}
    return {}
