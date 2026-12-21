"""Regras de lançamentos: dados, tracklist, links, status e efeito nas etapas."""

from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone

from apps.compositions.services import trash_composition
from apps.compositions.tests.factories import CompositionFactory
from apps.core.tests.imaging import upload
from apps.profiles.models import PlatformLink
from apps.profiles.services import create_artist_profile
from apps.projects.models import ActivityLog
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.releases import services
from apps.releases.models import Release
from apps.releases.services import ReleaseError, Status
from apps.releases.validators import normalize_upc, validate_upc
from apps.streaming.models import Platform
from apps.workflow.services import change_stage

from .factories import ReleaseFactory, join_artist, manage

pytestmark = pytest.mark.django_db


@pytest.fixture
def songs(user):
    return [CompositionFactory(by=user, title=title) for title in ("Um", "Dois", "Três")]


@pytest.fixture
def release(user, songs):
    return ReleaseFactory(
        by=user, title="Marés", kind="ep", tracks=songs, release_date=timezone.localdate()
    )


def rows(release):
    return list(release.tracks.values_list("position", "composition__title"))


def data(release, **changes):
    """Argumentos de `update_release` que não mudam nada, com `changes` por cima."""
    current = {
        "title": release.title,
        "kind": release.kind,
        "release_date": release.release_date,
        "upc": release.upc,
    }
    return current | changes


# --- UPC -------------------------------------------------------------------------------


@pytest.mark.parametrize("upc", ["789123456789", "7891234567895"])
def test_upc_accepts_12_or_13_digits(upc):
    validate_upc(upc)


@pytest.mark.parametrize(
    "upc", ["78912345678", "78912345678950", "78912345678A", "789123456789\n", "٧٨٩١٢٣٤٥٦٧٨٩"]
)
def test_upc_refuses_the_rest(upc):
    with pytest.raises(ValidationError):
        validate_upc(upc)


def test_upc_is_normalized():
    assert normalize_upc(" 7-891234 567895 ") == "7891234567895"
    assert normalize_upc(None) == ""


def test_service_normalizes_and_validates_the_upc(user):
    assert ReleaseFactory(by=user, upc="7891234-567895").upc == "7891234567895"
    with pytest.raises(ValidationError):
        ReleaseFactory(by=user, upc="123")


# --- Criar e editar --------------------------------------------------------------------


def test_create_starts_planned(user):
    release = ReleaseFactory(by=user)

    assert (release.status, release.kind) == (Status.PLANNED, "single")


def test_create_requires_membership_in_the_artist(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")

    with pytest.raises(Http404):
        ReleaseFactory(by=other_user, artist_profile=artist)

    manage(artist, other_user, by=user, can_view_compositions=True)
    with pytest.raises(Http404):
        ReleaseFactory(by=other_user, artist_profile=artist)


def test_update_changes_fields_and_guests(user, release):
    guest = create_artist_profile(owner=user, stage_name="Convidada")

    services.update_release(
        release,
        by=user,
        **data(release, title="Outro", distributor="Selo", notes="x", featured_artists=[guest]),
    )

    release.refresh_from_db()
    assert (release.title, release.distributor, release.notes) == ("Outro", "Selo", "x")
    assert list(release.featured_artists.all()) == [guest]


def test_planned_release_can_lose_the_date(user, release):
    assert services.update_release(release, by=user, **data(release, release_date=None))


def test_scheduled_release_keeps_its_requirements(user, release):
    services.set_status(release, "scheduled", by=user)

    with pytest.raises(ReleaseError, match="data de lançamento"):
        services.update_release(release, by=user, **data(release, release_date=None))
    with pytest.raises(ReleaseError, match="ao menos uma faixa"):
        services.set_tracklist(release, [], by=user)
    assert len(rows(release)) == 3


def test_released_date_cannot_go_to_the_future(user, release):
    services.set_status(release, "scheduled", by=user)
    services.set_status(release, "released", by=user)

    tomorrow = timezone.localdate() + timedelta(days=1)
    with pytest.raises(ReleaseError, match="no futuro"):
        services.update_release(release, by=user, **data(release, release_date=tomorrow))


def test_cover_is_replaced_kept_and_removed(user, media_root, django_capture_on_commit_callbacks):
    def files():
        return [path for path in media_root.rglob("*") if path.is_file()]

    release = ReleaseFactory(by=user, cover=upload())
    original = release.cover.name

    with django_capture_on_commit_callbacks(execute=True):
        release = services.update_release(release, by=user, **data(release, cover=None))
    assert release.cover.name == original

    with django_capture_on_commit_callbacks(execute=True):
        release = services.update_release(release, by=user, **data(release, cover=upload()))
    assert release.cover.name != original and len(files()) == 1

    with django_capture_on_commit_callbacks(execute=True):
        release = services.update_release(release, by=user, **data(release, cover=False))
    assert not release.cover and files() == []


def test_purge_deletes_the_cover(user, media_root, django_capture_on_commit_callbacks):
    release = ReleaseFactory(by=user, cover=upload())
    without_cover = ReleaseFactory(by=user)

    with django_capture_on_commit_callbacks(execute=True):
        release.hard_delete()
        without_cover.hard_delete()

    assert not [path for path in media_root.rglob("*") if path.is_file()]


# --- Tracklist -------------------------------------------------------------------------


def test_tracklist_keeps_the_given_order(user, release, songs):
    assert rows(release) == [(1, "Um"), (2, "Dois"), (3, "Três")]

    services.set_tracklist(release, reversed(songs), by=user)

    assert rows(release) == [(1, "Três"), (2, "Dois"), (3, "Um")]


def test_removing_leaves_no_gap(user, release, songs):
    services.remove_track(release, songs[0].pk, by=user)

    assert rows(release) == [(1, "Dois"), (2, "Três")]


def test_removing_a_track_that_is_not_there(user, release):
    with pytest.raises(Http404):
        services.remove_track(release, CompositionFactory(by=user).pk, by=user)


def test_adding_goes_to_the_end(user, release):
    services.add_track(release, CompositionFactory(by=user, title="Quatro").pk, by=user)

    assert rows(release)[-1] == (4, "Quatro")


def test_replacing_and_reordering_together(user, release, songs):
    new = CompositionFactory(by=user, title="Nova")

    services.set_tracklist(release, [songs[2], new, songs[0]], by=user)

    assert rows(release) == [(1, "Três"), (2, "Nova"), (3, "Um")]


def test_duplicate_is_refused(user, release, songs):
    with pytest.raises(ReleaseError, match="já está na tracklist"):
        services.add_track(release, songs[0].pk, by=user)
    with pytest.raises(ReleaseError, match="já está na tracklist"):
        services.set_tracklist(release, [songs[0], songs[0]], by=user)
    assert len(rows(release)) == 3


def test_database_refuses_repeated_composition_and_position(release, songs):
    with pytest.raises(IntegrityError), transaction.atomic():
        release.tracks.create(composition=songs[0], position=9)
    first, second, _third = release.tracks.all()
    second.position = first.position
    with pytest.raises(IntegrityError), transaction.atomic():
        second.save()
        # A restrição é adiada para o fim da transação; aqui a conferência é antecipada.
        transaction.get_connection().check_constraints()


def test_adding_requires_seeing_the_composition(user, other_user, release):
    theirs = CompositionFactory(by=other_user)

    with pytest.raises(Http404):
        services.add_track(release, theirs.pk, by=user)
    with pytest.raises(Http404):
        services.set_tracklist(release, [theirs], by=user)

    # Basta poder ver.
    join(theirs, user, Role.VIEWER)
    services.add_track(release, theirs.pk, by=user)
    assert len(rows(release)) == 4


def test_track_stays_after_losing_access(user, other_user, release, songs):
    theirs = CompositionFactory(by=other_user, title="Deles")
    membership = join(theirs, user, Role.VIEWER)
    services.add_track(release, theirs.pk, by=user)
    membership.delete()

    services.reorder_tracks(release, [theirs.pk, *(song.pk for song in songs)], by=user)
    assert rows(release)[0] == (1, "Deles")

    # Depois de tirada, só volta por quem a vê.
    services.remove_track(release, theirs.pk, by=user)
    with pytest.raises(Http404):
        services.add_track(release, theirs.pk, by=user)


def test_reorder_refuses_a_stale_list(user, release, songs):
    ids = [song.pk for song in songs]
    extra = CompositionFactory(by=user).pk

    for stale in (ids[:2], [*ids, extra], [ids[0], ids[0], ids[1]], []):
        with pytest.raises(ReleaseError, match="mudou em outra tela"):
            services.reorder_tracks(release, stale, by=user)


# --- Links -----------------------------------------------------------------------------


def test_links_are_added_changed_and_removed(user, release):
    spotify, deezer = Platform.objects.filter(slug__in=["spotify", "deezer"]).order_by("-slug")

    services.set_links(release, {spotify: "https://a.com/1", deezer: ""}, by=user)
    services.set_links(release, {deezer: "http://b.com/2"}, by=user)
    services.set_links(release, {spotify: "https://a.com/3"}, by=user)
    assert dict(release.platform_links.values_list("platform__slug", "url")) == {
        "spotify": "https://a.com/3",
        "deezer": "http://b.com/2",
    }

    services.set_links(release, {spotify: "", deezer: ""}, by=user)
    assert not release.platform_links.exists()


@pytest.mark.parametrize("url", ["javascript:alert(1)", "ftp://a.com/x", "data:text/html,x", "oi"])
def test_only_http_links_are_accepted(user, release, url):
    with pytest.raises(ValidationError):
        services.set_links(release, {Platform.objects.first(): url}, by=user)


def test_link_has_exactly_one_target_and_one_per_platform(user, release, songs):
    platform = Platform.objects.first()
    link = {"platform": platform, "url": "https://a.com"}

    for targets in ({}, {"release": release, "composition": songs[0]}):
        with pytest.raises(IntegrityError), transaction.atomic():
            PlatformLink.objects.create(**link, **targets)

    PlatformLink.objects.create(**link, release=release)
    PlatformLink.objects.create(**link, composition=songs[0])
    with pytest.raises(IntegrityError), transaction.atomic():
        PlatformLink.objects.create(**link, release=release)


# --- Status ----------------------------------------------------------------------------


def put_in(release, status):
    Release.objects.filter(pk=release.pk).update(status=status)


@pytest.mark.parametrize("old", Status.values)
@pytest.mark.parametrize("new", Status.values)
def test_status_machine(user, release, old, new):
    put_in(release, old)
    allowed = {
        ("planned", "scheduled"),
        ("scheduled", "planned"),
        ("scheduled", "released"),
        ("released", "scheduled"),
    }

    if (old, new) in allowed:
        services.set_status(release, new, by=user)
        expected = new
    else:
        with pytest.raises(ReleaseError):
            services.set_status(release, new, by=user)
        expected = old
    release.refresh_from_db()
    assert release.status == expected


def test_unknown_status(user, release):
    with pytest.raises(ReleaseError, match="inválido"):
        services.set_status(release, "deleted", by=user)


def test_scheduling_requires_date_and_tracks(user, songs):
    no_date = ReleaseFactory(by=user, tracks=songs)
    with pytest.raises(ReleaseError, match="Informe a data"):
        services.set_status(no_date, "scheduled", by=user)

    no_tracks = ReleaseFactory(by=user, release_date=timezone.localdate())
    with pytest.raises(ReleaseError, match="ao menos uma faixa"):
        services.set_status(no_tracks, "scheduled", by=user)


def test_release_day_must_have_come(user, release):
    today = timezone.localdate()
    Release.objects.update(status="scheduled", release_date=today + timedelta(days=1))

    with pytest.raises(ReleaseError, match="no futuro"):
        services.set_status(release, "released", by=user)

    Release.objects.update(release_date=today)
    services.set_status(release, "released", by=user)


def test_only_the_artist_owner_reverts(user, other_user, release):
    join_artist(release.artist_profile, other_user)
    put_in(release, "released")

    with pytest.raises(PermissionDenied):
        services.set_status(release, "scheduled", by=other_user)

    services.set_status(release, "scheduled", by=user)
    # As demais mudanças continuam valendo para qualquer membro.
    services.set_status(release, "planned", by=other_user)


# --- Efeito nas etapas -----------------------------------------------------------------


def test_releasing_advances_every_song(user, release, songs):
    put_in(release, "scheduled")

    result = services.set_status(release, "released", by=user)

    assert result.advanced == songs and result.skipped == []
    for song in songs:
        song.refresh_from_db()
        assert song.current_stage == "released"
        change = song.stage_changes.last()
        assert (change.note, change.changed_by) == ("Lançada em Marés", user)
        assert song.activities.filter(verb=ActivityLog.Verb.STAGE_CHANGED).count() == 1


def test_songs_already_released_are_left_alone(user, release, songs):
    change_stage(songs[0], "released", user)
    put_in(release, "scheduled")

    result = services.set_status(release, "released", by=user)

    assert result.advanced == songs[1:] and result.skipped == []
    assert songs[0].stage_changes.count() == 2


def test_songs_without_permission_are_reported(user, other_user, release, songs):
    """O membro do artista só edita a primeira; a última está na lixeira."""
    join_artist(release.artist_profile, other_user)
    join(songs[0], other_user, Role.EDITOR)
    join(songs[1], other_user, Role.COMMENTER)
    trash_composition(songs[2], by=user)
    put_in(release, "scheduled")

    result = services.set_status(release, "released", by=other_user)

    assert result.advanced == [songs[0]] and result.skipped == songs[1:]
    release.refresh_from_db()
    assert release.status == "released"
    songs[1].refresh_from_db()
    assert songs[1].current_stage == "idea"


def test_reverting_keeps_the_stages(user, release, songs):
    put_in(release, "scheduled")
    services.set_status(release, "released", by=user)

    result = services.set_status(release, "scheduled", by=user)

    songs[0].refresh_from_db()
    assert songs[0].current_stage == "released" and result.advanced == []


def test_long_title_fits_in_the_stage_note(user, songs):
    release = ReleaseFactory(
        by=user, title="x" * 200, tracks=songs[:1], release_date=timezone.localdate()
    )
    put_in(release, "scheduled")

    assert services.set_status(release, "released", by=user).advanced == songs[:1]
