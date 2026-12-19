import pytest
from django.core.files.base import ContentFile
from django.urls import reverse

from apps.core import media
from apps.core.tests.imaging import image_bytes
from apps.profiles.services import create_artist_profile

pytestmark = pytest.mark.django_db


@pytest.fixture
def avatar_user(user):
    user.profile.avatar.save("a.jpg", ContentFile(image_bytes()), save=True)
    return user


def _url(kind, pk):
    return reverse("core:image", kwargs={"kind": kind, "pk": pk})


def test_requires_login(client, avatar_user):
    response = client.get(_url("avatar", avatar_user.profile.pk))

    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


def test_serves_image_with_private_cache_and_nosniff(client, avatar_user, other_user):
    client.force_login(other_user)  # qualquer usuário logado vê avatares

    response = client.get(_url("avatar", avatar_user.profile.pk))

    assert response.status_code == 200
    assert response["Content-Type"] == "image/jpeg"
    assert response["Cache-Control"].startswith("private")
    assert response["X-Content-Type-Options"] == "nosniff"
    assert b"".join(response.streaming_content)[:2] == b"\xff\xd8"  # assinatura JPEG


@pytest.mark.parametrize(("kind", "pk"), [("desconhecido", 1), ("avatar", 999999)])
def test_unknown_kind_or_object_is_404(auth_client, kind, pk):
    assert auth_client.get(_url(kind, pk)).status_code == 404


def test_object_without_image_is_404(auth_client, user):
    assert auth_client.get(_url("avatar", user.profile.pk)).status_code == 404


def test_missing_file_on_disk_is_404(auth_client, avatar_user):
    avatar_user.profile.avatar.storage.delete(avatar_user.profile.avatar.name)

    assert auth_client.get(_url("avatar", avatar_user.profile.pk)).status_code == 404


def test_trashed_artist_photo_is_404(auth_client, user):
    artist = create_artist_profile(owner=user, stage_name="Banda")
    artist.photo.save("p.jpg", ContentFile(image_bytes()), save=True)
    assert auth_client.get(_url("artist", artist.pk)).status_code == 200

    artist.soft_delete()

    assert auth_client.get(_url("artist", artist.pk)).status_code == 404


def test_post_not_allowed(auth_client, avatar_user):
    assert auth_client.post(_url("avatar", avatar_user.profile.pk)).status_code == 405


def test_image_url_changes_with_file_name(avatar_user):
    profile = avatar_user.profile
    first = profile.avatar_url
    profile.avatar.save("b.jpg", ContentFile(image_bytes()), save=True)

    assert first != profile.avatar_url
    assert profile.avatar_url.startswith(_url("avatar", profile.pk) + "?v=")


def test_register_and_unregister():
    media.register_image("teste", lambda pk: None)
    assert "teste" in media._image_getters
    media.unregister_image("teste")
    assert "teste" not in media._image_getters
