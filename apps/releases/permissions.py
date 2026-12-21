"""
Acesso a lançamentos (docs/permissoes.md §5, "Lançamentos").

O papel vem do **perfil artístico**, e não de um `Membership`: membros veem e editam, o
responsável também exclui e desfaz um lançamento publicado, e o empresário com
`can_view_compositions` só lê. A política é registrada em `apps.projects.permissions`
(ver `ReleasesConfig.ready`), então as telas usam os mesmos `can` e `require` de sempre.
"""

from enum import StrEnum

from django.db.models import Exists, OuterRef, Q

from apps.profiles.models import ArtistMember
from apps.projects.permissions import composition_manager_links


class ReleaseAction(StrEnum):
    VIEW = "release_view"
    EDIT = "release_edit"
    # Desfazer um lançamento já publicado.
    REVERT = "release_revert"
    # Enviar para a lixeira e restaurar.
    DELETE = "release_delete"


ROLE_ACTIONS = {
    ArtistMember.Role.MEMBER: frozenset({ReleaseAction.VIEW, ReleaseAction.EDIT}),
    ArtistMember.Role.OWNER: frozenset(ReleaseAction),
}


def _memberships(user):
    # Com o artista na lixeira, os lançamentos dele somem junto e voltam com ele.
    return ArtistMember.objects.filter(user=user, artist_profile__deleted_at__isnull=True)


def visible_q(user) -> Q:
    """Filtro com os lançamentos que `user` vê (a lixeira é tratada por quem chama)."""
    if not user.is_authenticated:
        return Q(pk__in=[])
    artist = OuterRef("artist_profile")
    return Q(Exists(_memberships(user).filter(artist_profile=artist))) | Q(
        Exists(composition_manager_links(user).filter(artist_profile=artist))
    )


def owned_q(user) -> Q:
    """Filtro com os lançamentos dos artistas pelos quais `user` é responsável."""
    owned = _memberships(user).filter(role=ArtistMember.Role.OWNER)
    return Q(Exists(owned.filter(artist_profile=OuterRef("artist_profile"))))


def allowed_actions(user, release) -> frozenset[ReleaseAction]:
    if not user.is_authenticated:
        return frozenset()
    artist_id = release.artist_profile_id
    membership = _memberships(user).filter(artist_profile=artist_id).first()
    if membership:
        allowed = ROLE_ACTIONS[membership.role]
    elif composition_manager_links(user).filter(artist_profile=artist_id).exists():
        allowed = frozenset({ReleaseAction.VIEW})
    else:
        return frozenset()
    # Na lixeira só resta restaurar.
    return allowed & {ReleaseAction.DELETE} if release.is_deleted else allowed
