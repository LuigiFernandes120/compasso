"""
Rotas de conta em /conta/: caminhos em pt-BR, nomes em inglês com namespace (D-097).

A fase 02 listava caminhos em inglês (`signup/`, `logout/`...); a pessoa decidiu
seguir a regra geral do projeto e usar português (DA-018).
"""

from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("cadastro/", views.SignUpView.as_view(), name="signup"),
    path("entrar/", views.EmailLoginView.as_view(), name="login"),
    path("sair/", views.LogoutView.as_view(), name="logout"),
    # Rotas fixas antes da rota com <uidb64>/<token>, para não serem confundidas com ela.
    path("senha/redefinir/", views.PasswordResetView.as_view(), name="password_reset"),
    path(
        "senha/redefinir/enviado/",
        views.PasswordResetDoneView.as_view(),
        name="password_reset_done",
    ),
    path(
        "senha/redefinir/concluido/",
        views.PasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),
    path(
        "senha/redefinir/<uidb64>/<token>/",
        views.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path("senha/alterar/", views.PasswordChangeView.as_view(), name="password_change"),
    path(
        "senha/alterar/concluido/",
        views.PasswordChangeDoneView.as_view(),
        name="password_change_done",
    ),
    path("configuracoes/", views.AccountSettingsView.as_view(), name="settings"),
    path("configuracoes/email/", views.EmailChangeView.as_view(), name="email_change"),
    path(
        "configuracoes/email/confirmar/<str:token>/",
        views.EmailChangeConfirmView.as_view(),
        name="email_change_confirm",
    ),
    path("exportar/", views.ExportView.as_view(), name="export"),
    path("excluir/", views.DeleteAccountView.as_view(), name="delete"),
    path("excluir/transferir/", views.delete_transfer, name="delete_transfer"),
    path("excluir/descartar/", views.delete_discard, name="delete_discard"),
    path("excluida/", views.DeletedView.as_view(), name="deleted"),
]
