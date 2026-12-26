from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import Http404

from apps.compositions.models import Composition
from apps.compositions.tests.factories import CompositionFactory
from apps.profiles import services as profile_services
from apps.profiles.models import ManagerLink
from apps.projects.models import Membership, Project
from apps.projects.permissions import (
    MINIMUM_ROLE,
    Action,
    Role,
    action_q,
    can,
    effective_role,
    manageable_roles,
    require,
    role_q,
)

from .factories import ProjectFactory, join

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
ADMIN_UP = {
    Action.EDIT_RIGHTS,
    Action.VIEW_FINANCE,
    Action.EDIT_FINANCE,
    Action.MANAGE_MEMBERS,
    Action.MODERATE_COMMENTS,
}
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


@pytest.fixture
def project(user):
    return ProjectFactory(by=user)


# --- Matriz ----------------------------------------------------------------------------


def test_every_action_has_a_minimum_role():
    assert set(MINIMUM_ROLE) == set(Action)


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("action", list(Action))
@pytest.mark.parametrize("kind", ["composition", "project"])
def test_matrix(request, other_user, kind, role, action):
    target = request.getfixturevalue(kind)
    if role == Role.OWNER:
        target.memberships.all().delete()
    join(target, other_user, role)

    allowed = action in ALLOWED[role]

    assert can(other_user, action, target) is allowed
    # A tabela literal acima e a constante da implementação precisam concordar.
    assert allowed is (role.rank >= MINIMUM_ROLE[action].rank)


# Linha da tabela de docs/permissoes.md §3 → ações correspondentes.
DOC_ROWS = {
    "Ver composição, letra": [Action.VIEW],
    "Comentar": [Action.COMMENT],
    "Editar metadados e letra": [Action.EDIT],
    "Enviar/remover arquivos": [Action.MANAGE_FILES],
    "Criar/restaurar versão": [Action.CREATE_VERSION],
    "Mudar etapa": [Action.CHANGE_STAGE],
    "Criar/editar/excluir tarefas": [Action.MANAGE_TASKS],
    "Mudar status das": [Action.UPDATE_OWN_TASK],
    "Ver divisão": [Action.VIEW_RIGHTS],
    "Editar divisão": [Action.EDIT_RIGHTS],
    "Ver financeiro": [Action.VIEW_FINANCE],
    "Lançar receitas": [Action.EDIT_FINANCE],
    "Convidar/remover": [Action.MANAGE_MEMBERS],
    "Excluir comentário": [Action.MODERATE_COMMENTS],
    "Enviar para a lixeira": [Action.TRASH],
    "Restaurar da lixeira": [Action.RESTORE, Action.TRANSFER],
}


def test_documentation_table_matches_the_code():
    text = (Path(settings.BASE_DIR) / "docs/permissoes.md").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if "✔" in line and line.startswith("|")]
    columns = [Role.OWNER, Role.ADMIN, Role.EDITOR, Role.COMMENTER, Role.VIEWER]

    assert len(lines) == len(DOC_ROWS)
    for (label, actions), line in zip(DOC_ROWS.items(), lines, strict=True):
        _empty, title, *cells, _end = [cell.strip() for cell in line.split("|")]
        assert title.startswith(label)
        documented = {role for role, cell in zip(columns, cells, strict=True) if "✔" in cell}
        for action in actions:
            assert documented == {role for role in Role if role.rank >= MINIMUM_ROLE[action].rank}


# --- Papel efetivo ---------------------------------------------------------------------


def test_creator_is_owner_and_others_have_no_role(composition, user, other_user):
    assert effective_role(user, composition) == Role.OWNER
    assert effective_role(other_user, composition) is None
    assert effective_role(AnonymousUser(), composition) is None


def test_role_comes_from_membership_and_not_from_the_creator(composition, user):
    composition.memberships.all().delete()

    assert effective_role(user, composition) is None
    assert not Composition.objects.visible_to(user).exists()


def test_project_role_is_inherited(composition, project, other_user):
    join(project, other_user, Role.EDITOR)
    assert effective_role(other_user, composition) is None

    Composition.objects.filter(pk=composition.pk).update(project=project)
    composition.refresh_from_db()

    assert effective_role(other_user, composition) == Role.EDITOR
    assert list(Composition.objects.visible_to(other_user)) == [composition]


@pytest.mark.parametrize(
    ("direct", "inherited", "expected"),
    [
        (Role.VIEWER, Role.EDITOR, Role.EDITOR),
        (Role.ADMIN, Role.COMMENTER, Role.ADMIN),
        (Role.EDITOR, Role.EDITOR, Role.EDITOR),
    ],
)
def test_highest_role_wins(composition, project, other_user, direct, inherited, expected):
    composition.project = project
    composition.save()
    join(composition, other_user, direct)
    join(project, other_user, inherited)

    assert effective_role(other_user, composition) == expected
    # Alcançada por dois caminhos, a composição aparece uma vez só.
    assert Composition.objects.visible_to(other_user).count() == 1


def test_trashed_project_gives_no_access(composition, project, other_user):
    composition.project = project
    composition.save()
    join(project, other_user, Role.EDITOR)
    project.soft_delete()

    assert effective_role(other_user, composition) is None
    assert not Composition.objects.visible_to(other_user).exists()

    project.restore()
    assert effective_role(other_user, composition) == Role.EDITOR


def test_composition_role_gives_no_access_to_the_project(composition, project, other_user):
    composition.project = project
    composition.save()
    join(composition, other_user, Role.ADMIN)

    assert effective_role(other_user, project) is None
    assert not Project.objects.visible_to(other_user).exists()


def test_platform_staff_does_not_see_content(composition, project, other_user):
    other_user.is_staff = other_user.is_superuser = True

    assert not can(other_user, Action.VIEW, composition)
    assert not can(other_user, Action.VIEW, project)
    assert not Composition.objects.visible_to(other_user).exists()


# --- Empresário ------------------------------------------------------------------------


@pytest.fixture
def link(user, other_user, composition):
    artist = profile_services.create_artist_profile(owner=user, stage_name="Lia")
    composition.artist_profiles.add(artist)
    link = profile_services.invite_manager(
        artist, email=other_user.email, by=user, can_view_compositions=True
    )
    return profile_services.accept_link(link, by=other_user)


def test_manager_with_flag_only_reads(link, composition, other_user):
    CompositionFactory(by=link.invited_by)  # sem o artista: continua invisível

    assert effective_role(other_user, composition) == Role.VIEWER
    assert [action for action in Action if can(other_user, action, composition)] == [Action.VIEW]
    assert list(Composition.objects.visible_to(other_user)) == [composition]


@pytest.mark.parametrize(
    "change",
    [
        {"can_view_compositions": False, "can_view_metrics": True, "can_view_finance": True},
        {"status": ManagerLink.Status.PENDING},
        {"status": ManagerLink.Status.REVOKED},
        {"status": ManagerLink.Status.DECLINED},
    ],
)
def test_manager_without_an_active_flagged_link(link, composition, other_user, change):
    ManagerLink.objects.filter(pk=link.pk).update(**change)

    assert effective_role(other_user, composition) is None
    assert not Composition.objects.visible_to(other_user).exists()


def test_manager_with_finance_flag_only_reads_revenue(link, composition, other_user):
    def finance():
        found = Composition.objects.filter(action_q(other_user, Action.VIEW_FINANCE))
        # As duas formas da regra (objeto e consulta) precisam concordar.
        assert found.exists() == can(other_user, Action.VIEW_FINANCE, composition)
        assert not can(other_user, Action.EDIT_FINANCE, composition)
        assert not Composition.objects.filter(action_q(other_user, Action.EDIT_FINANCE)).exists()
        return found.exists()

    assert not finance()
    ManagerLink.objects.update(can_view_finance=True)
    assert finance()
    # Sem a flag das composições, só as receitas continuam visíveis (no relatório).
    ManagerLink.objects.update(can_view_compositions=False)
    assert finance() and not can(other_user, Action.VIEW, composition)
    ManagerLink.objects.update(status=ManagerLink.Status.REVOKED)
    assert not finance()


def test_manager_loses_access_with_a_trashed_artist(link, composition, other_user):
    link.artist_profile.soft_delete()

    assert effective_role(other_user, composition) is None
    assert not Composition.objects.visible_to(other_user).exists()


def test_manager_link_does_not_lower_a_direct_role(link, composition, other_user):
    join(composition, other_user, Role.EDITOR)

    assert effective_role(other_user, composition) == Role.EDITOR


# --- require, lixeira e consultas ------------------------------------------------------


def test_require_404_without_access_and_403_without_permission(composition, user, other_user):
    require(user, Action.TRASH, composition)
    with pytest.raises(Http404):
        require(other_user, Action.VIEW, composition)

    join(composition, other_user, Role.VIEWER)
    with pytest.raises(PermissionDenied):
        require(other_user, Action.EDIT, composition)


def test_trashed_object_only_allows_restore(composition, user, other_user):
    join(composition, other_user, Role.ADMIN)
    composition.soft_delete()

    assert [action for action in Action if can(user, action, composition)] == [Action.RESTORE]
    with pytest.raises(Http404):
        require(user, Action.EDIT, composition)
    assert not can(other_user, Action.RESTORE, composition)


def test_manageable_roles(composition, user, other_user):
    assert manageable_roles(user, composition) == [
        Role.ADMIN,
        Role.EDITOR,
        Role.COMMENTER,
        Role.VIEWER,
    ]
    assert manageable_roles(other_user, composition) == []
    member = join(composition, other_user, Role.ADMIN)
    assert manageable_roles(other_user, composition) == [Role.EDITOR, Role.COMMENTER, Role.VIEWER]
    Membership.objects.filter(pk=member.pk).update(role=Role.EDITOR)
    assert manageable_roles(other_user, composition) == []


def test_query_and_object_rules_agree(link, project, composition, user, other_user):
    """`role_q` e `effective_role` são a mesma regra escrita duas vezes."""
    in_project = CompositionFactory(by=user)
    Composition.objects.filter(pk=in_project.pk).update(project=project)
    direct = CompositionFactory(by=user)
    CompositionFactory(by=user)
    join(project, other_user, Role.ADMIN)
    join(direct, other_user, Role.COMMENTER)

    for person in (user, other_user):
        for minimum in Role:
            expected = {
                item.pk
                for item in Composition.objects.all()
                if (role := effective_role(person, item)) and role.rank >= minimum.rank
            }
            found = Composition.objects.filter(role_q(person, minimum))
            assert set(found.values_list("pk", flat=True)) == expected


def test_visible_to_hides_trash_and_anonymous(composition, project, user, other_user):
    CompositionFactory(by=user).soft_delete()
    CompositionFactory(by=other_user)

    assert list(Composition.objects.visible_to(user)) == [composition]
    assert list(Composition.all_objects.visible_to(user)) == [composition]
    assert not Composition.objects.visible_to(AnonymousUser()).exists()
    assert not Project.objects.visible_to(AnonymousUser()).exists()


@pytest.mark.parametrize("amount", [1, 6])
def test_visible_to_uses_one_query(user, amount, django_assert_num_queries):
    for _ in range(amount):
        CompositionFactory(by=user)
        ProjectFactory(by=user)

    with django_assert_num_queries(1):
        assert len(Composition.objects.visible_to(user)) == amount
    with django_assert_num_queries(1):
        assert len(Project.objects.visible_to(user)) == amount
