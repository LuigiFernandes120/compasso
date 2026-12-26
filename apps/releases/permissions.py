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
from apps.projects.permissions import composition_manager_links, finance_manager_links


class ReleaseAction(StrEnum):
    VIEW = "release_view"
    EDIT = "release_edit"
    # Desfazer um lançamento já publicado.
    REVERT = "release_revert"
    # Enviar para a lixeira e restaurar.
    DELETE = "release_delete"
    # Orçamento, despesas e retorno (fase 16): só o responsável; o empresário com
    # `can_view_finance` lê.
    VIEW_FINANCE = "release_view_finance"
    EDIT_FINANCE = "release_edit_finance"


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


def finance_q(user) -> Q:
    """Filtro com os lançamentos cujo financeiro `user` pode ver."""
    if not user.is_authenticated:
        return Q(pk__in=[])
    links = finance_manager_links(user).filter(artist_profile=OuterRef("artist_profile"))
    return owned_q(user) | Q(Exists(links))


def allowed_actions(user, release) -> frozenset[ReleaseAction]:
    if not user.is_authenticated:
        return frozenset()
    artist_id = release.artist_profile_id
    membership = _memberships(user).filter(artist_profile=artist_id).first()
    allowed = ROLE_ACTIONS[membership.role] if membership else frozenset()
    if not membership and composition_manager_links(user).filter(artist_profile=artist_id).exists():
        allowed = frozenset({ReleaseAction.VIEW})
    if (
        ReleaseAction.VIEW_FINANCE not in allowed
        and finance_manager_links(user).filter(artist_profile=artist_id).exists()
    ):
        allowed |= {ReleaseAction.VIEW_FINANCE}
    # Na lixeira só resta restaurar.
    return allowed & {ReleaseAction.DELETE} if release.is_deleted else allowed
