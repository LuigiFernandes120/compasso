from importlib import import_module

import pytest
from django.apps import apps
from django.urls import reverse
from django.utils import timezone

from apps.accounts.forms import SignUpForm
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

DATA = {
    "email": "nova@exemplo.com",
    "full_name": "Nova Pessoa",
    "password1": "melodia-forte-2026",
    "password2": "melodia-forte-2026",
}


def test_signup_requires_the_terms(client):
    response = client.post(reverse("accounts:signup"), DATA)

    assert "é preciso aceitar os termos" in response.text
    assert not User.objects.exists()


def test_signup_records_date_and_version(client, settings):
    settings.TERMS_VERSION = "7.3"
    before = timezone.now()

    client.post(reverse("accounts:signup"), {**DATA, "accept_terms": "on"})

    user = User.objects.get()
    assert before <= user.terms_accepted_at <= timezone.now()
    assert user.terms_version == "7.3"


def test_signup_links_to_both_pages(client):
    html = client.get(reverse("accounts:signup")).text

    assert 'href="/termos/"' in html
    assert 'href="/privacidade/"' in html


def test_backfill_uses_the_signup_date():
    old, recent = UserFactory(), UserFactory(terms_accepted_at=timezone.now(), terms_version="1.0")
    accepted = recent.terms_accepted_at

    import_module("apps.accounts.migrations.0003_backfill_terms").backfill(apps, None)

    old.refresh_from_db()
    recent.refresh_from_db()
    assert (old.terms_accepted_at, old.terms_version) == (old.date_joined, "")
    assert recent.terms_accepted_at == accepted


@pytest.mark.parametrize("name", ["terms", "privacy"])
def test_legal_pages_are_open_and_carry_the_notice(client, name):
    address = reverse(f"core:{name}")

    response = client.get(address)
    assert response.status_code == 200
    assert "não constitui aconselhamento jurídico" in response.text
    assert "modelo" in response.text

    client.force_login(UserFactory(onboarding_completed=False))
    assert client.get(address).status_code == 200


def test_footer_links_to_the_pages(client, auth_client):
    for html in (client.get("/").text, auth_client.get("/").text):
        assert 'href="/termos/"' in html
        assert 'href="/privacidade/"' in html


def test_reserved_domain_is_refused():
    form = SignUpForm({**DATA, "email": "removido-1@INVALID.local", "accept_terms": "on"})

    assert "email" in form.errors
