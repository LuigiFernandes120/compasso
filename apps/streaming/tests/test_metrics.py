"""Métricas: restrições do banco, serviços, permissões por alvo e consultas."""

from datetime import date

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404

from apps.compositions.services import trash_composition
from apps.compositions.tests.factories import CompositionFactory
from apps.profiles.models import ArtistMember
from apps.profiles.permissions import ArtistAction
from apps.profiles.services import create_artist_profile, trash_artist
from apps.projects.permissions import Role, allowed_actions, require
from apps.projects.tests.factories import join
from apps.releases.tests.factories import ReleaseFactory, join_artist, manage
from apps.streaming import selectors, services
from apps.streaming.models import MetricEntry, MetricType, Platform
from apps.streaming.services import MetricError, WriteStatus

pytestmark = pytest.mark.django_db

MARCH, APRIL, MAY = date(2026, 3, 1), date(2026, 4, 1), date(2026, 5, 1)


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
def artist(user):
    return create_artist_profile(owner=user, stage_name="Banda Azul")


def put(target, platform, metric, start, value, user, granularity="month"):
    return services.set_metric(target, platform, metric, granularity, start, value, user)


# --- Modelo e banco --------------------------------------------------------------------


def test_metric_levels():
    assert MetricType.STREAMS.level == "track"
    assert MetricType.FOLLOWERS.level == "artist"


@pytest.mark.parametrize(
    "targets",
    [
        {"song": True, "artist": True, "metric": "streams"},
        {"song": False, "artist": False, "metric": "streams"},
        {"song": True, "artist": False, "metric": "followers"},
        {"song": False, "artist": True, "metric": "streams"},
    ],
)
def test_database_refuses_bad_targets(user, song, artist, spotify, targets):
    with pytest.raises(IntegrityError), transaction.atomic():
        MetricEntry.objects.create(
            composition=song if targets["song"] else None,
            artist_profile=artist if targets["artist"] else None,
            platform=spotify,
            metric=targets["metric"],
            period_start=MARCH,
            value=1,
            created_by=user,
        )


def test_database_refuses_duplicates_and_negatives(user, song, artist, spotify):
    base = {"platform": spotify, "period_start": MARCH, "created_by": user}
    MetricEntry.objects.create(composition=song, metric="streams", value=1, **base)
    MetricEntry.objects.create(artist_profile=artist, metric="followers", value=1, **base)
    # Outra granularidade no mesmo dia é outro registro.
    MetricEntry.objects.create(
        composition=song, metric="streams", value=1, **{**base, "granularity": "day"}
    )

    for duplicate in (
        {"composition": song, "metric": "streams", "value": 2},
        {"artist_profile": artist, "metric": "followers", "value": 2},
        {"composition": song, "metric": "likes", "value": -1},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            MetricEntry.objects.create(**duplicate, **base)


def test_str(user, song, spotify):
    entry = put(song, spotify, "streams", MARCH, 10, user).entry

    assert str(entry) == "Maré · Spotify · Streams (2026-03-01)"


# --- set_metric ------------------------------------------------------------------------


def test_created_updated_unchanged(user, song, spotify):
    first = put(song, spotify, "streams", date(2026, 3, 20), 100, user)
    assert (first.status, first.previous, first.entry.period_start) == ("created", None, MARCH)

    same = put(song, spotify, "streams", MARCH, 100, user)
    assert (same.status, same.entry.pk) == (WriteStatus.UNCHANGED, first.entry.pk)

    changed = put(song, spotify, "streams", date(2026, 3, 5), 150, user)
    assert (changed.status, changed.previous) == (WriteStatus.UPDATED, 100)
    assert MetricEntry.objects.get().value == 150


def test_week_and_day_are_normalized(user, song, spotify):
    week = put(song, spotify, "streams", date(2026, 4, 2), 5, user, granularity="week")
    day = put(song, spotify, "streams", date(2026, 4, 2), 5, user, granularity="day")

    assert week.entry.period_start == date(2026, 3, 30)
    assert day.entry.period_start == date(2026, 4, 2)


@pytest.mark.parametrize(
    ("metric", "value", "granularity", "start", "message"),
    [
        ("followers", 1, "month", MARCH, "não é uma métrica deste tipo"),
        ("bogus", 1, "month", MARCH, "não é uma métrica deste tipo"),
        ("streams", -1, "month", MARCH, "zero ou positivo"),
        ("streams", 2**63, "month", MARCH, "zero ou positivo"),
        ("streams", 1.5, "month", MARCH, "inteiro"),
        ("streams", True, "month", MARCH, "inteiro"),
        ("streams", "10", "month", MARCH, "inteiro"),
        ("streams", 1, "year", MARCH, "Granularidade"),
        ("streams", 1, "month", date(2999, 1, 1), "futuro"),
    ],
)
def test_invalid_values(user, song, spotify, metric, value, granularity, start, message):
    with pytest.raises(MetricError, match=message):
        services.set_metric(song, spotify, metric, granularity, start, value, user)
    assert not MetricEntry.objects.exists()


def test_artist_takes_only_artist_metrics(user, artist, spotify):
    put(artist, spotify, "monthly_listeners", MARCH, 900, user)
    with pytest.raises(MetricError):
        put(artist, spotify, "streams", MARCH, 1, user)


def test_bulk_writes_filled_values(user, song, spotify):
    put(song, spotify, "likes", MARCH, 7, user)

    results = services.set_metrics_bulk(
        song,
        spotify,
        "month",
        date(2026, 3, 9),
        {"streams": 1000, "views": None, "likes": 8, "saves": 0, "shares": 3},
        user,
    )

    assert {metric: result.status for metric, result in results.items()} == {
        "streams": "created",
        "likes": "updated",
        "saves": "created",
        "shares": "created",
    }
    assert dict(song.metrics.values_list("metric", "value")) == {
        "streams": 1000,
        "likes": 8,
        "saves": 0,
        "shares": 3,
    }


def test_bulk_is_all_or_nothing(user, song, spotify):
    put(song, spotify, "likes", MARCH, 7, user)

    with pytest.raises(MetricError):
        services.set_metrics_bulk(
            song, spotify, "month", MARCH, {"streams": 10, "likes": 8, "shares": -1}, user
        )
    with pytest.raises(MetricError, match="ao menos um valor"):
        services.set_metrics_bulk(song, spotify, "month", MARCH, {"streams": None}, user)

    assert dict(song.metrics.values_list("metric", "value")) == {"likes": 7}


def test_bulk_rolls_back_a_failure_in_the_middle(user, song, spotify, monkeypatch):
    calls = []
    original = services._write

    def flaky(*args):
        calls.append(args)
        if len(calls) == 2:
            raise IntegrityError("simulado")
        return original(*args)

    monkeypatch.setattr(services, "_write", flaky)
    with pytest.raises(IntegrityError):
        services.set_metrics_bulk(song, spotify, "month", MARCH, {"streams": 1, "likes": 2}, user)

    assert not MetricEntry.objects.exists()


def test_delete(user, song, spotify):
    entry = put(song, spotify, "streams", MARCH, 1, user).entry

    services.delete_metric(entry, by=user)

    assert not MetricEntry.objects.exists()


def test_unknown_target(user, spotify):
    with pytest.raises(TypeError):
        services.metrics_for(spotify)


# --- Permissões ------------------------------------------------------------------------


def test_composition_editor_writes_viewer_only_reads(user, other_user, song, spotify):
    def attempt():
        put(song, spotify, "streams", MARCH, 1, other_user)

    with pytest.raises(Http404):
        attempt()
    membership = join(song, other_user, Role.VIEWER)
    with pytest.raises(PermissionDenied):
        attempt()
    membership.role = Role.EDITOR
    membership.save()
    attempt()


def test_trashed_composition_takes_no_metrics(user, song, spotify):
    """Na lixeira a composição some (404), como em qualquer outra ação."""
    entry = put(song, spotify, "streams", MARCH, 1, user).entry
    trash_composition(song, by=user)

    with pytest.raises(Http404):
        put(song, spotify, "streams", APRIL, 1, user)
    with pytest.raises(Http404):
        services.delete_metric(entry, by=user)


def test_artist_actions(user, other_user, artist):
    everything = set(ArtistAction)
    assert allowed_actions(user, artist) == everything
    assert allowed_actions(other_user, artist) == set()
    assert allowed_actions(AnonymousUser(), artist) == set()

    link = manage(artist, other_user, by=user, can_view_compositions=True)
    assert allowed_actions(other_user, artist) == set()
    link.can_view_metrics = True
    link.save()
    assert allowed_actions(other_user, artist) == {ArtistAction.VIEW_METRICS}
    with pytest.raises(PermissionDenied):
        require(other_user, ArtistAction.EDIT_METRICS, artist)

    join_artist(artist, other_user)
    assert allowed_actions(other_user, artist) == {ArtistAction.VIEW_METRICS}
    ArtistMember.objects.filter(user=user).update(role="member")
    ArtistMember.objects.filter(user=other_user).update(role="owner")
    assert allowed_actions(other_user, artist) == everything

    trash_artist(artist, by=other_user)
    artist.refresh_from_db()
    assert allowed_actions(other_user, artist) == set()


def test_only_the_artist_owner_writes(user, other_user, artist, spotify):
    def attempt():
        put(artist, spotify, "followers", MARCH, 1, other_user)

    with pytest.raises(Http404):
        attempt()
    join_artist(artist, other_user)
    with pytest.raises(PermissionDenied):
        attempt()
    put(artist, spotify, "followers", MARCH, 1, user)


# --- Consultas -------------------------------------------------------------------------


def test_series_sums_platforms_keeps_gaps_and_filters(user, song, spotify, deezer):
    put(song, spotify, "streams", MAY, 30, user)
    put(song, spotify, "streams", MARCH, 10, user)
    put(song, deezer, "streams", MARCH, 5, user)
    put(song, spotify, "likes", APRIL, 99, user)
    put(song, spotify, "streams", date(2026, 4, 8), 7, user, granularity="day")

    assert selectors.series(song, "streams") == [(MARCH, 15), (MAY, 30)]
    assert selectors.series(song, "streams", deezer) == [(MARCH, 5)]
    assert selectors.series(song, "streams", start=APRIL) == [(MAY, 30)]
    assert selectors.series(song, "streams", end=APRIL) == [(MARCH, 15)]
    assert selectors.series(song, "streams", granularity="day") == [(date(2026, 4, 8), 7)]
    assert selectors.latest_value(song, "streams") == (MAY, 30)
    assert selectors.latest_value(song, "streams", deezer) == (MARCH, 5)
    assert selectors.latest_value(song, "views") is None


def test_totals_by_platform(user, song, spotify, deezer):
    put(song, spotify, "streams", MARCH, 10, user)
    put(song, spotify, "streams", APRIL, 20, user)
    put(song, deezer, "streams", APRIL, 40, user)

    assert selectors.totals_by_platform(song, "streams") == [(deezer, 40), (spotify, 30)]
    assert selectors.totals_by_platform(song, "streams", start=APRIL, end=APRIL) == [
        (deezer, 40),
        (spotify, 20),
    ]


def test_history_and_grid_values(user, song, spotify, deezer):
    put(song, spotify, "streams", MARCH, 10, user)
    put(song, spotify, "likes", MARCH, 2, user)
    put(song, deezer, "streams", MAY, 4, user)

    assert [e.value for e in selectors.history(song)] == [4, 2, 10]
    assert [e.value for e in selectors.history(song, platform=spotify)] == [2, 10]
    assert [e.value for e in selectors.history(song, start=APRIL)] == [4]
    assert [e.value for e in selectors.history(song, end=MARCH)] == [2, 10]
    assert selectors.grid_values(song, spotify, "month", MARCH) == {"streams": 10, "likes": 2}


def test_entries_visible_to(user, other_user, song, artist, spotify, django_assert_num_queries):
    theirs = CompositionFactory(by=other_user)
    their_artist = create_artist_profile(owner=other_user, stage_name="Deles")
    put(song, spotify, "streams", MARCH, 1, user)
    put(artist, spotify, "followers", MARCH, 2, user)
    put(theirs, spotify, "streams", MARCH, 3, other_user)
    put(their_artist, spotify, "followers", MARCH, 4, other_user)

    def values(who):
        with django_assert_num_queries(1):
            return sorted(selectors.entries_visible_to(who).values_list("value", flat=True))

    assert values(user) == [1, 2]
    assert values(other_user) == [3, 4]
    # O visitante nem chega a consultar o banco.
    assert not selectors.entries_visible_to(AnonymousUser()).exists()

    # Empresário: composições pela flag de composições, artista pela de métricas.
    link = manage(their_artist, user, by=other_user, can_view_compositions=True)
    theirs.artist_profiles.add(their_artist)
    assert values(user) == [1, 2, 3]
    link.can_view_metrics = True
    link.save()
    assert values(user) == [1, 2, 3, 4]

    trash_artist(their_artist, by=other_user)
    assert values(user) == [1, 2]


def test_release_streams_counts_only_visible_tracks(user, other_user, song, spotify, deezer):
    theirs = CompositionFactory(by=other_user, title="Deles")
    join(theirs, user, Role.VIEWER)
    release = ReleaseFactory(by=user, tracks=[song, theirs])
    join_artist(release.artist_profile, other_user)
    put(song, spotify, "streams", MARCH, 10, user)
    put(song, spotify, "streams", APRIL, 20, user)
    put(song, deezer, "streams", APRIL, 5, user)
    put(theirs, spotify, "streams", APRIL, 100, other_user)
    put(theirs, spotify, "streams", MAY, 7, other_user)
    put(song, spotify, "likes", MAY, 1, user)

    mine = selectors.release_streams(user, release)
    assert mine["month"] == MAY and mine["total"] == 7

    # O outro membro não vê "Maré": só os números de "Deles".
    assert selectors.release_streams(other_user, release)["total"] == 7
    put(theirs, spotify, "streams", MAY, 0, other_user)
    assert selectors.release_streams(other_user, release)["platforms"] == [(spotify, 0)]

    # Sem streams mensais de nenhuma faixa visível.
    assert selectors.release_streams(other_user, ReleaseFactory(by=other_user)) is None
