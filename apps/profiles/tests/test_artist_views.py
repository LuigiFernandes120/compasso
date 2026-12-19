import pytest
from django.test import Client
from django.urls import reverse

from apps.core.tests.imaging import upload
from apps.profiles import services
from apps.profiles.models import ArtistMember, ArtistProfile, Genre

pytestmark = pytest.mark.django_db


@pytest.fixture
def artist(user):
    return services.create_artist_profile(owner=user, stage_name="Banda Azul")


@pytest.fixture
def member_client(artist, other_user, user):
    # Cliente próprio: o fixture `client` é compartilhado com `auth_client`.
    services.add_member(artist, email=other_user.email, by=user)
    member = Client()
    member.force_login(other_user)
    return member


@pytest.fixture
def outsider_client():
    from apps.accounts.tests.factories import UserFactory

    outsider = Client()
    outsider.force_login(UserFactory())
    return outsider


def test_list_shows_only_my_profiles(auth_client, artist, other_user):
    services.create_artist_profile(owner=other_user, stage_name="Alheio")

    response = auth_client.get(reverse("profiles:artist_list"))

    assert "Banda Azul" in response.text
    assert "Alheio" not in response.text


def test_empty_list(client, other_user):
    client.force_login(other_user)

    response = client.get(reverse("profiles:artist_list"))

    assert "Você ainda não participa" in response.text


def test_create_with_photo_and_genres(auth_client, user):
    rock = Genre.objects.get(name="Rock")

    response = auth_client.post(
        reverse("profiles:artist_create"),
        {"stage_name": "Nova Banda", "bio": "Bio", "genres": [rock.pk], "photo": upload()},
    )

    artist = ArtistProfile.objects.get(stage_name="Nova Banda")
    assert response.url == reverse("profiles:artist_detail", args=[artist.pk])
    assert artist.photo.name.startswith("profiles/artists/")
    assert list(artist.genres.all()) == [rock]
    assert artist.memberships.get().user == user


def test_create_rejects_fake_photo(auth_client):
    from django.core.files.uploadedfile import SimpleUploadedFile

    fake = SimpleUploadedFile("foto.jpg", b"MZ executavel", "image/jpeg")
    response = auth_client.post(
        reverse("profiles:artist_create"), {"stage_name": "X", "photo": fake}
    )

    assert response.status_code == 200
    assert "photo" in response.context["form"].errors
    assert not ArtistProfile.objects.exists()


def test_create_page_renders(auth_client):
    assert auth_client.get(reverse("profiles:artist_create")).status_code == 200


def test_detail_for_owner_member_and_outsider(auth_client, member_client, artist):
    url = reverse("profiles:artist_detail", args=[artist.pk])

    owner_page = auth_client.get(url)
    member_page = member_client.get(url)

    assert owner_page.status_code == 200 and "Editar" in owner_page.text
    assert member_page.status_code == 200 and "Sair deste perfil" in member_page.text
    assert reverse("profiles:artist_edit", args=[artist.pk]) not in member_page.text


def test_outsider_gets_404_everywhere(outsider_client, artist):
    for name in ["artist_detail", "artist_edit", "artist_links"]:
        assert outsider_client.get(reverse(f"profiles:{name}", args=[artist.pk])).status_code == 404
    for name in ["artist_trash", "member_add", "artist_leave", "artist_transfer"]:
        assert (
            outsider_client.post(reverse(f"profiles:{name}", args=[artist.pk])).status_code == 404
        )


def test_member_gets_403_on_owner_actions(member_client, artist):
    for name in ["artist_edit", "artist_links"]:
        assert member_client.get(reverse(f"profiles:{name}", args=[artist.pk])).status_code == 403
    for name in ["artist_trash", "member_add", "artist_transfer"]:
        assert member_client.post(reverse(f"profiles:{name}", args=[artist.pk])).status_code == 403


def test_edit_replaces_photo_and_deletes_old_file(auth_client, artist):
    url = reverse("profiles:artist_edit", args=[artist.pk])
    auth_client.post(url, {"stage_name": "Banda Azul", "photo": upload("a.jpg")})
    artist.refresh_from_db()
    old = artist.photo.name
    storage = artist.photo.storage
    assert storage.exists(old)

    auth_client.post(url, {"stage_name": "Banda Azul Nova", "photo": upload("b.png", "PNG")})

    artist.refresh_from_db()
    assert artist.stage_name == "Banda Azul Nova"
    assert artist.photo.name.endswith(".png")
    assert not storage.exists(old)
    assert artist.slug == "banda-azul"


def test_edit_page_renders(auth_client, artist):
    assert auth_client.get(reverse("profiles:artist_edit", args=[artist.pk])).status_code == 200


def test_trash_view(auth_client, artist):
    response = auth_client.post(reverse("profiles:artist_trash", args=[artist.pk]), follow=True)

    assert "foi para a lixeira" in response.text
    assert not ArtistProfile.objects.filter(pk=artist.pk).exists()
    # Na lixeira, o perfil some (404) inclusive para o responsável.
    assert auth_client.get(reverse("profiles:artist_detail", args=[artist.pk])).status_code == 404


def test_member_add_remove_via_views(auth_client, artist, other_user):
    add = reverse("profiles:member_add", args=[artist.pk])

    response = auth_client.post(add, {"email": other_user.email}, follow=True)
    assert "agora é membro" in response.text
    response = auth_client.post(add, {"email": "ninguem@exemplo.com"}, follow=True)
    assert "Não há conta" in response.text
    response = auth_client.post(add, {"email": "invalido"}, follow=True)
    assert "e-mail válido" in response.text

    member = artist.memberships.get(user=other_user)
    auth_client.post(reverse("profiles:member_remove", args=[artist.pk, member.pk]))
    assert not artist.memberships.filter(user=other_user).exists()


def test_owner_cannot_remove_self_via_view(auth_client, artist, user):
    owner = artist.memberships.get(user=user)

    response = auth_client.post(
        reverse("profiles:member_remove", args=[artist.pk, owner.pk]), follow=True
    )

    assert "não pode ser removido" in response.text


def test_leave_via_view(member_client, artist, other_user):
    response = member_client.post(reverse("profiles:artist_leave", args=[artist.pk]), follow=True)

    assert "Você saiu" in response.text
    assert not artist.memberships.filter(user=other_user).exists()


def test_owner_cannot_leave_via_view(auth_client, artist):
    response = auth_client.post(reverse("profiles:artist_leave", args=[artist.pk]), follow=True)

    assert "não pode sair" in response.text


def test_transfer_via_view(auth_client, artist, other_user, user):
    member = services.add_member(artist, email=other_user.email, by=user)

    response = auth_client.post(
        reverse("profiles:artist_transfer", args=[artist.pk]), {"member": member.pk}, follow=True
    )

    assert "agora é a pessoa responsável" in response.text
    assert artist.memberships.get(role=ArtistMember.Role.OWNER).user == other_user
    # O antigo responsável agora recebe 403 nas ações de responsável.
    assert auth_client.get(reverse("profiles:artist_edit", args=[artist.pk])).status_code == 403


def test_transfer_invalid_choice(auth_client, artist):
    response = auth_client.post(
        reverse("profiles:artist_transfer", args=[artist.pk]), {"member": 999}, follow=True
    )

    assert "Escolha um membro" in response.text


def test_profile_pages_require_login(client, artist):
    response = client.get(reverse("profiles:artist_list"))

    assert response.status_code == 302
