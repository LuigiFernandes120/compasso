"""Projetos na busca global (`core.search`): nome e descrição."""

from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import gettext_lazy as _

from apps.core.search import SearchResult, register_provider

from .selectors import project_list


def _results(user, term, limit):
    return [
        SearchResult(project.name, project.get_absolute_url())
        for project in project_list(user, term)[:limit]
    ]


def register() -> None:
    register_provider(
        _("Projetos"),
        _results,
        icon="collection",
        order=20,
        more_url=lambda term: f"{reverse('projects:list')}?{urlencode({'q': term})}",
    )
