"""Lançamentos na busca global (`core.search`): título."""

from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import gettext_lazy as _

from apps.core.search import SearchResult, register_provider

from .selectors import release_list


def _results(user, term, limit):
    return [
        SearchResult(
            release.title,
            release.get_absolute_url(),
            f"{release.artist_profile} · {release.get_kind_display()}",
        )
        for release in release_list(user, q=term)[:limit]
    ]


def register() -> None:
    register_provider(
        _("Lançamentos"),
        _results,
        icon="vinyl",
        order=30,
        more_url=lambda term: f"{reverse('releases:list')}?{urlencode({'q': term})}",
    )
