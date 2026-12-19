import pytest
from django.urls import reverse


@pytest.mark.parametrize(
    ("name", "kwargs", "path"),
    [
        ("accounts:signup", {}, "/conta/cadastro/"),
        ("accounts:login", {}, "/conta/entrar/"),
        ("accounts:logout", {}, "/conta/sair/"),
        ("accounts:password_reset", {}, "/conta/senha/redefinir/"),
        ("accounts:password_reset_done", {}, "/conta/senha/redefinir/enviado/"),
        ("accounts:password_reset_complete", {}, "/conta/senha/redefinir/concluido/"),
        (
            "accounts:password_reset_confirm",
            {"uidb64": "MQ", "token": "abc-123"},
            "/conta/senha/redefinir/MQ/abc-123/",
        ),
        ("accounts:password_change", {}, "/conta/senha/alterar/"),
        ("accounts:password_change_done", {}, "/conta/senha/alterar/concluido/"),
        ("accounts:settings", {}, "/conta/configuracoes/"),
        ("accounts:email_change", {}, "/conta/configuracoes/email/"),
    ],
)
def test_account_paths_are_in_portuguese(name, kwargs, path):
    # Caminhos em pt-BR, nomes de rota em inglês (D-097, DA-018).
    assert reverse(name, kwargs=kwargs) == path
