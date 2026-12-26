from datetime import UTC, date, datetime, timedelta
from io import StringIO

import pytest
import time_machine
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.compositions.tests.factories import CompositionFactory
from apps.notifications import services
from apps.notifications.models import Notification
from apps.notifications.services import notify, notify_many
from apps.projects.models import Membership
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.workflow.models import Task
from apps.workflow.services import create_task, set_task_status, trash_task

pytestmark = pytest.mark.django_db
COMMENT = Notification.Kind.COMMENT


class TestNotify:
    def test_creates(self, user, other_user):
        assert notify(user, COMMENT, "Oi", "Texto", "/x/", actor=other_user)
        found = Notification.objects.get()
        assert (found.recipient, found.kind, found.title) == (user, "comment", "Oi")
        assert (found.body, found.url, found.read_at) == ("Texto", "/x/", None)

    def test_skips_actor_repeated_and_inactive_people(self, user, other_user):
        inactive = UserFactory(is_active=False)
        assert notify_many([user, other_user, other_user, inactive], COMMENT, "Oi", actor=user) == 1
        assert Notification.objects.get().recipient == other_user
        assert not notify(user, COMMENT, "Oi", actor=user)

    def test_dedupe_key_is_per_person(self, user, other_user):
        assert notify(user, COMMENT, "Oi", dedupe_key="a")
        assert not notify(user, COMMENT, "Outro texto", dedupe_key="a")
        assert notify_many([user, other_user], COMMENT, "Oi", dedupe_key="a") == 1
        # Sem chave, repetir é permitido.
        assert notify(user, COMMENT, "Oi") and notify(user, COMMENT, "Oi")
        assert Notification.objects.count() == 4

    def test_database_blocks_a_repeated_key(self, user):
        values = {"recipient": user, "kind": COMMENT, "title": "Oi", "dedupe_key": "a"}
        Notification.objects.create(**values)
        with pytest.raises(IntegrityError), transaction.atomic():
            Notification.objects.create(**values)

    def test_two_processes_at_once(self, user, monkeypatch):
        """O outro processo gravou depois da conferência: a restrição descarta sem erro."""
        notify(user, COMMENT, "Oi", dedupe_key="a")
        monkeypatch.setattr(services, "unsent", list)
        notify(user, COMMENT, "Oi", dedupe_key="a")
        assert Notification.objects.count() == 1

    def test_failure_is_logged_and_swallowed(self, user, caplog):
        assert notify(user, "inexistente", "Oi") is False
        assert "Falha ao notificar" in caplog.text
        # Um erro do banco não estraga a transação de quem chamou.
        assert notify(user, COMMENT, "nulo \0") is False
        assert notify(user, COMMENT, "Oi")

    def test_long_texts_are_cut(self, user):
        notify(user, COMMENT, "a" * 300, "b" * 600)
        found = Notification.objects.get()
        assert (len(found.title), len(found.body)) == (255, 500)


# 20/05, 23h30 em Manaus: em UTC já é dia 21.
NIGHT = datetime(2026, 5, 21, 3, 30, tzinfo=UTC)
TODAY = date(2026, 5, 20)


def run(command="check_deadlines", **options) -> str:
    out = StringIO()
    call_command(command, stdout=out, **options)
    return out.getvalue()


class TestCheckDeadlines:
    @pytest.fixture(autouse=True)
    def _clock(self):
        with time_machine.travel(NIGHT, tick=False):
            yield

    @pytest.fixture
    def song(self, user, other_user):
        song = CompositionFactory(by=user, title="Maré")
        join(song, other_user, Role.COMMENTER)
        return song

    @pytest.fixture
    def add(self, song, user, other_user):
        def add(days, **changes):
            values = {"title": f"Dia {days}", "assignee": other_user} | changes
            due = None if days is None else TODAY + timedelta(days=days)
            return create_task(song, by=user, due_date=due, **values)

        return add

    def found(self):
        return set(Notification.objects.values_list("title", flat=True))

    def test_window(self, add, other_user):
        for days in (None, -30, -1, 0, 2, 3):
            add(days)
        assert "2 aviso(s) de prazo próximo e 2 de tarefa vencida" in run()
        assert self.found() == {
            "A tarefa “Dia -30” venceu em 20/04/2026",
            "A tarefa “Dia -1” venceu em 19/05/2026",
            "A tarefa “Dia 0” vence em 20/05/2026",
            "A tarefa “Dia 2” vence em 22/05/2026",
        }
        assert set(Notification.objects.values_list("recipient", flat=True)) == {other_user.pk}

    def test_only_open_tasks_with_a_reachable_assignee(self, add, song, user, other_user):
        set_task_status(add(0, title="Concluída"), "done", by=user)
        trash_task(add(0, title="Excluída"), by=user)
        add(0, title="Sem responsável", assignee=None)
        add(0, title="Sem acesso")
        Membership.objects.filter(composition=song, user=other_user).delete()
        run()
        assert not self.found()

        add(0, title="Conta desativada", assignee=user)
        user.is_active = False
        user.save()
        run()
        assert not self.found()

    def test_song_in_the_trash(self, add, song):
        add(0)
        song.soft_delete()
        run()
        assert not self.found()

    def test_is_idempotent(self, add, user):
        task = add(1)
        run()
        assert "0 aviso(s) de prazo próximo e 0" in run()
        assert Notification.objects.count() == 1
        # Prazo novo, aviso novo; vencida, um só aviso por mais que os dias passem.
        Task.objects.update(due_date=TODAY + timedelta(days=2))
        run()
        assert Notification.objects.count() == 2
        for days in (5, 6, 60):
            with time_machine.travel(NIGHT + timedelta(days=days), tick=False):
                run()
        assert Notification.objects.count() == 3
        # A pessoa que assume a tarefa também precisa saber.
        Task.objects.filter(pk=task.pk).update(assignee=user, due_date=TODAY - timedelta(days=1))
        run()
        assert Notification.objects.filter(recipient=user).count() == 1

    def test_dry_run(self, add):
        add(0)
        assert "[simulação] 1 aviso(s)" in run(dry_run=True)
        assert not self.found()

    def test_purge_keeps_the_single_overdue_notice(self, add, user):
        task = add(-1)
        run()
        old = timezone.now() - timedelta(days=91)
        Notification.objects.update(read_at=old)
        assert "0 notificação" in run("purge_notifications")
        set_task_status(task, "done", by=user)
        assert "1 notificação" in run("purge_notifications")


class TestPurge:
    def test_only_old_and_read(self, user):
        now = timezone.now()
        for title, days in (("velha", 91), ("recente", 89), ("não lida", None)):
            notify(user, COMMENT, title)
            read_at = None if days is None else now - timedelta(days=days)
            Notification.objects.filter(title=title).update(
                read_at=read_at, created_at=now - timedelta(days=400)
            )
        assert "1 notificação(ões) seriam" in run("purge_notifications", dry_run=True)
        run("purge_notifications")
        assert set(Notification.objects.values_list("title", flat=True)) == {"recente", "não lida"}
        run("purge_notifications", days=30)
        assert Notification.objects.count() == 1
        with pytest.raises(CommandError):
            run("purge_notifications", days=-1)
