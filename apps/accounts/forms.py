"""Formulários de cadastro, login e configurações da conta."""

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import BaseUserCreationForm
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from . import throttle
from .models import User


class SignUpForm(BaseUserCreationForm):
    """
    Cadastro aberto (D-016): e-mail, nome e senha duas vezes.

    A validação de senha (tamanho, senha comum, só números, parecida com o nome/e-mail)
    vem dos `AUTH_PASSWORD_VALIDATORS` via `BaseUserCreationForm`, com as mensagens
    traduzidas do próprio Django.
    """

    class Meta:
        model = User
        fields = ("email", "full_name")
        labels = {"email": _("E-mail"), "full_name": _("Nome completo")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # No modelo o nome é opcional (contas criadas pelo Admin, anonimização da
        # fase 19); no cadastro pela interface ele é pedido (DA-017).
        self.fields["full_name"].required = True
        self.fields["email"].widget.attrs.update({"autocomplete": "email", "autofocus": True})
        self.fields["full_name"].widget.attrs["autocomplete"] = "name"

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data["email"])
        # O banco também garante (UniqueConstraint em Lower(email)); a checagem aqui é
        # para mostrar uma mensagem amigável em vez de um erro de integridade.
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                _("Já existe uma conta com este e-mail."), code="duplicate_email"
            )
        return email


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
        seconds = throttle.blocked_seconds_left(email, ip)
        if seconds:
            raise self._blocked_error(seconds)

        self.user_cache = authenticate(self.request, email=email, password=password)
        if self.user_cache is None:
            # O ModelBackend devolve None também para conta desativada (is_active=False).
            throttle.register_failure(email, ip)
            seconds = throttle.blocked_seconds_left(email, ip)
            if seconds:
                raise self._blocked_error(seconds)
            raise forms.ValidationError(self.error_messages["invalid_login"], code="invalid_login")

        throttle.reset(email, ip)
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
