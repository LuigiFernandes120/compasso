"""Exportar meus dados: o que entra, o que nunca entra e a senha."""

import io
import json
import re
import zipfile
from datetime import date

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse

from apps.accounts import exporting
from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import image_bytes, upload
from apps.finance.tests.factories import spend
from apps.notifications.models import Notification
from apps.profiles.models import ArtistProfile
from apps.profiles.services import create_artist_profile
from apps.projects import services as projects
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.releases.tests.factories import ReleaseFactory, join_artist
from apps.rights import services as rights
from apps.rights.tests.factories import draft, person, revenue
from apps.streaming.models import Platform
from apps.streaming.services import set_metric
from apps.workflow.services import create_task

pytestmark = pytest.mark.django_db

URL = "/conta/exportar/"
PASSWORD = "senha-forte-123"
# O que Bruno escreveu, gastou ou recebeu no cenário de `world`.
OTHERS = (
    "Comentário de Bruno",
    "Segredo de Bruno",
    "77.77",
    "400.00",
    "Só de Bruno",
    "Aviso de Bruno",
)


def download(client, **data):
    response = client.post(URL, {"password": PASSWORD, **data})
    assert response.get("Content-Disposition"), response.text
    archive = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))
    assert archive.testzip() is None
    return archive


def read(archive, name):
    return json.loads(archive.read(name).decode())


@pytest.fixture
def world(user, other_user, media_root):
    """Ana e Bruno dividem trabalho; cada um tem também o que é só seu."""
    song = CompositionFactory(by=user, title="Canção de Ana", tags=["mpb"])
    join(song, other_user, Role.ADMIN)
    compositions.add_section(song, by=user, kind="verse", text="Água de março")
    compositions.create_version(song, author=user, note="Primeira")
    ana = person(user, "Ana Souza", user=user, email=user.email)
    bruno = person(user, "Bruno Lima", user=other_user, email=other_user.email)
    compositions.add_credit(song, participant=bruno, role="producer", by=user)
    split = rights.submit_split(
        draft(song, user, (ana, "lyricist", "60"), (bruno, "melodist", "40")), user
    )
    for share, account in zip(
        split.shares.order_by("-percentage"), (user, other_user), strict=True
    ):
        rights.respond_share(share, account, True)
    revenue(song, user, gross="1000")

    projects.add_comment("composition", song.pk, by=user, body="Comentário de Ana")
    projects.add_comment("composition", song.pk, by=other_user, body="Comentário de Bruno")
    create_task(song, by=other_user, title="Tarefa de Ana", assignee=user)
    create_task(song, by=user, title="Tarefa de Bruno", assignee=other_user)
    artist = create_artist_profile(owner=user, stage_name="Banda Azul")
    join_artist(artist, other_user)
    ReleaseFactory(by=user, artist_profile=artist, title="Disco Azul", tracks=[song])
    spotify = Platform.objects.get(slug="spotify")
    set_metric(song, spotify, "streams", "month", date(2026, 1, 1), 4242, user=user)
    Notification.objects.create(recipient=user, kind="payment", title="Pagamento registrado")
    Notification.objects.create(recipient=other_user, kind="payment", title="Aviso de Bruno")
    spend(user, "11.11", description="Cordas")
    spend(other_user, "77.77", description="Segredo de Bruno")
    CompositionFactory(by=other_user, title="Só de Bruno")
    return song


def test_every_section_has_the_expected_content(auth_client, world, user):
    archive = download(auth_client)

    assert set(archive.namelist()) == set(exporting.SECTIONS)
    assert read(archive, "conta.json")["email"] == user.email
    [artist] = read(archive, "perfis_artisticos.json")
    assert artist["membros"][1] == {"nome": "Bruno Lima", "papel": "Membro"}
    [song] = read(archive, "composicoes.json")
    assert song["titulo"] == "Canção de Ana"
    assert song["letra"][0]["texto"] == "Água de março"
    assert song["versoes"][0]["letra"][0]["texto"] == "Água de março"
    assert song["creditos"] == [{"nome": "Bruno Lima", "funcao": "Produtor(a)"}]
    assert song["tags"] == ["mpb"]
    assert [task["titulo"] for task in read(archive, "tarefas.json")] == ["Tarefa de Ana"]
    assert [c["texto"] for c in read(archive, "comentarios.json")] == ["Comentário de Ana"]
    assert read(archive, "lancamentos.json")[0]["faixas"] == ["Canção de Ana"]
    assert read(archive, "metricas.json")[0]["valor"] == 4242
    money = read(archive, "direitos.json")
    assert [share["percentual"] for share in money["participacoes"]] == ["60.00"]
    assert [part["valor"] for part in money["recebimentos"]] == ["600.00"]
    assert read(archive, "despesas_pessoais.json")[0]["valor"] == "11.11"
    [notice] = read(archive, "notificacoes.json")
    assert notice["titulo"] == "Pagamento registrado"
    # Legível num editor de texto: sem \u00e7.
    assert "Canção" in archive.read("composicoes.json").decode()


def test_nothing_from_other_people(auth_client, world, user):
    archive = download(auth_client)

    text = "".join(archive.read(name).decode() for name in archive.namelist())
    assert set(re.findall(r"[\w.+-]+@[\w.-]+", text)) == {user.email}
    for secret in (
        "Comentário de Bruno",
        "Segredo de Bruno",
        "77.77",
        "400.00",
        "Só de Bruno",
        "Aviso de",
    ):
        assert secret not in text


def test_song_created_but_no_longer_visible_is_left_out(auth_client, user, other_user):
    song = CompositionFactory(by=user, title="Passada adiante")
    join(song, other_user, Role.ADMIN)
    projects.transfer_ownership(song, to=other_user, by=user)
    assert len(read(download(auth_client), "composicoes.json")) == 1

    projects.leave(song, user=user)

    assert read(download(auth_client), "composicoes.json") == []


def test_own_trash_is_included(auth_client, user):
    CompositionFactory(by=user).soft_delete()

    [song] = read(download(auth_client), "composicoes.json")
    assert song["na_lixeira"] is True


@pytest.mark.parametrize("password", ["", "errada"])
def test_password_is_required(auth_client, password):
    response = auth_client.post(URL, {"password": password})

    assert response.status_code == 200
    assert "Content-Disposition" not in response


def test_download_is_never_cached(auth_client):
    response = auth_client.post(URL, {"password": PASSWORD})

    assert response["Cache-Control"] == "no-store"
    assert "compasso-meus-dados-" in response["Content-Disposition"]


# --- Arquivos ------------------------------------------------------------------------------


@pytest.fixture
def files(user, other_user, media_root):
    song = CompositionFactory(by=user, title="Rio")
    join(song, other_user, Role.EDITOR)
    for person_, name in ((user, "minha.mp3"), (other_user, "alheia.mp3")):
        compositions.upload_new_attachment(
            song, category="demo", title=name, by=person_, file=upload(name)
        )
    user.profile.avatar.save("a.png", ContentFile(image_bytes()), save=True)
    artist = create_artist_profile(owner=user, stage_name="Banda")
    artist.photo.save("p.png", ContentFile(image_bytes()), save=True)
    return song


def test_files_only_when_asked_and_only_mine(auth_client, files):
    assert not [n for n in download(auth_client).namelist() if n.startswith("arquivos/")]

    archive = download(auth_client, include_files="on")

    names = sorted(n for n in archive.namelist() if n.startswith("arquivos/"))
    assert names[0] == "arquivos/artistas/banda.png"
    assert re.fullmatch(rf"arquivos/composicoes/{files.pk}-rio/\d+-minha\.mp3", names[1])
    assert names[2] == "arquivos/perfil.png"
    assert len(names) == 3
    assert archive.read(names[1]).startswith(b"ID3")


def test_file_missing_on_disk_does_not_break_the_export(auth_client, user, files):
    ArtistProfile.objects.get().photo.storage.delete(ArtistProfile.objects.get().photo.name)

    names = download(auth_client, include_files="on").namelist()

    assert "arquivos/artistas/banda.png" not in names
    assert "arquivos/perfil.png" in names


def test_size_limit_applies_only_with_files(auth_client, files, monkeypatch):
    monkeypatch.setattr(exporting, "MAX_FILES_BYTES", 100)

    response = auth_client.post(URL, {"password": PASSWORD, "include_files": "on"})

    assert "Exporte sem os arquivos" in response.text
    assert download(auth_client)


def test_query_count_does_not_grow(user, django_assert_max_num_queries):
    for number in range(4):
        song = CompositionFactory(by=user, title=f"S{number}")
        compositions.create_version(song, author=user, note="Versão")

    with django_assert_max_num_queries(30):
        exporting.build_archive(user).close()


def test_settings_page_offers_both(auth_client):
    html = auth_client.get(reverse("accounts:settings")).text

    assert URL in html
    assert "/conta/excluir/" in html


def test_empty_account_exports(client):
    client.force_login(UserFactory(full_name="", onboarding_completed=False))

    assert read(download(client), "composicoes.json") == []
