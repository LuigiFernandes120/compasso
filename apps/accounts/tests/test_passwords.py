import re

import pytest
from django.core import mail
from django.urls import reverse

from apps.accounts.models import User
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

NEW = "nova-senha-forte-321"


def _request_reset(client, email="ana@exemplo.com"):
    return client.post(reverse("accounts:password_reset"), {"email": email})


def _reset_link():
    body = mail.outbox[-1].body
    match = re.search(r"https?://[^/\s]+(/conta/password-reset/confirm/\S+/)", body)
    assert match, body
    return match.group(1)


def test_reset_sends_portuguese_email_in_text_and_html(client, user):
    response = _request_reset(client, "ANA@exemplo.com")

    assert response.status_code == 302
    assert response.url == reverse("accounts:password_reset_done")
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ["ana@exemplo.com"]
    assert message.subject == "Compasso: redefinição de senha"
    assert "Olá, Ana!" in message.body
    html, mimetype = message.alternatives[0]
    assert mimetype == "text/html"
    assert "Compasso" in html
    assert "/conta/password-reset/confirm/" in html


def test_reset_for_unknown_email_sends_nothing_but_looks_the_same(client, db):
    response = _request_reset(client, "ninguem@exemplo.com")

    assert response.status_code == 302
    assert response.url == reverse("accounts:password_reset_done")
    assert mail.outbox == []


def test_full_reset_flow_and_link_works_only_once(client, user):
    _request_reset(client)
    link = _reset_link()

    # 1º acesso: o Django troca o token da URL por um marcador na sessão e redireciona.
    response = client.get(link, follow=True)
    set_password_url = response.redirect_chain[-1][0]
    assert response.context["validlink"] is True

    response = client.post(set_password_url, {"new_password1": NEW, "new_password2": NEW})
    assert response.status_code == 302
    assert response.url == reverse("accounts:password_reset_complete")

    user.refresh_from_db()
    assert user.check_password(NEW)

    # Login com a senha nova funciona.
    login = client.post(reverse("accounts:login"), {"email": "ana@exemplo.com", "password": NEW})
    assert login.status_code == 302

    # O mesmo link não vale de novo (o token depende do hash da senha, que mudou).
    client.post(reverse("accounts:logout"))
    again = client.get(link, follow=True)
    assert again.context["validlink"] is False
    assert "Link inválido" in again.text


def test_invalid_token_shows_error(client, user):
    response = client.get(
        reverse(
            "accounts:password_reset_confirm",
            kwargs={"uidb64": "MQ", "token": "token-invalido"},
        )
    )

    assert response.status_code == 200
    assert response.context["validlink"] is False
    assert "Link inválido" in response.text


def test_reset_pages_render(client):
    for name in ["password_reset", "password_reset_done", "password_reset_complete"]:
        response = client.get(reverse(f"accounts:{name}"))
        assert response.status_code == 200


class TestPasswordChange:
    URL = reverse("accounts:password_change")

    def test_requires_current_password(self, auth_client, user):
        response = auth_client.post(
            self.URL,
            {"old_password": "errada", "new_password1": NEW, "new_password2": NEW},
        )

        assert response.status_code == 200
        assert "old_password" in response.context["form"].errors
        user.refresh_from_db()
        assert user.check_password(PASSWORD)

    def test_change_keeps_session_valid(self, auth_client, user):
        response = auth_client.post(
            self.URL,
            {"old_password": PASSWORD, "new_password1": NEW, "new_password2": NEW},
        )

        assert response.status_code == 302
        assert response.url == reverse("accounts:password_change_done")
        user.refresh_from_db()
        assert user.check_password(NEW)
        # update_session_auth_hash: a sessão atual continua autenticada.
        assert auth_client.get(reverse("accounts:settings")).status_code == 200

    def test_done_page(self, auth_client):
        assert auth_client.get(reverse("accounts:password_change_done")).status_code == 200


class TestAccountSettings:
    URL = reverse("accounts:settings")

    def test_shows_current_data(self, auth_client):
        response = auth_client.get(self.URL)

        assert response.status_code == 200
        assert "ana@exemplo.com" in response.text
        assert "Ana Souza" in response.text

    def test_updates_full_name(self, auth_client, user):
        response = auth_client.post(self.URL, {"full_name": "Ana Maria Souza"}, follow=True)

        user.refresh_from_db()
        assert user.full_name == "Ana Maria Souza"
        assert "Dados da conta atualizados." in response.text

    def test_full_name_is_required(self, auth_client, user):
        response = auth_client.post(self.URL, {"full_name": ""})

        assert response.status_code == 200
        user.refresh_from_db()
        assert user.full_name == "Ana Souza"

    def test_cannot_change_email_through_settings(self, auth_client, user):
        auth_client.post(self.URL, {"full_name": "Ana", "email": "outro@exemplo.com"})

        assert User.objects.get(pk=user.pk).email == "ana@exemplo.com"
