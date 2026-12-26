from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import MP3, PDF, upload
from apps.profiles import services as profiles
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.rights import reports, services
from apps.rights.models import RevenueEntry
from apps.streaming.models import Platform

from .factories import TODAY, active, draft, person, revenue

pytestmark = pytest.mark.django_db
USD = {"currency": "USD", "exchange_rate": Decimal("5.20")}


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


@pytest.fixture
def shared(song, user, other_user):
    """Bruno (com conta, sem papel na música) tem 40%; Rui, 60%."""
    split = draft(
        song,
        user,
        (person(user, "Rui Segredo"), "lyricist", "60"),
        (person(user, "Bruno", other_user), "melodist", "40"),
    )
    services.submit_split(split, user)
    services.respond_share(split.shares.get(participant__name="Bruno"), other_user, True)
    return split


def tab(song):
    return reverse("compositions:tab", args=[song.pk, "receitas"])


def fields(**changes):
    return {
        "revenue_type": "publishing",
        "period_start": "2026-03-01",
        "period_end": "2026-03-31",
        "gross": "1000",
        "distributor_fee": "100",
        "taxes": "50",
        "currency": "BRL",
    } | changes


class TestForm:
    def test_create(self, auth_client, song, shared):
        spotify = Platform.objects.get(slug="spotify")
        url = reverse("rights:revenue_create", args=[song.pk])
        assert auth_client.get(url).status_code == 200
        response = auth_client.post(url, fields(platform=spotify.pk, notes="março"))
        entry = RevenueEntry.objects.get()
        assert response.url == f"{tab(song)}?aberta={entry.pk}"
        html = auth_client.get(response.url).content.decode()
        for text in ("Spotify", "R$ 850,00", "R$ 510,00", "R$ 340,00", "março", "0 de 2 pagos"):
            assert text in html
        assert "<details open>" in html

    def test_errors_keep_the_typed_values(self, auth_client, song, shared):
        url = reverse("rights:revenue_create", args=[song.pk])
        html = auth_client.post(url, fields(currency="USD")).content.decode()
        assert "Informe a cotação do dólar." in html and 'value="1000"' in html
        assert not RevenueEntry.objects.exists()

    def test_leftover_rate_is_ignored_in_reais(self, auth_client, song, shared):
        url = reverse("rights:revenue_create", args=[song.pk])
        auth_client.post(url, fields(exchange_rate="5.2", distributor_fee="", taxes=""))
        entry = RevenueEntry.objects.get()
        assert entry.exchange_rate is None and entry.net == 1000

    def test_preview_saves_nothing(self, auth_client, song, shared):
        url = reverse("rights:revenue_preview", args=[song.pk])
        html = auth_client.get(url, fields(currency="USD", exchange_rate="5.2")).content.decode()
        assert "US$ 850,00" in html and "US$ 340,00" in html and "R$ 1.768,00" in html
        assert "Preencha o período" in auth_client.get(url).content.decode()
        html = auth_client.get(url, fields(revenue_type="master")).content.decode()
        assert "Defina a divisão" in html and "R$ 850,00" in html
        assert not RevenueEntry.objects.exists()

    def test_after_a_payment_only_notes_change(self, auth_client, song, user, shared):
        entry = revenue(song, user)
        services.mark_paid(entry.distributions.first(), TODAY, user=user)
        url = reverse("rights:revenue_edit", args=[song.pk, entry.pk])
        assert "só as notas podem mudar" in auth_client.get(url).content.decode()
        auth_client.post(url, fields(gross="9", notes="nova"))
        entry.refresh_from_db()
        assert (entry.gross, entry.notes) == (1000, "nova")

    def test_edit_and_delete(self, auth_client, song, user, shared):
        entry = revenue(song, user)
        url = reverse("rights:revenue_edit", args=[song.pk, entry.pk])
        assert 'value="1000.00"' in auth_client.get(url).content.decode()
        auth_client.post(url, fields(gross="150"))
        entry.refresh_from_db()
        assert entry.net == 0
        delete = reverse("rights:revenue_delete", args=[song.pk, entry.pk])
        services.mark_paid(entry.distributions.first(), TODAY, user=user)
        assert "já tem pagamento" in auth_client.post(delete, follow=True).content.decode()
        services.mark_unpaid(entry.distributions.first(), user=user)
        assert "Receita excluída" in auth_client.post(delete, follow=True).content.decode()


class TestTabAndPayment:
    def pay(self, client, song, part, **extra):
        url = reverse("rights:part_pay", args=[song.pk, part.pk])
        return client.post(url, {"paid_at": "2026-03-10", "page": "1", **extra}, follow=True)

    def test_pay_with_receipt_and_undo(self, auth_client, song, user, shared, media_root):
        part = revenue(song, user).distributions.first()
        html = self.pay(auth_client, song, part, receipt=upload("pix.pdf", PDF)).content.decode()
        assert "Pagamento registrado" in html and "1 de 2 pagos" in html and "10/03/2026" in html
        assert reverse("rights:receipt", args=[part.pk]) in html
        undo = reverse("rights:part_unpay", args=[song.pk, part.pk])
        assert "Pagamento desfeito" in auth_client.post(undo, follow=True).content.decode()
        assert "ainda não foi paga" in auth_client.post(undo, follow=True).content.decode()

    def test_invalid_payment(self, auth_client, song, user, shared, media_root):
        part = revenue(song, user).distributions.first()
        html = self.pay(auth_client, song, part, receipt=upload("a.mp3", MP3)).content.decode()
        assert "PDF, PNG ou JPG" in html
        assert "futuro" in self.pay(auth_client, song, part, paid_at="2999-01-01").content.decode()
        part.refresh_from_db()
        assert part.status == "pending"

    def test_queries_do_not_grow(self, auth_client, song, user, shared):
        def count():
            with CaptureQueriesContext(connection) as captured:
                auth_client.get(tab(song))
            return len(captured)

        revenue(song, user)
        before = count()
        for _ in range(15):
            revenue(song, user)
        assert count() <= before


class TestManager:
    @pytest.fixture
    def manager(self, song, user):
        manager = UserFactory()
        artist = profiles.create_artist_profile(owner=user, stage_name="Banda")
        song.artist_profiles.add(artist)
        link = profiles.invite_manager(
            artist, email=manager.email, by=user, can_view_compositions=True, can_view_finance=True
        )
        profiles.accept_link(link, by=manager)
        return manager

    def test_with_the_flag_reads_only(self, client, song, user, shared, manager, media_root):
        entry = revenue(song, user)
        part = services.mark_paid(
            entry.distributions.first(), TODAY, receipt=upload("a.pdf", PDF), user=user
        )
        client.force_login(manager)
        html = client.get(tab(song)).content.decode()
        assert "R$ 1.000,00" in html and "Rui Segredo" in html
        assert "Lançar receita" not in html and "Desfazer" not in html and "comprovante" not in html
        assert client.get(reverse("rights:revenue_create", args=[song.pk])).status_code == 403
        assert client.get(reverse("rights:receipt", args=[part.pk])).status_code == 404
        assert client.get(reverse("rights:report")).context["summary"]["total"] == 1000

    def test_without_the_flag_sees_nothing(self, client, song, user, shared, manager):
        revenue(song, user)
        manager.managed_links.update(can_view_finance=False)
        client.force_login(manager)
        assert client.get(tab(song)).status_code == 404
        assert client.get(reverse("rights:report")).context["summary"]["entries"] == 0


class TestEarnings:
    url = "/recebimentos/"

    def test_only_own_parts_and_totals(self, client, song, user, other_user, shared):
        revenue(song, user, gross="100")
        paid = revenue(song, user, gross="50").distributions.get(participant__name="Bruno")
        services.mark_paid(paid, TODAY, user=user)
        revenue(song, user, gross="10", **USD)
        client.force_login(other_user)
        response = client.get(self.url)
        html = response.content.decode()
        assert response.context["totals"] == [
            {"currency": "BRL", "pending": Decimal("40.00"), "paid": Decimal("20.00")},
            {"currency": "USD", "pending": Decimal("4.00"), "paid": Decimal("0.00")},
        ]
        assert "US$ 4,00" in html and "R$ 20,80" in html
        assert "Segredo" not in html and "60,00" not in html
        # Dono da música sem parte vinculada à conta: nada a receber.
        client.force_login(user)
        assert not client.get(self.url).context["totals"]

    def test_filters(self, client, song, user, other_user, shared):
        march = revenue(song, user)
        april = revenue(song, user, period_start=date(2026, 4, 1), period_end=date(2026, 4, 30))
        services.mark_paid(april.distributions.get(participant__name="Bruno"), TODAY, user=user)
        client.force_login(other_user)

        def found(**query):
            page = client.get(self.url, query).context["page_obj"]
            return {part.entry_id for part in page.object_list}

        both = {march.pk, april.pk}
        assert found() == found(musica=song.pk) == both
        assert found(situacao="paid") == found(de="2026-04-01") == {april.pk}
        assert found(situacao="pending") == found(ate="2026-03-31") == {march.pk}
        assert found(de="2026-05-01", ate="2026-04-01") == set()
        assert found(musica=CompositionFactory(by=user).pk) == set()

    def test_trashed_song(self, client, song, user, other_user, shared):
        revenue(song, user)
        compositions.trash_composition(song, by=user)
        client.force_login(other_user)
        assert not client.get(self.url).context["totals"]


def test_receipt_access(client, song, user, other_user, shared, media_root):
    parts = revenue(song, user).distributions
    bruno, rui = parts.get(participant__name="Bruno"), parts.get(participant__name="Rui Segredo")
    for part in (bruno, rui):
        services.mark_paid(part, TODAY, receipt=upload("Pix março.pdf", PDF), user=user)
    admin, editor = UserFactory(), UserFactory()
    join(song, admin, Role.ADMIN)
    join(song, editor, Role.EDITOR)

    def status(who, part):
        client.force_login(who)
        return client.get(reverse("rights:receipt", args=[part.pk])).status_code

    assert [status(who, bruno) for who in (user, admin, other_user, editor)] == [200, 200, 200, 404]
    assert status(other_user, rui) == 404

    client.force_login(other_user)
    response = client.get(reverse("rights:receipt", args=[bruno.pk]))
    assert response["Content-Type"] == "application/pdf"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert b"".join(response.streaming_content) == PDF
    client.logout()
    assert client.get(reverse("rights:receipt", args=[bruno.pk])).status_code == 302

    services.mark_unpaid(rui, user=user)
    assert status(user, rui) == 404
    bruno.refresh_from_db()
    bruno.receipt.storage.delete(bruno.receipt.name)
    assert status(user, bruno) == 404


class TestReport:
    @pytest.fixture
    def data(self, song, user, shared):
        spotify = Platform.objects.get(slug="spotify")
        other = CompositionFactory(by=user, title="=Sol")
        active(other, user)
        revenue(song, user, gross="100", fee="10", platform=spotify)
        revenue(song, user, gross="10.01", platform=spotify, **USD)
        may = {"period_start": date(2026, 5, 10), "period_end": date(2026, 6, 30)}
        revenue(other, user, gross="30", **may)
        stranger = UserFactory()
        hidden = CompositionFactory(by=stranger, title="Alheia")
        active(hidden, stranger)
        revenue(hidden, stranger)
        return reports.ReportFilters(user=user)

    @staticmethod
    def rows(found):
        return [(r.label, r.entries, str(r.brl), str(r.usd), str(r.total)) for r in found]

    def test_exact_sums(self, data):
        # US$ 10,01 → 6,01 e 4,00 → R$ 31,25 + R$ 20,80 = R$ 52,05.
        assert reports.summary(data) == {
            "entries": 3,
            "brl": Decimal("120.00"),
            "usd": Decimal("10.01"),
            "total": Decimal("172.05"),
        }
        march = (2, "90.00", "10.01", "142.05")
        may = (1, "30.00", "0.00", "30.00")
        assert self.rows(reports.by_track(data)) == [("Maré", *march), ("=Sol", *may)]
        assert self.rows(reports.by_platform(data)) == [
            ("Spotify", *march),
            ("Sem plataforma", *may),
        ]
        assert self.rows(reports.by_month(data)) == [("03/2026", *march), ("05/2026", *may)]

    def test_page_and_filters(self, data, auth_client):
        def total(**query):
            return auth_client.get(reverse("rights:report"), query).context["summary"]["total"]

        assert total() == Decimal("172.05")
        assert total(moeda="USD") == Decimal("52.05")
        assert total(de="2026-04-01") == total(moeda="BRL", de="2026-05-10") == 30
        assert total(ate="2026-03-31") == Decimal("142.05")
        response = auth_client.get(
            reverse("rights:report"), {"de": "2026-05-01", "ate": "2026-01-01"}
        )
        assert (
            "não pode vir antes" in response.content.decode() and "summary" not in response.context
        )

    def test_charts(self, data, auth_client):
        def chart(name, **query):
            return auth_client.get(reverse("rights:report_chart", args=[name]), query)

        payload = chart("periodo").json()
        assert payload["labels"] == ["03/2026", "04/2026", "05/2026"]
        assert payload["datasets"][0]["data"] == ["142.05", None, "30.00"]
        assert payload["currency"] == "BRL"
        assert chart("musicas").json()["labels"] == ["Maré", "=Sol"]
        assert chart("plataformas", moeda="USD").json()["datasets"][0]["data"] == ["52.05"]
        assert chart("periodo", de="2030-01-01").json()["empty"]
        assert chart("x").status_code == 404
        assert chart("musicas", moeda="x").status_code == 400

    def test_csv(self, data, auth_client):
        lines = auth_client.get(reverse("rights:report_export")).content.decode().splitlines()
        assert len(lines) == 4 and "Alheia" not in "".join(lines)
        assert (
            "Maré;Autoral;Spotify;01/03/2026;31/03/2026;USD;10,01;0,00;0,00;10,01;5,2000;52,05"
            in (lines)
        )
        assert lines[-1].startswith("'=Sol;")
        url = reverse("rights:report_export")
        assert auth_client.get(url, {"moeda": "x"}).status_code == 302

    def test_editor_and_trash_are_left_out(self, data, client, song, user):
        editor = UserFactory()
        join(song, editor, Role.EDITOR)
        assert reports.summary(reports.ReportFilters(user=editor))["entries"] == 0
        compositions.trash_composition(song, by=user)
        assert reports.summary(data)["entries"] == 1


def test_menu_marks_rights_as_active(auth_client):
    html = auth_client.get("/recebimentos/").context["nav_sections"]
    active_items = [item["url_name"] for s in html for item in s["items"] if item["active"]]
    assert active_items == ["rights:overview"]


def test_admin_is_read_only(client, song, user, shared):
    entry = revenue(song, user)
    boss = get_user_model().objects.create_superuser(email="chefe@exemplo.com", password="x")
    client.force_login(boss)
    base = "/admin/rights/revenueentry/"
    assert client.get(base).status_code == 200
    assert client.get(f"{base}{entry.pk}/change/").status_code == 200
    assert client.get(f"{base}add/").status_code == 403
