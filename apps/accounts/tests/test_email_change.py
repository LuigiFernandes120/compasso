import re
from datetime import timedelta

import pytest
import time_machine
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.accounts import services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

CHANGE = reverse("accounts:email_change")


def _ask(client, new_email="ana.nova@exemplo.com", password=PASSWORD):
    return client.post(CHANGE, {"new_email": new_email, "password": password})


def _confirm_path():
    match = re.search(
        r"https?://[^/\s]+(/conta/configuracoes/email/confirmar/\S+/)", mail.outbox[-1].body
    )
    assert match, mail.outbox[-1].body
    return match.group(1)


def test_request_sends_confirmation_to_new_address_only(auth_client, user):
    response = _ask(auth_client, "Ana.Nova@Exemplo.com")

    assert response.status_code == 302
    assert response.url == reverse("accounts:settings")
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ["ana.nova@exemplo.com"]
    assert message.subject == "Compasso: confirme seu novo e-mail"
    assert message.alternatives[0][1] == "text/html"
    # Nada muda até a confirmação.
    user.refresh_from_db()
    assert user.email == "ana@exemplo.com"


def test_confirm_flow_changes_email_and_notifies_old_address(auth_client, user):
    _ask(auth_client)
    path = _confirm_path()

    preview = auth_client.get(path)
    assert preview.status_code == 200
    assert "ana.nova@exemplo.com" in preview.text
    user.refresh_from_db()
    assert user.email == "ana@exemplo.com"  # GET não altera nada

    response = auth_client.post(path, follow=True)

    user.refresh_from_db()
    assert user.email == "ana.nova@exemplo.com"
    assert "E-mail da conta alterado para ana.nova@exemplo.com." in response.text
    notice = mail.outbox[-1]
    assert notice.to == ["ana@exemplo.com"]
    assert "foi alterado" in notice.subject
    # A sessão continua válida e o login passa a ser pelo e-mail novo.
    assert auth_client.get(reverse("accounts:settings")).status_code == 200


def test_link_works_only_once(auth_client, user):
    _ask(auth_client)
    path = _confirm_path()
    auth_client.post(path)

    again = auth_client.post(path)

    assert "já foi usado" in again.text


def test_login_with_new_email_after_change(client, auth_client, user):
    _ask(auth_client)
    auth_client.post(_confirm_path())
    auth_client.post(reverse("accounts:logout"))

    response = auth_client.post(
        reverse("accounts:login"), {"email": "ana.nova@exemplo.com", "password": PASSWORD}
    )

    assert response.status_code == 302


@pytest.mark.parametrize(
    ("new_email", "password", "field", "message"),
    [
        ("ana.nova@exemplo.com", "errada", "password", "Senha incorreta."),
        ("ANA@exemplo.com", PASSWORD, "new_email", "Este já é o seu e-mail."),
        ("bruno@exemplo.com", PASSWORD, "new_email", "Já existe uma conta com este e-mail."),
        ("nao-e-email", PASSWORD, "new_email", None),
    ],
)
def test_invalid_requests(auth_client, other_user, new_email, password, field, message):
    response = _ask(auth_client, new_email, password)

    assert response.status_code == 200
    assert field in response.context["form"].errors
    if message:
        assert message in response.context["form"].errors[field]
    assert mail.outbox == []


def test_link_from_other_account_is_rejected(client, user, other_user):
    token = services.make_email_change_token(user, "ana.nova@exemplo.com")
    client.force_login(other_user)

    response = client.post(reverse("accounts:email_change_confirm", kwargs={"token": token}))

    assert "outra conta" in response.text
    other_user.refresh_from_db()
    assert other_user.email == "bruno@exemplo.com"


def test_expired_link(auth_client, user):
    token = services.make_email_change_token(user, "ana.nova@exemplo.com")

    with time_machine.travel(timezone.now() + timedelta(hours=25)):
        response = auth_client.get(
            reverse("accounts:email_change_confirm", kwargs={"token": token})
        )

    assert "expirou" in response.text


def test_tampered_link(auth_client):
    response = auth_client.get(
        reverse("accounts:email_change_confirm", kwargs={"token": "token-adulterado"})
    )

    assert "inválido" in response.text


def test_email_taken_between_request_and_confirmation(auth_client, user):
    _ask(auth_client)
    path = _confirm_path()
    UserFactory(email="ana.nova@exemplo.com")

    response = auth_client.post(path)

    assert "passou a ser usado por outra conta" in response.text
    assert User.objects.get(pk=user.pk).email == "ana@exemplo.com"


def test_pages_require_login(client):
    token = "qualquer"
    for url in [CHANGE, reverse("accounts:email_change_confirm", kwargs={"token": token})]:
        response = client.get(url)
        assert response.status_code == 302
        assert response.url.startswith(reverse("accounts:login"))


def test_settings_page_links_to_email_change(auth_client):
    assert f'href="{CHANGE}"' in auth_client.get(reverse("accounts:settings")).text
