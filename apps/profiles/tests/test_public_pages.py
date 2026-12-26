"""Página pública: o que aparece, o que nunca aparece e quem decide."""

from datetime import date

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.core.tests.imaging import image_bytes
from apps.finance.tests.factories import spend
from apps.notifications.models import Notification
from apps.profiles import services
from apps.profiles.models import ArtistProfile, Genre
from apps.releases.models import Release
from apps.releases.tests.factories import ReleaseFactory, join_artist
from apps.streaming.models import Platform

pytestmark = pytest.mark.django_db

ALL_ON = dict.fromkeys(services.PUBLIC_BLOCKS, True)
ALL_OFF = dict.fromkeys(services.PUBLIC_BLOCKS, False)


def publish(artist, *, is_public=True, slug=None, **blocks):
    return services.update_public_page(
        artist,
        by=artist.memberships.get(role="owner").user,
        is_public=is_public,
        slug=slug or artist.slug,
        **(ALL_ON | blocks),
    )


def released(artist, user, title, day, *, status=Release.Status.RELEASED, cover=True):
    release = ReleaseFactory(
        by=user, artist_profile=artist, title=title, kind="single", release_date=day
    )
    # Direto no banco: o caminho até "lançado" (tracklist, data) é assunto dos lançamentos.
    Release.objects.filter(pk=release.pk).update(status=status)
    release.refresh_from_db()
    if cover:
        release.cover.save("c.jpg", ContentFile(image_bytes()), save=True)
    return release


@pytest.fixture
def artist(user):
    artist = services.create_artist_profile(
        owner=user, stage_name="Banda Azul", bio="Primeira linha\nSegunda linha"
    )
    artist.genres.set([Genre.objects.get(name="Forró")])
    artist.photo.save("p.jpg", ContentFile(image_bytes()), save=True)
    spotify = Platform.objects.get(slug="spotify")
    services.set_artist_links(artist, {spotify: "https://open.spotify.com/artist/1"}, by=user)
    released(artist, user, "Disco de Estreia", date(2024, 5, 1))
    return ArtistProfile.objects.get(pk=artist.pk)


def url(artist):
    return reverse("profiles:public_page", args=[artist.slug])


def photo_url(artist):
    return reverse("profiles:public_photo", args=[artist.slug])


def cover_url(artist, release):
    return reverse("profiles:public_cover", args=[artist.slug, release.pk])


# --- Padrão e visibilidade ---------------------------------------------------------------


def test_new_profile_is_private_with_every_block_off(user):
    artist = services.create_artist_profile(owner=user, stage_name="Nova")

    assert not artist.is_public
    assert not any(getattr(artist, name) for name in services.PUBLIC_BLOCKS)


MARKS = {
    "show_photo": "/foto/",
    "show_bio": "Primeira linha",
    "show_genres": "Forró",
    "show_discography": "Disco de Estreia",
    "show_links": "https://open.spotify.com/artist/1",
}


@pytest.mark.parametrize("enabled", [*services.PUBLIC_BLOCKS, None])
def test_each_block_shows_only_its_own_content(client, artist, enabled):
    publish(artist, **(ALL_OFF | ({enabled: True} if enabled else {})))

    html = client.get(url(artist)).content.decode()

    assert "Banda Azul" in html
    assert {name for name, mark in MARKS.items() if mark in html} == ({enabled} - {None})


@pytest.mark.parametrize("disabled", services.PUBLIC_BLOCKS)
def test_turning_a_block_off_removes_it(client, artist, disabled):
    publish(artist, **{disabled: False})

    html = client.get(url(artist)).content.decode()

    assert {name for name, mark in MARKS.items() if mark in html} == set(MARKS) - {disabled}


def _private(artist, user):
    publish(artist, is_public=False)


def _trashed(artist, user):
    publish(artist).delete()


def _hidden(artist, user):
    services.hide_artist(publish(artist), note="Motivo", by=user)


@pytest.mark.parametrize("close", [_private, _trashed, _hidden])
def test_closed_profile_is_404_everywhere(client, artist, user, close):
    release = Release.objects.get()
    close(artist, user)

    for address in (url(artist), photo_url(artist), cover_url(artist, release)):
        assert client.get(address).status_code == 404
    assert "Banda Azul" not in client.get(reverse("profiles:public_directory")).content.decode()


def test_unknown_slug_is_404(client):
    assert client.get("/a/ninguem/").status_code == 404


def test_owner_logged_in_also_gets_404_while_private(auth_client, artist):
    assert auth_client.get(url(artist)).status_code == 404


# --- Discografia -------------------------------------------------------------------------


def test_only_released_appear_newest_first(client, artist, user):
    released(artist, user, "Mais Novo", date(2025, 3, 1))
    released(artist, user, "Mais Antigo", date(2020, 3, 1))
    for status in set(Release.Status) - {Release.Status.RELEASED}:
        released(artist, user, f"Oculto {status}", date(2025, 1, 1), status=status)
    released(artist, user, "Na Lixeira", date(2025, 1, 1)).delete()
    publish(artist)

    html = client.get(url(artist)).content.decode()

    order = [html.index(title) for title in ("Mais Novo", "Disco de Estreia", "Mais Antigo")]
    assert order == sorted(order)
    assert "Single · 2025" in html
    assert "Oculto" not in html
    assert "Na Lixeira" not in html


def test_release_of_another_artist_is_not_served(client, artist, other_user):
    publish(artist)
    other = services.create_artist_profile(owner=other_user, stage_name="Outra")
    foreign = released(other, other_user, "Alheio", date(2024, 1, 1))

    assert client.get(cover_url(artist, foreign)).status_code == 404


# --- Imagens -----------------------------------------------------------------------------


def test_public_images_have_cache_headers_and_hide_the_real_name(client, artist):
    publish(artist)
    release = Release.objects.get()

    for address, field in (
        (photo_url(artist), artist.photo),
        (cover_url(artist, release), release.cover),
    ):
        response = client.get(address)
        assert response.status_code == 200
        assert response["Content-Type"] == "image/jpeg"
        assert response["Cache-Control"] == "public, max-age=300"
        assert response["X-Content-Type-Options"] == "nosniff"
        assert field.name.rsplit("/", 1)[-1] not in str(response.headers)


@pytest.mark.parametrize("status", sorted(set(Release.Status) - {Release.Status.RELEASED}))
def test_cover_of_unreleased_is_404(client, artist, user, status):
    publish(artist)
    release = released(artist, user, "Segredo", date(2030, 1, 1), status=status)

    assert client.get(cover_url(artist, release)).status_code == 404


def test_image_of_disabled_block_is_404(client, artist):
    release = Release.objects.get()
    publish(artist, show_photo=False, show_discography=False)

    assert client.get(photo_url(artist)).status_code == 404
    assert client.get(cover_url(artist, release)).status_code == 404


# --- Conteúdo: escape, vazamento, cache --------------------------------------------------


def test_bio_is_escaped_and_keeps_line_breaks(client, artist):
    ArtistProfile.objects.filter(pk=artist.pk).update(bio="<script>x()</script>\noi")
    publish(artist)

    html = client.get(url(artist)).content.decode()

    assert "<script>x()" not in html
    assert "&lt;script&gt;x()&lt;/script&gt;<br>oi" in html


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "data:text/html,x", "ftp://a.com/x"])
def test_dangerous_link_is_refused(auth_client, artist, user, bad):
    spotify = Platform.objects.get(slug="spotify")
    with pytest.raises(ValidationError):
        services.set_artist_links(artist, {spotify: bad}, by=user)

    address = reverse("profiles:artist_platform_links", args=[artist.pk])
    response = auth_client.post(address, {f"platform_{spotify.pk}": bad})

    assert response.status_code == 200
    assert artist.platform_links.get().url == "https://open.spotify.com/artist/1"


def test_links_open_safely(client, artist):
    publish(artist)

    html = client.get(url(artist)).content.decode()

    link = html[html.rindex("<a ", 0, html.index("open.spotify.com")) :].split(">", 1)[0]
    assert 'rel="noopener noreferrer nofollow"' in link
    assert 'target="_blank"' in link


def test_nothing_private_leaks(client, artist, user):
    user.full_name = "Nome Civil Secreto"
    user.save()
    member = UserFactory(email="membro@exemplo.com")
    join_artist(artist, member)
    released(artist, user, "Projeto Secreto", date(2030, 1, 1), status=Release.Status.PLANNED)
    spend(user, "4321.99", release=Release.objects.get(title="Disco de Estreia"))
    ArtistProfile.objects.filter(pk=artist.pk).update(moderation_note="nota interna")
    publish(artist)

    for address in (url(artist), reverse("profiles:public_directory")):
        html = client.get(address).content.decode()
        for secret in (
            user.email,
            member.email,
            "@exemplo.com",
            "Nome Civil Secreto",
            "Projeto Secreto",
            "4321",
            "4.321",
            "nota interna",
            artist.photo.name,
            "/midia/imagem/",
        ):
            assert secret not in html, (address, secret)


@pytest.mark.parametrize("logged_in", [False, True])
def test_cacheable_response_does_not_depend_on_the_visitor(client, artist, user, logged_in):
    publish(artist)
    anonymous = client.get(url(artist)).content
    if logged_in:
        client.force_login(user)

    for address in (url(artist), reverse("profiles:public_directory")):
        response = client.get(address)
        assert response["Cache-Control"] == "public, max-age=300"
        assert response["X-Content-Type-Options"] == "nosniff"
        assert not response.cookies
        assert "Cookie" not in response.get("Vary", "")
        assert user.email not in response.content.decode()
    assert client.get(url(artist)).content == anonymous


def test_open_graph(client, artist):
    publish(artist)

    html = client.get(url(artist)).content.decode()

    assert "<title>Banda Azul" in html
    assert '<meta property="og:title" content="Banda Azul">' in html
    assert '<meta property="og:description" content="Primeira linha' in html
    assert f'<meta property="og:image" content="http://testserver{photo_url(artist)}">' in html


def test_open_graph_respects_the_blocks(client, artist):
    publish(artist, **ALL_OFF)

    html = client.get(url(artist)).content.decode()

    assert "og:image" not in html
    assert "Primeira linha" not in html


def test_user_without_onboarding_can_open_public_pages(client, artist):
    publish(artist)
    client.force_login(UserFactory(onboarding_completed=False))

    assert client.get(url(artist)).status_code == 200
    assert client.get(reverse("profiles:public_directory")).status_code == 200


# --- Endereço ----------------------------------------------------------------------------


def test_new_slug_replaces_the_old_one(client, artist):
    old = url(artist)
    renamed = publish(artist, slug="  Azul-Oficial ")

    assert renamed.slug == "azul-oficial"
    assert client.get(url(renamed)).status_code == 200
    assert client.get(old).status_code == 404


@pytest.mark.parametrize(
    "slug", ["admin", "artistas-publicos", "com espaço", "ação", "a_b", "-a", "a-", "a--b", "a/b"]
)
def test_invalid_or_reserved_slug_is_refused(artist, slug):
    with pytest.raises(services.ProfileError):
        publish(artist, slug=slug)

    artist.refresh_from_db()
    assert (artist.slug, artist.is_public) == ("banda-azul", False)


def test_slug_in_use_is_refused_even_in_the_trash(artist, other_user):
    services.create_artist_profile(owner=other_user, stage_name="Tomado").delete()

    with pytest.raises(services.ProfileError, match="em uso"):
        publish(artist, slug="tomado")


def test_slug_taken_at_the_last_moment(artist, other_user, monkeypatch):
    services.create_artist_profile(owner=other_user, stage_name="Tomado")
    monkeypatch.setattr(services, "clean_artist_slug", lambda slug, artist: slug)

    with pytest.raises(services.ProfileError, match="em uso"):
        publish(artist, slug="tomado")


# --- Tela do responsável -----------------------------------------------------------------


def settings_url(artist):
    return reverse("profiles:artist_public", args=[artist.pk])


OWNER_ROUTES = ["artist_public", "artist_preview", "artist_platform_links"]


@pytest.mark.parametrize("name", OWNER_ROUTES)
def test_only_the_owner_configures(client, artist, name):
    address = reverse(f"profiles:{name}", args=[artist.pk])
    assert client.get(address).status_code == 302

    client.force_login(UserFactory())
    assert client.get(address).status_code == 404

    member = UserFactory()
    join_artist(artist, member)
    client.force_login(member)
    assert client.get(address).status_code == 403


def test_services_refuse_common_members(artist):
    member = UserFactory()
    join_artist(artist, member)

    with pytest.raises(PermissionDenied):
        services.update_public_page(artist, by=member, is_public=True, slug="x", **ALL_ON)
    with pytest.raises(PermissionDenied):
        services.set_artist_links(artist, {}, by=member)


def test_owner_publishes_from_the_screen(auth_client, client, artist):
    response = auth_client.post(
        settings_url(artist), {"is_public": "on", "slug": "banda-azul", "show_bio": "on"}
    )

    assert response.status_code == 302
    artist.refresh_from_db()
    assert artist.is_public
    assert [n for n in services.PUBLIC_BLOCKS if getattr(artist, n)] == ["show_bio"]
    assert "http://testserver/a/banda-azul/" in auth_client.get(response.url).content.decode()


def test_refused_slug_keeps_the_saved_address_on_screen(auth_client, artist):
    response = auth_client.post(settings_url(artist), {"is_public": "on", "slug": "admin"})

    html = response.content.decode()
    assert "Este endereço é reservado" in html
    assert "http://testserver/a/banda-azul/" in html
    assert "Privada" in html


def test_preview_shows_the_page_without_publishing(auth_client, client, artist):
    publish(artist, is_public=False, show_bio=False)

    html = auth_client.get(reverse("profiles:artist_preview", args=[artist.pk])).content.decode()

    assert "só você vê" in html
    assert "Disco de Estreia" in html
    assert "Primeira linha" not in html
    # Imagens pelas rotas internas: as públicas dariam 404.
    assert artist.photo_url.replace("&", "&amp;") in html
    assert "/midia/publico/" not in html
    assert client.get(url(artist)).status_code == 404


def test_owner_edits_and_removes_links(auth_client, artist):
    address = reverse("profiles:artist_platform_links", args=[artist.pk])
    spotify, deezer = (Platform.objects.get(slug=slug) for slug in ("spotify", "deezer"))

    auth_client.post(
        address, {f"platform_{spotify.pk}": "", f"platform_{deezer.pk}": "deezer.com/azul"}
    )

    assert [link.url for link in artist.platform_links.all()] == ["https://deezer.com/azul"]


# --- Moderação ---------------------------------------------------------------------------


@pytest.fixture
def moderator(client):
    client.force_login(UserFactory(is_staff=True, is_superuser=True))
    return client


def moderate(client, artist, action, **data):
    return client.post(
        reverse("admin:profiles_artistprofile_changelist"),
        {"action": action, "_selected_action": [artist.pk], **data},
        follow=True,
    )


@pytest.mark.parametrize("data", [{}, {"note": "  "}])
def test_hiding_requires_a_note(moderator, artist, data):
    publish(artist)

    response = moderate(moderator, artist, "hide_artists", **data)

    assert response.status_code == 200
    assert "Motivo" in response.content.decode()
    artist.refresh_from_db()
    assert artist.is_public
    with pytest.raises(services.ProfileError):
        services.hide_artist(artist, note=" ", by=None)


def test_hiding_takes_it_down_and_warns_the_owner(
    moderator, artist, user, django_capture_on_commit_callbacks
):
    publish(artist)

    with django_capture_on_commit_callbacks(execute=True):
        moderate(moderator, artist, "hide_artists", note="Foto de outra pessoa")

    artist.refresh_from_db()
    assert (artist.is_public, artist.moderated_hidden) == (False, True)
    assert moderator.get(url(artist)).status_code == 404
    notice = Notification.objects.get(recipient=user)
    assert notice.kind == Notification.Kind.MODERATION
    assert notice.body == "Foto de outra pessoa"
    assert notice.url == settings_url(artist)


def test_hidden_profile_cannot_be_published(auth_client, artist, user):
    services.hide_artist(artist, note="Foto de outra pessoa", by=user)

    html = auth_client.get(settings_url(artist)).content.decode()
    assert "ocultado pela moderação" in html
    assert "Foto de outra pessoa" in html

    auth_client.post(settings_url(artist), {"is_public": "on", "slug": artist.slug})
    artist.refresh_from_db()
    assert not artist.is_public
    with pytest.raises(services.ProfileError, match="moderação"):
        publish(artist)
    # Última barreira, para quem gravar sem passar pelo serviço.
    with pytest.raises(IntegrityError), transaction.atomic():
        ArtistProfile.objects.filter(pk=artist.pk).update(is_public=True)


def test_unhiding_does_not_publish(moderator, artist, user, django_capture_on_commit_callbacks):
    services.hide_artist(publish(artist), note="Motivo", by=user)

    with django_capture_on_commit_callbacks(execute=True):
        moderate(moderator, artist, "unhide_artists")

    artist.refresh_from_db()
    assert (artist.is_public, artist.moderated_hidden, artist.moderation_note) == (False, False, "")
    assert "liberado" in Notification.objects.get(recipient=user).title
    publish(artist)


def test_staff_without_permission_cannot_moderate(client, artist):
    from django.contrib.auth.models import Permission

    staff = UserFactory(is_staff=True)
    staff.user_permissions.add(Permission.objects.get(codename="view_artistprofile"))
    client.force_login(staff)
    publish(artist)

    moderate(client, artist, "hide_artists", note="Motivo")

    artist.refresh_from_db()
    assert not artist.moderated_hidden


# --- Lista e buscadores ------------------------------------------------------------------


def test_directory_lists_searches_and_paginates(client, user):
    for number in range(25):
        name = f"Coração {number:02}"
        publish(services.create_artist_profile(owner=user, stage_name=name), **ALL_OFF)
    services.create_artist_profile(owner=user, stage_name="Coração Privado")
    address = reverse("profiles:public_directory")

    first = client.get(address, {"q": "coracao"}).content.decode()
    second = client.get(address, {"q": "coracao", "page": 2}).content.decode()

    assert first.count('href="/a/') == 24
    assert "?q=coracao&amp;page=2" in first
    assert second.count('href="/a/') == 1
    assert "Privado" not in first + second
    assert "Nenhum artista encontrado" in client.get(address, {"q": "zzz"}).content.decode()


def test_directory_respects_photo_and_genre_blocks(client, artist):
    address = reverse("profiles:public_directory")
    publish(artist)
    html = client.get(address).content.decode()
    assert photo_url(artist) in html
    assert "Forró" in html

    publish(artist, **ALL_OFF)
    html = client.get(address).content.decode()
    assert photo_url(artist) not in html
    assert "Forró" not in html


def test_directory_query_count_is_constant(client, user, django_assert_max_num_queries):
    for number in range(5):
        publish(services.create_artist_profile(owner=user, stage_name=f"Banda {number}"))

    with django_assert_max_num_queries(3):
        client.get(reverse("profiles:public_directory"))


def test_visitor_home_links_to_the_directory(client):
    assert reverse("profiles:public_directory") in client.get("/").content.decode()


@pytest.mark.parametrize("path", ["/", "/conta/entrar/", "/artistas/", "/admin/login/", "/nada/"])
def test_private_routes_are_not_indexed(client, path):
    assert client.get(path)["X-Robots-Tag"] == "noindex, nofollow"


def test_public_pages_can_be_indexed(client, artist):
    publish(artist)

    assert "X-Robots-Tag" not in client.get(url(artist)).headers
    assert "X-Robots-Tag" not in client.get(reverse("profiles:public_directory")).headers


def test_migration_turns_old_blocks_off(artist):
    from importlib import import_module

    from django.apps import apps

    publish(artist, is_public=False)
    import_module("apps.profiles.migrations.0007_hide_blocks").hide_blocks(apps, None)

    artist.refresh_from_db()
    assert not any(getattr(artist, name) for name in services.PUBLIC_BLOCKS)
