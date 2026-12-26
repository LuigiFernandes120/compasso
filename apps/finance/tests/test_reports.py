from datetime import date
from decimal import Decimal

import pytest

from apps.accounts.tests.factories import UserFactory
from apps.compositions.tests.factories import CompositionFactory
from apps.finance import reports, scopes, services
from apps.finance.models import Expense
from apps.finance.reports import Period
from apps.projects import services as projects
from apps.projects.permissions import Role
from apps.projects.tests.factories import ProjectFactory, join
from apps.releases.tests.factories import ReleaseFactory
from apps.rights import services as rights
from apps.rights.tests.factories import active, draft, person, revenue

from .factories import manager_of, spend

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def song(user):
    song = CompositionFactory(by=user, title="Maré")
    active(song, user)
    return song


@pytest.fixture
def release(user, song):
    return ReleaseFactory(by=user, title="Águas", tracks=[song])


def numbers(balance):
    return (balance.revenue, balance.expenses, balance.balance, balance.receivable)


class TestPersonal:
    @pytest.fixture
    def part(self, user):
        """Ana tem 60% de uma música; a receita líquida é R$ 200,00."""
        song = CompositionFactory(by=user)
        split = draft(
            song,
            user,
            (person(user, "Ana", user), "lyricist", "60"),
            (person(user, "Rui"), "melodist", "40"),
        )
        rights.submit_split(split, user)
        rights.respond_share(split.shares.get(participant__name="Ana"), user, True)
        return revenue(song, user, gross="200").distributions.get(participant__name="Ana")

    def test_balance_changes_when_paid(self, user, part, release):
        spend(user, "50.55")
        spend(user, "999", release=release)  # não é pessoal
        spend(UserFactory(), "999")
        scope = scopes.personal(user)
        assert numbers(reports.balance(scope)) == (0, D("50.55"), D("-50.55"), 120)
        rights.mark_paid(part, date(2026, 4, 2), user=user)
        assert numbers(reports.balance(scope)) == (120, D("50.55"), D("69.45"), 0)

    def test_income_counts_on_the_payment_date(self, user, part):
        rights.mark_paid(part, date(2026, 4, 2), user=user)
        scope = scopes.personal(user)
        april, march = (
            Period(date(2026, 4, 1), date(2026, 4, 30)),
            Period(end=date(2026, 3, 31)),
        )
        assert reports.balance(scope, april).revenue == 120
        assert reports.balance(scope, march).revenue == 0
        rights.mark_unpaid(part, user=user)
        assert reports.balance(scope, march).receivable == 120


class TestShared:
    def test_release_with_dollar(self, user, song, release):
        revenue(song, user, gross="100", fee="10")
        revenue(song, user, gross="10.01", currency="USD", exchange_rate=D("5.20"))
        spend(user, "42.05", release=release)
        balance = reports.balance(scopes.for_release(user, release))
        assert numbers(balance) == (D("142.05"), D("42.05"), 100, None)
        assert balance.roi == D("237.81")  # 100 ÷ 42,05

    def test_roi_without_expenses(self, user, song, release):
        revenue(song, user)
        assert reports.balance(scopes.for_release(user, release)).roi is None

    def test_roi_can_be_negative(self, user, release):
        spend(user, "10", release=release)
        assert reports.balance(scopes.for_release(user, release)).roi == -100

    def test_revenue_of_songs_i_cannot_see_is_left_out(self, user, release):
        stranger = UserFactory()
        guest = CompositionFactory(by=stranger)
        active(guest, stranger)
        revenue(guest, stranger)
        join(guest, user, Role.EDITOR)
        release.tracks.create(composition=guest, position=2)
        scope = scopes.for_release(user, release)
        assert reports.balance(scope).revenue == 0 and scope.hidden_tracks == 1

    def test_project(self, user, song):
        project = ProjectFactory(by=user)
        projects.add_composition(project, song, by=user)
        revenue(song, user, gross="30")
        spend(user, "10", project=project)
        assert numbers(reports.balance(scopes.for_project(user, project))) == (30, 10, 20, None)

    def test_artist_does_not_count_a_song_twice(self, user, song, release):
        artist = release.artist_profile
        song.artist_profiles.add(artist)
        second = ReleaseFactory(by=user, artist_profile=artist, tracks=[song])
        unreleased = CompositionFactory(by=user)
        unreleased.artist_profiles.add(artist)
        active(unreleased, user)
        revenue(song, user, gross="100")
        revenue(unreleased, user, gross="7")
        spend(user, "10", release=release)
        spend(user, "5", release=second)
        spend(user, "999")
        assert numbers(reports.balance(scopes.for_artist(user, artist))) == (107, 15, 92, None)
        second.soft_delete()
        assert reports.balance(scopes.for_artist(user, artist)).expenses == 10


class TestGroups:
    def test_trashed_expenses_do_not_count(self, user):
        kept, gone = spend(user, "10"), spend(user, "5", category="video")
        scope = scopes.personal(user)
        services.trash_expense(gone, user=user)
        assert reports.balance(scope).expenses == 10
        assert reports.expenses_by_category(scope.expenses) == [("studio", 10)]
        gone = Expense.all_objects.get(pk=gone.pk)
        services.restore_expense(gone, user=user)
        assert reports.balance(scope).expenses == 15 and kept.amount == 10

    def test_by_category_in_fixed_order(self, user):
        for category, amount in (("other", "1.10"), ("studio", "2.20"), ("other", "3.30")):
            spend(user, amount, category=category)
        rows = reports.expenses_by_category(Expense.objects.all())
        assert rows == [("studio", D("2.20")), ("other", D("4.40"))]

    def test_by_month_and_accumulated(self, user, song, release):
        revenue(song, user, gross="100")  # março
        spend(user, "30.50", release=release, date=date(2026, 1, 31))
        spend(user, "9.50", release=release, date=date(2026, 1, 1))
        spend(user, "10", release=release, date=date(2026, 3, 31))
        scope = scopes.for_release(user, release)
        assert reports.expenses_by_month(scope.expenses) == {
            date(2026, 1, 1): D("40.00"),
            date(2026, 3, 1): D("10.00"),
        }
        rows = [(m.label, m.revenue, m.expenses, m.accumulated) for m in reports.monthly(scope)]
        assert rows == [
            ("01/2026", 0, 40, -40),
            ("02/2026", 0, 0, -40),
            ("03/2026", 100, 10, 50),
        ]
        # Um período começa a contar do zero.
        march = reports.monthly(scope, Period(start=date(2026, 3, 1)))
        assert [month.accumulated for month in march] == [90]
        assert reports.monthly(scope, Period(start=date(2030, 1, 1))) == []

    def test_charts(self, user):
        spend(user, "5", category="other")
        spend(user, "7", category="video", date=date(2026, 5, 1))
        scope, period = scopes.personal(user), Period()
        charts = {name: build(scope, period) for name, build in reports.CHARTS.items()}
        rosca = charts["categorias"]
        assert (rosca["type"], rosca["labels"]) == ("doughnut", ["Videoclipe", "Outros"])
        assert rosca["datasets"][0]["colors"] == ["4", "other"]
        assert charts["meses"]["datasets"][0]["data"] == [5, 0, 7]
        assert charts["saldo"]["datasets"][0]["data"] == [-5, -5, -12]
        empty = reports.CHARTS["meses"](scope, Period(start=date(2030, 1, 1)))
        assert empty["empty"]


class TestBudget:
    def test_equal_above_below_and_without_plan(self, user, release):
        plan = {"studio": "100", "producer": "100", "marketing": "200", "video": "0"}
        for category, value in plan.items():
            services.set_budget(release, category, D(value), user=user)
        spent = {
            "studio": "100",
            "producer": "100.01",
            "marketing": "50",
            "video": "1",
            "other": "9",
        }
        for category, value in spent.items():
            spend(user, value, category=category, release=release)
        lines, total = reports.budget_vs_actual(release)
        found = {
            line.category: (line.variation, line.variation_percent, line.over_budget, line.progress)
            for line in lines
        }
        assert found == {
            "studio": (0, 0, False, 100),
            "producer": (D("0.01"), D("0.01"), True, 100),
            "marketing": (-150, -75, False, 25),
            "video": (1, None, True, 100),
            "equipment": (None, None, False, 0),
            "other": (None, None, False, 0),
        }
        assert (total.planned, total.actual) == (400, D("260.01"))

    def test_without_any_plan(self, release):
        _lines, total = reports.budget_vs_actual(release)
        assert (total.planned, total.actual, total.variation) == (None, 0, None)


class TestScopes:
    def test_choices_are_only_what_the_person_sees(self, user, other_user, release):
        project = ProjectFactory(by=user, name="Turnê")
        join(project, other_user, Role.EDITOR)
        keys = lambda who: [  # noqa: E731
            key
            for item in scopes.choices(who)
            for key in ([item[0]] if isinstance(item[1], str) else [k for k, _label in item[1]])
        ]
        artist = f"artista:{release.artist_profile_id}"
        launch = f"lancamento:{release.pk}"
        assert keys(user) == ["pessoal", artist, launch, f"projeto:{project.pk}"]
        assert keys(other_user) == ["pessoal"]
        manager_of(release.artist_profile, user, other_user, can_view_finance=True)
        assert keys(other_user) == ["pessoal", artist, launch]
        for key in keys(user):
            assert scopes.resolve(user, key).key == key

    def test_fixed_number_of_queries(self, user, song, release, django_assert_num_queries):
        def run():
            scope = scopes.for_release(user, release)
            with django_assert_num_queries(2):
                reports.balance(scope)
            with django_assert_num_queries(2):
                reports.monthly(scope)
            with django_assert_num_queries(1):
                reports.expenses_by_category(scope.expenses)
            with django_assert_num_queries(2):
                reports.budget_vs_actual(release)

        run()
        for month in range(1, 13):
            spend(user, "1", release=release, date=date(2025, month, 1))
            revenue(song, user)
        run()
