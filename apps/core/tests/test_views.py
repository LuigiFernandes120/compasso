from unittest import mock

import pytest
from django.db import OperationalError
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_home_returns_200(client):
    response = client.get(reverse("core:home"))

    assert response.status_code == 200
    assert "Compasso" in response.text


def test_home_for_visitor_shows_landing_with_login(client):
    response = client.get(reverse("core:home"))

    assert "core/landing.html" in [t.name for t in response.templates]
    assert "Entrar" in response.text
    assert "Criar conta" in response.text
    assert 'href="/conta/entrar/"' in response.text
    assert 'href="/conta/cadastro/"' in response.text


def test_home_for_user_shows_dashboard_placeholders(auth_client):
    response = auth_client.get(reverse("core:home"))

    assert response.status_code == 200
    assert "core/dashboard.html" in [t.name for t in response.templates]
    for title in [
        "Músicas em andamento",
        "Minhas tarefas pendentes",
        "Próximos prazos",
        "Notificações recentes",
        "Resumo de métricas",
        "Próximos lançamentos",
    ]:
        assert title in response.text


def test_layout_has_sidebar_theme_toggle_and_htmx_csrf(auth_client):
    html = auth_client.get(reverse("core:home")).text

    assert '<html lang="pt-br">' in html
    assert 'id="cp-sidebar"' in html
    assert 'data-theme-value="dark"' in html
    assert 'hx-headers=\'{"X-CSRFToken": "' in html
    assert 'aria-current="page"' in html  # "Início" marcado como ativo
    # O script que aplica o tema fica no <head>, antes do CSS e sem `defer`: evita o "flash".
    head = html.split("</head>")[0]
    assert '<script src="/static/js/theme-init.js"></script>' in head
    assert head.index("theme-init.js") < head.index("bootstrap.min.css")


@pytest.mark.parametrize("logged_in", [False, True])
def test_pages_do_not_load_external_resources(client, user, logged_in):
    if logged_in:
        client.force_login(user)

    html = client.get(reverse("core:home")).text

    # Nenhum CSS/JS/fonte de CDN (AGENTS.md §2): só caminhos locais.
    for marker in ('src="http', "src='http", 'href="http', "href='http", "//cdn"):
        assert marker not in html


def test_health_ok_with_database(client):
    response = client.get(reverse("core:health"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    assert reverse("core:health") == "/saude/"


def test_health_returns_503_when_database_fails(client):
    # Simula o banco fora do ar: abrir o cursor dispara o erro do driver.
    with mock.patch(
        "apps.core.views.connection.cursor", side_effect=OperationalError("banco fora")
    ):
        response = client.get(reverse("core:health"))

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "error"}


def test_health_rejects_post(client):
    assert client.post(reverse("core:health")).status_code == 405
