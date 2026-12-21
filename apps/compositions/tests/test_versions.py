import json
import threading
from datetime import date
from pathlib import Path

import pytest
from django.db import connection, transaction

from apps.compositions import services
from apps.compositions.models import (
    Attachment,
    AttachmentVersion,
    Composition,
    CompositionVersion,
)
from apps.compositions.snapshots import build_snapshot
from apps.profiles.models import ArtistProfile, Genre, Participant

from .factories import CompositionFactory
from .files import MP3, upload, wav_bytes

pytestmark = pytest.mark.django_db


@pytest.fixture
def song(user):
    song = CompositionFactory(by=user, title="Maré", bpm=90, tags=["mar", "calma"])
    services.set_lyrics(song, [{"kind": "verse", "text": "o mar azul"}], by=user)
    return song


def save(song, user, note="uma nota"):
    return services.create_version(song, author=user, note=note)


def restore(version, user):
    return services.restore_version(version, actor=user)


def add_file(song, user, title="Guia"):
    return services.upload_new_attachment(
        song, by=user, file=upload("guia.wav", wav_bytes()), title=title, category="demo"
    )


def content(attachment):
    with Attachment.objects.get(pk=attachment.pk).current_version.file.open("rb") as file:
        return file.read()


class TestSnapshot:
    def test_deterministic_and_json(self, song):
        first = build_snapshot(song)

        assert first == build_snapshot(Composition.objects.get(pk=song.pk))
        assert json.loads(json.dumps(first)) == first

    def test_tag_order_does_not_matter(self, song):
        before = build_snapshot(song)
        services.set_tags(song, [])
        services.set_tags(song, ["calma", "mar"])

        assert build_snapshot(song) == before

    def test_line_endings_do_not_matter(self, song):
        services.set_lyrics(song, [{"kind": "verse", "text": "a\nb"}], by=song.created_by)
        before = build_snapshot(song)
        services.set_lyrics(song, [{"kind": "verse", "text": "a\r\nb"}], by=song.created_by)

        assert build_snapshot(song)["sections"] == before["sections"]

    def test_lists_only_live_attachments_by_reference(self, song, user, media_root):
        kept = add_file(song, user)
        services.trash_attachment(add_file(song, user, "Outra"), by=user)

        assert build_snapshot(song)["attachments"] == [
            {
                "attachment_id": kept.pk,
                "title": "Guia",
                "category": "demo",
                "version_number": 1,
            }
        ]


class TestCreateVersion:
    def test_numbers_are_sequential_per_composition(self, song, user):
        other = CompositionFactory(by=user)
        assert save(song, user).number == 1
        services.update_composition(song, bpm=100, by=user)

        assert save(song, user).number == 2
        assert save(other, user).number == 1

    @pytest.mark.parametrize("note", ["", "  ", "ab", " ab "])
    def test_note_is_required(self, song, user, note):
        with pytest.raises(services.CompositionError, match="nota"):
            save(song, user, note)
        assert not song.versions.exists()

    def test_identical_version_is_refused(self, song, user):
        save(song, user)

        with pytest.raises(services.CompositionError, match="Nada mudou desde a versão 1"):
            save(song, user)
        assert song.versions.count() == 1

    def test_renaming_a_participant_is_not_a_change(self, song, user):
        person = Participant.objects.create(created_by=user, name="Rui")
        services.add_credit(song, participant=person, role="composer", by=user)
        save(song, user)
        Participant.objects.filter(pk=person.pk).update(name="Rui Lima")

        with pytest.raises(services.CompositionError, match="Nada mudou"):
            save(song, user)

    def test_is_immutable(self, song, user):
        version = save(song, user)
        version.note = "outra"

        with pytest.raises(TypeError):
            version.save()


@pytest.mark.django_db(transaction=True)
class TestConcurrency:
    def test_simultaneous_saves_never_share_a_number(self, song, user):
        barrier = threading.Barrier(2)
        errors = []

        def work():
            try:
                barrier.wait(timeout=10)
                save(song, user)
            except Exception as exc:
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=work) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)

        # A segunda espera a primeira, vê que nada mudou e é recusada com a mensagem
        # normal, e não com erro de número repetido.
        assert list(song.versions.values_list("number", flat=True)) == [1]
        assert [type(error) for error in errors] == [services.CompositionError]

    def test_second_save_waits_and_takes_the_next_number(self, song, user):
        numbers = []

        def work():
            try:
                numbers.append(save(song, user, "segunda").number)
            finally:
                connection.close()

        thread = threading.Thread(target=work)
        with transaction.atomic():
            save(song, user, "primeira")
            services.update_composition(song, bpm=111, by=user)
            thread.start()
            thread.join(timeout=1)
            assert thread.is_alive()
        thread.join(timeout=20)

        assert numbers == [2]


class TestRestore:
    def test_metadata_tags_credits_and_lyrics(self, song, user):
        genre = Genre.objects.create(name="Gênero raro", slug="genero-raro")
        rui = Participant.objects.create(created_by=user, name="Rui")
        ana = Participant.objects.create(created_by=user, name="Ana")
        artist = ArtistProfile.objects.create(stage_name="Lia")
        services.update_composition(
            song, genre=genre, composed_on=date(2026, 1, 31), artist_profiles=[artist], by=user
        )
        services.add_credit(song, participant=rui, role="composer", by=user)
        v1 = save(song, user)
        wanted = build_snapshot(song)

        services.update_composition(
            song,
            title="Outra",
            bpm=140,
            genre=None,
            composed_on=date(2026, 2, 1),
            tags=["nova"],
            artist_profiles=[],
            by=user,
        )
        services.remove_credit(song.credits.get(), by=user)
        services.add_credit(song, participant=ana, role="lyricist", by=user)
        services.set_lyrics(
            song, [{"kind": "chorus", "text": "x"}, {"kind": "verse", "text": "y"}], by=user
        )
        save(song, user, "segunda")

        result = restore(v1, user)

        assert build_snapshot(Composition.objects.get(pk=song.pk)) == wanted
        assert result.warnings == []

    def test_history_is_kept_with_safety_version(self, song, user):
        v1 = save(song, user)
        services.update_composition(song, bpm=100, by=user)
        save(song, user, "segunda")
        services.update_composition(song, bpm=110, by=user)

        result = restore(v1, user)

        assert list(song.versions.order_by("number").values_list("number", "note")) == [
            (1, "uma nota"),
            (2, "segunda"),
            (3, "Antes de restaurar a versão 1"),
            (4, "Restaurada a partir da versão 1"),
        ]
        assert song.versions.get(number=3).snapshot["metadata"]["bpm"] == 110
        assert result.version.snapshot["metadata"]["bpm"] == 90

    def test_no_safety_version_without_pending_changes(self, song, user):
        v1 = save(song, user)
        services.update_composition(song, bpm=100, by=user)
        save(song, user, "segunda")

        assert restore(v1, user).version.number == 3

    def test_already_equal(self, song, user):
        v1 = save(song, user)

        with pytest.raises(services.CompositionError, match="já está igual"):
            restore(v1, user)
        assert song.versions.count() == 1

    def test_stage_is_not_restored(self, song, user):
        v1 = save(song, user)
        Composition.objects.filter(pk=song.pk).update(current_stage="mixing", bpm=100)

        restore(v1, user)

        song.refresh_from_db()
        assert (song.current_stage, song.bpm) == ("mixing", 90)

    def test_missing_references_are_reported(self, song, user):
        rui = Participant.objects.create(created_by=user, name="Rui")
        artist = ArtistProfile.objects.create(stage_name="Lia")
        genre = Genre.objects.create(name="Gênero raro", slug="genero-raro")
        services.update_composition(song, genre=genre, artist_profiles=[artist], by=user)
        services.add_credit(song, participant=rui, role="composer", by=user)
        v1 = save(song, user)
        services.update_composition(song, genre=None, artist_profiles=[], bpm=100, by=user)
        services.remove_credit(song.credits.get(), by=user)
        for item in (rui, artist, genre):
            type(item)._base_manager.filter(pk=item.pk).delete()

        result = restore(v1, user)

        assert result.warnings == [
            "Gênero “Gênero raro”",
            "Artista “Lia”",
            "Crédito de “Rui”",
        ]
        song.refresh_from_db()
        assert song.bpm == 90

        # Restaurar de novo não tem o que fazer, e a mensagem diz o motivo.
        with pytest.raises(services.CompositionError, match="não existe mais"):
            restore(v1, user)


class TestRestoreAttachments:
    @pytest.fixture
    def guide(self, song, user, media_root):
        return add_file(song, user)

    def test_old_file_is_copied_as_a_new_version(self, song, user, guide):
        original = content(guide)
        v1 = save(song, user)
        services.upload_new_version(guide, by=user, file=upload("nova.mp3", MP3))

        restore(v1, user)

        first, _second, third = guide.versions.order_by("number")
        assert (third.number, third.note) == (3, "Restaurada da versão 1")
        assert (third.original_name, third.mime) == ("guia.wav", first.mime)
        assert third.file.name != first.file.name
        assert content(guide) == original

    def test_trashed_attachment_comes_back(self, song, user, guide):
        v1 = save(song, user)
        services.trash_attachment(guide, by=user)

        restore(v1, user)

        assert song.attachments.get() == guide
        assert guide.versions.count() == 1

    def test_newer_attachment_is_kept(self, song, user, guide):
        v1 = save(song, user)
        newer = add_file(song, user, "Nova")
        services.update_composition(song, bpm=100, by=user)

        restore(v1, user)

        assert set(song.attachments.all()) == {guide, newer}

    def test_purged_attachment_is_reported(self, song, user, guide):
        v1 = save(song, user)
        guide.hard_delete()
        services.update_composition(song, bpm=100, by=user)

        assert restore(v1, user).warnings == ["Arquivo “Guia”"]

    def test_file_missing_on_disk_is_reported(self, song, user, guide):
        v1 = save(song, user)
        services.upload_new_version(guide, by=user, file=upload("nova.mp3", MP3))
        services.update_composition(song, bpm=100, by=user)
        Path(guide.versions.get(number=1).file.path).unlink()

        assert restore(v1, user).warnings == ["Arquivo “Guia”"]
        assert guide.versions.count() == 2

    def test_failure_midway_changes_nothing(self, song, user, guide, monkeypatch, settings):
        v1 = save(song, user)
        services.upload_new_version(guide, by=user, file=upload("nova.mp3", MP3))
        services.update_composition(song, bpm=100, by=user)
        before = build_snapshot(song)
        real_save, copies = services._save_version, []

        def files():
            return {path for path in Path(settings.MEDIA_ROOT).rglob("*") if path.is_file()}

        def fail_on_the_last(*args, **kwargs):
            if kwargs["note"].startswith("Restaurada"):
                copies.append(len(files()))
                raise RuntimeError("falha simulada")
            return real_save(*args, **kwargs)

        original_files = files()
        monkeypatch.setattr(services, "_save_version", fail_on_the_last)
        with pytest.raises(RuntimeError):
            restore(v1, user)

        assert build_snapshot(Composition.objects.get(pk=song.pk)) == before
        assert CompositionVersion.objects.count() == 1
        assert AttachmentVersion.objects.count() == 2
        # O arquivo já tinha sido copiado quando houve a falha, e foi apagado depois.
        assert copies == [len(original_files) + 1]
        assert files() == original_files
