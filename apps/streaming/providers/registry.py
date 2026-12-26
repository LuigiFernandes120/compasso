"""Provedores disponíveis, por slug da plataforma."""

from .base import StreamingProvider

_providers: dict[str, StreamingProvider] = {}


def register(provider: StreamingProvider, *, replace: bool = False) -> None:
    """`replace=True` é para trocar o provedor vazio de uma plataforma pelo real."""
    if provider.slug in _providers and not replace:
        raise ValueError(f"Já existe um provedor para {provider.slug!r}.")
    _providers[provider.slug] = provider


def get_provider(slug: str) -> StreamingProvider:
    """Lança `KeyError` se a plataforma não tiver provedor."""
    return _providers[slug]


def all_providers() -> list[StreamingProvider]:
    return sorted(_providers.values(), key=lambda provider: provider.display_name)
