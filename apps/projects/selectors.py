"""Consultas de leitura de projetos, membros e convites."""

import uuid

from django.db.models import Count, Q, QuerySet

from apps.compositions.models import Composition
from apps.core.search import icontains_unaccent
from apps.profiles.models import ManagerLink

from .models import Invitation, Membership, Project
from .permissions import Action, Role, allowed_actions, can, manageable_roles, role_q


def project_list(user, term: str = "") -> QuerySet:
    projects = Project.objects.visible_to(user)
    found = icontains_unaccent(projects, "name", term) | icontains_unaccent(
        projects, "description", term
    )
    return found.annotate(
        composition_count=Count(
            "compositions", filter=Q(compositions__deleted_at__isnull=True), distinct=True
        )
    ).order_by("-updated_at", "-pk")


def addable_compositions(user) -> QuerySet:
    """Composições que a pessoa pode colocar num projeto: é proprietária e estão soltas."""
    return (
        Composition.objects.filter(role_q(user, Role.OWNER))
        .filter(project__isnull=True)
        .order_by("title")
    )


def members_of(target) -> list[Membership]:
    """Membros diretos, do maior papel para o menor."""
    members = target.memberships.select_related("user__profile")
    return sorted(members, key=lambda member: -Role(member.role).rank)


def sharing_context(user, target) -> dict:
    """Tudo o que o painel "Compartilhamento" mostra, para composições e projetos."""
    actions = allowed_actions(user, target)
    manageable = manageable_roles(user, target)
    members = members_of(target)
    for member in members:
        member.can_manage = member.role in manageable
    own = next((member for member in members if member.user_id == user.pk), None)

    # Só composições herdam. O nome do projeto aparece apenas para quem pode vê-lo.
    project = None if isinstance(target, Project) else target.project
    inherited = []
    if project and not project.is_deleted:
        inherited = members_of(project)
    can_see_project = bool(project) and can(user, Action.VIEW, project)

    invitations = Invitation.objects.none()
    if manageable:
        invitations = target.invitations.filter(status=Invitation.Status.PENDING)
    return {
        "target": target,
        "target_kind": "projeto" if isinstance(target, Project) else "composicao",
        "members": members,
        "inherited": inherited,
        "parent_project": project if can_see_project else None,
        "can_leave_project": bool(project)
        and (
            Action.TRANSFER in actions
            or (can_see_project and Action.EDIT in actions and can(user, Action.EDIT, project))
        ),
        "manageable_roles": manageable,
        "invitations": [
            {"object": item, "can_manage": item.role in manageable} for item in invitations
        ],
        "can_leave": own is not None and not own.is_owner,
        "transfer_candidates": [member for member in members if not member.is_owner]
        if Action.TRANSFER in actions
        else [],
    }


def open_invitation(token: str) -> Invitation | None:
    """Convite que ainda pode ser aceito, ou `None` (inclusive para token malformado)."""
    try:
        token = uuid.UUID(token)
    except ValueError:
        return None
    invitation = Invitation.objects.filter(token=token).first()
    return invitation if invitation and invitation.is_open else None


def managed_links(user) -> QuerySet:
    """Vínculos ativos do empresário, com o artista fora da lixeira."""
    return (
        ManagerLink.objects.filter(
            manager=user,
            status=ManagerLink.Status.ACTIVE,
            artist_profile__deleted_at__isnull=True,
        )
        .select_related("artist_profile")
        .order_by("artist_profile__stage_name")
    )
