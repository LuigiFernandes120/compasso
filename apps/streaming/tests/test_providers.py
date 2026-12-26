"""Interface de provedores: registro, provedores vazios e o comando sync_metrics."""

from datetime import date
from io import StringIO

import pytest
from django.core.management import call_command

from apps.streaming.models import MetricType, Platform
from apps.streaming.providers import registry
from apps.streaming.providers.base import (
    MetricData,
    ProviderNotConfiguredError,
    StreamingProvider,
)

MARCH = date(2026, 3, 1)


class FakeProvider(StreamingProvider):
    slug = "falsa"
    display_name = "Falsa"
    capabilities = frozenset({MetricType.FOLLOWERS})

    def is_configured(self):
        return True

    def fetch_metrics(self, target, start, end):
        yield MetricData(MetricType.FOLLOWERS, start, 10)


@pytest.fixture
def providers(monkeypatch):
    """Cópia do registro: o que o teste registrar não vaza para os outros."""
    monkeypatch.setattr(registry, "_providers", dict(registry._providers))
    return registry


def test_register_and_find(providers):
    fake = FakeProvider()
    providers.register(fake)

    assert providers.get_provider("falsa") is fake and fake in providers.all_providers()
    data = list(fake.fetch_metrics(None, MARCH, MARCH))
    assert data == [MetricData(MetricType.FOLLOWERS, MARCH, 10, "month")]


def test_duplicate_is_refused_unless_replacing(providers):
    providers.register(FakeProvider())
    with pytest.raises(ValueError, match="falsa"):
        providers.register(FakeProvider())

    newer = FakeProvider()
    providers.register(newer, replace=True)
    assert providers.get_provider("falsa") is newer
    with pytest.raises(KeyError):
        providers.get_provider("inexistente")


def test_the_contract_is_abstract():
    with pytest.raises(TypeError):
        StreamingProvider()


@pytest.mark.django_db
def test_every_platform_has_a_stub():
    stubs = {provider.slug: provider for provider in registry.all_providers()}

    assert set(stubs) == set(Platform.objects.values_list("slug", flat=True))
    for stub in stubs.values():
        assert stub.is_configured() is False and stub.capabilities == frozenset()
        with pytest.raises(ProviderNotConfiguredError, match=stub.display_name):
            stub.fetch_metrics(None, MARCH, MARCH)


def test_sync_metrics(providers):
    out = StringIO()
    call_command("sync_metrics", stdout=out)
    assert "Spotify (spotify): não configurado" in out.getvalue()
    assert out.getvalue().rstrip().endswith("Nenhum provedor configurado.")

    providers.register(FakeProvider())
    out = StringIO()
    call_command("sync_metrics", stdout=out)
    assert "Falsa (falsa): configurado" in out.getvalue()
    assert "1 provedor(es) configurado(s)" in out.getvalue()
