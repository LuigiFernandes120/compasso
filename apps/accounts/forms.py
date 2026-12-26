"""Formulários de cadastro, login e configurações da conta."""

from django import forms
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.forms import BaseUserCreationForm, PasswordResetForm
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from apps.core.trash import CONFIRM_WORD

from . import throttle
from .models import REMOVED_DOMAIN, User


def clean_new_email(value: str) -> str:
    """
    E-mail normalizado que ainda pode ser usado numa conta.

    O banco também garante (UniqueConstraint em Lower(email)); a checagem aqui é para
    mostrar uma mensagem amigável em vez de um erro de integridade.
    """
    email = User.objects.normalize_email(value)
    if email.endswith(f"@{REMOVED_DOMAIN}"):
        # Reservado às contas excluídas: ocupar um destes impediria alguém de sair.
        raise forms.ValidationError(_("Este e-mail não pode ser usado."), code="reserved_email")
    if User.objects.filter(email__iexact=email).exists():
        raise forms.ValidationError(
            _("Já existe uma conta com este e-mail."), code="duplicate_email"
        )
    return email


class SignUpForm(BaseUserCreationForm):
    """
    Cadastro aberto (D-016): e-mail, nome e senha duas vezes.

    A validação de senha (tamanho, senha comum, só números, parecida com o nome/e-mail)
    vem dos `AUTH_PASSWORD_VALIDATORS` via `BaseUserCreationForm`, com as mensagens
    traduzidas do próprio Django.
    """

    accept_terms = forms.BooleanField(
        error_messages={"required": _("Para criar a conta, é preciso aceitar os termos.")}
    )

    class Meta:
        model = User
        fields = ("email", "full_name")
        labels = {"email": _("E-mail"), "full_name": _("Nome completo")}

    def __init__(self, *args, invited_email=None, **kwargs):
        """`invited_email`: cadastro vindo de um convite, com o e-mail fixo."""
        super().__init__(*args, **kwargs)
        if invited_email:
            # `disabled` faz o Django ignorar o valor enviado: alterar o campo pelo
            # navegador não muda nada.
            self.fields["email"].initial = invited_email
            self.fields["email"].disabled = True
            self.fields["email"].help_text = _("É o e-mail que recebeu o convite.")
        # No modelo o nome é opcional (contas criadas pelo Admin, anonimização da
        # fase 19); no cadastro pela interface ele é pedido (DA-017).
        self.fields["full_name"].required = True
        self.fields["email"].widget.attrs.update({"autocomplete": "email", "autofocus": True})
        self.fields["full_name"].widget.attrs["autocomplete"] = "name"
        # Aqui, e não na declaração: os endereços só existem com as rotas carregadas.
        self.fields["accept_terms"].label = format_html(
            _(
                'Li e aceito os <a href="{}" target="_blank">termos de uso</a> e a '
                '<a href="{}" target="_blank">política de privacidade</a>'
            ),
            reverse("core:terms"),
            reverse("core:privacy"),
        )

    def clean_email(self):
        return clean_new_email(self.cleaned_data["email"])

    def save(self, commit=True):
        self.instance.terms_accepted_at = timezone.now()
        self.instance.terms_version = settings.TERMS_VERSION
        return super().save(commit)


class EmailAuthenticationForm(forms.Form):
    """
    Login por e-mail com limite de tentativas.

    A mensagem de erro é sempre a mesma ("E-mail ou senha incorretos") para e-mail
    inexistente, senha errada ou conta desativada: assim o formulário não revela quais
    e-mails têm conta. A interface segue a do `AuthenticationForm` (`get_user`), então
    funciona com a `LoginView` do Django.
    """

    email = forms.EmailField(
        label=_("E-mail"),
        widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}),
    )
    password = forms.CharField(
        label=_("Senha"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    error_messages = {
        "invalid_login": _("E-mail ou senha incorretos."),
    }

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        email = self.cleaned_data.get("email")
        password = self.cleaned_data.get("password")
        if not email or not password:
            return self.cleaned_data

        email = User.objects.normalize_email(email)
        ip = throttle.client_ip(self.request)

        # O bloqueio vem antes de conferir a senha: durante o bloqueio nem a senha
        # correta entra, senão o atacante saberia que acertou.
        seconds = throttle.LOGIN.seconds_left(email, ip)
        if seconds:
            raise self._blocked_error(seconds)

        self.user_cache = authenticate(self.request, email=email, password=password)
        if self.user_cache is None:
            # O ModelBackend devolve None também para conta desativada (is_active=False).
            throttle.LOGIN.hit(email, ip)
            seconds = throttle.LOGIN.seconds_left(email, ip)
            if seconds:
                raise self._blocked_error(seconds)
            raise forms.ValidationError(self.error_messages["invalid_login"], code="invalid_login")

        throttle.LOGIN.reset(email, ip)
        return self.cleaned_data

    def _blocked_error(self, seconds):
        minutes = throttle.minutes_left(seconds)
        message = ngettext(
            "Muitas tentativas de login sem sucesso. Tente novamente em %(minutes)d minuto.",
            "Muitas tentativas de login sem sucesso. Tente novamente em %(minutes)d minutos.",
            minutes,
        ) % {"minutes": minutes}
        return forms.ValidationError(message, code="too_many_attempts")

    def get_user(self):
        return self.user_cache


class AccountSettingsForm(forms.ModelForm):
    """Dados que a própria pessoa edita nesta fase: o nome (perfil completo na fase 03)."""

    class Meta:
        model = User
        fields = ("full_name",)
        labels = {"full_name": _("Nome completo")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["full_name"].required = True


class ThrottledPasswordResetForm(PasswordResetForm):
    """
    "Esqueci a senha" com limite por IP (5 pedidos por hora, `throttle.PASSWORD_RESET`).

    O limite vale para qualquer e-mail digitado, exista ou não a conta: a resposta
    continua sem revelar quais e-mails estão cadastrados.
    """

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)
        self.fields["email"].label = _("E-mail")

    def clean(self):
        cleaned = super().clean()
        if self.errors:
            return cleaned
        ip = throttle.client_ip(self.request)
        seconds = throttle.PASSWORD_RESET.seconds_left(ip)
        if seconds:
            minutes = throttle.minutes_left(seconds)
            message = ngettext(
                "Muitos pedidos de redefinição de senha. Tente novamente em %(minutes)d minuto.",
                "Muitos pedidos de redefinição de senha. Tente novamente em %(minutes)d minutos.",
                minutes,
            ) % {"minutes": minutes}
            raise forms.ValidationError(message, code="too_many_requests")
        throttle.PASSWORD_RESET.hit(ip)
        return cleaned


class PasswordConfirmationForm(forms.Form):
    """Confirma quem está no teclado antes de uma ação delicada, mesmo com a sessão aberta."""

    password = forms.CharField(
        label=_("Senha atual"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError(_("Senha incorreta."), code="wrong_password")
        return password


class ExportForm(PasswordConfirmationForm):
    include_files = forms.BooleanField(
        label=_("Incluir meus arquivos enviados"),
        required=False,
        help_text=_("Áudios, documentos, fotos e comprovantes. Pode demorar."),
    )


class DeleteAccountForm(PasswordConfirmationForm):
    confirm = forms.CharField(
        label=_("Digite %(word)s para confirmar") % {"word": CONFIRM_WORD},
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )

    def clean_confirm(self):
        if self.cleaned_data["confirm"].strip().upper() != CONFIRM_WORD:
            raise forms.ValidationError(_("Digite %(word)s.") % {"word": CONFIRM_WORD})
        return CONFIRM_WORD


class EmailChangeForm(PasswordConfirmationForm):
    """
    Pedido de troca do e-mail (que também é o login).

    Exige a senha atual: quem pegar um computador com a sessão aberta não consegue
    trocar o e-mail e, com isso, tomar a conta pelo "esqueci a senha". A troca só vale
    depois da confirmação no endereço novo (`services.confirm_email_change`).
    """

    new_email = forms.EmailField(
        label=_("Novo e-mail"), widget=forms.EmailInput(attrs={"autocomplete": "email"})
    )
    field_order = ("new_email", "password")

    def clean_new_email(self):
        email = User.objects.normalize_email(self.cleaned_data["new_email"])
        if email == self.user.email:
            raise forms.ValidationError(_("Este já é o seu e-mail."), code="same_email")
        return clean_new_email(email)
