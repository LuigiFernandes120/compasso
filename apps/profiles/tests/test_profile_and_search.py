import pytest
from django.contrib.admin.sites import site
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from django.urls import reverse
from PIL import Image

from apps.accounts.models import User
from apps.core.tests.imaging import upload
from apps.profiles import services
from apps.profiles.models import ArtistProfile, Genre, Participant
from apps.profiles.search import search_profiles

pytestmark = pytest.mark.django_db
URL = reverse("profiles:profile")


def test_profile_page_and_update(auth_client, user):
    assert auth_client.get(URL).status_code == 200

    response = auth_client.post(
        URL,
        {"display_name": "Ana S.", "bio": "Compositora", "functions": ["composer", "artist"]},
        follow=True,
    )

    user.profile.refresh_from_db()
    assert user.profile.display_name == "Ana S."
    assert user.profile.functions == ["composer", "artist"]
    assert "Perfil atualizado." in response.text


def test_avatar_upload_resized_and_replaced(auth_client, user):
    auth_client.post(URL, {"display_name": "Ana", "avatar": upload(size=(1200, 900))})
    user.profile.refresh_from_db()
    first = user.profile.avatar.name
    storage = user.profile.avatar.storage
    with storage.open(first) as fh:
        assert Image.open(fh).size == (512, 384)

    auth_client.post(URL, {"display_name": "Ana", "avatar": upload("b.webp", "WEBP")})

    user.profile.refresh_from_db()
    assert user.profile.avatar.name.endswith(".webp")
    assert not storage.exists(first)
    # O topo passa a mostrar a foto.
    assert user.profile.avatar_url in auth_client.get("/").text


def test_avatar_clear(auth_client, user):
    auth_client.post(URL, {"display_name": "Ana", "avatar": upload()})
    user.profile.refresh_from_db()
    old = user.profile.avatar.name

    auth_client.post(URL, {"display_name": "Ana", "avatar-clear": "on"})

    user.profile.refresh_from_db()
    assert not user.profile.avatar
    assert not user.profile.avatar.storage.exists(old)


def test_fake_avatar_rejected(auth_client, user):
    fake = SimpleUploadedFile("programa.jpg", b"MZ\x90\x00binario", "image/jpeg")

    response = auth_client.post(URL, {"display_name": "Ana", "avatar": fake})

    assert response.status_code == 200
    assert "não é uma imagem válida" in response.text
    user.profile.refresh_from_db()
    assert not user.profile.avatar


def test_user_menu_links_to_profile(auth_client):
    assert f'href="{URL}"' in auth_client.get("/").text


class TestSearch:
    def test_returns_visible_artists_and_own_participants(self, user, other_user):
        mine = services.create_artist_profile(owner=user, stage_name="Coração de Pedra")
        services.create_artist_profile(owner=other_user, stage_name="Coração Alheio")
        p = services.create_participant(by=user, name="Zé do Coração")
        services.create_participant(by=other_user, name="Coração de Outro")

        result = search_profiles(user, "coracao")

        assert result["artist_profiles"] == [mine]
        assert result["participants"] == [p]

    def test_blank_term_or_anonymous(self, user):
        from django.contrib.auth.models import AnonymousUser

        assert search_profiles(user, "  ") == {"artist_profiles": [], "participants": []}
        assert search_profiles(AnonymousUser(), "x") == {"artist_profiles": [], "participants": []}

    def test_limit(self, user):
        for i in range(5):
            services.create_participant(by=user, name=f"Banda {i}")

        assert len(search_profiles(user, "banda", limit=3)["participants"]) == 3


class TestAdmin:
    def _request(self):
        request = RequestFactory().get("/")
        request.user = User.objects.create_superuser("adm@exemplo.com", "senha-forte-123")
        return request

    def test_genre_is_editable(self):
        request = self._request()
        admin = site._registry[Genre]

        assert admin.has_add_permission(request)
        assert admin.has_change_permission(request)

    @pytest.mark.parametrize("model", [ArtistProfile, Participant])
    def test_people_data_is_read_only(self, model):
        request = self._request()
        admin = site._registry[model]

        assert not admin.has_add_permission(request)
        assert not admin.has_change_permission(request)
        assert not admin.has_delete_permission(request)
        assert admin.has_view_permission(request)

    def test_admin_pages_load(self, client, user):
        services.create_artist_profile(owner=user, stage_name="Banda").soft_delete()
        services.create_participant(by=user, name="P")
        client.force_login(User.objects.create_superuser("a2@exemplo.com", "senha-forte-123"))

        for name in [
            "profiles_genre",
            "profiles_artistprofile",
            "profiles_participant",
            "profiles_managerlink",
            "profiles_profile",
        ]:
            assert client.get(reverse(f"admin:{name}_changelist")).status_code == 200
        # O suporte vê também perfis na lixeira.
        assert "Banda" in client.get(reverse("admin:profiles_artistprofile_changelist")).text
