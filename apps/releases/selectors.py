"""Consultas de lançamentos."""

from django.db.models import Count, F, QuerySet

from apps.compositions.models import Composition
from apps.compositions.selectors import matching
from apps.core.search import icontains_unaccent
from apps.streaming.models import Platform

from .models import Release, ReleaseTrack

TRACK_RESULTS = 8


def release_list(user, *, q="", status="", kind="", artist=None) -> QuerySet:
    """Lançamentos visíveis ao usuário, filtrados: sem data primeiro, depois os mais novos."""
    qs = icontains_unaccent(Release.objects.visible_to(user), "title", q)
    filters = {"status": status, "kind": kind, "artist_profile": artist}
    qs = qs.filter(**{name: value for name, value in filters.items() if value})
    # A contagem agrupa a consulta, e o Django descarta a ordem padrão do modelo nesse caso.
    return (
        qs.select_related("artist_profile")
        .annotate(track_count=Count("tracks"))
        .order_by(*Release._meta.ordering)
    )


def upcoming_releases(user, limit: int = 5) -> QuerySet:
    """Cartão "Próximos lançamentos": ainda não lançados, os sem data por último."""
    return (
        Release.objects.visible_to(user)
        .exclude(status=Release.Status.RELEASED)
        .select_related("artist_profile")
        .order_by(F("release_date").asc(nulls_last=True), "title", "pk")[:limit]
    )


def releases_with(user, composition) -> QuerySet:
    """Lançamentos com a composição, **só os que o usuário vê**: os demais não vazam."""
    return Release.objects.visible_to(user).filter(tracks__composition=composition)


def tracklist(user, release) -> list[ReleaseTrack]:
    """
    Faixas em ordem, cada uma com `is_visible`: se o usuário pode abrir a composição.

    Uma faixa continua no disco mesmo que ele não veja a música; nesse caso aparece só o
    título, sem link.
    """
    tracks = list(release.tracks.select_related("composition"))
    visible = set(
        Composition.objects.visible_to(user)
        .filter(release_tracks__release=release)
        .values_list("pk", flat=True)
    )
    for track in tracks:
        track.is_visible = track.composition_id in visible
    return tracks


def addable_tracks(user, release, term: str) -> QuerySet:
    """Composições visíveis que ainda não estão no disco (as mais recentes, sem termo)."""
    qs = matching(Composition.objects.visible_to(user), term)
    return qs.exclude(release_tracks__release=release).order_by("-updated_at")[:TRACK_RESULTS]


def platform_urls(release) -> list[tuple[Platform, str]]:
    """Todas as plataformas com o link do lançamento, ou vazio."""
    urls = dict(release.platform_links.values_list("platform_id", "url"))
    return [(platform, urls.get(platform.pk, "")) for platform in Platform.objects.all()]
