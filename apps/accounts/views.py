"""
Telas de conta: cadastro, login, logout, senha e configurações (D-016).

Sempre que possível reaproveitamos as views de autenticação do Django, que já trazem
proteções importantes: `LoginView` só aceita `next` do próprio site, `LogoutView` só
aceita POST, as views de senha usam tokens de uso único e `PasswordChangeView` mantém
a sessão válida após a troca (`update_session_auth_hash`).
"""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.http import FileResponse
from django.shortcuts import redirect, resolve_url
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, FormView, TemplateView, UpdateView

from apps.core.trash import RETENTION_DAYS
from apps.projects.selectors import open_invitation

from . import deletion, exporting, services
from .forms import (
    AccountSettingsForm,
    DeleteAccountForm,
    EmailAuthenticationForm,
    EmailChangeForm,
    ExportForm,
    SignUpForm,
    ThrottledPasswordResetForm,
)


def safe_next_url(request, default=None):
    """
    Destino do parâmetro `next`, só se for deste site; senão `default`.

    Impede o "redirecionamento aberto": um link de phishing como
    `/conta/cadastro/?next=https://site-falso.com` não leva a pessoa para fora daqui.
    A `LoginView` do Django já faz a mesma checagem internamente.
    """
    candidate = request.POST.get("next") or request.GET.get("next")
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return resolve_url(settings.LOGIN_REDIRECT_URL) if default is None else default


class SignUpView(CreateView):
    form_class = SignUpForm
    template_name = "accounts/signup.html"

    def dispatch(self, request, *args, **kwargs):
        # Quem já está logado não precisa de outra conta.
        if request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        # `?convite=<token>`: convite inválido ou vencido é ignorado (cadastro comum).
        self.invitation = open_invitation(request.GET.get("convite", ""))
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        email = self.invitation.email if self.invitation else None
        return {**super().get_form_kwargs(), "invited_email": email}

    def form_valid(self, form):
        user = form.save()
        # Entra direto após o cadastro: não há confirmação de e-mail neste projeto.
        login(self.request, user)
        messages.success(self.request, _("Conta criada com sucesso. Boas-vindas ao Compasso!"))
        if self.invitation:
            return redirect(self.invitation)
        return redirect(safe_next_url(self.request))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Repassa um `next` válido para o formulário e para o link "Já tenho conta".
        context["next"] = safe_next_url(self.request, default="")
        return context


class EmailLoginView(auth_views.LoginView):
    """Login por e-mail; o limite de tentativas fica no formulário."""

    authentication_form = EmailAuthenticationForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True


class LogoutView(auth_views.LogoutView):
    """Somente POST (GET responde 405, comportamento padrão do Django 5)."""

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        # A sessão já foi trocada; a mensagem vai para a sessão nova (anônima).
        messages.info(request, _("Você saiu da sua conta."))
        return response


class PasswordResetView(auth_views.PasswordResetView):
    form_class = ThrottledPasswordResetForm
    template_name = "accounts/password_reset_form.html"
    subject_template_name = "registration/password_reset_subject.txt"
    email_template_name = "registration/password_reset_email.txt"
    html_email_template_name = "registration/password_reset_email.html"
    success_url = reverse_lazy("accounts:password_reset_done")

    def get_form_kwargs(self):
        # O formulário precisa do IP para aplicar o limite de pedidos.
        return {**super().get_form_kwargs(), "request": self.request}


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    # Depois do 1º acesso o Django troca o token da URL por este marcador (o token
    # passa a ficar só na sessão, fora do histórico do navegador). Padrão: "set-password".
    reset_url_token = "nova-senha"
    success_url = reverse_lazy("accounts:password_reset_complete")


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"


class PasswordChangeView(auth_views.PasswordChangeView):
    # Já exige login: o Django aplica login_required no dispatch desta view.
    template_name = "accounts/password_change_form.html"
    success_url = reverse_lazy("accounts:password_change_done")


class PasswordChangeDoneView(auth_views.PasswordChangeDoneView):
    template_name = "accounts/password_change_done.html"


class AccountSettingsView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    form_class = AccountSettingsForm
    template_name = "accounts/settings.html"
    success_url = reverse_lazy("accounts:settings")
    success_message = _("Dados da conta atualizados.")

    def get_object(self, queryset=None):
        # Sempre a própria conta: não há id na URL para alguém trocar.
        return self.request.user


class EmailChangeView(LoginRequiredMixin, FormView):
    """Pede a troca de e-mail; a troca só acontece após a confirmação no endereço novo."""

    form_class = EmailChangeForm
    template_name = "accounts/email_change_form.html"
    success_url = reverse_lazy("accounts:settings")

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.request.user}

    def form_valid(self, form):
        new_email = form.cleaned_data["new_email"]
        services.send_email_change_confirmation(self.request, self.request.user, new_email)
        messages.info(
            self.request,
            _(
                "Enviamos um link de confirmação para %(email)s. O e-mail da conta só muda "
                "depois que você abrir esse link (válido por 24 horas)."
            )
            % {"email": new_email},
        )
        return super().form_valid(form)


class EmailChangeConfirmView(LoginRequiredMixin, TemplateView):
    """
    GET mostra o que será trocado; POST confirma.

    A troca não acontece no GET: leitores de e-mail e antivírus costumam abrir links
    sozinhos para pré-visualizar, e isso não pode alterar a conta.
    """

    template_name = "accounts/email_change_confirm.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        try:
            context["new_email"] = services.read_email_change_token(
                self.kwargs["token"], self.request.user
            )
        except services.EmailChangeError as exc:
            context["error"] = str(exc)
        return context

    def post(self, request, *args, **kwargs):
        try:
            new_email = services.confirm_email_change(request.user, kwargs["token"])
        except services.EmailChangeError as exc:
            return self.render_to_response({"error": str(exc)})
        messages.success(
            request, _("E-mail da conta alterado para %(email)s.") % {"email": new_email}
        )
        return redirect("accounts:settings")


# --- Meus dados (D-078) ----------------------------------------------------------------


class ExportView(LoginRequiredMixin, FormView):
    """A senha é pedida a cada exportação: uma sessão esquecida aberta não basta."""

    form_class = ExportForm
    template_name = "accounts/export.html"

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.request.user}

    def form_valid(self, form):
        try:
            archive = exporting.build_archive(
                self.request.user, include_files=form.cleaned_data["include_files"]
            )
        except exporting.ExportError as exc:
            form.add_error("include_files", str(exc))
            return self.form_invalid(form)
        response = FileResponse(archive, as_attachment=True, filename=exporting.archive_name())
        response["Cache-Control"] = "no-store"
        return response


class DeleteAccountView(LoginRequiredMixin, FormView):
    """Primeiro as pendências; sem elas, a confirmação com senha e palavra."""

    form_class = DeleteAccountForm
    template_name = "accounts/delete.html"
    success_url = reverse_lazy("accounts:deleted")

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.request.user}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        items = deletion.owned_items(self.request.user)
        return context | {
            "pending": [item for item in items if item.others],
            "solo": [item for item in items if not item.others],
            "retention_days": RETENTION_DAYS,
        }

    def form_valid(self, form):
        try:
            services.delete_account(self.request.user)
        except services.DeletionError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        logout(self.request)
        return super().form_valid(form)


class DeletedView(TemplateView):
    template_name = "accounts/deleted.html"


@require_POST
@login_required
def delete_transfer(request):
    data = request.POST
    try:
        item = deletion.transfer_item(
            request.user, data.get("kind"), data.get("pk"), data.get("to")
        )
    except deletion.DeletionError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("“%(name)s” foi transferido.") % {"name": item.object})
    return redirect("accounts:delete")


@require_POST
@login_required
def delete_discard(request):
    item = deletion.discard_item(request.user, request.POST.get("kind"), request.POST.get("pk"))
    messages.success(request, _("“%(name)s” foi para a lixeira.") % {"name": item.object})
    return redirect("accounts:delete")
