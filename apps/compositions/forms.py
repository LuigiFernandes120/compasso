"""Formulários de composição, letra, créditos e filtros da lista."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.core.forms import BootstrapFormMixin
from apps.profiles.models import ArtistProfile, Genre
from apps.profiles.permissions import artist_profiles_for, participants_for
from apps.workflow.stages import Stage

from .models import Attachment, AttachmentVersion, Composition, Credit, LyricSection, Tag
from .selectors import tags_for
from .services import normalize_tags
from .uploads import EXTENSIONS, extensions_for, validate_upload
from .validators import BPM_MAX, BPM_MIN, normalize_isrc

TAG_MAX_LENGTH = Tag._meta.get_field("name").max_length


class IsrcField(forms.CharField):
    """
    Aceita o ISRC com hífens ou espaços e entrega a forma compacta.

    A normalização fica em `to_python`, antes dos validadores: assim o limite de 12
    caracteres e o formato são conferidos no código já limpo.
    """

    def to_python(self, value):
        return normalize_isrc(super().to_python(value))


class TagsField(forms.CharField):
    """Texto separado por vírgulas ↔ lista de nomes normalizados."""

    def prepare_value(self, value):
        return ", ".join(value) if isinstance(value, (list, tuple)) else value

    def to_python(self, value):
        return normalize_tags(super().to_python(value).split(","))

    def validate(self, value):
        super().validate(value)
        too_long = next((name for name in value if len(name) > TAG_MAX_LENGTH), None)
        if too_long:
            raise forms.ValidationError(
                _("A tag “%(name)s” passa de %(max)s caracteres."),
                code="tag_too_long",
                params={"name": too_long, "max": TAG_MAX_LENGTH},
            )


class CompositionForm(forms.ModelForm):
    isrc = IsrcField(
        label=_("ISRC"),
        required=False,
        help_text=_("Código da gravação, como BR-ABC-24-00001. Os hífens são opcionais."),
    )
    # Substitui o M2M do modelo: aqui as tags são texto livre, gravadas por `set_tags`.
    tag_names = TagsField(
        label=_("Tags"),
        required=False,
        help_text=_("Separe por vírgulas."),
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    artist_profiles = forms.ModelMultipleChoiceField(
        label=_("Artistas/intérpretes"),
        queryset=ArtistProfile.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = Composition
        fields = (
            "title",
            "status",
            "composed_on",
            "genre",
            "key",
            "bpm",
            "language",
            "explicit",
            "isrc",
            "notes",
            "references",
            "artist_profiles",
        )
        widgets = {
            # O <input type="date"> só aceita valores no formato ISO.
            "composed_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "bpm": forms.NumberInput(attrs={"min": BPM_MIN, "max": BPM_MAX}),
            "notes": forms.Textarea(attrs={"rows": 4}),
            "references": forms.Textarea(attrs={"rows": 3}),
        }
        help_texts = {
            "references": _("Músicas, links ou ideias que inspiram esta composição."),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        # Um artista já associado continua na lista mesmo que a pessoa não seja (mais)
        # membro dele; senão, salvar qualquer outro campo o removeria em silêncio.
        allowed = set(artist_profiles_for(user).values_list("pk", flat=True))
        if self.instance.pk:
            allowed |= set(self.instance.artist_profiles.values_list("pk", flat=True))
            self.initial["tag_names"] = [tag.name for tag in self.instance.tags.all()]
        self.fields["artist_profiles"].queryset = ArtistProfile.objects.filter(pk__in=allowed)
        self.tag_suggestions = tags_for(user)

    def service_data(self) -> dict:
        """Dados validados com os nomes que `create_composition`/`update_composition` esperam."""
        data = dict(self.cleaned_data)
        data["tags"] = data.pop("tag_names")
        return data


class CompositionFilterForm(BootstrapFormMixin, forms.Form):
    """
    Filtros da lista, lidos da querystring.

    Um valor inválido (link antigo, tag que não existe mais) é ignorado em vez de virar
    erro: `clean()` do Django já deixa o campo inválido fora de `cleaned_data`.
    """

    SORT_CHOICES = [
        ("-updated", _("Atualizadas recentemente")),
        ("-created", _("Criadas recentemente")),
        ("created", _("Mais antigas")),
        ("title", _("Título (A–Z)")),
        ("-title", _("Título (Z–A)")),
        ("bpm", _("BPM (menor primeiro)")),
        ("-bpm", _("BPM (maior primeiro)")),
    ]

    q = forms.CharField(
        label=_("Busca"),
        required=False,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": _("Título, tag ou letra")}),
    )
    status = forms.ChoiceField(
        label=_("Status"),
        required=False,
        choices=[("", _("Todos")), *Composition.Status.choices],
    )
    stage = forms.ChoiceField(
        label=_("Etapa"), required=False, choices=[("", _("Todas")), *Stage.choices]
    )
    genre = forms.ModelChoiceField(
        label=_("Gênero"), required=False, queryset=Genre.objects.all(), empty_label=_("Todos")
    )
    tag = forms.ModelChoiceField(
        label=_("Tag"),
        required=False,
        queryset=Tag.objects.none(),
        to_field_name="slug",
        empty_label=_("Todas"),
    )
    shared = forms.BooleanField(label=_("Compartilhadas comigo"), required=False)
    sort = forms.ChoiceField(label=_("Ordenar por"), required=False, choices=SORT_CHOICES)

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tag"].queryset = tags_for(user)

    def filters(self) -> dict:
        self.is_valid()
        return self.cleaned_data

    @property
    def has_filters(self) -> bool:
        return any(value for name, value in self.filters().items() if name != "sort")


class NewSectionForm(BootstrapFormMixin, forms.ModelForm):
    """Tipo e rótulo; o texto é escrito em seguida, no cartão da própria seção."""

    class Meta:
        model = LyricSection
        fields = ("kind", "label")
        widgets = {"label": forms.TextInput(attrs={"placeholder": _("Ex.: Verso 2 (opcional)")})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kind"].choices = LyricSection.Kind.choices  # sem a opção vazia


class SectionForm(NewSectionForm):
    class Meta(NewSectionForm.Meta):
        fields = ("kind", "label", "text")
        widgets = {
            **NewSectionForm.Meta.widgets,
            "text": forms.Textarea(attrs={"rows": 6, "autofocus": True}),
        }


class CreditForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Credit
        fields = ("participant", "role")

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        # Validação: só participantes que a pessoa enxerga podem ser creditados.
        self.fields["participant"].queryset = participants_for(user)
        self.fields["participant"].error_messages["required"] = _("Escolha um participante.")
        self.fields["role"].choices = Credit.Role.choices

    @property
    def participant_options(self):
        """Primeiras opções do select; a busca HTMX troca a lista (fase 03)."""
        return self.fields["participant"].queryset.order_by("name")[:20]


class UploadFormMixin(BootstrapFormMixin):
    """Valida o arquivo já no formulário, para o erro aparecer ao lado do campo."""

    def upload_category(self) -> str | None:
        raise NotImplementedError

    def clean(self):
        data = super().clean()
        file, category = data.get("file"), self.upload_category()
        if file and category:
            try:
                validate_upload(file, category)
            except forms.ValidationError as exc:
                self.add_error("file", exc)
        return data


class AttachmentForm(UploadFormMixin, forms.ModelForm):
    file = forms.FileField(
        label=_("Arquivo"), widget=forms.FileInput(attrs={"accept": ",".join(EXTENSIONS)})
    )
    note = forms.CharField(label=_("Nota"), required=False, max_length=255)

    class Meta:
        model = Attachment
        fields = ("category", "title")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = Attachment.Category.choices  # sem a opção vazia

    def upload_category(self):
        return self.cleaned_data.get("category")


class VersionForm(UploadFormMixin, forms.ModelForm):
    """Nova versão de um anexo: a categoria é a do anexo e não muda."""

    file = forms.FileField(label=_("Arquivo"), widget=forms.FileInput)

    class Meta:
        model = AttachmentVersion
        fields = ("note",)

    def __init__(self, *args, attachment, **kwargs):
        # Ids próprios por anexo: há um formulário destes por anexo na página.
        super().__init__(*args, auto_id=f"id_v{attachment.pk}_%s", **kwargs)
        self.attachment = attachment
        self.fields["file"].widget.attrs["accept"] = ",".join(extensions_for(attachment.category))

    def upload_category(self):
        return self.attachment.category
