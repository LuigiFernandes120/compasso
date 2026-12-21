"""
Única fonte de verdade sobre quem pode o quê (docs/permissoes.md).

Views, templates, selectors e serviços perguntam aqui; ninguém compara papéis "na mão".

**Regra provisória (fase 04):** só existe um papel, o de `owner`, dado a quem criou o
objeto. A fase 07 amplia `effective_role` e `visible_q` com memberships, projetos e
empresários, sem mudar quem chama esta API.

Este módulo não importa modelos de outros apps de propósito: os próprios modelos usam
`visible_q`, e um import de volta seria circular.
"""

from enum import StrEnum

from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404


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
    VIEW_FINANCE = "view_finance"
    MANAGE_MEMBERS = "manage_members"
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
    Action.MANAGE_MEMBERS: Role.ADMIN,
    Action.TRASH: Role.OWNER,
    Action.RESTORE: Role.OWNER,
    Action.TRANSFER: Role.OWNER,
}


def visible_q(user) -> Q:
    """
    Filtro com os objetos em que `user` tem algum papel, para uso em QuerySets.

    É a versão "em lote" de `effective_role`: as duas precisam mudar juntas.
    """
    if not user.is_authenticated:
        return Q(pk__in=[])
    return Q(created_by=user)


def effective_role(user, obj) -> Role | None:
    """Maior papel de `user` em `obj`, ou `None` se ele não tem acesso."""
    if not user.is_authenticated:
        return None
    if obj.created_by_id == user.pk:
        return Role.OWNER
    return None


def can(user, action: Action, obj) -> bool:
    role = effective_role(user, obj)
    if role is None:
        return False
    # Na lixeira o item só pode ser restaurado (ou apagado de vez, que usa a mesma regra).
    if getattr(obj, "is_deleted", False) and action != Action.RESTORE:
        return False
    return role.rank >= MINIMUM_ROLE[action].rank


def require(user, action: Action, obj) -> None:
    """
    Garante que `user` pode executar `action`.

    Quem não pode nem ver recebe 404 (não revelamos que o objeto existe); quem vê mas
    não pode agir recebe 403.
    """
    if can(user, action, obj):
        return
    if can(user, Action.VIEW, obj):
        raise PermissionDenied
    raise Http404
