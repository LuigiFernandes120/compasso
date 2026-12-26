"""Quem vê, edita e exclui lançamentos (docs/permissoes.md §5)."""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import Http404

from apps.profiles.models import ArtistMember
from apps.profiles.services import trash_artist
from apps.projects.permissions import allowed_actions, can, require
from apps.releases import services
from apps.releases.models import Release
from apps.releases.permissions import ReleaseAction

from .factories import ReleaseFactory, join_artist, manage

pytestmark = pytest.mark.django_db

VIEW, EDIT, REVERT, DELETE, VIEW_FINANCE, EDIT_FINANCE = ReleaseAction
EVERYTHING = {VIEW, EDIT, REVERT, DELETE, VIEW_FINANCE, EDIT_FINANCE}


@pytest.fixture
def release(user):
    return ReleaseFactory(by=user)


def sees(user):
    return Release.objects.visible_to(user).exists()


def test_owner_member_manager_and_stranger(user, other_user, release):
    artist = release.artist_profile
    assert allowed_actions(user, release) == EVERYTHING and sees(user)
    assert allowed_actions(other_user, release) == set() and not sees(other_user)

    link = manage(artist, other_user, by=user, can_view_metrics=True)
    assert allowed_actions(other_user, release) == set() and not sees(other_user)

    link.can_view_compositions = True
    link.save()
    assert allowed_actions(other_user, release) == {VIEW} and sees(other_user)

    # Ser membro vale mais que o vínculo de empresário.
    member = join_artist(artist, other_user)
    assert allowed_actions(other_user, release) == {VIEW, EDIT}
    assert Release.objects.visible_to(other_user).count() == 1

    member.delete()
    link.status = "revoked"
    link.save()
    assert allowed_actions(other_user, release) == set() and not sees(other_user)


def test_finance_is_separate_from_viewing(user, other_user, release):
    """O empresário com a permissão lê o dinheiro sem ver o lançamento; o membro, o contrário."""
    link = manage(release.artist_profile, other_user, by=user, can_view_finance=True)
    assert allowed_actions(other_user, release) == {VIEW_FINANCE} and not sees(other_user)
    link.can_view_compositions = True
    link.save()
    assert allowed_actions(other_user, release) == {VIEW, VIEW_FINANCE}


def test_anonymous(release):
    assert allowed_actions(AnonymousUser(), release) == set() and not sees(AnonymousUser())


def test_require_uses_404_and_403(user, other_user, release):
    with pytest.raises(Http404):
        require(other_user, EDIT, release)

    manage(release.artist_profile, other_user, by=user, can_view_compositions=True)
    require(other_user, VIEW, release)
    with pytest.raises(PermissionDenied):
        require(other_user, EDIT, release)


def test_being_a_guest_gives_no_access(user, other_user, release):
    guest = ReleaseFactory(by=other_user).artist_profile
    release.featured_artists.add(guest)

    assert not can(other_user, VIEW, release)


def test_services_check_permission(user, other_user, release):
    calls = [
        lambda by: services.update_release(release, by=by, title="X", kind="ep"),
        lambda by: services.set_tracklist(release, [], by=by),
        lambda by: services.add_track(release, 1, by=by),
        lambda by: services.remove_track(release, 1, by=by),
        lambda by: services.reorder_tracks(release, [], by=by),
        lambda by: services.set_links(release, {}, by=by),
        lambda by: services.set_status(release, "scheduled", by=by),
        lambda by: services.trash_release(release, by=by),
    ]
    for call in calls:
        with pytest.raises(Http404):
            call(other_user)
    manage(release.artist_profile, other_user, by=user, can_view_compositions=True)
    for call in calls:
        with pytest.raises(PermissionDenied):
            call(other_user)


def test_trash_and_restore_belong_to_the_owner(user, other_user, release):
    join_artist(release.artist_profile, other_user)
    with pytest.raises(PermissionDenied):
        services.trash_release(release, by=other_user)

    services.trash_release(release, by=user)
    release.refresh_from_db()
    assert allowed_actions(user, release) == {DELETE} and not sees(user)
    assert allowed_actions(other_user, release) == set()

    with pytest.raises(Http404):
        services.restore_release(release, by=other_user)
    services.restore_release(release, by=user)
    assert sees(user) and sees(other_user)


def test_releases_follow_the_artist_to_the_trash(user, release):
    artist = release.artist_profile
    trash_artist(artist, by=user)
    assert not sees(user) and allowed_actions(user, release) == set()

    artist.restore()
    assert sees(user)


def test_role_change_takes_effect(user, other_user, release):
    member = join_artist(release.artist_profile, other_user)
    ArtistMember.objects.filter(user=user).update(role="member")
    ArtistMember.objects.filter(pk=member.pk).update(role="owner")

    assert allowed_actions(other_user, release) == EVERYTHING
    assert allowed_actions(user, release) == {VIEW, EDIT}
