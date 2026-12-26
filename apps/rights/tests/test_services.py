import threading
from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, connection, transaction
from django.http import Http404

from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.projects.models import RIGHTS_VERBS, ActivityLog
from apps.projects.permissions import Role
from apps.projects.selectors import composition_activity
from apps.projects.tests.factories import join
from apps.rights import services
from apps.rights.models import RightsShare, RightsSplit
from apps.rights.services import RightsError, split_for

from .factories import TODAY, active, draft, person, rows

pytestmark = pytest.mark.django_db


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


def verbs(song):
    logged = ActivityLog.objects.filter(composition=song, verb__in=RIGHTS_VERBS)
    return list(logged.order_by("created_at", "pk").values_list("verb", flat=True))


class TestSum:
    @pytest.mark.parametrize(
        "values",
        [
            ("100",),
            ("100.00",),
            ("33.33", "33.33", "33.34"),
            ("50", "30", "20"),
            ("0.01", "99.99"),
        ],
    )
    def test_exactly_100_is_accepted(self, song, user, values):
        people = [(person(user, f"P{i}"), "other", value) for i, value in enumerate(values)]
        split = services.submit_split(draft(song, user, *people), user)
        assert split.status == "active" and split.total == Decimal("100.00")

    @pytest.mark.parametrize(
        ("values", "message"),
        [
            (("33.33", "33.33", "33.33"), "faltam 0,01%"),
            (("99.99",), "faltam 0,01%"),
            (("50", "50.01"), "sobram 0,01%"),
            (("100", "100"), "sobram 100,00%"),
        ],
    )
    def test_no_tolerance(self, song, user, values, message):
        people = [(person(user, f"P{i}"), "other", value) for i, value in enumerate(values)]
        split = draft(song, user, *people)
        with pytest.raises(RightsError, match=message):
            services.submit_split(split, user)
        split.refresh_from_db()
        assert split.status == "draft"

    def test_empty_split_cannot_be_submitted(self, song, user):
        with pytest.raises(RightsError, match="ao menos um"):
            services.submit_split(draft(song, user), user)

    @pytest.mark.parametrize("value", ["0", "-1", "100.01", "0.001", "33.333", "NaN"])
    def test_invalid_percentage(self, song, user, value):
        with pytest.raises(RightsError):
            draft(song, user, (person(user), "other", value))
        assert not RightsSplit.objects.exists()

    def test_float_is_refused(self, song, user):
        with pytest.raises(TypeError):
            services.create_draft(song, "master", TODAY, [(person(user), "other", 50.0)], user)

    def test_database_also_refuses_the_range(self, song, user):
        split = draft(song, user)
        for value in (0, 101):
            with pytest.raises(IntegrityError), transaction.atomic():
                RightsShare.objects.create(
                    split=split, participant=person(user), role="other", percentage=value
                )

    def test_same_person_only_with_different_roles(self, song, user):
        rui = person(user)
        draft(song, user, (rui, "lyricist", "50"), (rui, "melodist", "50"))
        with pytest.raises(RightsError, match="duas vezes"):
            draft(song, user, (rui, "lyricist", "50"), (rui, "lyricist", "50"))

    def test_invalid_kind_and_role(self, song, user):
        with pytest.raises(RightsError):
            draft(song, user, kind="x")
        with pytest.raises(RightsError):
            draft(song, user, (person(user), "x", "50"))


class TestStateMachine:
    @pytest.fixture
    def split(self, song, user, other_user):
        """Ana e Bruno com conta, Rui sem conta."""
        return draft(
            song,
            user,
            (person(user, "Ana", user), "lyricist", "50"),
            (person(user, "Bruno", other_user), "melodist", "30"),
            (person(user, "Rui"), "arranger", "20"),
        )

    def share(self, split, name):
        return split.shares.get(participant__name=name)

    def test_accepted_by_all(self, song, split, user, other_user):
        split = services.submit_split(split, user)
        assert split.status == "pending_acceptance"
        assert [s.acceptance for s in split.shares.all()] == [
            "pending",
            "pending",
            "not_applicable",
        ]
        services.respond_share(self.share(split, "Ana"), user, True)
        split.refresh_from_db()
        assert split.status == "pending_acceptance" and split_for(song, "authorship", TODAY) is None
        share = services.respond_share(self.share(split, "Bruno"), other_user, True)
        assert share.split.status == "active" and share.responded_at
        assert split_for(song, "authorship", TODAY) == split
        assert verbs(song) == [
            "rights_created",
            "rights_submitted",
            "rights_accepted",
            "rights_accepted",
            "rights_activated",
        ]

    def test_refusal_returns_to_draft_and_keeps_answers(self, song, split, user, other_user):
        services.submit_split(split, user)
        services.respond_share(self.share(split, "Ana"), user, True)
        services.respond_share(self.share(split, "Bruno"), other_user, False)
        split.refresh_from_db()
        assert split.status == "draft"
        assert self.share(split, "Ana").acceptance == "accepted"
        assert self.share(split, "Bruno").acceptance == "declined"
        # Reenviar pede todas as respostas de novo.
        services.submit_split(split, user)
        assert self.share(split, "Ana").acceptance == "pending"
        assert self.share(split, "Bruno").responded_at is None

    def test_only_the_linked_person_answers_once(self, split, user, other_user):
        services.submit_split(split, user)
        with pytest.raises(PermissionDenied):
            services.respond_share(self.share(split, "Bruno"), user, True)
        with pytest.raises(PermissionDenied):
            services.respond_share(self.share(split, "Rui"), user, True)
        services.respond_share(self.share(split, "Ana"), user, True)
        with pytest.raises(RightsError, match="já respondeu"):
            services.respond_share(self.share(split, "Ana"), user, False)

    def test_cannot_answer_a_draft(self, split, user):
        with pytest.raises(RightsError):
            services.respond_share(self.share(split, "Ana"), user, True)

    def test_share_replaced_by_an_edit_is_gone(self, song, split, user):
        services.submit_split(split, user)
        old = self.share(split, "Ana")
        services.withdraw_split(split, user)
        services.update_draft(split, TODAY, rows((old.participant, "lyricist", "100")), user)
        services.submit_split(split, user)
        with pytest.raises(RightsError, match="não existe mais"):
            services.respond_share(old, user, True)

    def test_inactive_account_is_not_waited_for(self, song, user):
        gone = UserFactory(is_active=False)
        split = draft(song, user, (person(user, user=gone), "other", "100"))
        assert services.submit_split(split, user).status == "active"

    def test_withdraw(self, split, user):
        services.submit_split(split, user)
        assert services.withdraw_split(split, user).status == "draft"
        with pytest.raises(RightsError):
            services.withdraw_split(split, user)

    def test_same_date_and_kind_supersedes(self, song, user):
        old, master = active(song, user), active(song, user, kind="master")
        later = active(song, user, start=date(2026, 5, 1))
        new = active(song, user)
        for item, status in (
            (old, "superseded"),
            (master, "active"),
            (later, "active"),
            (new, "active"),
        ):
            item.refresh_from_db()
            assert item.status == status

    def test_old_split_is_valid_until_the_new_one_is_accepted(self, song, user):
        old = active(song, user)
        new = draft(song, user, (person(user, "Ana", user), "other", "100"))
        services.submit_split(new, user)
        assert split_for(song, "authorship", TODAY) == old
        services.respond_share(new.shares.get(), user, True)
        assert split_for(song, "authorship", TODAY) == new

    def test_only_one_waiting_per_date(self, song, user):
        ana = person(user, "Ana", user)
        services.submit_split(draft(song, user, (ana, "other", "100")), user)
        with pytest.raises(RightsError, match="aguardando aceite"):
            services.submit_split(draft(song, user, (ana, "other", "100")), user)

    @pytest.mark.parametrize("status", ["active", "pending_acceptance"])
    def test_partial_uniqueness_in_the_database(self, song, user, status):
        values = {"composition": song, "effective_from": TODAY, "created_by": user}
        RightsSplit.objects.create(**values, kind="master", status=status)
        RightsSplit.objects.create(**values, kind="authorship", status=status)
        for _ in range(2):
            RightsSplit.objects.create(**values, kind="master", status="draft")
            RightsSplit.objects.create(**values, kind="master", status="superseded")
        with pytest.raises(IntegrityError), transaction.atomic():
            RightsSplit.objects.create(**values, kind="master", status=status)


class TestImmutability:
    @pytest.mark.parametrize("status", ["active", "pending_acceptance", "superseded"])
    def test_only_drafts_change(self, song, user, status):
        split = active(song, user)
        RightsSplit.objects.filter(pk=split.pk).update(status=status)
        changes = (
            lambda: services.update_draft(split, date(2027, 1, 1), [], user),
            lambda: services.submit_split(split, user),
            lambda: services.delete_draft(split, user),
        )
        for change in changes:
            with pytest.raises(RightsError):
                change()
        split.refresh_from_db()
        assert (split.effective_from, split.status, split.shares.count()) == (TODAY, status, 1)

    def test_draft_changes_and_is_deleted(self, song, user):
        split = draft(song, user, (person(user), "other", "10"))
        services.update_draft(
            split, date(2026, 4, 1), rows((person(user, "Lia"), "label", "40")), user
        )
        split.refresh_from_db()
        assert split.effective_from == date(2026, 4, 1) and split.total == Decimal("40")
        services.delete_draft(split, user)
        assert not RightsShare.objects.exists()
        with pytest.raises(RightsError):
            services.submit_split(split, user)

    def test_trashed_composition_is_frozen(self, song, user):
        split = draft(song, user)
        compositions.trash_composition(song, by=user)
        with pytest.raises(RightsError):
            services.delete_draft(split, user)
        with pytest.raises(RightsError):
            draft(song, user)


def test_split_for(song, user):
    first = active(song, user, start=date(2026, 1, 1))
    second = active(song, user, start=date(2026, 6, 1))
    draft(song, user, start=date(2026, 3, 1))

    assert split_for(song, "authorship", date(2025, 12, 31)) is None
    assert split_for(song, "authorship", date(2026, 1, 1)) == first
    assert split_for(song, "authorship", date(2026, 5, 31)) == first
    assert split_for(song, "authorship", date(2026, 6, 1)) == second
    assert split_for(song, "authorship", date(2030, 1, 1)) == second
    assert split_for(song, "master", date(2030, 1, 1)) is None


class TestPermissions:
    @pytest.mark.parametrize("role", [Role.EDITOR, Role.COMMENTER, Role.VIEWER, None])
    def test_only_admins_write(self, song, user, other_user, role):
        if role:
            join(song, other_user, role)
        split = draft(song, user)
        for change in (
            lambda: draft(song, other_user),
            lambda: services.update_draft(split, TODAY, [], other_user),
            lambda: services.submit_split(split, other_user),
            lambda: services.delete_draft(split, other_user),
        ):
            # Quem não vê a composição recebe 404; quem vê, 403.
            with pytest.raises(PermissionDenied if role else Http404):
                change()

    def test_admin_uses_people_already_in_the_song(self, song, user, other_user):
        join(song, other_user, Role.ADMIN)
        credited, sharing, unknown = person(user, "A"), person(user, "B"), person(user, "C")
        compositions.add_credit(song, participant=credited, role="producer", by=user)
        draft(song, user, (sharing, "other", "1"))
        draft(song, other_user, (credited, "other", "1"), (sharing, "other", "1"))
        with pytest.raises(RightsError, match="cadastrou"):
            draft(song, other_user, (unknown, "other", "1"))

    def test_activity_is_only_for_who_sees_rights(self, song, user):
        editor, viewer = UserFactory(), UserFactory()
        join(song, editor, Role.EDITOR)
        join(song, viewer, Role.VIEWER)
        active(song, user)

        def seen(who):
            return composition_activity(who, song).filter(verb__in=RIGHTS_VERBS).count()

        assert (seen(user), seen(editor), seen(viewer)) == (3, 3, 0)
        # As outras atividades continuam visíveis para o leitor.
        assert composition_activity(viewer, song).exists()


@pytest.mark.django_db(transaction=True)
def test_simultaneous_acceptances_activate_once(user, other_user):
    song = CompositionFactory(by=user)
    split = draft(
        song,
        user,
        (person(user, "Ana", user), "lyricist", "50"),
        (person(user, "Bruno", other_user), "melodist", "50"),
    )
    services.submit_split(split, user)
    barrier, errors = threading.Barrier(2), []

    def work(share, who):
        try:
            barrier.wait(timeout=10)
            services.respond_share(share, who, True)
        except Exception as exc:
            errors.append(exc)
        finally:
            connection.close()

    pairs = [(s, s.participant.user) for s in split.shares.select_related("participant__user")]
    threads = [threading.Thread(target=work, args=pair) for pair in pairs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    split.refresh_from_db()
    assert errors == [] and split.status == "active"
    assert verbs(song).count("rights_activated") == 1
