"""Telas de lançamentos e os pontos em que eles aparecem nos outros apps."""

import re
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.compositions.tests.factories import CompositionFactory
from apps.core.search import global_search
from apps.core.tests.imaging import upload
from apps.profiles.services import create_artist_profile
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.releases import services
from apps.releases.models import Release
from apps.streaming.models import Platform

from .factories import ReleaseFactory, join_artist, manage

pytestmark = pytest.mark.django_db


@pytest.fixture
def artist(user):
    return create_artist_profile(owner=user, stage_name="Banda Azul")


@pytest.fixture
def songs(user):
    return [CompositionFactory(by=user, title=title) for title in ("Um", "Dois", "Três")]


@pytest.fixture
def release(user, artist, songs):
    return ReleaseFactory(
        by=user,
        artist_profile=artist,
        title="Marés",
        kind="ep",
        tracks=songs,
        release_date=timezone.localdate(),
    )


def url(name, release, *args):
    return reverse(f"releases:{name}", args=[release.pk, *args])


# --- Lista -----------------------------------------------------------------------------


def test_empty_list(auth_client):
    assert "Nenhum lançamento ainda." in auth_client.get(reverse("releases:list")).text


def test_list_shows_only_visible(auth_client, release, other_user):
    ReleaseFactory(by=other_user, title="Alheio")

    text = auth_client.get(reverse("releases:list")).text

    assert "Marés" in text and "3 faixas" in text and "Alheio" not in text


def test_list_order(auth_client, user, artist, release):
    ReleaseFactory(by=user, artist_profile=artist, title="Sem data")
    old = timezone.localdate() - timedelta(days=400)
    ReleaseFactory(by=user, artist_profile=artist, title="Antigo", release_date=old)

    page = auth_client.get(reverse("releases:list")).context["page_obj"]

    assert [item.title for item in page] == ["Sem data", "Marés", "Antigo"]


def test_filters(auth_client, user, release):
    other = ReleaseFactory(by=user, title="Solo", kind="single")

    def titles(**params):
        page = auth_client.get(reverse("releases:list"), params).context["page_obj"]
        return {item.title for item in page}

    assert titles() == {"Marés", "Solo"}
    assert titles(kind="ep") == {"Marés"}
    assert titles(status="released") == set()
    assert titles(artist=other.artist_profile_id) == {"Solo"}
    assert titles(q="mares") == {"Marés"}
    assert titles(kind="invalido", artist="999999") == {"Marés", "Solo"}
    text = auth_client.get(reverse("releases:list"), {"status": "released"}).text
    assert "Nenhum lançamento encontrado." in text


def test_list_does_not_query_per_release(
    auth_client, user, artist, release, django_assert_num_queries
):
    with django_assert_num_queries(20, exact=False) as one:
        auth_client.get(reverse("releases:list"))
    for _ in range(5):
        ReleaseFactory(by=user, artist_profile=artist)
    with django_assert_num_queries(len(one)):
        auth_client.get(reverse("releases:list"))


# --- Criar e editar --------------------------------------------------------------------


def test_create_needs_an_artist(auth_client):
    response = auth_client.get(reverse("releases:create"))

    assert response.url == reverse("profiles:artist_create")


def test_create(auth_client, artist, media_root):
    response = auth_client.post(
        reverse("releases:create"),
        {
            "artist_profile": artist.pk,
            "title": "Marés",
            "kind": "album",
            "release_date": "2027-03-01",
            "upc": "7891234-567895",
            "distributor": "Selo",
            "cover": upload(),
        },
    )

    release = Release.objects.get()
    assert response.url == release.get_absolute_url()
    assert (release.upc, release.kind, release.status) == ("7891234567895", "album", "planned")
    assert auth_client.get(release.cover_url).status_code == 200


def test_create_preselects_the_artist(auth_client, user, artist):
    create_artist_profile(owner=user, stage_name="Outra")

    form = auth_client.get(reverse("releases:create"), {"artist": artist.pk}).context["form"]
    assert str(form["artist_profile"].value()) == str(artist.pk)
    assert auth_client.get(reverse("releases:create"), {"artist": "x"}).status_code == 200


def test_create_for_someone_elses_artist_is_refused(auth_client, artist, other_user):
    theirs = create_artist_profile(owner=other_user, stage_name="Deles")

    response = auth_client.post(
        reverse("releases:create"), {"artist_profile": theirs.pk, "title": "X", "kind": "ep"}
    )

    assert response.context["form"].errors["artist_profile"]
    assert "Deles" not in response.text
    assert not Release.objects.exists()


def test_main_artist_cannot_be_a_guest(auth_client, user, artist):
    guest = create_artist_profile(owner=user, stage_name="Convidada")
    form = {"artist_profile": artist.pk, "title": "X", "kind": "ep"}

    response = auth_client.post(
        reverse("releases:create"), {**form, "featured_artists": [artist.pk]}
    )
    assert "O artista principal não pode ser também participante." in response.text

    auth_client.post(reverse("releases:create"), {**form, "featured_artists": [guest.pk]})
    page = auth_client.get(Release.objects.get().get_absolute_url())
    assert "feat. Convidada" in page.text


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("upc", "123", "12 ou 13 dígitos"),
        ("title", "", "obrigatório"),
        ("cover", SimpleUploadedFile("capa.jpg", b"MZ nao sou imagem"), "não é uma imagem válida"),
        ("cover", SimpleUploadedFile("capa.exe", b"MZ"), "JPG, PNG ou WebP"),
    ],
)
def test_invalid_form(auth_client, artist, field, value, message):
    form = {"artist_profile": artist.pk, "title": "X", "kind": "ep", field: value}

    response = auth_client.post(reverse("releases:create"), form)

    assert message in response.text
    assert not Release.objects.exists()


def test_edit(auth_client, release, media_root):
    form = {"title": "Marés vivas", "kind": "album", "release_date": "", "cover": upload()}
    assert auth_client.post(url("edit", release), form).status_code == 302

    release.refresh_from_db()
    cover = release.cover.name
    assert (release.title, release.release_date, bool(cover)) == ("Marés vivas", None, True)

    # Sem mandar a capa, ela fica; o perfil artístico é ignorado se vier no POST.
    del form["cover"]
    auth_client.post(url("edit", release), {**form, "artist_profile": 999})
    release.refresh_from_db()
    assert release.cover.name == cover

    auth_client.post(url("edit", release), {**form, "cover-clear": "on"})
    release.refresh_from_db()
    assert not release.cover


def test_edit_shows_status_errors_in_the_date(auth_client, user, release):
    services.set_status(release, "scheduled", by=user)

    response = auth_client.post(url("edit", release), {"title": "X", "kind": "ep"})

    assert "Informe a data" in str(response.context["form"].errors["release_date"])
    release.refresh_from_db()
    assert release.title == "Marés"


def test_edit_keeps_a_guest_from_another_member(client, user, other_user, release):
    guest = create_artist_profile(owner=user, stage_name="Convidada")
    release.featured_artists.add(guest)
    join_artist(release.artist_profile, other_user)
    client.force_login(other_user)

    assert "Convidada" in client.get(url("edit", release)).text
    client.post(url("edit", release), {"title": "X", "kind": "ep", "featured_artists": [guest.pk]})

    assert list(release.featured_artists.all()) == [guest]


# --- Detalhe e status ------------------------------------------------------------------


def test_detail_for_the_owner(auth_client, release):
    text = auth_client.get(release.get_absolute_url()).text

    for expected in ("Agendar", "Excluir", "Adicionar faixa", "Editar links", "js/releases.js"):
        assert expected in text


def test_detail_for_the_manager_is_read_only(client, user, other_user, release):
    manage(release.artist_profile, other_user, by=user, can_view_compositions=True)
    client.force_login(other_user)

    text = client.get(release.get_absolute_url()).text

    assert "Marés" in text and "Um" in text
    for hidden in ("Agendar", "Excluir", "Adicionar faixa", "Editar links", "cp-drag-handle"):
        assert hidden not in text


def test_tracks_the_member_cannot_open_have_no_link(client, other_user, release, songs):
    join_artist(release.artist_profile, other_user)
    join(songs[0], other_user, Role.VIEWER)
    client.force_login(other_user)

    text = client.get(release.get_absolute_url()).text

    assert songs[0].get_absolute_url() in text
    assert "Dois" in text and songs[1].get_absolute_url() not in text


def test_status_flow(auth_client, release, songs):
    def change(status):
        return auth_client.post(url("status", release), {"status": status}, follow=True).text

    assert "Status do lançamento: agendado." in change("scheduled")
    assert "3 músicas foram para a etapa “Lançada”." in change("released")
    assert "Não dá para passar de “Lançado” para “Planejado”." in change("planned")
    assert "Marcar como lançado" in change("scheduled")
    history = auth_client.get(reverse("compositions:tab", args=[songs[0].pk, "fluxo"])).text
    assert "Lançada em Marés" in history


def test_status_reports_songs_without_permission(client, other_user, release, songs):
    join_artist(release.artist_profile, other_user)
    join(songs[0], other_user, Role.EDITOR)
    Release.objects.update(status="scheduled")
    client.force_login(other_user)

    text = client.post(url("status", release), {"status": "released"}, follow=True).text

    assert "1 música foi para a etapa “Lançada”." in text
    assert "A etapa não mudou por falta de permissão em: Dois, Três." in text
    # Só o responsável desfaz.
    assert "Voltar para agendado" not in text


def test_scheduling_without_requirements_explains(auth_client, user, artist):
    empty = ReleaseFactory(by=user, artist_profile=artist)

    text = auth_client.post(url("status", empty), {"status": "scheduled"}, follow=True).text

    assert "Informe a data de lançamento antes de agendar." in text


# --- Links -----------------------------------------------------------------------------


def test_links_page(auth_client, release):
    spotify = Platform.objects.get(slug="spotify")
    field = f"platform_{spotify.pk}"
    assert auth_client.get(url("links", release)).text.count('type="url"') == 6

    auth_client.post(url("links", release), {field: "open.spotify.com/album/1"})

    text = auth_client.get(release.get_absolute_url()).text
    link = re.search(r'<a href="https://open\.spotify\.com/album/1"[^>]*>', text).group()
    assert 'target="_blank"' in link and 'rel="noopener noreferrer"' in link


@pytest.mark.parametrize("value", ["javascript:alert(1)", "ftp://a.com/x", "nada"])
def test_links_refuse_other_schemes(auth_client, release, value):
    field = f"platform_{Platform.objects.first().pk}"

    response = auth_client.post(url("links", release), {field: value})

    assert response.status_code == 200 and response.context["form"].errors[field]
    assert not release.platform_links.exists()


# --- Tracklist -------------------------------------------------------------------------


def titles(release):
    return list(release.tracks.values_list("composition__title", flat=True))


def test_search_offers_visible_songs_outside_the_release(auth_client, user, other_user, release):
    CompositionFactory(by=user, title="Quarta canção")
    CompositionFactory(by=other_user, title="Canção alheia")

    text = auth_client.get(url("track_search", release), {"q": "cancao"}).text
    assert "Quarta canção" in text and "alheia" not in text
    assert "Quarta canção" in auth_client.get(url("track_search", release)).text
    assert "Nenhuma composição" in auth_client.get(url("track_search", release), {"q": "Um"}).text


def test_add_remove_and_reorder(auth_client, user, release, songs):
    new = CompositionFactory(by=user, title="Quatro")

    text = auth_client.post(url("track_add", release), {"composition": new.pk}).text
    assert "Quatro" in text and titles(release)[-1] == "Quatro"

    auth_client.post(url("track_remove", release, songs[0].pk))
    assert titles(release) == ["Dois", "Três", "Quatro"]

    order = [new.pk, songs[2].pk, songs[1].pk]
    auth_client.post(url("track_order", release), {"order": order})
    assert titles(release) == ["Quatro", "Três", "Dois"]


def test_refusals_come_with_the_current_list(auth_client, release, songs):
    text = auth_client.post(url("track_add", release), {"composition": songs[0].pk}).text
    assert "Esta composição já está na tracklist." in text and "Três" in text

    text = auth_client.post(url("track_order", release), {"order": [songs[0].pk]}).text
    assert "A tracklist mudou em outra tela." in text and "Três" in text


def test_bad_track_requests_are_404(auth_client, other_user, release):
    theirs = CompositionFactory(by=other_user)

    for value in (theirs.pk, "x", ""):
        response = auth_client.post(url("track_add", release), {"composition": value})
        assert response.status_code == 404
    assert auth_client.post(url("track_add", release)).status_code == 404
    assert auth_client.post(url("track_order", release), {"order": "x"}).status_code == 404


def test_ids_have_no_thousand_separator(auth_client, user, release):
    song = CompositionFactory(by=user, title="Longe")
    song.pk = 1_234_567
    song.save(force_insert=True)
    join(song, user, Role.OWNER)

    assert f'"{song.pk}"' in auth_client.get(url("track_search", release), {"q": "Longe"}).text


# --- Outros apps -----------------------------------------------------------------------


def test_trash_and_restore(auth_client, release):
    auth_client.post(url("trash", release))
    assert auth_client.get(release.get_absolute_url()).status_code == 404

    assert "Marés" in auth_client.get(reverse("core:trash")).text
    restore = reverse("core:trash_restore", kwargs={"key": "releases.release", "pk": release.pk})
    auth_client.post(restore)
    assert auth_client.get(release.get_absolute_url()).status_code == 200


def test_global_search(user, other_user, release):
    def found(who):
        groups = {group["label"]: group["results"] for group in global_search(who, "mares")}
        return [result.title for result in groups.get("Lançamentos", [])]

    assert found(user) == ["Marés"]
    assert found(other_user) == []


def test_cover_is_only_for_who_sees_the_release(client, user, other_user, media_root):
    release = ReleaseFactory(by=user, cover=upload())
    client.force_login(other_user)
    assert client.get(release.cover_url).status_code == 404

    client.force_login(user)
    response = client.get(release.cover_url)
    assert response.status_code == 200
    response.close()


def test_home_shows_upcoming_by_date(auth_client, user, artist, release):
    today = timezone.localdate()
    ReleaseFactory(by=user, artist_profile=artist, title="Sem data")
    ReleaseFactory(
        by=user, artist_profile=artist, title="Depois", release_date=today + timedelta(days=9)
    )
    done = ReleaseFactory(by=user, artist_profile=artist, title="Pronto")
    Release.objects.filter(pk=done.pk).update(status="released")

    response = auth_client.get("/")

    assert [r.title for r in response.context["releases"]] == ["Marés", "Depois", "Sem data"]
    assert release.get_absolute_url() in response.text


def test_artist_tab(auth_client, client, user, artist, release):
    ReleaseFactory(by=user, title="De outro perfil")
    tab = reverse("releases:artist", args=[artist.pk])

    assert tab in auth_client.get(reverse("profiles:artist_detail", args=[artist.pk])).text
    text = auth_client.get(tab).text
    assert "Marés" in text and "De outro perfil" not in text

    empty = create_artist_profile(owner=user, stage_name="Vazia")
    text = auth_client.get(reverse("releases:artist", args=[empty.pk])).text
    assert f"{reverse('releases:create')}?artist={empty.pk}" in text


def test_artist_tab_is_for_members(client, other_user, artist):
    client.force_login(other_user)

    assert client.get(reverse("releases:artist", args=[artist.pk])).status_code == 404


def test_composition_lists_only_visible_releases(auth_client, client, other_user, release, songs):
    assert "Presente em" in auth_client.get(songs[0].get_absolute_url()).text

    join(songs[0], other_user, Role.EDITOR)
    client.force_login(other_user)
    text = client.get(songs[0].get_absolute_url()).text
    assert "Presente em" not in text and "Marés" not in text


def test_admin(client, release):
    from apps.accounts.tests.factories import UserFactory

    client.force_login(UserFactory(is_staff=True, is_superuser=True))

    for name in ("releases_release", "streaming_platform", "profiles_platformlink"):
        assert client.get(reverse(f"admin:{name}_changelist")).status_code == 200
    change = client.get(reverse("admin:releases_release_change", args=[release.pk]))
    assert "Marés" in change.text and 'name="_save"' not in change.text


def test_seeded_platforms():
    assert set(Platform.objects.values_list("slug", flat=True)) == {
        "spotify",
        "youtube_music",
        "apple_music",
        "deezer",
        "amazon_music",
        "soundcloud",
    }
    assert str(Platform.objects.get(slug="deezer")) == "Deezer"
