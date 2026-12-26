"""
Única fonte de verdade sobre quem pode o quê (docs/permissoes.md).

Views, templates, selectors e serviços perguntam aqui; ninguém compara papéis "na mão".

O papel efetivo é o **maior** entre o papel direto, o herdado do projeto e o de leitura
do empresário vinculado. A regra existe em duas formas que precisam mudar juntas:
`effective_role` (um objeto) e `role_q`/`project_role_q` (consultas).

Este módulo só importa modelos dentro das funções: os próprios modelos usam `visible_q`,
e um import no topo seria circular.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from django.core.exceptions import PermissionDenied
from django.db.models import Exists, OuterRef, Q
from django.http import Http404
from django.utils.translation import gettext_lazy as _


class Role(StrEnum):
    """Papéis de acesso, do menor para o maior (a ordem de declaração é a hierarquia)."""

    VIEWER = "viewer"
    COMMENTER = "commenter"
    EDITOR = "editor"
    ADMIN = "admin"
    OWNER = "owner"

    @property
    def rank(self) -> int:
        return list(type(self)).index(self)


ROLE_LABELS = {
    Role.VIEWER: _("Leitor(a)"),
    Role.COMMENTER: _("Comentarista"),
    Role.EDITOR: _("Editor(a)"),
    Role.ADMIN: _("Administrador(a)"),
    Role.OWNER: _("Proprietário(a)"),
}


class Action(StrEnum):
    VIEW = "view"
    COMMENT = "comment"
    EDIT = "edit"
    MANAGE_FILES = "manage_files"
    CREATE_VERSION = "create_version"
    CHANGE_STAGE = "change_stage"
    MANAGE_TASKS = "manage_tasks"
    UPDATE_OWN_TASK = "update_own_task"
    VIEW_RIGHTS = "view_rights"
    EDIT_RIGHTS = "edit_rights"
    # Também liberada, só para leitura, ao empresário com `can_view_finance`.
    VIEW_FINANCE = "view_finance"
    EDIT_FINANCE = "edit_finance"
    MANAGE_MEMBERS = "manage_members"
    # Excluir comentário de outra pessoa; o próprio autor não precisa dela.
    MODERATE_COMMENTS = "moderate_comments"
    TRASH = "trash"
    RESTORE = "restore"
    TRANSFER = "transfer"


# A matriz da seção 3 é "em escada": quem tem um papel pode tudo o que os papéis menores
# podem. Por isso basta guardar o menor papel que permite cada ação.
MINIMUM_ROLE: dict[Action, Role] = {
    Action.VIEW: Role.VIEWER,
    Action.COMMENT: Role.COMMENTER,
    Action.UPDATE_OWN_TASK: Role.COMMENTER,
    Action.EDIT: Role.EDITOR,
    Action.MANAGE_FILES: Role.EDITOR,
    Action.CREATE_VERSION: Role.EDITOR,
    Action.CHANGE_STAGE: Role.EDITOR,
    Action.MANAGE_TASKS: Role.EDITOR,
    Action.VIEW_RIGHTS: Role.EDITOR,
    Action.EDIT_RIGHTS: Role.ADMIN,
    Action.VIEW_FINANCE: Role.ADMIN,
    Action.EDIT_FINANCE: Role.ADMIN,
    Action.MANAGE_MEMBERS: Role.ADMIN,
    Action.MODERATE_COMMENTS: Role.ADMIN,
    Action.TRASH: Role.OWNER,
    Action.RESTORE: Role.OWNER,
    Action.TRANSFER: Role.OWNER,
}


def _roles_from(minimum: Role) -> list[str]:
    return [role.value for role in Role if role.rank >= minimum.rank]


def _memberships(user, minimum: Role):
    from .models import Membership

    return Membership.objects.filter(user=user, role__in=_roles_from(minimum))


def composition_manager_links(user):
    """Vínculos que dão leitura das composições: ativos, com a flag e artista fora da lixeira."""
    from apps.profiles.models import ManagerLink

    return ManagerLink.objects.filter(
        manager=user,
        status=ManagerLink.Status.ACTIVE,
        can_view_compositions=True,
        artist_profile__deleted_at__isnull=True,
    )


def finance_manager_links(user):
    """Vínculos que dão leitura das receitas do artista, com ou sem a das composições."""
    from apps.profiles.models import ManagerLink

    return ManagerLink.objects.filter(
        manager=user,
        status=ManagerLink.Status.ACTIVE,
        can_view_finance=True,
        artist_profile__deleted_at__isnull=True,
    )


def role_q(user, minimum: Role = Role.VIEWER) -> Q:
    """
    Filtro com as **composições** em que o papel efetivo de `user` é pelo menos `minimum`.

    São subconsultas `EXISTS`, e não JOINs: tudo cabe numa consulta só e uma composição
    alcançada por dois caminhos não aparece repetida.
    """
    if not user.is_authenticated:
        return Q(pk__in=[])
    memberships = _memberships(user, minimum)
    q = Q(Exists(memberships.filter(composition=OuterRef("pk")))) | Q(
        # Um projeto na lixeira não dá acesso a ninguém até ser restaurado.
        Exists(memberships.filter(project=OuterRef("project"), project__deleted_at__isnull=True))
    )
    if minimum == Role.VIEWER:
        q |= Q(
            Exists(
                composition_manager_links(user).filter(artist_profile__compositions=OuterRef("pk"))
            )
        )
    return q


def project_role_q(user, minimum: Role = Role.VIEWER) -> Q:
    """Como `role_q`, para **projetos** (neles só vale o papel direto)."""
    if not user.is_authenticated:
        return Q(pk__in=[])
    return Q(Exists(_memberships(user, minimum).filter(project=OuterRef("pk"))))


def action_q(user, action: Action) -> Q:
    """Filtro com as **composições** em que `user` pode executar `action`."""
    q = role_q(user, MINIMUM_ROLE[action])
    if action == Action.VIEW_FINANCE and user.is_authenticated:
        links = finance_manager_links(user)
        q |= Q(Exists(links.filter(artist_profile__compositions=OuterRef("pk"))))
    return q


def project_action_q(user, action: Action) -> Q:
    """Filtro com os **projetos** em que `user` pode executar `action`."""
    return project_role_q(user, MINIMUM_ROLE[action])


def members_who_can(action: Action, composition):
    """
    Pessoas ativas que podem executar `action` em `composition` por papel direto ou herdado.

    Não inclui o empresário vinculado, que só tem leitura: use com ações acima de `VIEW`.
    """
    from django.contrib.auth import get_user_model

    from .models import Membership

    members = Membership.objects.filter(role__in=_roles_from(MINIMUM_ROLE[action])).filter(
        Q(composition=composition)
        | Q(
            project__isnull=False,
            project=composition.project_id,
            project__deleted_at__isnull=True,
        )
    )
    return get_user_model().objects.filter(is_active=True, pk__in=members.values("user"))


# Nomes usados pelos `visible_to` dos QuerySets.
visible_q = role_q
project_visible_q = project_role_q


def effective_role(user, obj) -> Role | None:
    """Maior papel de `user` em `obj` (composição ou projeto), ou `None` sem acesso."""
    from .models import Project

    if not user.is_authenticated:
        return None
    memberships = _memberships(user, Role.VIEWER)
    if isinstance(obj, Project):
        roles = memberships.filter(project=obj)
    else:
        roles = memberships.filter(
            Q(composition=obj)
            | Q(
                project__isnull=False,
                project=obj.project_id,
                project__deleted_at__isnull=True,
            )
        )
    found = [Role(role) for role in roles.values_list("role", flat=True)]
    if found:
        return max(found, key=lambda role: role.rank)
    if (
        not isinstance(obj, Project)
        and composition_manager_links(user).filter(artist_profile__compositions=obj).exists()
    ):
        return Role.VIEWER
    return None


@dataclass(frozen=True)
class Policy:
    """Regras de um modelo cujo papel não vem de `Membership` (ex.: lançamentos)."""

    view: StrEnum  # ação que decide entre 404 (não vê) e 403 (vê, mas não pode)
    allowed_actions: Callable[[object, object], frozenset]


_policies: dict[type, Policy] = {}


def register_policy(model, *, view, allowed_actions) -> None:
    """
    Faz `allowed_actions`, `can` e `require` valerem também para `model`.

    O app dono registra a própria política no `ready()`: `projects` não o importa.
    """
    _policies[model] = Policy(view, allowed_actions)


def _reads_finance_as_manager(user, obj) -> bool:
    from .models import Project

    if not user.is_authenticated or isinstance(obj, Project):
        return False
    return finance_manager_links(user).filter(artist_profile__compositions=obj).exists()


def allowed_actions(user, obj) -> frozenset[StrEnum]:
    """Tudo o que `user` pode fazer em `obj`, calculando o papel uma vez só."""
    if policy := _policies.get(type(obj)):
        return policy.allowed_actions(user, obj)
    role = effective_role(user, obj)
    allowed = {action for action in Action if role and role.rank >= MINIMUM_ROLE[action].rank}
    if Action.VIEW_FINANCE not in allowed and _reads_finance_as_manager(user, obj):
        allowed.add(Action.VIEW_FINANCE)
    # Na lixeira o item só pode ser restaurado (ou apagado de vez, que usa a mesma regra).
    if obj.is_deleted:
        allowed &= {Action.RESTORE}
    return frozenset(allowed)


def can(user, action: StrEnum, obj) -> bool:
    return action in allowed_actions(user, obj)


def require(user, action: StrEnum, obj) -> None:
    """
    Garante que `user` pode executar `action`.

    Quem não pode nem ver recebe 404 (não revelamos que o objeto existe); quem vê mas
    não pode agir recebe 403.
    """
    allowed = allowed_actions(user, obj)
    if action in allowed:
        return
    policy = _policies.get(type(obj))
    if (policy.view if policy else Action.VIEW) in allowed:
        raise PermissionDenied
    raise Http404


def manageable_roles(user, obj) -> list[Role]:
    """
    Papéis que `user` pode conceder, alterar e remover em `obj` (nota da matriz, §3).

    O `owner` nunca entra: ele só muda por transferência de propriedade.
    """
    actions = allowed_actions(user, obj)
    if Action.MANAGE_MEMBERS not in actions:
        return []
    roles = [Role.EDITOR, Role.COMMENTER, Role.VIEWER]
    # Só quem pode transferir (o owner) mexe em administradores.
    return [Role.ADMIN, *roles] if Action.TRANSFER in actions else roles
