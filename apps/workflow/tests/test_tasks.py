"""Tarefas: serviços, matriz de permissões, telas e painel inicial."""

from datetime import date, timedelta

import pytest
import time_machine
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.urls import reverse
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.projects import services as projects
from apps.projects.models import ActivityLog, Comment
from apps.projects.permissions import Action, Role, members_who_can
from apps.projects.tests.factories import ProjectFactory, join
from apps.workflow import services
from apps.workflow.models import Task
from apps.workflow.services import WorkflowError

HX = {"HX-Request": "true"}


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


def make(song, title="Mixar", **fields):
    return services.create_task(song, by=song.created_by, title=title, **fields)


def member(target, role, **fields):
    person = UserFactory(**fields)
    join(target, person, role)
    return person


def column(song, status="todo"):
    return [
        (task.position, task.title)
        for task in Task.objects.filter(composition=song, status=status).order_by("position")
    ]


def update(task, **changes):
    task = Task.objects.get(pk=task.pk)
    names = ("title", "description", "assignee", "due_date", "priority", "stage")
    data = {name: getattr(task, name) for name in names} | changes
    return services.update_task(task, by=task.created_by, **data)


def verbs():
    return list(ActivityLog.objects.order_by("pk").values_list("verb", flat=True))


class TestCreateAndUpdate:
    def test_create(self, song, user):
        ana = member(song, Role.COMMENTER, full_name="Bia Reis")
        ActivityLog.objects.all().delete()

        task = make(song, assignee=ana, due_date=date(2027, 1, 2), priority="high", stage="mixing")

        assert (task.status, task.position, task.completed_at) == ("todo", 1, None)
        assert (task.assignee, task.created_by, str(task)) == (ana, user, "Mixar")
        assert make(song, "Outra").position == 2
        created, assigned, _other = ActivityLog.objects.order_by("pk")
        assert created.summary.endswith("criou a tarefa “Mixar”")
        assert assigned.summary.endswith("atribuiu a tarefa “Mixar” a Bia Reis")
        assert assigned.data == {"task": task.pk, "user": ana.pk}

    @pytest.mark.parametrize(
        "fields", [{"title": ""}, {"title": "x" * 201}, {"priority": "max"}, {"stage": "solo"}]
    )
    def test_invalid_data(self, song, fields):
        with pytest.raises(ValidationError):
            make(song, **{"title": "Ok", **fields})
        assert not Task.objects.exists()

    def test_assignee_needs_access_to_comment(self, song, other_user):
        inactive = member(song, Role.EDITOR, is_active=False)
        for person in (other_user, member(song, Role.VIEWER), inactive):
            with pytest.raises(WorkflowError, match="precisa ter acesso"):
                make(song, assignee=person)
        assert not Task.objects.exists()

    def test_assignee_by_inherited_role(self, song, user, other_user):
        project = ProjectFactory(by=user)
        projects.add_composition(project, song, by=user)
        join(project, other_user, Role.COMMENTER)
        song.refresh_from_db()

        assert make(song, assignee=other_user).assignee == other_user
        allowed = members_who_can(Action.UPDATE_OWN_TASK, song)
        assert set(allowed) == {user, other_user}
        projects.trash_project(project, by=user)
        assert set(allowed.all()) == {user}

    def test_update_logs_only_a_new_assignee(self, song, user):
        task = make(song, assignee=user)
        ActivityLog.objects.all().delete()

        update(task, title="Mixar tudo", description="Com calma")
        assert verbs() == []
        update(task, assignee=member(song, Role.EDITOR))
        update(task, assignee=None)
        assert verbs() == ["task_assigned"]
        task.refresh_from_db()
        assert (task.title, task.assignee) == ("Mixar tudo", None)

    def test_former_member_does_not_block_other_edits(self, song):
        person = member(song, Role.EDITOR)
        task = make(song, assignee=person)
        song.memberships.filter(user=person).delete()

        assert update(task, title="Novo").assignee == person
        services.assign_task(task, None, by=song.created_by)
        with pytest.raises(WorkflowError):
            services.assign_task(task, person, by=song.created_by)

    def test_assign_task(self, song, user):
        task = make(song)
        services.assign_task(task, user, by=user)
        services.assign_task(task, user, by=user)  # já é a responsável: nada a registrar
        task.refresh_from_db()
        assert task.assignee == user and verbs().count("task_assigned") == 1

    def test_task_deleted_meanwhile(self, song, user):
        task = make(song)
        Task.objects.get(pk=task.pk).soft_delete()
        with pytest.raises(WorkflowError, match="não existe mais"):
            services.set_task_status(task, "done", by=user)


class TestStatus:
    def test_completed_at_is_set_and_cleared(self, song, user):
        task = make(song)
        for status, done in (("doing", False), ("done", True), ("todo", False), ("done", True)):
            task = services.set_task_status(task, status, by=user)
            task.refresh_from_db()
            assert task.status == status and (task.completed_at is not None) == done
        assert verbs().count("task_completed") == 2

    def test_same_status_keeps_everything(self, song, user):
        task = services.set_task_status(make(song), "done", by=user)
        before = task.completed_at
        make(song, "Outra")
        services.set_task_status(task, "done", by=user)
        task.refresh_from_db()
        assert task.completed_at == before and verbs().count("task_completed") == 1

    def test_unknown_status(self, song, user):
        task = make(song)
        for operation in (
            lambda: services.set_task_status(task, "nada", by=user),
            lambda: services.move_task(task, "nada", [task.pk], by=user),
        ):
            with pytest.raises(WorkflowError, match="Status inválido"):
                operation()

    def test_database_refuses_inconsistent_completion(self, song):
        task = make(song)
        with pytest.raises(IntegrityError), transaction.atomic():
            Task.objects.filter(pk=task.pk).update(status="done")


class TestPosition:
    @pytest.fixture
    def abcd(self, song):
        return [make(song, title) for title in "ABCD"]

    def test_status_change_keeps_both_columns_continuous(self, song, user, abcd):
        services.set_task_status(abcd[1], "doing", by=user)
        services.set_task_status(abcd[0], "doing", by=user)
        assert column(song) == [(1, "C"), (2, "D")]
        assert column(song, "doing") == [(1, "B"), (2, "A")]

    def test_reorder_in_the_same_column(self, song, user, abcd):
        a, b, c, d = (task.pk for task in abcd)
        services.move_task(abcd[3], "todo", [a, d, b, c], by=user)
        assert column(song) == [(1, "A"), (2, "D"), (3, "B"), (4, "C")]
        services.move_task(abcd[0], "todo", [d, b, c, a], by=user)
        assert column(song) == [(1, "D"), (2, "B"), (3, "C"), (4, "A")]
        assert "task_completed" not in verbs()

    def test_move_between_columns(self, song, user, abcd):
        a, b, c, _d = (task.pk for task in abcd)
        services.move_task(abcd[0], "done", [a], by=user)
        services.move_task(abcd[2], "done", [c, a], by=user)
        services.move_task(abcd[1], "done", [c, b, a], by=user)
        assert column(song, "done") == [(1, "C"), (2, "B"), (3, "A")]
        assert column(song) == [(1, "D")]
        assert Task.objects.filter(completed_at__isnull=False).count() == 3

    def test_filtered_screen_sends_part_of_the_column(self, song, user, abcd):
        """Só B e D apareciam: D arrastada para cima de B não mexe em A nem em C."""
        _a, b, c, d = (task.pk for task in abcd)
        services.move_task(abcd[3], "todo", [d, b], by=user)
        assert [title for _p, title in column(song)] == ["A", "D", "B", "C"]
        services.move_task(abcd[3], "todo", [c, d], by=user)
        assert [title for _p, title in column(song)] == ["A", "B", "C", "D"]

    def test_invalid_order_changes_nothing(self, song, user, abcd):
        a, b, c, d = (task.pk for task in abcd)
        foreign = make(CompositionFactory(by=user), "X").pk
        doing = services.set_task_status(abcd[3], "doing", by=user).pk
        for order in ([], [b, c], [a, a, b, c], [a, b, foreign], [a, b, doing]):
            with pytest.raises(WorkflowError, match="mudaram em outro lugar"):
                services.move_task(abcd[0], "todo", order, by=user)
        assert column(song) == [(1, "A"), (2, "B"), (3, "C")] and doing == d

    def test_trash_and_restore(self, song, user, abcd):
        services.trash_task(abcd[1], by=user)
        assert column(song) == [(1, "A"), (2, "C"), (3, "D")]
        services.restore_task(Task.all_objects.get(pk=abcd[1].pk), by=user)
        assert column(song) == [(1, "A"), (2, "C"), (3, "D"), (4, "B")]


class TestPermissions:
    """Matriz de docs/permissoes.md §3, com a tarefa própria e a de outra pessoa."""

    @pytest.mark.parametrize("role", list(Role))
    def test_matrix(self, song, user, role):
        person = user if role == Role.OWNER else member(song, role)
        own = make(song, "Própria", assignee=None if role == Role.VIEWER else person)
        # Uma tarefa atribuída antes de a pessoa ser rebaixada a leitora.
        if role == Role.VIEWER:
            Task.objects.filter(pk=own.pk).update(assignee=person)
            own.refresh_from_db()
        other = make(song, "Alheia", assignee=member(song, Role.EDITOR))
        manages = role in (Role.EDITOR, Role.ADMIN, Role.OWNER)
        updates_own = role != Role.VIEWER

        def allowed(operation):
            try:
                with transaction.atomic():
                    operation()
            except PermissionDenied:
                return False
            return True

        for task, expected in ((own, updates_own), (other, manages)):
            assert (
                allowed(lambda t=task: services.set_task_status(t, "doing", by=person)) == expected
            )
            assert (
                allowed(lambda t=task: services.move_task(t, "done", [t.pk], by=person)) == expected
            )
            task.refresh_from_db()
            assert task.status == ("done" if expected else "todo")
            # Devolve para a coluna vazia, para a próxima tarefa ficar sozinha nela.
            services.set_task_status(task, "todo", by=user)
        for operation in (
            lambda: services.create_task(song, by=person, title="Nova"),
            lambda: services.add_quick_task(song, "lyrics", by=person),
            lambda: services.assign_task(own, None, by=person),
            lambda: services.update_task(
                own,
                by=person,
                title="X",
                description="",
                assignee=None,
                due_date=None,
                priority="low",
                stage="",
            ),
            lambda: services.trash_task(own, by=person),
        ):
            assert allowed(operation) == manages

    def test_stranger_gets_404(self, song, other_user):
        task = make(song)
        for operation in (
            lambda: services.create_task(song, by=other_user, title="Nova"),
            lambda: services.set_task_status(task, "done", by=other_user),
            lambda: services.trash_task(task, by=other_user),
        ):
            with pytest.raises(Http404):
                operation()

    def test_only_the_owner_restores(self, song):
        task = make(song)
        services.trash_task(task, by=song.created_by)
        with pytest.raises(PermissionDenied):
            services.restore_task(task, by=member(song, Role.ADMIN))


class TestQuickTasks:
    def test_each_suggestion_once_while_open(self, song, user):
        for key, (title, stage) in services.QUICK_TASKS.items():
            task, created = services.add_quick_task(song, key, by=user)
            again, repeated = services.add_quick_task(song, key, by=user)
            assert (task.title, task.stage, created) == (str(title), stage, True)
            assert (again, repeated) == (task, False)
        assert Task.objects.count() == 5

    def test_done_or_trashed_ones_can_be_added_again(self, song, user):
        first, _created = services.add_quick_task(song, "lyrics", by=user)
        services.set_task_status(first, "done", by=user)
        second, created = services.add_quick_task(song, "lyrics", by=user)
        assert created
        services.trash_task(second, by=user)
        assert services.add_quick_task(song, "lyrics", by=user)[1]

    def test_same_title_typed_by_hand_and_unknown_key(self, song, user):
        make(song, "revisar LETRA")
        assert services.add_quick_task(song, "lyrics", by=user)[1] is False
        with pytest.raises(WorkflowError):
            services.add_quick_task(song, "nada", by=user)


def url(name, pk):
    return reverse(f"workflow:{name}", args=[pk])


def form_data(**changes):
    return {"title": "Gravar", "priority": "medium", **changes}


class TestCompositionPages:
    def test_create_edit_and_trash_by_modal(self, auth_client, song, user):
        assert "Criar tarefa" in auth_client.get(url("task_create", song.pk)).text
        response = auth_client.post(
            url("task_create", song.pk), form_data(assignee=user.pk, due_date="2027-01-02")
        )
        assert response.status_code == 204 and "tasksChanged" in response["HX-Trigger"]
        task = Task.objects.get()
        assert (task.assignee, task.due_date) == (user, date(2027, 1, 2))

        page = auth_client.get(url("task", task.pk)).text
        assert 'value="2027-01-02"' in page and "comment-body-tarefa" in page
        assert auth_client.post(url("task", task.pk), form_data(title="Novo")).status_code == 204
        task.refresh_from_db()
        assert (task.title, task.assignee, task.due_date) == ("Novo", None, None)

        assert auth_client.post(url("task_trash", task.pk)).status_code == 204
        assert not Task.objects.exists()

    def test_errors_come_back_in_the_modal(self, auth_client, song, other_user):
        response = auth_client.post(url("task_create", song.pk), form_data(title=""))
        assert response.status_code == 200 and "is-invalid" in response.text
        # Quem não tem acesso nem aparece na lista; forçar o id também é recusado.
        response = auth_client.post(url("task_create", song.pk), form_data(assignee=other_user.pk))
        assert "is-invalid" in response.text and not Task.objects.exists()

    def test_former_assignee_stays_in_the_form(self, auth_client, song):
        person = member(song, Role.EDITOR)
        task = make(song, assignee=person)
        song.memberships.filter(user=person).delete()
        assert f'value="{person.pk}" selected' in auth_client.get(url("task", task.pk)).text

    def test_viewer_reads_without_controls(self, client, song):
        task = make(song, description="<b>x</b>")
        client.force_login(member(song, Role.VIEWER))

        tab = client.get(reverse("compositions:tab", args=[song.pk, "tarefas"])).text
        assert "Mixar" in tab and "data-locked" in tab and 'name="status" aria-label' not in tab
        assert "Nova tarefa" not in tab and "Sugestões" not in tab
        modal = client.get(url("task", task.pk)).text
        assert "&lt;b&gt;x&lt;/b&gt;" in modal and "<form" not in modal

    def test_commenter_finishes_own_task_only(self, client, song):
        person = member(song, Role.COMMENTER)
        own, other = make(song, "Própria", assignee=person), make(song, "Alheia")
        client.force_login(person)

        tab = client.get(url("composition_tasks", song.pk)).text
        assert tab.count('name="status" aria-label') == 1 and tab.count("data-locked") == 1
        assert client.post(url("task_status", own.pk), {"status": "done"}).status_code == 204
        for name, data in (
            ("task_status", {"status": "done"}),
            ("task_move", {"status": "done", "order": [other.pk]}),
        ):
            assert client.post(url(name, other.pk), data).status_code == 403
        own.refresh_from_db()
        other.refresh_from_db()
        assert (own.status, other.status) == ("done", "todo")

    def test_move(self, auth_client, song):
        first, second = make(song, "A"), make(song, "B")
        response = auth_client.post(
            url("task_move", second.pk), {"status": "todo", "order": [second.pk, first.pk]}
        )
        assert response.status_code == 204 and column(song) == [(1, "B"), (2, "A")]

        foreign = make(CompositionFactory(by=song.created_by), "X").pk
        for data in (
            {"status": "todo", "order": [first.pk, second.pk, foreign]},
            {"status": "todo", "order": ["x"]},
            {"status": "nada", "order": [second.pk]},
            {},
        ):
            assert auth_client.post(url("task_move", second.pk), data).status_code == 400
        assert column(song) == [(1, "B"), (2, "A")]
        assert auth_client.post(url("task_status", first.pk), {}).status_code == 400

    def test_quick_buttons(self, auth_client, song):
        for _click in range(2):
            page = auth_client.post(url("task_quick_add", song.pk), {"key": "lyrics"})
            assert page.status_code == 204
        assert Task.objects.get().title == "Revisar letra"
        assert auth_client.post(url("task_quick_add", song.pk), {"key": "x"}).status_code == 400
        quick = auth_client.get(url("composition_tasks", song.pk)).context["quick_tasks"]
        assert [item["key"] for item in quick if item["exists"]] == ["lyrics"]

    def test_filters(self, auth_client, song, user):
        today = timezone.localdate()
        late = make(song, "Atrasada", due_date=today - timedelta(days=1), priority="high")
        make(song, "De hoje", due_date=today, stage="mixing", assignee=user)
        done = make(song, "Feita", due_date=today - timedelta(days=1))
        services.set_task_status(done, "done", by=user)

        def titles(**params):
            page = auth_client.get(url("composition_tasks", song.pk), params)
            return [task.title for task in page.context["page_obj"]]

        assert titles() == ["Atrasada", "De hoje", "Feita"]
        assert titles(status="done") == ["Feita"]
        assert titles(responsavel=user.pk) == ["De hoje"]
        assert titles(prioridade="high") == ["Atrasada"]
        assert titles(etapa="mixing") == ["De hoje"]
        assert titles(vencidas="on") == ["Atrasada"]
        assert titles(status="nada", responsavel="x") == ["Atrasada", "De hoje", "Feita"]
        assert titles(status="doing") == []
        assert late.is_overdue and not late.is_due_today

    def test_pages_and_queries(self, client, song, user, django_assert_max_num_queries):
        for number in range(25):
            make(song, f"T{number}", assignee=member(song, Role.EDITOR), due_date=date(2027, 1, 1))
        client.force_login(user)
        with django_assert_max_num_queries(17):
            page = client.get(url("composition_tasks", song.pk))
        assert len(page.context["page_obj"]) == 20 and "page=2" in page.text
        # O Kanban não é paginado: a ordem precisa de todos os cartões.
        assert page.text.count("cp-task-card") == 25

    def test_comments_on_a_task(self, client, song):
        task = make(song)
        panel = reverse("projects:comments", args=["tarefa", task.pk])
        client.force_login(member(song, Role.COMMENTER))
        assert "Ficou bom" in client.post(panel, {"body": "Ficou bom"}).text
        assert ActivityLog.objects.first().summary.endswith("comentou em “Mixar”")
        client.force_login(member(song, Role.VIEWER))
        assert client.post(panel, {"body": "x"}).status_code == 403

        services.trash_task(task, by=song.created_by)
        assert client.get(panel).status_code == 404
        Task.all_objects.get(pk=task.pk).hard_delete()
        assert not Comment.objects.exists()

    def test_trash_page(self, auth_client, song, user):
        task = make(song)
        services.trash_task(task, by=user)
        restore = reverse("core:trash_restore", args=["workflow.task", task.pk])
        assert restore in auth_client.get(reverse("core:trash")).text
        auth_client.post(restore)
        assert column(song) == [(1, "Mixar")]

        services.trash_task(task, by=user)
        compositions.trash_composition(song, by=user)
        assert restore not in auth_client.get(reverse("core:trash")).text


class TestMyTasks:
    LIST = "/tarefas/"

    def test_only_mine_and_visible(self, client, song, user, other_user):
        join(song, other_user, Role.EDITOR)
        make(song, "Minha", assignee=other_user)
        make(song, "De outra pessoa", assignee=user)
        hidden = CompositionFactory(by=user, title="Escondida")
        join(hidden, other_user, Role.EDITOR)
        make(hidden, "Secreta", assignee=other_user, due_date=timezone.localdate())
        hidden.memberships.filter(user=other_user).delete()
        trashed = CompositionFactory(by=other_user, title="Jogada fora")
        make(trashed, "Perdida", assignee=other_user)
        compositions.trash_composition(trashed, by=other_user)
        client.force_login(other_user)

        for page in (self.LIST, "/"):
            html = client.get(page).text
            assert "Minha" in html
            for text in ("Secreta", "Escondida", "Perdida", "Jogada fora"):
                assert text not in html
        assert "De outra pessoa" not in client.get(self.LIST).text

    def test_grouped_and_filtered(self, auth_client, song, user, django_assert_max_num_queries):
        for title in ("Zumbi", "alvorada", "Brisa"):
            other = CompositionFactory(by=user, title=title)
            make(other, f"1 {title}", assignee=user, priority="high")
            make(other, f"2 {title}", assignee=user)

        with django_assert_max_num_queries(8):
            page = auth_client.get(self.LIST)
        assert page.text.count("cp-task-group") == 3
        titles = [task.title for task in page.context["page_obj"]]
        assert titles[0] == "1 alvorada" and titles[-1] == "2 Zumbi"
        assert len(page.context["boards"]) == 3
        assert "responsavel" not in page.context["filter_form"].fields

        panel = auth_client.get(self.LIST, {"prioridade": "high"}, headers=HX)
        assert "<html" not in panel.text and panel.context["task_total"] == 3
        assert "HX-Request" in panel["Vary"]

    def test_empty(self, auth_client):
        assert "As tarefas atribuídas a você" in auth_client.get(self.LIST).text
        assert "com estes filtros" in auth_client.get(self.LIST, {"status": "done"}).text


class TestHome:
    @time_machine.travel("2027-06-10 12:00Z", tick=False)
    def test_widgets(self, client, song, user):
        today = date(2027, 6, 10)
        make(song, "Sem prazo", assignee=user)
        for days in (-2, 0, 3, 7, 8):
            make(song, f"Em {days}", assignee=user, due_date=today + timedelta(days=days))
        make(song, "De ninguém", due_date=today)
        done = make(song, "Feita", assignee=user, due_date=today)
        services.set_task_status(done, "done", by=user)
        client.force_login(user)

        context = client.get("/").context

        mine = [task.title for task in context["my_tasks"]]
        assert mine == ["Em -2", "Em 0", "Em 3", "Em 7", "Em 8"]
        deadlines = [task.title for task in context["deadlines"]]
        assert deadlines == ["Em 0", "De ninguém", "Em 3", "Em 7"]
