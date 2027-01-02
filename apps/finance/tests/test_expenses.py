from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import MP3, PDF, upload
from apps.core.trash import registry
from apps.finance import services
from apps.finance.models import Budget, Expense
from apps.finance.permissions import ExpenseAction
from apps.finance.selectors import editable_ids, expenses_in_trash, expenses_visible_to
from apps.finance.services import FinanceError
from apps.profiles import services as profiles
from apps.profiles.models import ManagerLink, Participant
from apps.projects import services as projects
from apps.projects.permissions import Role, allowed_actions
from apps.projects.selectors import project_activity
from apps.projects.tests.factories import ProjectFactory, join
from apps.releases.tests.factories import ReleaseFactory, join_artist

from .factories import data, manager_of, spend

pytestmark = pytest.mark.django_db


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


@pytest.fixture
def release(user, song):
    return ReleaseFactory(by=user, title="Águas", tracks=[song])


@pytest.fixture
def project(user):
    return ProjectFactory(by=user, name="Turnê")


class TestScope:
    @pytest.mark.parametrize(
        ("scope", "with_release", "with_project", "valid"),
        [
            ("personal", False, False, True),
            ("personal", True, False, False),
            ("personal", False, True, False),
            ("release", True, False, True),
            ("release", False, False, False),
            ("release", True, True, False),
            ("project", False, True, True),
            ("project", False, False, False),
            ("project", True, False, False),
        ],
    )
    def test_model_and_database_agree(
        self, user, release, project, scope, with_release, with_project, valid
    ):
        expense = Expense(
            owner=user,
            **data(
                scope=scope,
                release=release if with_release else None,
                project=project if with_project else None,
            )._asdict()
            | {"scope": scope},
        )
        if valid:
            expense.full_clean()
            expense.save()
            return
        with pytest.raises(ValidationError):
            expense.clean()
        with pytest.raises(IntegrityError), transaction.atomic():
            expense.save()

    @pytest.mark.parametrize("amount", ["0", "-1"])
    def test_amount_is_positive(self, user, amount):
        with pytest.raises(FinanceError):
            spend(user, amount)
        with pytest.raises(IntegrityError), transaction.atomic():
            Expense.objects.create(owner=user, **data(amount)._asdict())


class TestServices:
    @pytest.mark.parametrize(
        "changes",
        [
            {"amount": Decimal("0.001")},
            {"amount": Decimal("NaN")},
            {"amount": Decimal("1000000000000")},
            {"category": "x"},
            {"scope": "x"},
            {"description": ""},
            {"description": "a" * 201},
            {"date": date(1999, 12, 31)},
            {"date": timezone.localdate() + timedelta(days=2)},
        ],
    )
    def test_invalid(self, user, changes):
        with pytest.raises(FinanceError):
            services.add_expense(data()._replace(**changes), user=user)
        assert not Expense.objects.exists()

    def test_float_is_refused(self, user):
        with pytest.raises(TypeError):
            services.add_expense(data()._replace(amount=1.5), user=user)

    def test_song_must_belong_to_the_target(self, user, song, release, project):
        other = CompositionFactory(by=user)
        spend(user, release=release, composition=song)
        with pytest.raises(FinanceError, match="lançamento escolhido"):
            spend(user, release=release, composition=other)
        with pytest.raises(FinanceError, match="projeto escolhido"):
            spend(user, project=project, composition=song)
        with pytest.raises(FinanceError, match="tem acesso"):
            spend(user, composition=CompositionFactory())

    def test_paid_to_is_someone_i_registered(self, user, other_user, project):
        mine = Participant.objects.create(created_by=user, name="Rui")
        expense = spend(user, project=project, paid_to=mine)
        with pytest.raises(FinanceError, match="cadastrou"):
            spend(other_user, paid_to=mine)
        # Quem edita depois mantém o que já estava gravado.
        join(project, other_user, Role.ADMIN)
        same = data("5", project=project, paid_to=mine)
        assert services.update_expense(expense, same, user=other_user).amount == 5

    def test_move_between_scopes(self, user, other_user, release, project):
        join(project, other_user, Role.ADMIN)
        expense = spend(user, project=project)
        with pytest.raises(FinanceError, match="pessoal"):
            services.update_expense(expense, data(), user=other_user)
        with pytest.raises(Http404):
            services.update_expense(expense, data(release=release), user=other_user)
        moved = services.update_expense(expense, data(release=release), user=user)
        assert (moved.scope, moved.project) == ("release", None)
        assert services.update_expense(moved, data(), user=user).scope == "personal"

    def test_trash_and_restore(self, user, other_user):
        expense = spend(user)
        services.trash_expense(expense, user=user)
        assert not Expense.objects.exists()
        assert list(expenses_in_trash(user)) == [expense] and not expenses_in_trash(other_user)
        expense.refresh_from_db(from_queryset=Expense.all_objects)
        entry = registry.get(Expense)
        assert entry.can_restore(user, expense) and not entry.can_restore(other_user, expense)
        with pytest.raises(Http404):
            services.trash_expense(expense, user=user)
        entry.restore(expense, user)
        assert Expense.objects.get() == expense

    def test_only_project_expenses_are_logged(self, user, project, release, song):
        spend(user, release=release, composition=song)
        spend(user, composition=song)
        expense = spend(user, "1234.56", project=project, description="Van")
        services.trash_expense(expense, user=user)
        admin, viewer = UserFactory(), UserFactory()
        join(project, admin, Role.ADMIN)
        join(project, viewer, Role.VIEWER)

        def seen(who):
            found = project_activity(who, project).filter(verb__startswith="expense")
            return list(found.values_list("summary", flat=True))

        assert seen(admin) == [
            "Ana Souza excluiu a despesa “Van”",
            "Ana Souza registrou a despesa “Van”",
        ]
        assert seen(viewer) == [] and "1234" not in "".join(seen(user))
        assert not song.activities.filter(verb__startswith="expense").exists()


class TestReceipt:
    def test_replace_and_remove(self, user, media_root, django_capture_on_commit_callbacks):
        expense = spend(user, receipt=upload("nota.pdf", PDF))
        first = Path(expense.receipt.path)
        assert expense.receipt_name == "nota.pdf" and first.exists()
        with django_capture_on_commit_callbacks(execute=True):
            expense = services.update_expense(expense, data("5"), user=user)
        assert first.exists()
        with django_capture_on_commit_callbacks(execute=True):
            new = upload("nova.pdf", PDF)
            expense = services.update_expense(expense, data(), receipt=new, user=user)
        second = Path(expense.receipt.path)
        assert not first.exists() and second.exists() and expense.receipt_name == "nova.pdf"
        with django_capture_on_commit_callbacks(execute=True):
            expense = services.update_expense(expense, data(), remove_receipt=True, user=user)
        assert not second.exists() and not expense.receipt and not expense.receipt_name

    @pytest.mark.parametrize(
        "file",
        [("a.mp3", MP3), ("a.pdf", MP3), ("a.pdf", PDF + b"0" * 10 * 1024 * 1024)],
        ids=["tipo", "assinatura", "tamanho"],
    )
    def test_invalid(self, user, media_root, file):
        with pytest.raises(FinanceError):
            spend(user, receipt=upload(*file))
        assert not Expense.objects.exists() and not list(media_root.rglob("*.*"))

    def test_leaves_only_with_the_permanent_deletion(
        self, user, media_root, django_capture_on_commit_callbacks
    ):
        expense = spend(user, receipt=upload("nota.pdf", PDF))
        path = Path(expense.receipt.path)
        services.trash_expense(expense, user=user)
        assert path.exists()
        with django_capture_on_commit_callbacks(execute=True):
            Expense.all_objects.all().hard_delete()
        assert not path.exists()


class TestPermissions:
    """Cada caso confere as duas formas da regra: a de um objeto e a de consulta."""

    def access(self, who, expense):
        actions = allowed_actions(who, expense)
        assert (ExpenseAction.VIEW in actions) == expenses_visible_to(who).filter(
            pk=expense.pk
        ).exists()
        edits = ExpenseAction.EDIT in actions
        assert edits == (editable_ids(who, [expense]) == {expense.pk})
        assert edits == (ExpenseAction.DELETE in actions)
        if edits:
            return "edit"
        return "view" if ExpenseAction.VIEW in actions else None

    def test_personal(self, user, other_user, release, project):
        expense = spend(user)
        join_artist(release.artist_profile, other_user)
        join(project, other_user, Role.ADMIN)
        assert self.access(user, expense) == "edit"
        assert self.access(other_user, expense) is None
        assert allowed_actions(AnonymousUser(), expense) == frozenset()

    def test_release(self, user, other_user, release, song):
        expense = spend(user, release=release)
        join_artist(release.artist_profile, other_user)
        join(song, other_user, Role.ADMIN)
        assert self.access(user, expense) == "edit"
        assert self.access(other_user, expense) is None  # membro não vê o financeiro
        with pytest.raises(PermissionDenied):
            spend(other_user, release=release)
        with pytest.raises(Http404):
            spend(UserFactory(), release=release)

    @pytest.mark.parametrize(
        ("role", "expected"),
        [(Role.ADMIN, "edit"), (Role.EDITOR, None), (Role.VIEWER, None), (None, None)],
    )
    def test_project(self, user, other_user, project, role, expected):
        expense = spend(user, project=project)
        if role:
            join(project, other_user, role)
        assert self.access(user, expense) == "edit"
        assert self.access(other_user, expense) == expected

    def test_manager(self, user, release, project):
        manager, member = UserFactory(), UserFactory()
        artist = release.artist_profile
        join_artist(artist, member)
        link = manager_of(artist, user, manager, can_view_compositions=True, can_view_finance=True)
        profiles.share_personal_expenses(link, by=user, allowed=True)
        cases = {
            "view": [spend(user), spend(user, release=release)],
            # `member` não autorizou: o acesso dado pelo responsável não vale para ele.
            None: [spend(member), spend(user, project=project), spend(UserFactory())],
        }
        for expected, expenses in cases.items():
            assert [self.access(manager, item) for item in expenses] == [expected] * len(expenses)
        for flags in ({"can_view_finance": False}, {"status": ManagerLink.Status.REVOKED}):
            ManagerLink.objects.update(can_view_finance=True, status=ManagerLink.Status.ACTIVE)
            ManagerLink.objects.update(**flags)
            assert self.access(manager, cases["view"][0]) is None
            assert self.access(manager, cases["view"][1]) is None

    def test_personal_needs_the_consent_of_each_person(self, user, release):
        """A autorização é de cada pessoa, para um empresário, e acaba quando ela quiser."""
        artist, member = release.artist_profile, UserFactory()
        join_artist(artist, member)
        first, second = UserFactory(), UserFactory()
        link = manager_of(artist, user, first, can_view_finance=True)
        manager_of(artist, user, second, can_view_finance=True)
        expense = spend(member)
        assert self.access(first, expense) is None

        profiles.share_personal_expenses(link, by=member, allowed=True)
        assert self.access(first, expense) == "view"
        assert self.access(second, expense) is None

        profiles.share_personal_expenses(link, by=member, allowed=False)
        assert self.access(first, expense) is None

    def test_consent_ends_when_the_person_leaves(self, user, release):
        artist, member = release.artist_profile, UserFactory()
        manager = UserFactory()
        join_artist(artist, member)
        link = manager_of(artist, user, manager, can_view_finance=True)
        profiles.share_personal_expenses(link, by=member, allowed=True)
        expense = spend(member)

        profiles.leave_artist(artist, member)
        assert self.access(manager, expense) is None
        # Voltar ao artista não traz a autorização de volta.
        join_artist(artist, member)
        assert self.access(manager, expense) is None

    def test_hidden_with_the_target_in_the_trash(self, user, release, project):
        expenses = [spend(user, release=release), spend(user, project=project)]
        release.soft_delete()
        projects.trash_project(project, by=user)
        for expense in expenses:
            expense = Expense.objects.select_related("release", "project").get(pk=expense.pk)
            assert self.access(user, expense) is None


class TestBudget:
    def test_set_change_and_clear(self, user, release):
        services.set_budget(release, "video", Decimal("100"), user=user)
        services.set_budget(release, "video", Decimal("0"), user=user)
        assert Budget.objects.get().planned_amount == 0
        services.set_budget(release, "video", None, user=user)
        assert not Budget.objects.exists()

    def test_invalid(self, user, release):
        for category, value in (("x", "1"), ("video", "-1"), ("video", "0.001")):
            with pytest.raises(FinanceError):
                services.set_budget(release, category, Decimal(value), user=user)

    def test_only_the_artist_owner(self, user, other_user, release):
        join_artist(release.artist_profile, other_user)
        with pytest.raises(PermissionDenied):
            services.set_budget(release, "video", Decimal("1"), user=other_user)
        with pytest.raises(Http404):
            services.set_budget(release, "video", Decimal("1"), user=UserFactory())

    def test_database_constraints(self, release):
        Budget.objects.create(release=release, category="video", planned_amount=1)
        for category, value in (("video", 2), ("studio", -1)):
            with pytest.raises(IntegrityError), transaction.atomic():
                Budget.objects.create(release=release, category=category, planned_amount=value)
