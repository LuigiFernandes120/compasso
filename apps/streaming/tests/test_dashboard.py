"""Painel: consultas com valores exatos, permissões, filtros, JSON, CSV e consultas ao banco."""

import csv
import io
import json
from datetime import date, timedelta

import pytest
import time_machine
from django.db import connection
from django.http import QueryDict
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.compositions.services import trash_composition
from apps.compositions.tests.factories import CompositionFactory
from apps.profiles.services import create_artist_profile
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.releases.tests.factories import ReleaseFactory, manage
from apps.streaming import dashboard, services
from apps.streaming.charts import CHARTS, build
from apps.streaming.dashboard import DashboardFilters
from apps.streaming.forms import DashboardFilterForm
from apps.streaming.models import MetricEntry, Platform

pytestmark = pytest.mark.django_db

JAN, FEB, MAR, APR = (date(2026, month, 1) for month in (1, 2, 3, 4))
PANEL = "/painel/"


@pytest.fixture(autouse=True)
def today():
    with time_machine.travel("2026-05-20 12:00-04:00", tick=False):
        yield


@pytest.fixture
def spotify():
    return Platform.objects.get(slug="spotify")


@pytest.fixture
def deezer():
    return Platform.objects.get(slug="deezer")


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


@pytest.fixture
def other_song(user):
    return CompositionFactory(by=user, title="Sol")


@pytest.fixture
def artist(user):
    return create_artist_profile(owner=user, stage_name="Banda Azul")


def put(target, platform, start, value, metric="streams", granularity="month", by=None):
    owner = by or getattr(target, "created_by", None) or target.memberships.get(role="owner").user
    return services.set_metric(target, platform, metric, granularity, start, value, owner).entry


def filters(user, **changes):
    values = {"user": user, "start": date(2025, 6, 1), "end": date(2026, 5, 31)}
    return DashboardFilters(**(values | changes))


def form(user, query=""):
    return DashboardFilterForm(QueryDict(query), user=user)


def chart(client, name, query=""):
    return client.get(reverse("streaming:chart_data", args=[name]) + query)


# --- Músicas ---------------------------------------------------------------------------


def test_totals_and_top_track(user, song, other_song, spotify, deezer):
    put(song, spotify, MAR, 100)
    put(song, deezer, MAR, 50)
    put(other_song, spotify, MAR, 120)
    put(other_song, spotify, APR, 40)
    put(song, spotify, MAR, 9999, metric="views")
    put(song, spotify, date(2025, 5, 1), 9999)  # antes do período

    assert dashboard.total_streams(filters(user)) == 310
    assert dashboard.top_track(filters(user)) == (other_song.pk, "Sol", 160)
    # Sempre por streams, mesmo com outra métrica escolhida.
    assert dashboard.top_track(filters(user, metric="views")).title == "Sol"
    assert dashboard.top_track(filters(user, platforms=[deezer])) == (song.pk, "Maré", 50)
    assert dashboard.top_track(filters(user, start=APR)).total == 40


def test_no_data(user):
    empty = filters(user)

    assert dashboard.total_streams(empty) is None and dashboard.top_track(empty) is None
    assert dashboard.streams_evolution(empty) == [] and dashboard.by_platform(empty) == []
    assert dashboard.compare_releases(empty) == [] and dashboard.focus_artist(empty) is None
    assert dashboard.listeners_growth(empty) is None and dashboard.home_summary(user) is None
    for name in CHARTS:
        data = build(name, empty)
        assert data["empty"] is True and data["labels"] == [] and data["datasets"] == []


def test_zero_is_data(user, song, spotify):
    put(song, spotify, MAR, 0)

    assert dashboard.total_streams(filters(user)) == 0
    assert build("evolucao", filters(user))["datasets"][0]["data"] == [0]


def test_evolution_keeps_gaps(user, song, other_song, spotify, deezer):
    put(song, spotify, JAN, 10)
    put(other_song, deezer, JAN, 5)
    put(song, spotify, APR, 7)

    assert dashboard.streams_evolution(filters(user)) == [(JAN, 15), (APR, 7)]
    data = build("evolucao", filters(user))
    assert data["labels"] == ["01/2026", "02/2026", "03/2026", "04/2026"]
    assert data["datasets"] == [{"label": "Streams", "data": [15, None, None, 7]}]


def test_granularities_never_mix(user, song, spotify):
    put(song, spotify, MAR, 100)
    put(song, spotify, date(2026, 3, 2), 20, granularity="week")
    put(song, spotify, date(2026, 3, 2), 3, granularity="day")
    put(song, spotify, date(2026, 3, 4), 4, granularity="day")

    assert dashboard.total_streams(filters(user)) == 100
    assert dashboard.total_streams(filters(user, granularity="week")) == 20
    days = build("evolucao", filters(user, granularity="day"))
    assert days["labels"] == ["02/03/2026", "03/03/2026", "04/03/2026"]
    assert days["datasets"][0]["data"] == [3, None, 4]


def test_by_platform(user, song, spotify, deezer):
    put(song, spotify, MAR, 100)
    put(song, deezer, MAR, 300)
    put(song, spotify, MAR, 7, metric="likes")

    assert dashboard.by_platform(filters(user)) == [
        ("Spotify", "likes", 7),
        ("Deezer", "streams", 300),
        ("Spotify", "streams", 100),
    ]
    assert build("plataformas", filters(user))["labels"] == ["Deezer", "Spotify"]
    likes = build("plataformas", filters(user, metric="likes"))
    assert likes["labels"] == ["Spotify"] and likes["datasets"][0]["label"] == "Curtidas"


def test_compare_releases(user, other_user, song, other_song, spotify):
    put(song, spotify, MAR, 100)
    put(song, spotify, APR, 10)
    put(song, spotify, APR, 5000, metric="views")
    put(song, spotify, date(2025, 1, 1), 9000)
    put(other_song, spotify, MAR, 30)
    first = ReleaseFactory(by=user, title="Um", tracks=[song])
    both = ReleaseFactory(by=user, title="Dois", tracks=[song, other_song])
    ReleaseFactory(by=user, title="Sem dados", tracks=[CompositionFactory(by=user)])
    # O disco é de outra pessoa: não aparece, embora a música seja visível.
    join(song, other_user, Role.VIEWER)
    ReleaseFactory(by=other_user, title="Alheio", tracks=[song])

    assert dashboard.compare_releases(filters(user)) == [("Dois", 140), ("Um", 110)]
    assert dashboard.compare_releases(filters(user, release=first)) == [("Um", 110)]
    assert dashboard.compare_releases(filters(user, tracks=[other_song])) == [("Dois", 30)]
    assert dashboard.total_streams(filters(user, release=both)) == 140


def test_release_total_skips_tracks_the_user_cannot_see(user, other_user, song, spotify, artist):
    hidden = CompositionFactory(by=other_user, title="Segredo")
    join(hidden, user, Role.EDITOR)
    release = ReleaseFactory(by=user, title="Disco", artist_profile=artist, tracks=[song, hidden])
    put(song, spotify, MAR, 10)
    put(hidden, spotify, MAR, 500)
    hidden.memberships.filter(user=user).delete()

    assert dashboard.compare_releases(filters(user, release=release)) == [("Disco", 10)]


def test_compare_tracks(user, song, other_song, spotify, deezer):
    put(song, spotify, JAN, 1)
    put(song, deezer, JAN, 2)
    put(song, spotify, MAR, 4)
    put(other_song, spotify, FEB, 8)

    assert dashboard.compare_tracks(filters(user), [song.pk, other_song.pk]) == [
        ("Maré", [(JAN, 3), (MAR, 4)]),
        ("Sol", [(FEB, 8)]),
    ]
    data = build("musicas", filters(user))
    assert data["datasets"] == [
        {"label": "Maré", "data": [3, None, 4]},
        {"label": "Sol", "data": [None, 8, None]},
    ]
    with pytest.raises(ValueError):
        dashboard.compare_tracks(filters(user), list(range(6)))


def test_tracks_chart_shows_the_five_biggest(user, spotify):
    songs = [CompositionFactory(by=user, title=f"F{n}") for n in range(7)]
    for value, item in enumerate(songs):
        put(item, spotify, MAR, value)

    labels = [dataset["label"] for dataset in build("musicas", filters(user))["datasets"]]
    assert labels == ["F2", "F3", "F4", "F5", "F6"]


def test_same_title_makes_two_series(user, song, spotify):
    twin = CompositionFactory(by=user, title="Maré")
    put(song, spotify, MAR, 1)
    put(twin, spotify, MAR, 2)

    assert [d["data"] for d in build("musicas", filters(user))["datasets"]] == [[1], [2]]


def test_artist_filter_does_not_count_twice(user, song, other_song, artist, spotify):
    song.artist_profiles.set([artist, create_artist_profile(owner=user, stage_name="Trio")])
    put(song, spotify, MAR, 10)
    put(other_song, spotify, MAR, 5)

    assert dashboard.total_streams(filters(user, artist=artist)) == 10
    assert dashboard.total_streams(filters(user)) == 15


# --- Artista ---------------------------------------------------------------------------


def test_growth_with_zero_one_and_many_points(user, artist, spotify):
    assert dashboard.listeners_growth(filters(user, artist=artist)) is None
    put(artist, spotify, JAN, 100, metric="monthly_listeners")
    assert dashboard.listeners_growth(filters(user)) is None

    put(artist, spotify, FEB, 5, metric="monthly_listeners")
    put(artist, spotify, MAR, 125, metric="monthly_listeners")
    growth = dashboard.listeners_growth(filters(user))
    assert (growth.first, growth.last, growth.absolute, growth.percent) == (100, 125, 25, 25)
    assert (growth.first_period, growth.last_period) == (JAN, MAR)
    fall = dashboard.listeners_growth(filters(user, end=FEB))
    assert (fall.absolute, fall.percent) == (-95, -95)


def test_growth_from_zero_has_no_percent(user, artist, spotify):
    put(artist, spotify, JAN, 0, metric="monthly_listeners")
    put(artist, spotify, FEB, 10, metric="monthly_listeners")

    growth = dashboard.listeners_growth(filters(user))
    assert growth.absolute == 10 and growth.percent is None


def test_growth_compares_the_same_platforms(user, artist, spotify, deezer):
    put(artist, spotify, JAN, 100, metric="monthly_listeners")
    put(artist, spotify, MAR, 110, metric="monthly_listeners")
    put(artist, deezer, MAR, 900, metric="monthly_listeners")
    assert dashboard.listeners_growth(filters(user)).absolute == 10

    # Nenhuma plataforma nas duas pontas: não há o que comparar.
    put(artist, deezer, APR, 950, metric="monthly_listeners")
    assert dashboard.listeners_growth(filters(user)) is None


def test_artist_chart(user, artist, song, spotify):
    trio = create_artist_profile(owner=user, stage_name="Trio")
    put(artist, spotify, JAN, 10, metric="monthly_listeners")
    put(artist, spotify, MAR, 3, metric="followers")
    put(trio, spotify, FEB, 99, metric="followers")

    # Sem filtro: um artista só, e não a soma dos dois.
    data = build("artista", filters(user, tracks=[song]))
    assert data["title"].endswith("Banda Azul")
    assert data["datasets"] == [
        {"label": "Ouvintes mensais", "data": [10, None, None]},
        {"label": "Seguidores", "data": [None, None, 3]},
    ]
    only = build("artista", filters(user, artist=trio, metric="followers"))
    assert only["datasets"] == [{"label": "Seguidores", "data": [99]}]


# --- Permissões ------------------------------------------------------------------------


def test_other_people_see_nothing(client, other_user, user, song, artist, spotify):
    put(song, spotify, MAR, 100)
    put(artist, spotify, MAR, 7, metric="followers")
    ReleaseFactory(by=user, artist_profile=artist, tracks=[song])
    client.force_login(other_user)

    page = client.get(PANEL).text
    assert "Maré" not in page and "Banda Azul" not in page
    assert all(chart(client, name).json()["empty"] for name in CHARTS)
    assert len(client.get("/painel/exportar/").content.decode().splitlines()) == 1
    # Pedir o item pelo id também não funciona.
    assert chart(client, "evolucao", f"?musica={song.pk}").status_code == 400
    assert chart(client, "artista", f"?artista={artist.pk}").status_code == 400


@pytest.mark.parametrize("allowed", [True, False])
def test_manager_needs_the_metrics_flag(client, other_user, user, artist, spotify, allowed):
    put(artist, spotify, MAR, 7, metric="followers")
    manage(artist, other_user, by=user, can_view_metrics=allowed)
    client.force_login(other_user)

    assert chart(client, "artista").json()["empty"] is not allowed


def test_trashed_song_leaves_the_dashboard(auth_client, user, song, spotify):
    put(song, spotify, MAR, 100)
    trash_composition(song, by=user)

    assert chart(auth_client, "evolucao").json()["empty"]


# --- Filtros ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "start", "end"),
    [
        ("", date(2025, 6, 1), date(2026, 5, 31)),
        ("periodo=3", MAR, date(2026, 5, 31)),
        ("periodo=6", date(2025, 12, 1), date(2026, 5, 31)),
        ("periodo=&granularidade=", date(2025, 6, 1), date(2026, 5, 31)),
        ("periodo=livre&de=2026-01-20&ate=2026-03-10", JAN, date(2026, 3, 10)),
    ],
)
def test_periods(user, query, start, end):
    bound = form(user, query)

    assert bound.is_valid(), bound.errors
    result = bound.to_filters()
    assert (result.start, result.end, result.granularity) == (start, end, "month")


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("periodo=livre", "de"),
        ("periodo=livre&de=2026-03-01", "de"),
        ("periodo=livre&de=2026-03-02&ate=2026-03-01", "ate"),
        ("periodo=livre&de=1900-01-01&ate=2026-03-01", "ate"),
        ("periodo=livre&de=ontem&ate=2026-03-01", "de"),
        ("periodo=99", "periodo"),
        ("granularidade=week", "granularidade"),
        ("metrica=aplausos", "metrica"),
        ("plataforma=999999", "plataforma"),
        ("lancamento=999999", "lancamento"),
    ],
)
def test_invalid_filters(auth_client, user, query, field):
    assert list(form(user, query).errors) == [field]
    page = auth_client.get(f"{PANEL}?{query}")
    assert page.status_code == 200 and "Confira os filtros:" in page.text
    assert "data-chart=" not in page.text
    response = chart(auth_client, "evolucao", f"?{query}")
    assert response.status_code == 400 and list(response.json()["errors"]) == [field]
    assert auth_client.get(f"/painel/exportar/?{query}").url == f"{PANEL}?{query}"


def test_week_is_offered_when_there_is_data(user, song, spotify):
    put(song, spotify, date(2026, 3, 2), 1, granularity="week")

    choices = [value for value, _label in form(user).fields["granularidade"].choices]
    assert choices == ["week", "month"]
    custom = form(user, "granularidade=week&periodo=livre&de=2026-03-04&ate=2026-03-05")
    assert custom.is_valid() and custom.to_filters().start == date(2026, 3, 2)


def test_combined_filters(auth_client, user, song, other_song, spotify, deezer):
    put(song, spotify, MAR, 1)
    put(song, deezer, MAR, 2)
    put(song, deezer, JAN, 4)
    put(other_song, deezer, MAR, 8)

    query = f"?musica={song.pk}&plataforma={deezer.pk}&periodo=3"
    assert chart(auth_client, "evolucao", query).json()["datasets"][0]["data"] == [2]


# --- Página e JSON ---------------------------------------------------------------------


def test_page_with_and_without_htmx(auth_client, song, artist, spotify):
    put(song, spotify, MAR, 1234)
    put(artist, spotify, JAN, 100, metric="monthly_listeners")
    put(artist, spotify, MAR, 80, metric="monthly_listeners")

    page = auth_client.get(PANEL + "?periodo=6").text
    assert "1.234" in page and "Maré" in page and "-20 (-20%)" in page
    assert page.count("data-chart=") == 5 and "/painel/api/musicas/?periodo=6" in page
    assert "/painel/exportar/?periodo=6" in page

    partial = auth_client.get(PANEL, HTTP_HX_REQUEST="true").text
    assert partial.lstrip().startswith('<div id="dashboard-results"') and "<form" not in partial


def test_json_contract(auth_client, user, song, artist, spotify):
    put(song, spotify, JAN, 1)
    put(song, spotify, MAR, 2)
    put(artist, spotify, MAR, 3, metric="followers")
    ReleaseFactory(by=user, artist_profile=artist, tracks=[song])

    for name in CHARTS:
        response = chart(auth_client, name)
        data = json.loads(response.content)
        assert response["Cache-Control"] == "private, no-store"
        assert set(data) == {"chart", "type", "title", "labels", "datasets", "empty"}
        assert data["chart"] == name and data["type"] in ("line", "bar")
        assert isinstance(data["title"], str) and data["empty"] is False
        assert all(isinstance(label, str) for label in data["labels"])
        for dataset in data["datasets"]:
            assert set(dataset) == {"label", "data"}
            assert len(dataset["data"]) == len(data["labels"])
            assert all(value is None or type(value) is int for value in dataset["data"])


def test_unknown_chart(auth_client):
    assert chart(auth_client, "pizza").status_code == 404


# --- CSV -------------------------------------------------------------------------------


def rows_of(response):
    text = response.content.decode("utf-8")
    assert text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(text[1:]), delimiter=";"))


def test_export(auth_client, user, artist, spotify):
    song = CompositionFactory(by=user, title='=Soma; "1"')
    put(song, spotify, MAR, 1234)
    put(song, spotify, MAR, 5, metric="likes")
    put(artist, spotify, FEB, 7, metric="followers")

    response = auth_client.get("/painel/exportar/")
    assert 'filename="metricas-2026-05-20.csv"' in response["Content-Disposition"]
    assert rows_of(response) == [
        ["alvo", "tipo", "plataforma", "métrica", "granularidade", "período", "valor"],
        ["Banda Azul", "Artista", "Spotify", "Seguidores", "Mês", "01/02/2026", "7"],
        ['\'=Soma; "1"', "Música", "Spotify", "Curtidas", "Mês", "01/03/2026", "5"],
        ['\'=Soma; "1"', "Música", "Spotify", "Streams", "Mês", "01/03/2026", "1234"],
    ]


def test_export_follows_the_filters(auth_client, user, song, other_song, artist, spotify, deezer):
    put(song, spotify, MAR, 1)
    put(song, deezer, MAR, 2)
    put(other_song, spotify, MAR, 3)
    put(artist, spotify, MAR, 4, metric="followers")

    def values(query):
        return sorted(row[-1] for row in rows_of(auth_client.get(f"/painel/exportar/?{query}"))[1:])

    assert values("") == ["1", "2", "3", "4"]
    assert values(f"musica={song.pk}") == ["1", "2"]
    assert values(f"plataforma={spotify.pk}&metrica=streams") == ["1", "3"]
    assert values("metrica=followers") == ["4"]
    assert values("periodo=livre&de=2026-04-01&ate=2026-04-30") == []


# --- Página inicial --------------------------------------------------------------------


def test_home_summary(auth_client, user, song, other_song, spotify):
    put(song, spotify, FEB, 100)
    put(song, spotify, MAR, 100)
    put(other_song, spotify, MAR, 50)

    summary = dashboard.home_summary(user)
    assert summary == {"month": MAR, "total": 150, "change": 50, "percent": 50}
    page = auth_client.get("/").text
    assert "+50 (+50%)" in page and "Abrir o painel" in page and "03/2026" in page


def test_home_summary_without_a_previous_month(auth_client, user, song, spotify):
    put(song, spotify, JAN, 100)
    put(song, spotify, MAR, 0)

    assert dashboard.home_summary(user)["change"] is None
    assert "Sem registro do mês anterior" in auth_client.get("/").text
    put(song, spotify, APR, 5)
    summary = dashboard.home_summary(user)
    assert summary["change"] == 5 and summary["percent"] is None
    put(song, spotify, date(2025, 12, 1), 1)
    assert dashboard.home_summary(user)["month"] == APR


# --- Volume ----------------------------------------------------------------------------


def seed(user, platforms, songs, days):
    MetricEntry.objects.bulk_create(
        MetricEntry(
            composition=song,
            platform=platform,
            metric="streams",
            granularity="day",
            period_start=date(2025, 6, 1) + timedelta(days=day),
            value=1,
            created_by=user,
        )
        for song in songs
        for platform in platforms
        for day in range(days)
    )


def test_query_count_does_not_grow_with_the_data(auth_client, user):
    platforms = list(Platform.objects.all())[:4]
    urls = [f"{PANEL}?granularidade=day", "/", "/painel/exportar/?granularidade=day&periodo=3"]
    urls += [reverse("streaming:chart_data", args=[n]) + "?granularidade=day" for n in CHARTS]

    def count():
        totals = []
        for url in urls:
            with CaptureQueriesContext(connection) as queries:
                assert auth_client.get(url).status_code == 200
            totals.append(len(queries))
        return totals

    first = CompositionFactory(by=user, title="Primeira")
    ReleaseFactory(by=user, tracks=[first])
    seed(user, platforms[:1], [first], 1)
    small = count()

    songs = [CompositionFactory(by=user) for _ in range(20)]
    for song in songs[:3]:
        ReleaseFactory(by=user, tracks=[song])
    seed(user, platforms, songs, 250)
    assert MetricEntry.objects.count() == 20_001

    assert count() == small
    assert max(small) <= 25
    data = chart(auth_client, "evolucao", "?granularidade=day").json()
    assert len(data["labels"]) == 250 and data["datasets"][0]["data"][1] == 80
