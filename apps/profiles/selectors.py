"""Consultas de perfis: links de plataformas e o que a página pública mostra."""

from django.db.models import Exists, OuterRef, Prefetch, QuerySet

from .models import ArtistMember, ArtistProfile, ManagerLink, PlatformLink


def platform_urls(target) -> list[tuple]:
    """Todas as plataformas com o link de `target` (artista ou lançamento), ou vazio."""
    from apps.streaming.models import Platform

    urls = dict(target.platform_links.values_list("platform_id", "url"))
    return [(platform, urls.get(platform.pk, "")) for platform in Platform.objects.all()]


def public_artists() -> QuerySet:
    """
    **Única** definição de "perfil público", para as páginas e para as imagens.

    `objects` já deixa a lixeira de fora.
    """
    return ArtistProfile.objects.filter(is_public=True, moderated_hidden=False)


def public_releases(artist) -> QuerySet:
    """Só o que já foi lançado (D-014), do mais novo para o mais antigo."""
    from apps.releases.models import Release

    return Release.objects.filter(artist_profile=artist, status=Release.Status.RELEASED).order_by(
        "-release_date", "title", "pk"
    )


def public_page(artist) -> dict:
    """
    O que a página pública de `artist` mostra.

    O template recebe só estes valores, e não o perfil: um bloco desligado nem chega a ele,
    e um campo novo do modelo não aparece por engano.
    """
    links = PlatformLink.objects.select_related("platform")
    releases = public_releases(artist).prefetch_related(Prefetch("platform_links", links))
    return {
        "name": artist.stage_name,
        "slug": artist.slug,
        "has_photo": artist.show_photo and bool(artist.photo),
        "bio": artist.bio.strip() if artist.show_bio else "",
        "genres": [genre.name for genre in artist.genres.all()] if artist.show_genres else [],
        "links": list(links.filter(artist_profile=artist)) if artist.show_links else [],
        "releases": [
            {
                "pk": release.pk,
                "title": release.title,
                "kind": release.get_kind_display(),
                # Texto: como número, a localização escreveria "2.024".
                "year": str(release.release_date.year) if release.release_date else "",
                "has_cover": bool(release.cover),
                "links": list(release.platform_links.all()),
            }
            for release in (releases if artist.show_discography else ())
        ],
    }


def expense_links_of(member: ArtistMember):
    """
    Empresários ativos com acesso ao financeiro do artista, para `member` decidir se cada um
    vê as despesas pessoais dele; `allowed` traz a escolha atual.
    """
    chosen = ManagerLink.expense_members.through.objects.filter(
        managerlink=OuterRef("pk"), artistmember=member
    )
    return (
        ManagerLink.objects.filter(
            artist_profile=member.artist_profile_id,
            status=ManagerLink.Status.ACTIVE,
            can_view_finance=True,
        )
        .select_related("manager")
        .annotate(allowed=Exists(chosen))
    )
