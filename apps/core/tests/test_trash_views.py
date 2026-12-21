from datetime import timedelta
from pathlib import Path

import pytest
import time_machine
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.compositions import services
from apps.compositions.models import Composition, LyricSection
from apps.compositions.tests.factories import CompositionFactory
from apps.profiles.models import ArtistProfile
from apps.profiles.services import create_artist_profile

pytestmark = pytest.mark.django_db

KEY = "compositions.composition"


@pytest.fixture
def trashed(user):
    composition = CompositionFactory(by=user, title="Descartada", tags=["rock"])
    services.set_lyrics(composition, [{"kind": "verse", "text": "Texto"}], by=user)
    services.trash_composition(composition, by=user)
    return composition


def url(name, obj, key=KEY):
    return reverse(f"core:{name}", args=[key, obj.pk])


def test_empty(auth_client):
    assert "A lixeira está vazia." in auth_client.get(reverse("core:trash")).text


def test_lists_only_what_i_can_restore(auth_client, user, other_user, trashed):
    CompositionFactory(by=user, title="Viva")
    CompositionFactory(by=other_user, title="Alheia").soft_delete()
    create_artist_profile(owner=user, stage_name="Banda Antiga").soft_delete()

    html = auth_client.get(reverse("core:trash")).text

    assert "Descartada" in html and "Banda Antiga" in html
    assert "Viva" not in html and "Alheia" not in html


def test_shows_the_deadline(auth_client, trashed):
    limit = timezone.localtime(trashed.deleted_at + timedelta(days=30))

    assert limit.strftime("%d/%m/%Y") in auth_client.get(reverse("core:trash")).text


def test_restore(auth_client, trashed):
    response = auth_client.post(url("trash_restore", trashed), follow=True)

    assert "foi restaurado" in response.text
    restored = Composition.objects.get(pk=trashed.pk)
    assert restored.lyric_sections.count() == 1 and restored.tags.count() == 1


def test_restore_requires_post(auth_client, trashed):
    assert auth_client.get(url("trash_restore", trashed)).status_code == 405


def test_purge_needs_the_word(auth_client, trashed):
    path = url("trash_purge", trashed)
    assert "EXCLUIR" in auth_client.get(path).text

    refused = auth_client.post(path, {"confirm": "sim"})
    assert "Digite EXCLUIR" in refused.text
    assert Composition.all_objects.filter(pk=trashed.pk).exists()

    auth_client.post(path, {"confirm": "excluir"})
    assert not Composition.all_objects.filter(pk=trashed.pk).exists()
    assert not LyricSection.objects.exists()


def test_other_user_cannot_restore_or_purge(trashed, other_user):
    client = Client()
    client.force_login(other_user)

    assert client.post(url("trash_restore", trashed)).status_code == 404
    response = client.post(url("trash_purge", trashed), {"confirm": "EXCLUIR"})
    assert response.status_code == 404
    assert Composition.all_objects.get(pk=trashed.pk).is_deleted


def test_live_item_or_unknown_type_is_404(auth_client, user, trashed):
    live = CompositionFactory(by=user)

    assert auth_client.post(url("trash_purge", live), {"confirm": "EXCLUIR"}).status_code == 404
    assert auth_client.post(url("trash_restore", trashed, key="x.y")).status_code == 404
    assert Composition.objects.filter(pk=live.pk).exists()


def test_protected_item_is_kept_with_a_message(auth_client, trashed, monkeypatch):
    def boom(self, *args, **kwargs):
        raise ProtectedError("em uso", set())

    monkeypatch.setattr(Composition, "hard_delete", boom)

    response = auth_client.post(url("trash_purge", trashed), {"confirm": "EXCLUIR"}, follow=True)

    assert "está em uso" in response.text


def test_purge_trash_command_after_30_days(user, trashed):
    now = timezone.now()
    with time_machine.travel(now + timedelta(days=29)):
        call_command("purge_trash")
        assert Composition.all_objects.filter(pk=trashed.pk).exists()
    with time_machine.travel(now + timedelta(days=31)):
        call_command("purge_trash")
        assert not Composition.all_objects.filter(pk=trashed.pk).exists()


def test_purging_an_artist_removes_the_photo(user, django_capture_on_commit_callbacks):
    artist = create_artist_profile(
        owner=user, stage_name="Banda", photo=ContentFile(b"x", name="foto.jpg")
    )
    path = Path(artist.photo.path)
    artist.soft_delete()
    assert path.exists()  # na lixeira a foto continua: o perfil pode voltar

    with django_capture_on_commit_callbacks(execute=True):
        ArtistProfile.all_objects.filter(pk=artist.pk).hard_delete()

    assert not path.exists()
