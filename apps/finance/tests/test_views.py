from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import MP3, PDF, upload
from apps.finance.models import Budget, Expense
from apps.projects.permissions import Role
from apps.projects.tests.factories import ProjectFactory, join
from apps.releases.tests.factories import ReleaseFactory, join_artist
from apps.rights.tests.factories import active, revenue

from .factories import manager_of, spend

pytestmark = pytest.mark.django_db


@pytest.fixture
def release(user):
    song = CompositionFactory(by=user, title="Maré")
    active(song, user)
    revenue(song, user, gross="100")
    return ReleaseFactory(by=user, title="Águas", tracks=[song])


def url(name, *args):
    return reverse(f"finance:{name}", args=args)


def fields(**changes):
    return {
        "scope": "personal",
        "category": "studio",
        "description": "Diária",
        "amount": "10.50",
        "date": "2026-03-10",
    } | changes


class TestExpenseModal:
    def test_create_refreshes_the_page(self, auth_client, user, media_root):
        assert (
            'value="personal" selected' in auth_client.get(url("expense_create")).content.decode()
        )
        response = auth_client.post(url("expense_create"), fields(receipt=upload("nota.pdf", PDF)))
        assert response["HX-Refresh"] == "true"
        expense = Expense.objects.get()
        assert (expense.owner, str(expense.amount), expense.receipt_name) == (
            user,
            "10.50",
            "nota.pdf",
        )
        response = auth_client.get(url("receipt", expense.pk))
        assert b"".join(response.streaming_content) == PDF
        assert response["Content-Type"] == "application/pdf"

    def test_starts_in_the_release(self, auth_client, release):
        page = auth_client.get(url("expense_create"), {"scope": "release", "release": release.pk})
        html = page.content.decode()
        assert 'value="release" selected' in html
        assert f'value="{release.pk}" selected' in html

    def test_errors_once(self, auth_client, media_root):
        html = auth_client.post(url("expense_create"), fields(scope="release")).content.decode()
        assert html.count("Escolha o lançamento.") == 1 and "não combina" not in html
        html = auth_client.post(
            url("expense_create"), fields(receipt=upload("a.mp3", MP3), amount="0")
        ).content.decode()
        assert "PDF, PNG ou JPG." in html and not Expense.objects.exists()
        html = auth_client.post(url("expense_create"), fields(date="2999-01-01")).content.decode()
        assert "entre 01/01/2000 e hoje" in html

    def test_hidden_target_is_ignored(self, auth_client, release):
        auth_client.post(url("expense_create"), fields(release=release.pk))
        assert Expense.objects.get().release is None

    def test_edit_and_trash(self, auth_client, user, media_root):
        expense = spend(user, receipt=upload("nota.pdf", PDF))
        html = auth_client.get(url("expense_edit", expense.pk)).content.decode()
        assert 'value="100.00"' in html and "Remover o comprovante atual" in html
        auth_client.post(url("expense_edit", expense.pk), fields(remove_receipt="on"))
        expense.refresh_from_db()
        assert str(expense.amount) == "10.50" and not expense.receipt
        assert auth_client.get(url("receipt", expense.pk)).status_code == 404
        assert auth_client.post(url("expense_trash", expense.pk))["HX-Refresh"] == "true"
        assert "Diária" in auth_client.get(reverse("core:trash")).content.decode()

    def test_another_persons_target_is_not_an_option(self, auth_client, other_user):
        other = ReleaseFactory(by=other_user)
        response = auth_client.post(
            url("expense_create"), fields(scope="release", release=other.pk)
        )
        assert "release" in response.context["form"].errors and not Expense.objects.exists()


class TestList:
    def test_filters_total_and_csv(self, auth_client, user, release):
        spend(user, "10", description="=Microfone", category="equipment")
        spend(user, "20", release=release, description="Clipe", category="video")
        spend(UserFactory(), "999", description="Alheia")
        spend(user, "5", description="Café", date=date(2025, 1, 1), category="other")

        def found(**query):
            context = auth_client.get(url("expenses"), query).context
            return {e.description for e in context["page_obj"].object_list}, context["total"]

        assert found() == ({"=Microfone", "Clipe", "Café"}, 35)
        assert found(q="cafe") == ({"Café"}, 5)
        assert found(categoria="video") == found(tipo="release") == ({"Clipe"}, 20)
        assert found(ate="2025-12-31") == ({"Café"}, 5)
        assert found(de="2026-01-01", ate="2025-01-01") == (set(), None)
        text = auth_client.get(url("expense_export"), {"de": "2026-01-01"}).content.decode()
        lines = text.splitlines()
        assert len(lines) == 3 and "Alheia" not in text
        assert "10/03/2026;Clipe;Videoclipe;Lançamento;Águas;;;Ana Souza;20,00" in lines
        assert ";'=Microfone;" in text
        assert auth_client.get(url("expense_export"), {"tipo": "x"}).status_code == 302

    def test_queries_do_not_grow(self, auth_client, user, release):
        def count():
            with CaptureQueriesContext(connection) as captured:
                auth_client.get(url("expenses"))
            return len(captured)

        spend(user, release=release)
        before = count()
        for _ in range(12):
            spend(user, release=release)
        assert count() <= before


class TestOverview:
    def test_cards_and_charts(self, auth_client, user, release):
        spend(user, "40", release=release)
        query = {"escopo": f"lancamento:{release.pk}"}
        response = auth_client.get(url("overview"), query)
        html = response.content.decode()
        assert response.context["balance"].balance == 60
        assert "R$ 60,00" in html and "A receber" not in html
        assert "A receber" in auth_client.get(url("overview")).content.decode()
        for name in ("categorias", "meses", "saldo"):
            payload = auth_client.get(url("chart_data", name), query).json()
            assert payload["chart"] == name and not payload["empty"]
        assert payload["datasets"][0]["data"] == ["60.00"]
        assert auth_client.get(url("chart_data", "x")).status_code == 404

    def test_scope_of_someone_else(self, client, other_user, release):
        client.force_login(other_user)
        query = {"escopo": f"lancamento:{release.pk}"}
        assert "scope" not in client.get(url("overview"), query).context
        assert client.get(url("chart_data", "saldo"), query).status_code == 400
        assert client.get(url("report_export"), query).status_code == 302

    def test_csv(self, auth_client, user, release):
        spend(user, "140", release=release)
        query = {"escopo": f"lancamento:{release.pk}"}
        lines = auth_client.get(url("report_export"), query).content.decode().splitlines()
        # O negativo continua número: sem o apóstrofo que protege textos.
        assert lines[1] == "Águas;03/2026;100,00;140,00;-40,00;-40,00"


class TestRelease:
    def test_budget(self, auth_client, user, release):
        spend(user, "150", release=release, category="video")
        page = url("release", release.pk)
        response = auth_client.post(url("budget_save", release.pk), {"video": "100", "studio": ""})
        assert response.url == page and Budget.objects.count() == 1
        html = auth_client.get(page).content.decode()
        assert "Acima do orçamento: Videoclipe." in html.replace("</i>", "")
        assert "R$ 50,00" in html and "(50,00%)" in html and "-33,33%" in html
        html = auth_client.post(url("budget_save", release.pk), {"video": "-1"}).content.decode()
        assert "maior ou igual a 0" in html and Budget.objects.get().planned_amount == 100
        lines = auth_client.get(url("budget_export", release.pk)).content.decode().splitlines()
        assert "Águas;Videoclipe;100,00;150,00;50,00;50,00;sim" in lines

    def test_without_expenses_roi_is_a_dash(self, auth_client, release):
        html = auth_client.get(url("release", release.pk)).content.decode()
        assert '<div class="cp-stat">—</div>' in html

    def test_member_sees_the_release_but_not_its_finance(self, client, other_user, release):
        join_artist(release.artist_profile, other_user)
        client.force_login(other_user)
        assert (
            url("release", release.pk)
            not in client.get(release.get_absolute_url()).content.decode()
        )
        assert client.get(url("release", release.pk)).status_code == 404

    def test_owner_gets_the_tab(self, auth_client, release):
        html = auth_client.get(release.get_absolute_url()).content.decode()
        assert url("release", release.pk) in html

    def test_manager_only_reads(self, client, user, other_user, release, media_root):
        expense = spend(user, release=release, receipt=upload("nota.pdf", PDF))
        manager_of(release.artist_profile, user, other_user, can_view_finance=True)
        client.force_login(other_user)
        html = client.get(url("release", release.pk)).content.decode()
        assert "Diária de estúdio" in html
        assert "Salvar orçamento" not in html and "Adicionar despesa" not in html
        assert "Detalhes" not in html  # sem acesso à tela do lançamento
        assert client.post(url("budget_save", release.pk), {}).status_code == 403
        for name in ("expense_edit", "receipt"):
            assert client.get(url(name, expense.pk)).status_code == 403
        assert client.post(url("expense_trash", expense.pk)).status_code == 403


def test_project_button_is_only_for_admins(client, user, other_user):
    project = ProjectFactory(by=user)
    join(project, other_user, Role.EDITOR)
    link = f"escopo=projeto:{project.pk}"
    for who, visible in ((user, True), (other_user, False)):
        client.force_login(who)
        html = client.get(project.get_absolute_url()).content.decode()
        assert (link in html) is visible


def test_admin_hides_personal_expenses(client, user, release):
    spend(user, description="Segredo")
    shared = spend(user, release=release, description="Clipe")
    boss = get_user_model().objects.create_superuser(email="chefe@exemplo.com", password="x")
    client.force_login(boss)
    html = client.get("/admin/finance/expense/").content.decode()
    assert "Clipe" in html and "Segredo" not in html
    assert client.get(f"/admin/finance/expense/{shared.pk}/change/").status_code == 200
    assert client.get("/admin/finance/budget/").status_code == 200
