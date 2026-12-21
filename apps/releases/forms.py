"""Formulários de lançamentos."""

from django import forms
from django.core.validators import URLValidator
from django.utils.translation import gettext_lazy as _

from apps.core.forms import BootstrapFormMixin
from apps.core.images import ProcessedImageField
from apps.profiles.models import ArtistProfile
from apps.profiles.permissions import artist_profiles_for

from .models import Release
from .selectors import platform_urls
from .validators import normalize_upc, validate_upc


class UpcField(forms.CharField):
    """Limpa em `to_python`, antes dos validadores, como o `IsrcField` das composições."""

    default_validators = [validate_upc]

    def to_python(self, value):
        return normalize_upc(super().to_python(value))


class ReleaseForm(forms.ModelForm):
    upc = UpcField(
        label=_("UPC"),
        required=False,
        help_text=_("Código de barras do lançamento, com 12 ou 13 dígitos."),
    )
    cover = ProcessedImageField(label=_("Capa"), required=False)

    class Meta:
        model = Release
        fields = (
            "artist_profile",
            "title",
            "kind",
            "release_date",
            "cover",
            "upc",
            "distributor",
            "featured_artists",
            "notes",
        )
        widgets = {
            # O <input type="date"> só aceita valores no formato ISO.
            "release_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "featured_artists": forms.CheckboxSelectMultiple,
            "notes": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        mine = artist_profiles_for(user)
        guests = set(mine.values_list("pk", flat=True))
        if self.instance.pk:
            # Escolhido na criação e nunca mais (ver services.update_release).
            del self.fields["artist_profile"]
            # Um participante já associado continua na lista mesmo que a pessoa não seja
            # membro dele; senão, salvar outro campo o removeria em silêncio.
            guests |= set(self.instance.featured_artists.values_list("pk", flat=True))
            guests.discard(self.instance.artist_profile_id)
            has_guests = bool(guests)
        else:
            self.fields["artist_profile"].queryset = mine
            self.fields["artist_profile"].empty_label = None
            # O único perfil da pessoa será o artista principal: não sobra participante.
            has_guests = len(guests) > 1
        if has_guests:
            self.fields["featured_artists"].queryset = ArtistProfile.objects.filter(pk__in=guests)
        else:
            del self.fields["featured_artists"]

    def clean(self):
        data = super().clean()
        main = data.get("artist_profile")
        if main and main in data.get("featured_artists", ()):
            self.add_error(
                "featured_artists", _("O artista principal não pode ser também participante.")
            )
        return data


class ReleaseFilterForm(BootstrapFormMixin, forms.Form):
    """Filtros da lista (querystring); valores inválidos são ignorados."""

    q = forms.CharField(
        label=_("Busca"),
        required=False,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": _("Título")}),
    )
    status = forms.ChoiceField(
        label=_("Status"), required=False, choices=[("", _("Todos")), *Release.Status.choices]
    )
    kind = forms.ChoiceField(
        label=_("Tipo"), required=False, choices=[("", _("Todos")), *Release.Kind.choices]
    )
    artist = forms.ModelChoiceField(
        label=_("Perfil artístico"), required=False, queryset=None, empty_label=_("Todos")
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        # A partir dos lançamentos: inclui os artistas que a pessoa acompanha como empresária.
        self.fields["artist"].queryset = ArtistProfile.objects.filter(
            pk__in=Release.objects.visible_to(user).values("artist_profile")
        )

    def filters(self) -> dict:
        self.is_valid()
        return self.cleaned_data

    @property
    def has_filters(self) -> bool:
        return any(self.filters().values())


class LinkField(forms.URLField):
    default_validators = [
        URLValidator(schemes=["http", "https"], message=_("Informe um endereço http ou https."))
    ]


class LinksForm(forms.Form):
    """Um campo por plataforma; em branco, o link é removido."""

    def __init__(self, *args, release, **kwargs):
        super().__init__(*args, **kwargs)
        self.platforms = {}
        for platform, url in platform_urls(release):
            name = f"platform_{platform.pk}"
            self.platforms[name] = platform
            self.fields[name] = LinkField(
                label=platform.name,
                required=False,
                max_length=500,
                initial=url,
                assume_scheme="https",
                widget=forms.URLInput(attrs={"placeholder": "https://"}),
            )

    def links(self) -> dict:
        return {platform: self.cleaned_data[name] for name, platform in self.platforms.items()}
