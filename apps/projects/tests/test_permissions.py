import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import Http404

from apps.compositions.models import Composition
from apps.compositions.tests.factories import CompositionFactory
from apps.projects import permissions
from apps.projects.permissions import MINIMUM_ROLE, Action, Role, can, effective_role, require

pytestmark = pytest.mark.django_db

# Linhas da matriz de docs/permissoes.md §3, com o menor papel que tem ✔.
VIEWER_UP = {Action.VIEW}
COMMENTER_UP = {Action.COMMENT, Action.UPDATE_OWN_TASK}
EDITOR_UP = {
    Action.EDIT,
    Action.MANAGE_FILES,
    Action.CREATE_VERSION,
    Action.CHANGE_STAGE,
    Action.MANAGE_TASKS,
    Action.VIEW_RIGHTS,
}
ADMIN_UP = {Action.EDIT_RIGHTS, Action.VIEW_FINANCE, Action.MANAGE_MEMBERS}
ALLOWED = {
    Role.VIEWER: VIEWER_UP,
    Role.COMMENTER: VIEWER_UP | COMMENTER_UP,
    Role.EDITOR: VIEWER_UP | COMMENTER_UP | EDITOR_UP,
    Role.ADMIN: VIEWER_UP | COMMENTER_UP | EDITOR_UP | ADMIN_UP,
    Role.OWNER: set(Action),
}


@pytest.fixture
def composition(user):
    return CompositionFactory(by=user)


def test_every_action_has_a_minimum_role():
    assert set(MINIMUM_ROLE) == set(Action)


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("action", list(Action))
def test_matrix(monkeypatch, composition, user, role, action):
    # Nesta fase só existe `owner`; simulamos os demais papéis para fixar a matriz já.
    monkeypatch.setattr(permissions, "effective_role", lambda u, o: role)

    assert can(user, action, composition) is (action in ALLOWED[role])


def test_creator_is_owner_and_others_have_no_role(composition, user, other_user):
    assert effective_role(user, composition) == Role.OWNER
    assert effective_role(other_user, composition) is None
    assert effective_role(AnonymousUser(), composition) is None


def test_platform_staff_does_not_see_content(composition, other_user):
    other_user.is_staff = other_user.is_superuser = True

    assert not can(other_user, Action.VIEW, composition)
    assert not Composition.objects.visible_to(other_user).exists()


def test_require_404_without_access_and_403_without_permission(
    monkeypatch, composition, user, other_user
):
    require(user, Action.TRASH, composition)
    with pytest.raises(Http404):
        require(other_user, Action.VIEW, composition)

    monkeypatch.setattr(permissions, "effective_role", lambda u, o: Role.VIEWER)
    with pytest.raises(PermissionDenied):
        require(other_user, Action.EDIT, composition)


def test_trashed_object_only_allows_restore(composition, user, other_user):
    composition.soft_delete()

    assert [action for action in Action if can(user, action, composition)] == [Action.RESTORE]
    with pytest.raises(Http404):
        require(user, Action.EDIT, composition)
    assert not can(other_user, Action.RESTORE, composition)


def test_visible_to_matches_effective_role(composition, user, other_user):
    trashed = CompositionFactory(by=user)
    trashed.soft_delete()
    CompositionFactory(by=other_user)

    assert list(Composition.objects.visible_to(user)) == [composition]
    assert list(Composition.all_objects.visible_to(user)) == [composition]
    assert not Composition.objects.visible_to(AnonymousUser()).exists()
