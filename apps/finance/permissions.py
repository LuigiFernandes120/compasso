"""
Quem vê e altera despesas (docs/permissoes.md §5).

- pessoal: só a própria pessoa; o empresário de um artista de que ela é membro lê;
- lançamento: o responsável pelo perfil artístico; o empresário dele lê;
- projeto: proprietário e administrador do projeto.

A regra existe em duas formas que precisam mudar juntas: `allowed_expense_actions` (uma
despesa) e os filtros `visible_q`/`editable_q` (consultas).
"""

from enum import StrEnum

from django.db.models import Q

from apps.profiles.models import ArtistMember, ArtistProfile
from apps.projects.models import Project
from apps.projects.permissions import Action, can, finance_manager_links, project_action_q
from apps.releases.models import Release
from apps.releases.permissions import ReleaseAction, finance_q, owned_q

from .models import Expense


class ExpenseAction(StrEnum):
    VIEW = "expense_view"
    EDIT = "expense_edit"
    # Enviar para a lixeira e restaurar.
    DELETE = "expense_delete"


# Modelo do alvo → (ação para ler, ação para alterar) o financeiro dele.
TARGET_ACTIONS = {
    Release: (ReleaseAction.VIEW_FINANCE, ReleaseAction.EDIT_FINANCE),
    Project: (Action.VIEW_FINANCE, Action.EDIT_FINANCE),
}


def _managed_people(user):
    """Membros dos artistas cujo financeiro `user` acompanha como empresário."""
    artists = finance_manager_links(user).values("artist_profile")
    return ArtistMember.objects.filter(artist_profile__in=artists).values("user")


def releases_with_finance(user):
    return Release.objects.filter(finance_q(user))


def releases_to_edit(user):
    return Release.objects.filter(owned_q(user))


def projects_with_finance(user):
    return Project.objects.filter(project_action_q(user, Action.VIEW_FINANCE))


def artists_with_finance(user):
    """Perfis (fora da lixeira) de que `user` é responsável ou empresário com a permissão."""
    owned = ArtistMember.objects.filter(user=user, role=ArtistMember.Role.OWNER)
    return ArtistProfile.objects.filter(
        Q(pk__in=owned.values("artist_profile"))
        | Q(pk__in=finance_manager_links(user).values("artist_profile"))
    )


def visible_q(user) -> Q:
    # Com o lançamento ou o projeto na lixeira, as despesas somem junto e voltam com ele.
    return (
        Q(scope=Expense.Scope.PERSONAL, owner=user)
        | Q(scope=Expense.Scope.PERSONAL, owner__in=_managed_people(user))
        | Q(release__in=releases_with_finance(user))
        | Q(project__in=projects_with_finance(user))
    )


def editable_q(user) -> Q:
    return (
        Q(scope=Expense.Scope.PERSONAL, owner=user)
        | Q(release__in=releases_to_edit(user))
        # No projeto, quem vê o financeiro também o altera.
        | Q(project__in=Project.objects.filter(project_action_q(user, Action.EDIT_FINANCE)))
    )


def allowed_expense_actions(user, expense) -> frozenset[ExpenseAction]:
    if not user.is_authenticated:
        return frozenset()
    if expense.scope == Expense.Scope.PERSONAL:
        edits = expense.owner_id == user.pk
        views = edits or _managed_people(user).filter(user=expense.owner_id).exists()
    else:
        target = expense.target
        view, edit = TARGET_ACTIONS[type(target)]
        edits, views = can(user, edit, target), can(user, view, target)
    if expense.is_deleted:
        # Na lixeira só resta restaurar.
        return frozenset({ExpenseAction.DELETE}) if edits else frozenset()
    if edits:
        return frozenset(ExpenseAction)
    return frozenset({ExpenseAction.VIEW}) if views else frozenset()
