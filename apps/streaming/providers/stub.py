"""Provedor vazio das seis plataformas iniciais: ocupa o lugar até existir um real."""

from datetime import date

from .base import MetricData, ProviderNotConfiguredError, StreamingProvider
from .registry import register

PLATFORMS = {
    "spotify": "Spotify",
    "youtube_music": "YouTube Music",
    "apple_music": "Apple Music",
    "deezer": "Deezer",
    "amazon_music": "Amazon Music",
    "soundcloud": "SoundCloud",
}


class NotImplementedProvider(StreamingProvider):
    def __init__(self, slug: str, display_name: str):
        self.slug, self.display_name = slug, display_name

    def is_configured(self) -> bool:
        return False

    def fetch_metrics(self, target, start: date, end: date) -> list[MetricData]:
        raise ProviderNotConfiguredError(f"{self.display_name}: integração não implementada.")


def register_stubs() -> None:
    for slug, name in PLATFORMS.items():
        # replace: o `ready()` pode rodar mais de uma vez no mesmo processo.
        register(NotImplementedProvider(slug, name), replace=True)
