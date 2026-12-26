from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.rights import services
from apps.rights.models import RightsSplit

from .factories import active, draft, person

pytestmark = pytest.mark.django_db


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


def tab(song):
    return reverse("compositions:tab", args=[song.pk, "direitos"])


def payload(*rows, start="2026-03-01", total=None, **extra):
    data = {
        "effective_from": start,
        "shares-TOTAL_FORMS": total or len(rows),
        "shares-INITIAL_FORMS": 0,
        **extra,
    }
    for index, row in enumerate(rows):
        if row:
            who, role, value = row
            data |= {
                f"shares-{index}-participant": who.pk if who else "",
                f"shares-{index}-role": role,
                f"shares-{index}-percentage": value,
            }
    return data


def create_url(song, kind="autoral"):
    return reverse("rights:split_create", args=[song.pk, kind])


class TestForm:
    def test_whole_flow(self, auth_client, client, song, user, other_user):
        ana, bruno, rui = (
            person(user, "Ana", user),
            person(user, "Bruno", other_user),
            person(user, "Rui"),
        )
        response = auth_client.post(
            create_url(song),
            payload(
                (ana, "lyricist", "50"),
                (bruno, "melodist", "30"),
                (rui, "arranger", "20"),
                submit="1",
            ),
        )
        assert response.url == tab(song)
        split = RightsSplit.objects.get()
        assert split.status == "pending_acceptance"
        for who, name in ((user, "Ana"), (other_user, "Bruno")):
            client.force_login(who)
            share = split.shares.get(participant__name=name)
            url = reverse("rights:share_respond", args=[share.pk])
            assert client.post(url, {"answer": "accept"}).url == reverse("rights:overview")
        split.refresh_from_db()
        assert split.status == "active"
        client.force_login(user)
        html = client.get(tab(song)).content.decode()
        assert "Vigente" in html and "Sem conta" in html and "50,00%" in html

    @pytest.mark.parametrize(
        ("value", "message"), [("49.99", "faltam 0,01%"), ("50.01", "sobram 0,01%")]
    )
    def test_wrong_sum_keeps_what_was_typed_and_saves_nothing(
        self, auth_client, song, user, value, message
    ):
        data = payload(
            (person(user, "A"), "other", "50"), (person(user, "B"), "other", value), submit="1"
        )
        response = auth_client.post(create_url(song, "fonograma"), data)
        html = response.content.decode()
        assert response.status_code == 200 and message in html and f'value="{value}"' in html
        assert not RightsSplit.objects.exists()

    def test_draft_may_be_incomplete_and_ignores_blank_and_removed_rows(
        self, auth_client, song, user
    ):
        rows = (None, (person(user), "other", "10"), (None, "", ""))
        auth_client.post(create_url(song), payload(*rows))
        split = RightsSplit.objects.get()
        assert split.status == "draft" and split.shares.count() == 1

    def test_removed_row_does_not_come_back_with_an_error(self, auth_client, song, user):
        rows = (None, (person(user), "other", "10"))
        response = auth_client.post(create_url(song), payload(*rows, submit="1"))
        assert [row.prefix for row in response.context["formset"].rows()] == ["shares-1"]

    def test_field_errors(self, auth_client, song, user):
        response = auth_client.post(
            create_url(song), payload((None, "other", "0"), (person(user), "", "101"))
        )
        first, second = response.context["formset"].errors
        assert set(first) == {"participant", "percentage"}
        assert set(second) == {"role", "percentage"}

    def test_too_many_shares(self, auth_client, song, user):
        rows = [(person(user, f"P{i}"), "other", "1") for i in range(51)]
        response = auth_client.post(create_url(song), payload(*rows))
        assert "no máximo 50" in response.content.decode()

    def test_edit_can_remove_a_saved_row(self, auth_client, song, user):
        a, b = person(user, "A"), person(user, "B")
        split = draft(song, user, (a, "other", "60"), (b, "other", "40"))
        url = reverse("rights:split_edit", args=[song.pk, split.pk])
        page = auth_client.get(url).content.decode()
        assert 'name="shares-INITIAL_FORMS" value="0"' in page
        assert 'value="60.00"' in page and 'value="2026-03-01"' in page
        auth_client.post(url, payload(None, (b, "label", "100"), submit="1"))
        split.refresh_from_db()
        assert split.status == "active" and split.shares.get().role == "label"

    def test_new_one_copies_the_current_and_keeps_history(self, auth_client, song, user):
        old = active(song, user)
        page = auth_client.get(create_url(song)).content.decode()
        assert "Copiada da divisão vigente" in page and 'value="100.00"' in page
        start = timezone.localdate() + timedelta(days=30)
        data = payload((person(user, "Lia"), "other", "100"), start=start.isoformat(), submit="1")
        auth_client.post(create_url(song), data)
        assert RightsSplit.objects.filter(status="active").count() == 2
        assert auth_client.get(tab(song)).context["cards"][0][2] == old

    def test_active_split_has_no_edit_page(self, auth_client, song, user):
        split = active(song, user)
        url = reverse("rights:split_edit", args=[song.pk, split.pk])
        assert auth_client.get(url).url == tab(song)

    def test_row(self, auth_client, song):
        url = reverse("rights:share_row", args=[song.pk, "autoral"])
        html = auth_client.get(url, {"shares-TOTAL_FORMS": "3"}).content.decode()
        assert "shares-3-role" in html and 'value="4"' in html
        for bad in ("", "x", "-1", "100"):
            assert auth_client.get(url, {"shares-TOTAL_FORMS": bad}).status_code == 404

    @pytest.mark.parametrize("name", ["split_create", "share_row"])
    def test_unknown_kind(self, auth_client, song, name):
        assert auth_client.get(reverse(f"rights:{name}", args=[song.pk, "x"])).status_code == 404

    def test_colleague_does_not_see_the_email(self, client, song, user, other_user):
        join(song, other_user, Role.ADMIN)
        draft(song, user, (person(user, "Rui", email="rui@exemplo.com"), "other", "10"))
        client.force_login(other_user)
        split = RightsSplit.objects.get()
        url = reverse("rights:split_edit", args=[song.pk, split.pk])
        for page in (url, tab(song)):
            html = client.get(page).content.decode()
            assert "Rui" in html and "rui@exemplo.com" not in html


class TestTab:
    def test_actions(self, auth_client, song, user):
        split = draft(song, user, (person(user, "Ana", user), "other", "100"))

        def act(name):
            url = reverse(f"rights:{name}", args=[song.pk, split.pk])
            return auth_client.post(url, follow=True).content.decode()

        assert "Retirar envio" in act("split_submit")
        assert "Uma divisão na situação" in act("split_delete")
        assert "Enviar para aceite" in act("split_withdraw")
        assert "Rascunho excluído" in act("split_delete")

    def test_editor_only_reads(self, client, song, user, other_user):
        join(song, other_user, Role.EDITOR)
        draft(song, user, (person(user), "other", "100"))
        client.force_login(other_user)
        html = client.get(tab(song)).content.decode()
        assert "Rascunho" in html
        assert "Nova divisão" not in html and "Enviar para aceite" not in html
        assert client.get(create_url(song)).status_code == 403

    @pytest.mark.parametrize("role", [Role.VIEWER, Role.COMMENTER])
    def test_others_do_not_even_see_the_tab(self, client, song, other_user, role):
        join(song, other_user, role)
        client.force_login(other_user)
        assert "/aba/direitos/" not in client.get(song.get_absolute_url()).content.decode()
        assert client.get(tab(song)).status_code in (403, 404)

    def test_suggests_inviting_who_has_email_but_no_account(self, auth_client, song, user):
        rui = person(user, "Rui", email="rui@exemplo.com")
        split = draft(song, user, (rui, "other", "60"), (person(user, "Lia"), "other", "40"))
        assert auth_client.get(tab(song)).context["without_account"] == []
        services.submit_split(split, user)
        assert auth_client.get(tab(song)).context["without_account"] == ["Rui"]

    def test_queries_do_not_grow(self, auth_client, song, user, django_assert_max_num_queries):
        def count():
            from django.db import connection
            from django.test.utils import CaptureQueriesContext

            with CaptureQueriesContext(connection) as captured:
                auth_client.get(tab(song))
            return len(captured)

        active(song, user)
        active(song, user, kind="master")
        before = count()
        for month in range(1, 11):
            active(song, user, start=date(2025, month, 1))
        assert count() <= before


class TestMyRights:
    url = "/direitos/"

    def test_sees_only_own_share_without_a_role(self, client, song, user, other_user):
        split = draft(
            song,
            user,
            (person(user, "Rui Segredo"), "lyricist", "61"),
            (person(user, "Bruno", other_user), "melodist", "39"),
        )
        client.force_login(other_user)
        assert "Maré" not in client.get(self.url).content.decode()  # rascunho
        services.submit_split(split, user)
        html = client.get(self.url).content.decode()
        assert "Maré" in html and "39,00%" in html and "Aceitar" in html
        assert "Segredo" not in html and "61,00" not in html
        assert song.get_absolute_url() not in html
        assert client.get(song.get_absolute_url()).status_code == 404

    def test_decline(self, client, song, user, other_user):
        split = draft(song, user, (person(user, "Bruno", other_user), "other", "100"))
        services.submit_split(split, user)
        client.force_login(other_user)
        url = reverse("rights:share_respond", args=[split.shares.get().pk])
        assert client.post(url, {"answer": "x"}).status_code == 404
        assert client.get(url).status_code == 405
        client.post(url, {"answer": "decline"})
        split.refresh_from_db()
        assert split.status == "draft"
        client.force_login(user)
        html = client.get(tab(song)).content.decode()
        assert "Recusada" in html
        assert "· Bruno Lima recusou a divisão de direitos (autoral)<" in html

    def test_other_person_cannot_answer(self, auth_client, song, user, other_user):
        split = draft(song, user, (person(user, "Bruno", other_user), "other", "100"))
        services.submit_split(split, user)
        url = reverse("rights:share_respond", args=[split.shares.get().pk])
        assert auth_client.post(url, {"answer": "accept"}).status_code == 404

    def test_second_answer_shows_a_message(self, client, song, user, other_user):
        people = (
            (person(user, "Bruno", other_user), "other", "50"),
            (person(user, "Ana", user), "other", "50"),
        )
        split = services.submit_split(draft(song, user, *people), user)
        client.force_login(other_user)
        url = reverse("rights:share_respond", args=[split.shares.get(participant__name="Bruno").pk])
        first = client.post(url, {"answer": "accept"}, follow=True).content.decode()
        assert "Faltam outras respostas" in first
        assert (
            "já respondeu" in client.post(url, {"answer": "accept"}, follow=True).content.decode()
        )

    def test_trashed_song_disappears(self, client, song, user, other_user):
        split = draft(song, user, (person(user, "Bruno", other_user), "other", "100"))
        services.submit_split(split, user)
        compositions.trash_composition(song, by=user)
        client.force_login(other_user)
        assert "Maré" not in client.get(self.url).content.decode()


def test_admin_is_read_only(client, song, user):
    split = active(song, user)
    boss = get_user_model().objects.create_superuser(email="chefe@exemplo.com", password="x")
    client.force_login(boss)
    base = "/admin/rights/rightssplit/"
    assert client.get(base).status_code == 200
    assert client.get(f"{base}{split.pk}/change/").status_code == 200
    assert client.get(f"{base}add/").status_code == 403
    assert client.post(f"{base}{split.pk}/delete/").status_code == 403
