"""
Busca de perfis artísticos e participantes, registrada na busca global (`core.search`).

Cada função devolve só o que o usuário pode ver: perfis artísticos de que é membro e
participantes que cadastrou.
"""

from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import gettext_lazy as _

from apps.core.search import SearchResult, icontains_unaccent, register_provider

from .permissions import artist_profiles_for, participants_for

DEFAULT_LIMIT = 10


def search_profiles(user, term: str, limit: int = DEFAULT_LIMIT) -> dict:
    """
    Perfis artísticos e participantes cujo nome contém `term`, sem diferenciar acentos e
    caixa. Termo vazio → nada.
    """
    term = (term or "").strip()
    if not term or not user.is_authenticated:
        return {"artist_profiles": [], "participants": []}
    artists = icontains_unaccent(artist_profiles_for(user), "stage_name", term)
    participants = icontains_unaccent(participants_for(user), "name", term)
    return {
        "artist_profiles": list(artists.order_by("stage_name")[:limit]),
        "participants": list(participants.order_by("name")[:limit]),
    }


def _artist_results(user, term, limit):
    return [
        SearchResult(artist.stage_name, reverse("profiles:artist_detail", args=[artist.pk]))
        for artist in search_profiles(user, term, limit)["artist_profiles"]
    ]


def _participant_results(user, term, limit):
    return [
        SearchResult(
            participant.name,
            reverse("profiles:participant_edit", args=[participant.pk]),
            participant.email,
        )
        for participant in search_profiles(user, term, limit)["participants"]
    ]


def register() -> None:
    register_provider(_("Perfis artísticos"), _artist_results, icon="person-badge", order=40)
    register_provider(
        _("Participantes"),
        _participant_results,
        icon="people",
        order=50,
        more_url=lambda term: f"{reverse('profiles:participant_list')}?{urlencode({'q': term})}",
    )
