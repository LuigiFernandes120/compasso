"""Telas de métricas: abas, grade, histórico, exclusão e Admin."""

from datetime import date

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.compositions.tests.factories import CompositionFactory
from apps.profiles.services import create_artist_profile
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.releases.tests.factories import ReleaseFactory, join_artist, manage
from apps.streaming import services
from apps.streaming.forms import last_month
from apps.streaming.models import MetricEntry, Platform

pytestmark = pytest.mark.django_db

MARCH = date(2026, 3, 1)


@pytest.fixture
def spotify():
    return Platform.objects.get(slug="spotify")


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


@pytest.fixture
def artist(user):
    return create_artist_profile(owner=user, stage_name="Banda Azul")


def grid(kind, target):
    return reverse("streaming:grid", args=[kind, target.pk])


def tab(song):
    return reverse("compositions:tab", args=[song.pk, "metricas"])


def march(spotify, **values):
    return {"platform": spotify.pk, "granularity": "month", "month": "2026-03", **values}


# --- Aba da composição -----------------------------------------------------------------


def test_tab_for_the_owner(auth_client, song):
    text = auth_client.get(tab(song)).text

    assert "Registrar métricas" in text and "Nenhuma métrica registrada." in text
    for label in ("Streams", "Visualizações", "Curtidas", "Salvamentos", "Compartilhamentos"):
        assert label in text
    assert "Seguidores" not in text
    assert 'class="form-control" min="0" step="1"' in text
    # A grade abre no último mês fechado.
    assert f'value="{last_month():%Y-%m}"' in text


def test_grid_saves_and_reopens(auth_client, song, spotify):
    values = {"streams": "1000", "views": "50", "likes": "", "saves": "0", "shares": "3"}

    response = auth_client.post(
        grid("composicao", song), march(spotify, **values), HTTP_HX_REQUEST="true"
    )

    assert response.status_code == 204 and response["HX-Redirect"] == tab(song)
    assert dict(song.metrics.values_list("metric", "value")) == {
        "streams": 1000,
        "views": 50,
        "saves": 0,
        "shares": 3,
    }
    page = auth_client.get(tab(song))
    assert "Métricas salvas: 4 novas, 0 alteradas, 0 iguais." in page.text

    reopened = auth_client.get(grid("composicao", song), march(spotify)).text
    assert 'name="streams" value="1000"' in reopened and 'name="likes"' in reopened

    auth_client.post(grid("composicao", song), march(spotify, streams="1200", views="50"))
    assert song.metrics.get(metric="streams").value == 1200
    assert song.metrics.count() == 4


def test_grid_with_week_granularity(auth_client, song, spotify):
    data = {"platform": spotify.pk, "granularity": "week", "day": "2026-04-02", "streams": "5"}

    auth_client.post(grid("composicao", song), data)

    assert song.metrics.get().period_start == date(2026, 3, 30)
    reopened = auth_client.get(grid("composicao", song), data).text
    assert "<details" in reopened and " open" in reopened and 'value="5"' in reopened


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"streams": "-1"}, "maior ou igual a 0"),
        ({"streams": "abc"}, "número inteiro"),
        ({"month": "2999-01", "streams": "1"}, "futuro"),
        ({"month": "", "streams": "1"}, "Informe o período."),
        ({"month": "março", "streams": "1"}, "data válida"),
        ({}, "Preencha ao menos um valor."),
    ],
)
def test_grid_errors_stay_in_the_form(auth_client, song, spotify, data, message):
    response = auth_client.post(grid("composicao", song), march(spotify, **data))

    assert response.status_code == 200 and message in response.text
    assert 'id="metric-grid"' in response.text
    assert not MetricEntry.objects.exists()


def test_grid_keeps_the_chosen_granularity_without_a_date(auth_client, song, spotify):
    text = auth_client.get(
        grid("composicao", song), {"platform": spotify.pk, "granularity": "week"}
    ).text

    assert '<option value="week" selected>' in text
    assert f'value="{timezone.localdate():%Y-%m-%d}"' in text


def test_grid_bad_selection_falls_back_to_the_default(auth_client, song):
    text = auth_client.get(grid("composicao", song), {"platform": "999", "month": "x"}).text

    assert f'value="{last_month():%Y-%m}"' in text


def test_viewer_sees_but_does_not_edit(client, other_user, song, spotify, user):
    services.set_metric(song, spotify, "streams", "month", MARCH, 1234, user)
    join(song, other_user, Role.VIEWER)
    client.force_login(other_user)

    text = client.get(tab(song)).text
    assert "03/2026" in text and "1.234" in text
    assert "Registrar métricas" not in text and "Excluir este registro?" not in text
    assert client.post(grid("composicao", song), march(spotify, streams="1")).status_code == 403
    assert client.get(grid("composicao", song)).status_code == 403


def test_history_filters_and_period_labels(auth_client, song, spotify, user):
    deezer = Platform.objects.get(slug="deezer")
    services.set_metric(song, spotify, "streams", "month", MARCH, 11, user)
    services.set_metric(song, deezer, "streams", "month", date(2026, 5, 1), 22, user)
    services.set_metric(song, spotify, "likes", "week", date(2026, 4, 1), 33, user)
    services.set_metric(song, spotify, "saves", "day", date(2026, 4, 9), 44, user)

    def values(**params):
        page = auth_client.get(tab(song), params).context["page_obj"]
        return [entry.value for entry in page]

    assert values() == [22, 44, 33, 11]
    assert values(plataforma=deezer.pk) == [22]
    # A semana entra pelo dia em que começa (30/03), e não pelos dias que alcança.
    assert values(de="2026-04", ate="2026-04") == [44]
    assert values(plataforma="x", de="bad") == [22, 44, 33, 11]
    text = auth_client.get(tab(song)).text
    assert "semana de 30/03/2026" in text and "09/04/2026" in text
    assert "Nenhum registro nesse filtro." in auth_client.get(tab(song), {"de": "2030-01"}).text


def test_delete_keeps_the_filters(auth_client, song, spotify, user):
    entry = services.set_metric(song, spotify, "streams", "month", MARCH, 1, user).entry
    url = reverse("streaming:entry_delete", args=[entry.pk])

    response = auth_client.post(url, {"query": "plataforma=1&de=2026-01&q=x&page=2"})

    assert response.url == f"{tab(song)}?plataforma=1&de=2026-01&page=2"
    assert not MetricEntry.objects.exists()


def test_delete_by_htmx_redirects(auth_client, song, spotify, user):
    entry = services.set_metric(song, spotify, "streams", "month", MARCH, 1, user).entry

    response = auth_client.post(
        reverse("streaming:entry_delete", args=[entry.pk]), HTTP_HX_REQUEST="true"
    )

    assert response["HX-Redirect"] == tab(song)


def test_unknown_kind_is_404(auth_client, song):
    assert auth_client.get(reverse("streaming:grid", args=["projeto", song.pk])).status_code == 404


# --- Aba do perfil artístico -----------------------------------------------------------


def test_artist_tab(auth_client, artist, spotify):
    url = reverse("streaming:artist", args=[artist.pk])
    assert url in auth_client.get(reverse("profiles:artist_detail", args=[artist.pk])).text

    text = auth_client.get(url).text
    assert "Ouvintes mensais" in text and "Seguidores" in text and "Streams" not in text

    auth_client.post(
        grid("artista", artist), march(spotify, monthly_listeners="900", followers="40")
    )
    assert dict(artist.metrics.values_list("metric", "value")) == {
        "monthly_listeners": 900,
        "followers": 40,
    }
    assert "900" in auth_client.get(url).text


def test_artist_member_reads_and_owner_writes(client, user, other_user, artist, spotify):
    services.set_metric(artist, spotify, "followers", "month", MARCH, 40, user)
    entry = artist.metrics.get()
    url = reverse("streaming:artist", args=[artist.pk])
    client.force_login(other_user)
    assert client.get(url).status_code == 404
    assert client.get(grid("artista", artist)).status_code == 404

    join_artist(artist, other_user)
    text = client.get(url).text
    assert "40" in text and "Registrar métricas" not in text
    assert client.post(grid("artista", artist), march(spotify, followers="1")).status_code == 403
    delete = reverse("streaming:entry_delete", args=[entry.pk])
    assert client.post(delete).status_code == 403


def test_manager_with_metrics_flag_cannot_open_the_artist_tab(client, user, other_user, artist):
    manage(artist, other_user, by=user, can_view_metrics=True)
    client.force_login(other_user)

    assert client.get(reverse("streaming:artist", args=[artist.pk])).status_code == 404
    assert client.get(grid("artista", artist)).status_code == 403


def test_artist_metrics_delete(auth_client, user, artist, spotify):
    services.set_metric(artist, spotify, "followers", "month", MARCH, 40, user)
    entry = artist.metrics.get()

    response = auth_client.post(reverse("streaming:entry_delete", args=[entry.pk]))

    assert response.url == reverse("streaming:artist", args=[artist.pk])
    stranger = Client()
    stranger.force_login(UserFactory())
    entry = services.set_metric(artist, spotify, "followers", "month", MARCH, 1, user).entry
    assert stranger.post(reverse("streaming:entry_delete", args=[entry.pk])).status_code == 404


# --- Lançamento e Admin ----------------------------------------------------------------


def test_release_block(auth_client, user, song, spotify):
    release = ReleaseFactory(by=user, tracks=[song])
    assert "Nenhum stream mensal registrado" in auth_client.get(release.get_absolute_url()).text

    services.set_metric(song, spotify, "streams", "month", MARCH, 4321, user)

    text = auth_client.get(release.get_absolute_url()).text
    assert "Streams das faixas em 03/2026" in text and "4.321" in text


def test_admin(client, user, song, spotify):
    services.set_metric(song, spotify, "streams", "month", MARCH, 1, user)
    client.force_login(UserFactory(is_staff=True, is_superuser=True))

    assert client.get(reverse("admin:streaming_metricentry_changelist")).status_code == 200
    assert client.get(reverse("admin:streaming_platform_add")).status_code == 403
    change = reverse("admin:streaming_platform_change", args=[spotify.pk])
    client.post(change, {"name": "Spotify BR", "icon": "spotify", "slug": "outro"})
    spotify.refresh_from_db()
    assert (spotify.name, spotify.slug) == ("Spotify BR", "spotify")
    entry = reverse("admin:streaming_metricentry_change", args=[MetricEntry.objects.get().pk])
    assert 'name="_save"' not in client.get(entry).text
