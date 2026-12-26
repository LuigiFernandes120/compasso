from datetime import date

import pytest
import time_machine
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.compositions.tests.factories import CompositionFactory
from apps.notifications import agenda
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.releases.tests.factories import ReleaseFactory
from apps.workflow.services import create_task, set_task_status

pytestmark = pytest.mark.django_db


def url(name, *args):
    return reverse(f"notifications:{name}", args=args)


def send(user, title="Oi", link="/tarefas/"):
    notify(user, "comment", title, "Corpo", link)
    return Notification.objects.filter(recipient=user).first()


class TestBell:
    def test_badge(self, auth_client, user, other_user):
        assert auth_client.get(url("badge")).text.strip() == ""
        send(user), send(user), send(other_user)
        html = auth_client.get(url("badge")).text
        assert ">2</span>" in html and "(2 não lidas)" in html
        Notification.objects.bulk_create(
            Notification(recipient=user, kind="comment", title="x") for _ in range(100)
        )
        assert "99+" in auth_client.get(url("badge")).text

    def test_expired_session_stops_the_polling(self, client):
        response = client.get(url("badge"))
        assert response.status_code == 286 and response.content == b""

    def test_menu_shows_the_ten_latest(self, auth_client, user, other_user):
        assert "Nenhuma notificação" in auth_client.get(url("menu")).text
        send(other_user, "Alheia")
        for number in range(12):
            send(user, f"Aviso {number:02}")
        html = auth_client.get(url("menu")).text
        assert html.count("Aviso ") == 10 and "Aviso 11" in html and "Aviso 01" not in html
        assert "Alheia" not in html and url("list") in html

    def test_every_page_has_the_bell(self, auth_client, client):
        html = auth_client.get("/").text
        assert url("badge") in html and "load, every 60s" in html

    def test_home_card(self, auth_client, user):
        send(user, "<b>Aviso</b>")
        html = auth_client.get("/").text
        assert "&lt;b&gt;Aviso&lt;/b&gt;" in html and url("calendar") in html


class TestList:
    def test_filters_and_mark_all(self, auth_client, user, other_user):
        old, _new, foreign = send(user, "Velha"), send(user, "Nova"), send(other_user, "Alheia")
        auth_client.get(url("open", old.pk))

        def titles(**query):
            page = auth_client.get(url("list"), query).context["page_obj"]
            return [item.title for item in page.object_list]

        assert titles() == titles(situacao="x") == ["Nova", "Velha"]
        assert titles(situacao="nao-lidas") == ["Nova"]
        assert titles(situacao="lidas") == ["Velha"]

        assert auth_client.get(url("mark_all_read")).status_code == 405
        old.refresh_from_db()
        first_read = old.read_at
        assert auth_client.post(url("mark_all_read")).url == url("list")
        assert titles(situacao="nao-lidas") == []
        assert auth_client.get(url("badge")).text.strip() == ""
        old.refresh_from_db()
        foreign.refresh_from_db()
        assert old.read_at == first_read and foreign.read_at is None

    def test_pages(self, auth_client, user):
        for _ in range(21):
            send(user)
        response = auth_client.get(url("list"))
        assert len(response.context["page_obj"].object_list) == 20 and "?page=2" in response.text

    def test_open(self, auth_client, user):
        notification = send(user, link="/tarefas/")
        assert auth_client.get(url("open", notification.pk)).url == "/tarefas/"
        notification.refresh_from_db()
        first_read = notification.read_at
        assert first_read
        auth_client.get(url("open", notification.pk))
        notification.refresh_from_db()
        assert notification.read_at == first_read

    @pytest.mark.parametrize("link", ["", "https://exemplo.com/", "//exemplo.com"])
    def test_open_never_leaves_the_site(self, auth_client, user, link):
        assert auth_client.get(url("open", send(user, link=link).pk)).url == url("list")

    def test_someone_elses(self, auth_client, other_user):
        notification = send(other_user)
        assert auth_client.get(url("open", notification.pk)).status_code == 404
        notification.refresh_from_db()
        assert notification.read_at is None

    def test_admin_does_not_show_the_content(self, client, user):
        notification = send(user, "Segredo", "/convite-secreto/")
        boss = get_user_model().objects.create_superuser(email="chefe@exemplo.com", password="x")
        client.force_login(boss)
        for page in ("", f"{notification.pk}/change/"):
            response = client.get(f"/admin/notifications/notification/{page}")
            assert response.status_code == 200 and "convite-secreto" not in response.text
            assert "Segredo" not in response.text


class TestTaskLink:
    def test_opens_the_task(self, auth_client, user):
        song = CompositionFactory(by=user)
        task = create_task(song, by=user, title="Voz")
        other = create_task(CompositionFactory(by=user), by=user, title="Outra")
        assert auth_client.get(task.get_absolute_url()).context["open_task"] == task.pk
        page = reverse("compositions:tab", args=[song.pk, "tarefas"])
        for value in (other.pk, "x", "", "²", "9" * 30):
            assert auth_client.get(page, {"tarefa": value}).context["open_task"] is None


class TestGrid:
    @pytest.mark.parametrize(
        ("month", "start", "end", "weeks", "days"),
        [
            ("2024-02", date(2024, 1, 28), date(2024, 3, 2), 5, 29),
            ("2026-02", date(2026, 2, 1), date(2026, 2, 28), 4, 28),  # começa no domingo
            ("2026-12", date(2026, 11, 29), date(2027, 1, 2), 5, 31),
            ("2027-01", date(2026, 12, 27), date(2027, 2, 6), 6, 31),
            ("2026-04", date(2026, 3, 29), date(2026, 5, 2), 5, 30),
        ],
    )
    def test_months(self, user, month, start, end, weeks, days):
        grid = agenda.month_weeks(user, agenda.parse_month(month), all_tasks=False)
        flat = [day for week in grid for day in week]
        assert (flat[0]["date"], flat[-1]["date"], len(grid)) == (start, end, weeks)
        assert all(week[0]["date"].weekday() == 6 for week in grid)
        assert sum(day["in_month"] for day in flat) == days

    def test_navigation_crosses_the_year(self):
        assert agenda.neighbors(date(2026, 12, 1)) == (date(2026, 11, 1), date(2027, 1, 1))
        assert agenda.neighbors(date(2027, 1, 1)) == (date(2026, 12, 1), date(2027, 2, 1))
        assert agenda.neighbors(date(2024, 1, 1))[1] == date(2024, 2, 1)
        assert agenda.neighbors(date(2000, 1, 1))[0] is None
        assert agenda.neighbors(date(2100, 12, 1))[1] is None

    @time_machine.travel("2026-06-01T02:00:00Z")  # em Manaus ainda é 31/05
    def test_invalid_month_is_the_current_one(self):
        for text in ("", "2026-13", "2026-00", "1999-01", "9999-12", "x", "2026-1", "²026-01"):
            assert agenda.parse_month(text) == date(2026, 5, 1)


class TestCalendar:
    @pytest.fixture(autouse=True)
    def _clock(self):
        with time_machine.travel("2026-05-20T15:00:00Z", tick=False):
            yield

    @pytest.fixture
    def song(self, user, other_user):
        song = CompositionFactory(by=user, title="Maré")
        join(song, other_user, Role.EDITOR)
        return song

    def day(self, client, day="2026-05-20", **query):
        response = client.get(url("calendar_day"), {"dia": day, **query})
        return [(item.title, item.state.key) for item in response.context["items"]]

    def test_tasks_states_and_filters(self, auth_client, user, other_user, song):
        due = date(2026, 5, 19)
        create_task(song, by=user, title="Minha", assignee=user, due_date=due)
        create_task(song, by=user, title="Dele", assignee=other_user, due_date=due)
        create_task(song, by=user, title="De ninguém", due_date=date(2026, 5, 20))
        done = create_task(song, by=user, title="Feita", assignee=user, due_date=due)
        set_task_status(done, "done", by=user)
        assert self.day(auth_client, "2026-05-19") == [("Minha", "overdue"), ("Feita", "done")]
        assert self.day(auth_client) == []
        assert self.day(auth_client, "2026-05-19", tarefas="todas") == [
            ("Dele", "overdue"),
            ("Minha", "overdue"),
            ("Feita", "done"),
        ]
        assert self.day(auth_client, tarefas="todas") == [("De ninguém", "open")]

    def test_nothing_invisible(self, auth_client, other_user):
        """Nem tarefas nem lançamentos de outras pessoas, em nenhum dos filtros."""
        day = date(2026, 5, 20)
        hidden = CompositionFactory(by=other_user)
        create_task(hidden, by=other_user, title="Alheia", assignee=other_user, due_date=day)
        ReleaseFactory(by=other_user, title="Disco alheio", release_date=day)
        for query in ({}, {"tarefas": "todas"}):
            assert self.day(auth_client, **query) == []
            html = auth_client.get(url("calendar"), query).text
            assert "Alheia" not in html and "Disco alheio" not in html

    def test_page(self, auth_client, user, song):
        day = date(2026, 5, 20)
        release = ReleaseFactory(by=user, title="Águas", release_date=day)
        for number in range(4):
            create_task(song, by=user, title=f"Tarefa {number}", assignee=user, due_date=day)
        response = auth_client.get(url("calendar"))
        html = response.text
        assert "Maio de 2026" in html and "Águas" in html and "Tarefa 1" in html
        assert "Tarefa 2" not in html and ">+2<" in html and "20 de maio: ver 5 itens" in html
        assert 'title="domingo"' in html.split("</th>")[0].lower()
        assert "?mes=2026-04" in html and "?mes=2026-06" in html
        page = auth_client.get(url("calendar_day"), {"dia": "2026-05-20"}).text
        assert release.get_absolute_url() in page and "?tarefa=" in page

    def test_filter_survives_the_navigation(self, auth_client):
        html = auth_client.get(url("calendar"), {"mes": "2026-12", "tarefas": "todas"}).text
        assert "?mes=2027-01&amp;tarefas=todas" in html

    def test_htmx_gets_only_the_grid(self, auth_client):
        response = auth_client.get(url("calendar"), headers={"HX-Request": "true"})
        assert "<html" not in response.text and 'id="calendar"' in response.text
        assert "HX-Request" in response["Vary"]
        headers = {"HX-Request": "true", "HX-History-Restore-Request": "true"}
        assert "<html" in auth_client.get(url("calendar"), headers=headers).text

    def test_invalid_day(self, auth_client):
        for day in ("", "x", "2026-02-30"):
            assert auth_client.get(url("calendar_day"), {"dia": day}).status_code == 404
        assert self.day(auth_client, "0001-01-01") == self.day(auth_client, "9999-12-31") == []

    def test_fixed_number_of_queries(self, user, song, django_assert_num_queries):
        first = date(2026, 5, 1)
        for number in range(1, 9):
            create_task(song, by=user, title="x", assignee=user, due_date=date(2026, 5, number))
            ReleaseFactory(by=user, release_date=date(2026, 5, number))
        for all_tasks in (False, True):
            with django_assert_num_queries(2):
                agenda.month_weeks(user, first, all_tasks=all_tasks)


@pytest.mark.parametrize("name", ["calendar_day", "mark_all_read"])
def test_login_is_required(client, name):
    """As demais rotas estão em tests/test_protected_urls.py."""
    call = client.post if name == "mark_all_read" else client.get
    assert call(url(name)).url.startswith(reverse("accounts:login"))
