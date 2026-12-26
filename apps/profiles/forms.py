"""Formulários de perfil, perfil artístico, vínculos e participantes."""

from django import forms
from django.core.validators import URLValidator
from django.utils.translation import gettext_lazy as _

from apps.core.images import ProcessedImageField

from . import services
from .models import ArtistProfile, Function, Genre, Participant, Profile
from .selectors import platform_urls


class FunctionsForm(forms.Form):
    """Passo 1 do onboarding: pelo menos uma função criativa (D-011, D-037)."""

    functions = forms.MultipleChoiceField(
        label=_("O que você faz?"),
        choices=Function.choices,
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": _("Escolha pelo menos uma função.")},
        help_text=_("Pode marcar mais de uma. Isso não muda o que você pode acessar."),
    )


class ProfileForm(forms.ModelForm):
    avatar = ProcessedImageField(label=_("Foto"), required=False)
    functions = forms.MultipleChoiceField(
        label=_("Funções"),
        choices=Function.choices,
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = Profile
        fields = ("display_name", "bio", "functions", "avatar")
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}
        help_texts = {"display_name": _("Como você quer aparecer para colaboradores.")}


class ArtistProfileForm(forms.ModelForm):
    photo = ProcessedImageField(label=_("Foto"), required=False)
    genres = forms.ModelMultipleChoiceField(
        label=_("Gêneros"),
        queryset=Genre.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = ArtistProfile
        fields = ("stage_name", "bio", "genres", "photo")
        widgets = {"bio": forms.Textarea(attrs={"rows": 4})}
        help_texts = {"stage_name": _("Nome do artista solo ou da banda.")}


class OnboardingArtistForm(forms.ModelForm):
    """Passo 2 do onboarding: só o essencial (nome e gêneros); o resto vem depois."""

    genres = forms.ModelMultipleChoiceField(
        label=_("Gêneros"),
        queryset=Genre.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = ArtistProfile
        fields = ("stage_name", "genres")


class MemberEmailForm(forms.Form):
    email = forms.EmailField(label=_("E-mail da pessoa"))


class TransferOwnershipForm(forms.Form):
    member = forms.ModelChoiceField(label=_("Nova pessoa responsável"), queryset=None)

    def __init__(self, artist, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Só membros comuns do próprio perfil podem receber a responsabilidade.
        self.fields["member"].queryset = artist.memberships.select_related("user").filter(
            role="member"
        )
        self.fields["member"].label_from_instance = lambda m: m.user.get_full_name()


class ManagerInviteForm(forms.Form):
    email = forms.EmailField(label=_("E-mail do(a) empresário(a)"))
    can_view_compositions = forms.BooleanField(label=_("Pode ver composições"), required=False)
    can_view_metrics = forms.BooleanField(label=_("Pode ver métricas"), required=False)
    can_view_finance = forms.BooleanField(label=_("Pode ver financeiro"), required=False)


class ManagerFlagsForm(forms.Form):
    can_view_compositions = forms.BooleanField(label=_("Composições"), required=False)
    can_view_metrics = forms.BooleanField(label=_("Métricas"), required=False)
    can_view_finance = forms.BooleanField(label=_("Financeiro"), required=False)


class ParticipantForm(forms.ModelForm):
    class Meta:
        model = Participant
        fields = ("name", "email")
        help_texts = {
            "email": _(
                "Opcional. Com o e-mail, o participante pode ser vinculado à conta da "
                "pessoa quando ela se cadastrar."
            )
        }


class LinkField(forms.URLField):
    default_validators = [
        URLValidator(schemes=["http", "https"], message=_("Informe um endereço http ou https."))
    ]


class LinksForm(forms.Form):
    """Links de um artista ou lançamento: um campo por plataforma; em branco, o link sai."""

    def __init__(self, *args, target, **kwargs):
        super().__init__(*args, **kwargs)
        self.platforms = {}
        for platform, url in platform_urls(target):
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


class PublicPageForm(forms.ModelForm):
    """Página pública do artista. Publicar um perfil ocultado pela moderação não é possível."""

    # Sem `max_length` curto nem SlugField: as mensagens do serviço explicam melhor a regra.
    slug = forms.CharField(
        label=_("Endereço"),
        max_length=services.SLUG_MAX_LENGTH,
        help_text=_(
            "Letras minúsculas sem acento, números e hífens. Ao mudar, o endereço antigo "
            "deixa de funcionar e pode ser usado por outro perfil."
        ),
    )

    class Meta:
        model = ArtistProfile
        fields = ("is_public", "slug", *services.PUBLIC_BLOCKS)
        labels = {
            "is_public": _("Tornar perfil público"),
            "show_photo": _("Foto"),
            "show_bio": _("Biografia"),
            "show_genres": _("Gêneros"),
            "show_discography": _("Discografia"),
            "show_links": _("Links das plataformas"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.moderated_hidden:
            self.fields["is_public"].disabled = True
        for name in ("is_public", *services.PUBLIC_BLOCKS):
            self.fields[name].widget.attrs |= {"class": "form-check-input", "role": "switch"}
        self.fields["slug"].widget.attrs |= {"class": "form-control", "spellcheck": "false"}

    def clean_slug(self):
        try:
            return services.clean_artist_slug(self.cleaned_data["slug"], self.instance)
        except services.ProfileError as exc:
            raise forms.ValidationError(str(exc)) from exc
