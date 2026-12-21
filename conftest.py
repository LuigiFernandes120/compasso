"""Fixtures compartilhadas por todos os testes do projeto."""

import pytest

from apps.accounts.tests.factories import UserFactory

PASSWORD = "senha-forte-123"


@pytest.fixture
def user(db):
    return UserFactory(email="ana@exemplo.com", full_name="Ana Souza")


@pytest.fixture
def other_user(db):
    return UserFactory(email="bruno@exemplo.com", full_name="Bruno Lima")


@pytest.fixture
def auth_client(client, user):
    """Cliente de teste já autenticado como `user`."""
    client.force_login(user)
    return client


@pytest.fixture(autouse=True)
def _clear_cache():
    """Cache limpo em cada teste: os contadores de login (throttle) não vazam entre testes."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def media_root(settings, tmp_path):
    """MEDIA_ROOT só deste teste: permite conferir exatamente o que foi gravado."""
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.MEDIA_ROOT.mkdir()
    return settings.MEDIA_ROOT
