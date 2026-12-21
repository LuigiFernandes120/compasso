"""Etapas: mudança, histórico, tempo em cada uma, aba "Fluxo" e migration de dados."""

from datetime import UTC, datetime, timedelta
from importlib import import_module

import pytest
import time_machine
from django.apps import apps as django_apps
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.models import Composition
from apps.compositions.tests.factories import CompositionFactory
from apps.projects.models import ActivityLog
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.workflow.models import StageChange
from apps.workflow.selectors import stage_durations
from apps.workflow.services import WorkflowError, change_stage
from apps.workflow.stages import Stage
from apps.workflow.templatetags.workflow_tags import duration, stage_badge

START = datetime(2027, 3, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


class TestChangeStage:
    def test_new_composition_starts_the_history(self, song, user):
        change = StageChange.objects.get()
        assert (change.composition, change.from_stage, change.to_stage) == (song, "", "idea")
        assert (change.changed_by, change.changed_at) == (user, song.created_at)

    @pytest.mark.parametrize("origin", Stage.values)
    def test_any_stage_to_any_other(self, song, user, origin):
        for target in Stage.values:
            Composition.objects.filter(pk=song.pk).update(current_stage=origin)
            song.refresh_from_db()
            if target == origin:
                with pytest.raises(WorkflowError, match="já está em"):
                    change_stage(song, target, user)
                continue
            change = change_stage(song, target, user)
            assert (change.from_stage, change.to_stage) == (origin, target)
            assert song.current_stage == target
            song.refresh_from_db()
            assert song.current_stage == target

    def test_history_note_and_activity(self, song, user):
        change_stage(song, "mixing", user, note="  Voz pronta ")
        change = change_stage(song, "recording", user)

        history = [(c.from_stage, c.to_stage, c.note) for c in song.stage_changes.all()]
        assert history == [
            ("", "idea", ""),
            ("idea", "mixing", "Voz pronta"),
            ("mixing", "recording", ""),
        ]
        event = ActivityLog.objects.first()
        assert (event.verb, event.composition, event.actor) == ("stage_changed", song, user)
        assert event.summary.endswith("mudou a etapa de “Mixagem” para “Gravação”")
        assert event.data == {"from": "mixing", "to": "recording"}
        assert str(change) == "Maré: Gravação"

    @pytest.mark.parametrize(("stage", "note"), [("solo", ""), ("", ""), ("mixing", "x" * 501)])
    def test_invalid_values_change_nothing(self, song, user, stage, note):
        with pytest.raises(WorkflowError):
            change_stage(song, stage, user, note=note)
        song.refresh_from_db()
        assert song.current_stage == "idea" and song.stage_changes.count() == 1

    @pytest.mark.parametrize("role", list(Role))
    def test_permissions(self, song, other_user, role):
        if role == Role.OWNER:
            person = song.created_by
        else:
            person = other_user
            join(song, person, role)
        if role in (Role.VIEWER, Role.COMMENTER):
            with pytest.raises(PermissionDenied):
                change_stage(song, "mixing", person)
        else:
            assert change_stage(song, "mixing", person).changed_by == person

    def test_stranger_and_trash(self, song, user, other_user):
        with pytest.raises(Http404):
            change_stage(song, "mixing", other_user)
        compositions.trash_composition(song, by=user)
        # Na lixeira, nem o proprietário a vê.
        with pytest.raises(Http404):
            change_stage(song, "mixing", user)


class TestDurations:
    def test_without_changes_counts_from_creation(self, user):
        with time_machine.travel(START, tick=False) as clock:
            song = CompositionFactory(by=user)
            clock.shift(timedelta(days=2))
            assert stage_durations(song) == {Stage.IDEA: timedelta(days=2)}

            # Mesmo sem histórico nenhum (dado antigo ou importado).
            StageChange.objects.all().delete()
            assert stage_durations(song) == {Stage.IDEA: timedelta(days=2)}

    def test_repeated_visits_add_up_and_current_runs_until_now(self, user):
        with time_machine.travel(START, tick=False) as clock:
            song = CompositionFactory(by=user)
            for hours, stage in ((1, "mixing"), (2, "recording"), (3, "mixing"), (4, "idea")):
                clock.shift(timedelta(hours=hours))
                change_stage(song, stage, user)
            clock.shift(timedelta(hours=10))

            durations = stage_durations(song)

            assert durations == {
                Stage.IDEA: timedelta(hours=1 + 10),
                Stage.RECORDING: timedelta(hours=3),
                Stage.MIXING: timedelta(hours=2 + 4),
            }
            assert list(durations) == [Stage.IDEA, Stage.RECORDING, Stage.MIXING]
            assert sum(durations.values(), timedelta()) == timedelta(hours=20)

            clock.shift(timedelta(hours=1))
            assert stage_durations(song)[Stage.IDEA] == timedelta(hours=12)


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (timedelta(seconds=59), "menos de 1 min"),
        (timedelta(minutes=12), "12 min"),
        (timedelta(hours=2), "2 h"),
        (timedelta(hours=2, minutes=5), "2 h e 5 min"),
        (timedelta(days=1), "1 dia"),
        (timedelta(days=3, hours=4, minutes=50), "3 dias e 4 h"),
    ],
)
def test_duration_text(value, text):
    assert duration(value) == text


def test_every_stage_has_icon():
    assert all(stage.icon for stage in Stage)
    assert stage_badge("") == {"stage": None}


class TestPages:
    def test_stepper_changes_the_stage(self, auth_client, song):
        page = auth_client.get(song.get_absolute_url()).text
        assert page.count('data-bs-target="#stage-modal"') == 8  # todas menos a atual

        url = reverse("workflow:stage_change", args=[song.pk])
        page = auth_client.post(url, {"stage": "mixing", "note": "<b>x</b>"}, follow=True)

        assert page.context["active_tab"].slug == "fluxo"
        assert "&lt;b&gt;x&lt;/b&gt;" in page.text and "está em “Mixagem”" in page.text
        assert page.text.count("cp-step-past") == 5
        rows = page.context["durations"]
        assert [row["stage"] for row in rows if row["is_current"]] == ["mixing"]

    @pytest.mark.parametrize("stage", ["idea", "nada", ""])
    def test_refused_change_shows_the_reason(self, auth_client, song, stage):
        url = reverse("workflow:stage_change", args=[song.pk])
        page = auth_client.post(url, {"stage": stage}, follow=True)
        assert "alert-danger" in page.text
        assert song.stage_changes.count() == 1

    def test_viewer_sees_the_stepper_without_buttons(self, client, song, other_user):
        join(song, other_user, Role.VIEWER)
        client.force_login(other_user)
        page = client.get(song.get_absolute_url()).text
        assert "cp-stepper" in page and "stage-modal" not in page

    def test_history_queries_do_not_grow(self, client, song, user, django_assert_max_num_queries):
        for index in range(12):
            person = UserFactory()
            join(song, person, Role.EDITOR)
            change_stage(song, Stage.values[(index + 1) % 9], person)
        client.force_login(user)
        with django_assert_max_num_queries(12):
            client.get(reverse("compositions:tab", args=[song.pk, "fluxo"]))


def test_migration_fills_the_history_once(user):
    old = CompositionFactory(by=user)
    trashed = CompositionFactory(by=user)
    recent = CompositionFactory(by=user)
    StageChange.objects.exclude(composition=recent).delete()
    Composition.objects.filter(pk=old.pk).update(current_stage="mixing")
    trashed.soft_delete()

    migration = import_module("apps.workflow.migrations.0002_initial_stage_changes")

    class PlainApps:
        """Como numa migration, onde os managers do projeto não existem."""

        @staticmethod
        def get_model(app, name):
            model = django_apps.get_model(app, name)
            if name != "Composition":
                return model
            return type("Plain", (), {"objects": model.all_objects})

    migration.create_initial_changes(PlainApps, None)

    assert StageChange.objects.count() == 3
    change = old.stage_changes.get()
    assert (change.from_stage, change.to_stage) == ("", "mixing")
    assert (change.changed_by, change.changed_at) == (user, old.created_at)
    assert StageChange.objects.filter(composition_id=trashed.pk).exists()
