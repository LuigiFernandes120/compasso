"""
Acesso a perfis artísticos (docs/permissoes.md §5, "Perfil artístico").

Membros (`owner` ou `member`) veem o perfil; só o `owner` edita, define o que é público,
gerencia membros e vínculos com empresários. Seguindo a regra geral do projeto:
quem não pode ver recebe **404**; quem vê mas não pode agir recebe **403**.

O papel de acesso em composições e projetos (owner/admin/editor...) é outra coisa e
mora em `apps.projects.permissions` (fases 04 e 07).
"""

from django.core.exceptions import PermissionDenied
from django.http import Http404

from .models import ArtistMember, ArtistProfile, Participant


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
