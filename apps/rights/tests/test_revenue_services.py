import threading
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connection, transaction
from django.http import Http404
from django.utils import timezone

from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import MP3, PDF, image_bytes, upload
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.rights import services
from apps.rights.models import RevenueDistribution, RevenueEntry
from apps.rights.services import RightsError

from .factories import TODAY, active, data, draft, person, revenue

pytestmark = pytest.mark.django_db


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


@pytest.fixture
def split(song, user):
    people = [
        (person(user, name), "other", pct) for name, pct in zip("ABC", (50, 30, 20), strict=True)
    ]
    return services.submit_split(draft(song, user, *people), user)


def amounts(entry, field="amount"):
    return [str(getattr(part, field)) for part in entry.distributions.all()]


class TestRegister:
    def test_net_is_divided(self, song, user, split):
        entry = revenue(song, user, gross="1000", fee="100", taxes="50")
        assert entry.net == Decimal("850.00")
        assert amounts(entry) == amounts(entry, "amount_brl") == ["425.00", "255.00", "170.00"]
        assert {part.status for part in entry.distributions.all()} == {"pending"}

    def test_three_equal_parts(self, song, user):
        people = [
            (person(user, n), "other", p)
            for n, p in zip("ABC", ("33.34", "33.33", "33.33"), strict=True)
        ]
        services.submit_split(draft(song, user, *people), user)
        assert amounts(revenue(song, user, gross="100")) == ["33.34", "33.33", "33.33"]

    def test_type_chooses_the_split(self, song, user):
        authorship, master = active(song, user), active(song, user, kind="master")
        for kind, expected in (("publishing", authorship), ("master", master)):
            entry = revenue(song, user, revenue_type=kind)
            assert entry.distributions.get().participant == expected.shares.get().participant

    def test_split_of_the_start_of_the_period(self, song, user):
        old = active(song, user, start=date(2026, 1, 1))
        active(song, user, start=date(2026, 3, 15))
        assert revenue(song, user).distributions.get().participant == old.shares.get().participant

    def test_without_an_active_split(self, song, user):
        active(song, user, kind="master")
        active(song, user, start=date(2026, 3, 2))
        with pytest.raises(RightsError, match="Defina a divisão de direitos antes") as error:
            revenue(song, user)
        assert "01/03/2026" in str(error.value) and not RevenueEntry.objects.exists()

    def test_two_roles_become_one_payment(self, song, user):
        rui = person(user)
        split = draft(song, user, (rui, "lyricist", "40"), (rui, "melodist", "60"))
        services.submit_split(split, user)
        part = revenue(song, user).distributions.get()
        assert (part.percentage, part.amount) == (100, 1000)

    def test_dollar(self, song, user, split):
        usd = {"currency": "USD", "exchange_rate": Decimal("5.20")}
        entry = revenue(song, user, gross="100.01", **usd)
        assert amounts(entry) == ["50.01", "30.00", "20.00"]
        assert amounts(entry, "amount_brl") == ["260.05", "156.00", "104.00"]

    @pytest.mark.parametrize(
        ("changes", "message"),
        [
            ({"currency": "USD"}, "cotação"),
            ({"currency": "USD", "exchange_rate": Decimal("0")}, "cotação"),
            ({"exchange_rate": Decimal("5")}, "dólar"),
            ({"gross": "10", "fee": "8", "taxes": "2.01"}, "não podem passar"),
            ({"gross": "-1"}, "positivos"),
            ({"gross": "1.001"}, "duas casas"),
            ({"gross": "NaN"}, "positivos"),
            ({"gross": "1000000000000"}, "positivos"),
            (
                {"gross": "999999999999", "currency": "USD", "exchange_rate": Decimal("5")},
                "grande",
            ),
            ({"period_end": date(2026, 2, 28)}, "fim do período"),
            ({"revenue_type": "x"}, "inválidos"),
        ],
    )
    def test_invalid_values(self, song, user, split, changes, message):
        with pytest.raises(RightsError, match=message):
            revenue(song, user, **changes)
        assert not RevenueEntry.objects.exists()

    def test_net_may_be_zero(self, song, user, split):
        assert amounts(revenue(song, user, gross="10", fee="10")) == ["0.00"] * 3

    @pytest.mark.parametrize(
        "changes",
        [
            {"net": Decimal("1")},
            {"exchange_rate": Decimal("5")},
            {"currency": "USD"},
            {"period_end": date(2020, 1, 1)},
        ],
    )
    def test_database_also_refuses(self, song, user, split, changes):
        entry = revenue(song, user)
        with pytest.raises(IntegrityError), transaction.atomic():
            RevenueEntry.objects.filter(pk=entry.pk).update(**changes)


class TestChange:
    def test_update_recalculates_without_duplicates(self, song, user, split):
        entry = revenue(song, user)
        services.update_revenue(entry, data(gross="200"), notes="corrigida", user=user)
        entry.refresh_from_db()
        assert (entry.net, entry.notes) == (200, "corrigida")
        assert amounts(entry) == ["100.00", "60.00", "40.00"]

    def test_only_notes_after_a_payment(self, song, user, split):
        entry = revenue(song, user)
        part = services.mark_paid(entry.distributions.first(), TODAY, user=user)
        with pytest.raises(RightsError, match="só as notas"):
            services.update_revenue(entry, data(gross="200"), user=user)
        with pytest.raises(RightsError, match="já tem pagamento"):
            services.delete_revenue(entry, user)
        services.update_revenue(entry, data(), notes="paga", user=user)
        entry.refresh_from_db()
        assert (entry.net, entry.notes, entry.distributions.count()) == (1000, "paga", 3)

        services.mark_unpaid(part, user=user)
        services.update_revenue(entry, data(gross="200"), user=user)
        services.delete_revenue(entry, user)
        assert not RevenueDistribution.objects.exists()

    def test_notes_do_not_bring_a_newer_split(self, song, user, split):
        entry = revenue(song, user)
        active(song, user)  # substitui a divisão da mesma data
        services.update_revenue(entry, data(), notes="só a nota", user=user)
        assert entry.distributions.count() == 3
        services.update_revenue(entry, data(gross="5"), user=user)
        assert entry.distributions.count() == 1

    def test_stale_or_trashed(self, song, user, split):
        entry = revenue(song, user)
        part = entry.distributions.first()
        services.update_revenue(entry, data(gross="200"), user=user)
        with pytest.raises(RightsError, match="mudaram"):
            services.mark_paid(part, TODAY, user=user)
        services.delete_revenue(entry, user)
        with pytest.raises(RightsError, match="não existe mais"):
            services.delete_revenue(entry, user)
        other = revenue(song, user)
        compositions.trash_composition(song, by=user)
        with pytest.raises(RightsError):
            services.delete_revenue(other, user)

    @pytest.mark.parametrize("role", [Role.EDITOR, Role.VIEWER, None])
    def test_only_admins(self, song, user, other_user, split, role):
        if role:
            join(song, other_user, role)
        entry = revenue(song, user)
        part = entry.distributions.first()
        for change in (
            lambda: revenue(song, other_user),
            lambda: services.update_revenue(entry, data(), user=other_user),
            lambda: services.delete_revenue(entry, other_user),
            lambda: services.mark_paid(part, TODAY, user=other_user),
            lambda: services.mark_unpaid(part, user=other_user),
        ):
            with pytest.raises(PermissionDenied if role else Http404):
                change()


class TestPayment:
    @pytest.fixture
    def part(self, song, user, split):
        return revenue(song, user).distributions.first()

    def test_paid_once_and_undone_once(self, part, user):
        part = services.mark_paid(part, TODAY, user=user)
        assert (part.status, part.paid_at) == ("paid", TODAY)
        with pytest.raises(RightsError, match="já está"):
            services.mark_paid(part, TODAY, user=user)
        part = services.mark_unpaid(part, user=user)
        assert (part.status, part.paid_at) == ("pending", None)
        with pytest.raises(RightsError, match="ainda não"):
            services.mark_unpaid(part, user=user)

    def test_not_in_the_future(self, part, user):
        with pytest.raises(RightsError, match="futuro"):
            services.mark_paid(part, timezone.localdate() + timedelta(days=1), user=user)

    @pytest.mark.parametrize(
        ("name", "content"),
        [("pix.pdf", PDF), ("pix.PNG", image_bytes()), ("pix.jpg", image_bytes("JPEG"))],
    )
    def test_receipt_is_kept_and_removed(
        self, part, user, media_root, name, content, django_capture_on_commit_callbacks
    ):
        part = services.mark_paid(part, TODAY, receipt=upload(name, content), user=user)
        path = Path(part.receipt.path)
        assert path.read_bytes() == content and part.receipt_name == name
        assert name not in part.receipt.name
        with django_capture_on_commit_callbacks(execute=True):
            services.mark_unpaid(part, user=user)
        part.refresh_from_db()
        assert not path.exists() and not part.receipt and not part.receipt_name

    @pytest.mark.parametrize(
        ("name", "content"),
        [
            ("a.mp3", MP3),
            ("a.webp", image_bytes("WEBP")),
            ("a.pdf", MP3),
            ("a.png", image_bytes()[:200]),
            ("sem-extensao", PDF),
        ],
    )
    def test_invalid_receipt(self, part, user, media_root, name, content):
        with pytest.raises(RightsError):
            services.mark_paid(part, TODAY, receipt=upload(name, content), user=user)
        part.refresh_from_db()
        assert part.status == "pending" and not list(media_root.rglob("*.*"))

    def test_receipt_limit(self, part, user, media_root):
        big = SimpleUploadedFile("a.pdf", PDF + b"0" * 10 * 1024 * 1024)
        with pytest.raises(RightsError, match="limite"):
            services.mark_paid(part, TODAY, receipt=big, user=user)

    def test_receipt_leaves_with_the_composition(
        self, part, user, song, media_root, django_capture_on_commit_callbacks
    ):
        part = services.mark_paid(part, TODAY, receipt=upload("a.pdf", PDF), user=user)
        with django_capture_on_commit_callbacks(execute=True):
            RevenueEntry.objects.all().delete()
        assert not Path(part.receipt.path).exists()


@pytest.mark.django_db(transaction=True)
def test_payment_and_correction_at_the_same_time(user):
    """Só um dos dois vale: nunca uma receita recalculada com uma parte já paga."""
    song = CompositionFactory(by=user)
    active(song, user)
    entry = revenue(song, user)
    part = entry.distributions.get()
    barrier, errors = threading.Barrier(2), []

    def work(action):
        try:
            barrier.wait(timeout=10)
            action()
        except RightsError as exc:
            errors.append(exc)
        finally:
            connection.close()

    actions = (
        lambda: services.mark_paid(part, TODAY, user=user),
        lambda: services.update_revenue(entry, data(gross="5"), user=user),
    )
    threads = [threading.Thread(target=work, args=(action,)) for action in actions]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    final = RevenueDistribution.objects.get()
    assert len(errors) == 1
    assert (final.status, final.amount) in {("paid", Decimal("1000")), ("pending", Decimal("5"))}
