"""
Provedor de busca de perfis (fase 03, tarefa 03.9).

A busca global (`core.search`) passa a reunir os provedores dos apps na fase 04; esta
função já devolve o que o usuário pode ver, para ser registrada lá.
"""

from apps.core.search import icontains_unaccent

from .models import Participant
from .permissions import artist_profiles_for

DEFAULT_LIMIT = 10


def search_profiles(user, term: str, limit: int = DEFAULT_LIMIT) -> dict:
    """
    Perfis artísticos (dos quais o usuário é membro) e participantes (que ele cadastrou)
    cujo nome contém `term`, sem diferenciar acentos e caixa. Termo vazio → nada.
    """
    term = (term or "").strip()
    if not term or not user.is_authenticated:
        return {"artist_profiles": [], "participants": []}
    artists = icontains_unaccent(artist_profiles_for(user), "stage_name", term)
    participants = icontains_unaccent(Participant.objects.filter(created_by=user), "name", term)
    return {
        "artist_profiles": list(artists.order_by("stage_name")[:limit]),
        "participants": list(participants.order_by("name")[:limit]),
    }
