"""Cabeçalhos de segurança (docs/seguranca.md)."""

import pytest
from django.http import HttpResponse
from django.urls import reverse

from apps.core.middleware import CONTENT_SECURITY_POLICY, ContentSecurityPolicyMiddleware


def answer(rf, status=200, headers=None):
    middleware = ContentSecurityPolicyMiddleware(
        lambda request: HttpResponse(status=status, headers=headers)
    )
    return middleware(rf.get("/"))


def directives() -> dict[str, str]:
    pairs = (part.split(" ", 1) for part in CONTENT_SECURITY_POLICY.split("; "))
    return dict(pairs)


def test_scripts_only_from_the_site():
    """Nada embutido, nem `eval`: é o que barra um trecho injetado."""
    assert directives()["script-src"] == "'self'"
    assert directives()["object-src"] == "'none'"
    assert directives()["frame-ancestors"] == "'none'"


@pytest.mark.parametrize("status", [200, 302, 403, 404, 500])
def test_policy_in_every_answer(rf, settings, status):
    settings.DEBUG = False

    assert answer(rf, status)["Content-Security-Policy"] == CONTENT_SECURITY_POLICY


def test_debug_error_page_keeps_its_scripts(rf, settings):
    settings.DEBUG = True

    assert "Content-Security-Policy" not in answer(rf, 500)
    assert "Content-Security-Policy" in answer(rf, 404)


def test_view_may_set_its_own_policy(rf):
    own = {"Content-Security-Policy": "default-src 'none'"}

    assert answer(rf, headers=own)["Content-Security-Policy"] == "default-src 'none'"


@pytest.mark.django_db
def test_other_security_headers(client):
    response = client.get(reverse("accounts:login"))

    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["X-Frame-Options"] == "DENY"
    assert response["Referrer-Policy"] == "same-origin"
