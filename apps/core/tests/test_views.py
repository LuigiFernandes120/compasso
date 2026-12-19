from unittest import mock

import pytest
from django.db import OperationalError
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_home_returns_200(client):
    response = client.get(reverse("core:home"))

    assert response.status_code == 200
    assert "Compasso" in response.text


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
