"""
Acesso a perfis artísticos (docs/permissoes.md §5, "Perfil artístico").

Membros (`owner` ou `member`) veem o perfil; só o `owner` edita, define o que é público,
gerencia membros e vínculos com empresários. Seguindo a regra geral do projeto:
quem não pode ver recebe **404**; quem vê mas não pode agir recebe **403**.

O papel de acesso em composições e projetos (owner/admin/editor...) é outra coisa e
mora em `apps.projects.permissions` (fases 04 e 07).
"""

from enum import StrEnum

from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404

from .models import ArtistMember, ArtistProfile, ManagerLink, Participant


def artist_profiles_for(user):
    """Perfis artísticos (fora da lixeira) dos quais o usuário é membro."""
    if not user.is_authenticated:
        return ArtistProfile.objects.none()
    return ArtistProfile.objects.filter(memberships__user=user).distinct()


def get_membership_or_404(user, artist_pk) -> ArtistMember:
    """Vínculo do usuário com o perfil; não-membro ou perfil na lixeira → 404."""
    membership = (
        ArtistMember.objects.select_related("artist_profile")
        .filter(
            artist_profile_id=artist_pk,
            artist_profile__deleted_at__isnull=True,
            user=user,
        )
        .first()
    )
    if membership is None:
        raise Http404
    return membership


def require_artist_owner(user, artist_pk) -> ArtistProfile:
    """Perfil para uma ação de responsável: não-membro → 404; membro comum → 403."""
    membership = get_membership_or_404(user, artist_pk)
    if not membership.is_owner:
        raise PermissionDenied
    return membership.artist_profile


def participants_for(user):
    """
    Participantes que o usuário administra: os que ele cadastrou (DA-027).

    Nas composições compartilhadas, os créditos mostram só o nome dos participantes de
    outras pessoas: o e-mail deles continua restrito a quem os cadastrou (DA-053).
    """
    return Participant.objects.filter(created_by=user)


# --- Ações sobre o perfil artístico (fase 11) -------------------------------------------
# Registradas em `apps.projects.permissions` (ProfilesConfig.ready), para que as telas usem
# os mesmos `can` e `require` das composições e dos lançamentos (DA-067).


class ArtistAction(StrEnum):
    VIEW_METRICS = "artist_view_metrics"
    EDIT_METRICS = "artist_edit_metrics"


def allowed_artist_actions(user, artist) -> frozenset[ArtistAction]:
    """Membros veem as métricas, o responsável as edita e o empresário com a flag as lê."""
    if not user.is_authenticated or artist.is_deleted:
        return frozenset()
    membership = ArtistMember.objects.filter(artist_profile=artist, user=user).first()
    if membership:
        return frozenset(ArtistAction) if membership.is_owner else {ArtistAction.VIEW_METRICS}
    if metric_links(user).filter(artist_profile=artist).exists():
        return frozenset({ArtistAction.VIEW_METRICS})
    return frozenset()


def metric_links(user):
    """Vínculos ativos de empresário que liberam as métricas do artista."""
    return ManagerLink.objects.filter(
        manager=user, status=ManagerLink.Status.ACTIVE, can_view_metrics=True
    )


def artists_with_metrics_for(user):
    """Perfis (fora da lixeira) cujas métricas `user` pode ver."""
    if not user.is_authenticated:
        return ArtistProfile.objects.none()
    return ArtistProfile.objects.filter(
        Q(memberships__user=user) | Q(pk__in=metric_links(user).values("artist_profile"))
    ).distinct()


def artists_with_editable_metrics_for(user):
    """Perfis (fora da lixeira) em que `user` pode editar métricas: a forma em consulta de
    `ArtistAction.EDIT_METRICS`. As duas precisam mudar juntas."""
    if not user.is_authenticated:
        return ArtistProfile.objects.none()
    owned = ArtistMember.objects.filter(user=user, role=ArtistMember.Role.OWNER)
    return ArtistProfile.objects.filter(pk__in=owned.values("artist_profile"))
