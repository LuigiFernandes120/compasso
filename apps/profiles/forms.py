"""Formulários de perfil, perfil artístico, vínculos e participantes."""

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.core.images import ProcessedImageField

from .models import ArtistProfile, Function, Genre, Participant, Profile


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
