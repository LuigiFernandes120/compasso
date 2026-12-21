"""Composições na busca global (`core.search`): título, tags e letra."""

from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import gettext_lazy as _

from apps.core.search import SearchResult, register_provider

from .models import Composition
from .selectors import matching


def _results(user, term, limit):
    compositions = matching(Composition.objects.visible_to(user), term)[:limit]
    return [
        SearchResult(
            composition.title,
            composition.get_absolute_url(),
            f"{composition.get_status_display()} · {composition.get_current_stage_display()}",
        )
        for composition in compositions
    ]


def register() -> None:
    register_provider(
        _("Composições"),
        _results,
        icon="music-note-list",
        order=10,
        more_url=lambda term: f"{reverse('compositions:list')}?{urlencode({'q': term})}",
    )
