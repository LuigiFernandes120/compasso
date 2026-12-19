import pytest
from django.test import override_settings

pytestmark = [pytest.mark.django_db, pytest.mark.urls("apps.core.tests.urls")]


def test_404_renders_in_portuguese_with_layout(auth_client):
    response = auth_client.get("/endereco-que-nao-existe/")

    assert response.status_code == 404
    assert "404.html" in [t.name for t in response.templates]
    assert "Página não encontrada" in response.text
    assert 'id="cp-sidebar"' in response.text


def test_404_for_visitor(client):
    response = client.get("/endereco-que-nao-existe/")

    assert response.status_code == 404
    assert "Página não encontrada" in response.text


def test_403_renders_in_portuguese_with_layout(auth_client):
    response = auth_client.get("/proibido/")

    assert response.status_code == 403
    assert "403.html" in [t.name for t in response.templates]
    assert "Você não tem permissão" in response.text


@override_settings(DEBUG=False)
def test_500_renders_without_context(client):
    client.raise_request_exception = False

    response = client.get("/quebra/")

    assert response.status_code == 500
    assert "Algo deu errado" in response.content.decode()
