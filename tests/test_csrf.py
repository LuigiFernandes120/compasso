"""CSRF: nenhum formulário sem token e nenhuma view isenta (fase 20, tarefa 20.4)."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client
from django.urls import URLResolver, get_resolver, reverse

from apps.compositions.tests.factories import CompositionFactory

TEMPLATES = [
    path
    for folder in ("templates", "apps")
    for path in (Path(settings.BASE_DIR) / folder).rglob("*.html")
]


def _callbacks(resolver):
    for pattern in resolver.url_patterns:
        if isinstance(pattern, URLResolver):
            yield from _callbacks(pattern)
        else:
            yield pattern.callback


def test_every_post_form_has_the_token():
    assert len(TEMPLATES) > 100
    for path in TEMPLATES:
        for form in re.findall(r"<form\b.*?</form>", path.read_text(encoding="utf-8"), re.S):
            if re.search(r'^<form[^>]*method="post"', form, re.I):
                # `{% crispy %}` põe o token sozinho.
                assert "csrf_token" in form or "{% crispy" in form, (path, form[:120])


def test_no_view_is_exempt():
    exempt = [view for view in _callbacks(get_resolver()) if getattr(view, "csrf_exempt", False)]

    assert exempt == []


@pytest.mark.django_db
def test_htmx_request_needs_the_header(user):
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    song = CompositionFactory(by=user)
    url = reverse("compositions:section_add", args=[song.pk])
    data = {"kind": "verse", "label": "", "text": "x"}

    assert client.post(url, data, headers={"HX-Request": "true"}).status_code == 403
    assert not song.lyric_sections.exists()

    # O mesmo token que `base.html` põe em `hx-headers`, no <body>.
    page = client.get(reverse("core:home")).text
    token = re.search(r'hx-headers=\'{"X-CSRFToken": "(\w+)"}', page).group(1)
    sent = client.post(url, data, headers={"HX-Request": "true", "X-CSRFToken": token})
    assert sent.status_code == 200
    assert song.lyric_sections.count() == 1
