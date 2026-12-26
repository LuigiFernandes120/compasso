import pytest
from django.urls import reverse

from apps.accounts.models import User
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

LOGIN = reverse("accounts:login")
GENERIC = "E-mail ou senha incorretos."


def _login(client, email, password=PASSWORD, **extra):
    return client.post(LOGIN, {"email": email, "password": password, **extra})


def test_login_page_renders(client):
    response = client.get(LOGIN)

    assert response.status_code == 200
    assert "E-mail" in response.text
    assert "Esqueci minha senha" in response.text


def test_valid_login_redirects_home_and_sets_last_login(client, user):
    assert user.last_login is None

    response = _login(client, "ana@exemplo.com")

    assert response.status_code == 302
    assert response.url == "/"
    user.refresh_from_db()
    assert user.last_login is not None  # receptor update_last_login do Django


def test_login_ignores_email_case(client, user):
    response = _login(client, "  ANA@Exemplo.COM ")

    assert response.status_code == 302


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("ana@exemplo.com", "senha-errada"),  # senha errada
        ("ninguem@exemplo.com", PASSWORD),  # conta inexistente
    ],
)
def test_invalid_login_shows_generic_message(client, user, email, password):
    response = _login(client, email, password)

    assert response.status_code == 200
    assert GENERIC in response.text
    assert "_auth_user_id" not in client.session


def test_inactive_user_gets_same_generic_message(client, user):
    User.objects.filter(pk=user.pk).update(is_active=False)

    response = _login(client, "ana@exemplo.com")

    assert GENERIC in response.text
    assert "_auth_user_id" not in client.session


def test_missing_fields(client):
    response = client.post(LOGIN, {"email": "", "password": ""})

    assert response.status_code == 200
    assert "_auth_user_id" not in client.session


def test_safe_next_is_respected(client, user):
    response = _login(client, "ana@exemplo.com", next="/composicoes/")

    assert response.url == "/composicoes/"


@pytest.mark.parametrize(
    "evil", ["https://externo.com", "//externo.com/x", "http://externo.com/composicoes/"]
)
def test_external_next_is_ignored(client, user, evil):
    response = _login(client, "ana@exemplo.com", next=evil)

    assert response.url == "/"


def test_logged_in_user_visiting_login_is_redirected(auth_client):
    response = auth_client.get(LOGIN)

    assert response.status_code == 302


def test_logout_requires_post(auth_client):
    response = auth_client.get(reverse("accounts:logout"))

    assert response.status_code == 405
    assert "_auth_user_id" in auth_client.session


def test_logout_with_post(auth_client):
    response = auth_client.post(reverse("accounts:logout"), follow=True)

    assert response.redirect_chain[-1][0] == "/"
    assert "_auth_user_id" not in auth_client.session
    assert "Você saiu da sua conta." in response.text


def test_full_flow_signup_logout_login(client):
    client.post(
        reverse("accounts:signup"),
        {
            "email": "fluxo@exemplo.com",
            "full_name": "Fluxo Completo",
            "password1": "acorde-maior-77",
            "password2": "acorde-maior-77",
            "accept_terms": "on",
        },
    )
    client.post(reverse("accounts:logout"))
    response = _login(client, "fluxo@exemplo.com", "acorde-maior-77")

    assert response.status_code == 302
    assert "_auth_user_id" in client.session


def test_user_bar_shows_name_email_settings_and_post_logout(auth_client):
    html = auth_client.get("/").text

    assert "Ana Souza" in html
    assert "ana@exemplo.com" in html
    assert 'href="/conta/configuracoes/"' in html
    assert '<form method="post" action="/conta/sair/">' in html
