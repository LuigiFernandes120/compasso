import io
from datetime import timedelta
from urllib.parse import quote

import pytest
import time_machine
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.db import DatabaseError
from django.http import Http404
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.compositions import services
from apps.compositions.models import Attachment, AttachmentVersion, Composition
from apps.compositions.selectors import attachments_by_category, storage_used
from apps.core.tests.imaging import upload as image_upload
from apps.projects import permissions
from apps.projects.permissions import Role

from .factories import CompositionFactory
from .files import MP3, PDF, ZIP, image_bytes, upload, wav_bytes

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("media_root")]

HX = {"HX-Request": "true"}


def files_in(root):
    return sorted(path for path in root.rglob("*") if path.is_file())


def add(composition, name="demo.mp3", content=MP3, category="demo", **extra):
    return services.upload_new_attachment(
        composition,
        by=composition.created_by,
        category=category,
        title=extra.pop("title", "Demo"),
        file=upload(name, content),
        **extra,
    )


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Canção")


@pytest.fixture
def attachment(song):
    return add(song)


def serve(version):
    return reverse("files:serve", args=[version.pk])


def body(response):
    return b"".join(response.streaming_content)


class TestServices:
    def test_upload_stores_metadata_from_the_content(self, song, user, media_root):
        version = add(song, "Minha Demo.MP3", note="primeira").current_version

        assert (version.number, version.size, version.mime) == (1, len(MP3), "audio/mpeg")
        assert (version.original_name, version.note) == ("Minha Demo.MP3", "primeira")
        assert version.uploaded_by == user
        assert version.file.name.startswith(f"compositions/{song.pk}/")
        assert "Demo" not in version.file.name and version.file.name.endswith(".mp3")
        assert [path.read_bytes() for path in files_in(media_root)] == [MP3]

    @pytest.mark.parametrize("name", ["../../x.mp3", "..\\..\\x.mp3", "/etc/x.mp3", "C:\\x.mp3"])
    def test_malicious_name_does_not_affect_the_path(self, song, media_root, name):
        file = upload("x.mp3")
        file._name = name  # burla a limpeza que o próprio Django faz no nome

        attachment = services.upload_new_attachment(
            song, by=song.created_by, category="demo", title="X", file=file
        )

        assert attachment.current_version.original_name == "x.mp3"
        assert [path.parent for path in files_in(media_root)] == [
            media_root / "compositions" / str(song.pk)
        ]

    def test_long_name_keeps_the_extension(self, song):
        file = upload("x.mp3")
        file._name = "a" * 400 + ".mp3"

        attachment = services.upload_new_attachment(
            song, by=song.created_by, category="demo", title="X", file=file
        )

        name = attachment.current_version.original_name
        assert len(name) == 255 and name.endswith(".mp3")

    def test_new_versions_are_numbered_and_keep_the_old_ones(self, attachment, user, media_root):
        services.upload_new_version(attachment, by=user, file=upload("b.wav", wav_bytes(10)))
        services.upload_new_version(attachment, by=user, file=upload("c.mp3"), note="mix 3")

        attachment = Attachment.objects.get(pk=attachment.pk)
        assert [v.number for v in attachment.versions.all()] == [3, 2, 1]
        assert attachment.current_version.note == "mix 3"
        assert len(files_in(media_root)) == 3

    def test_version_must_fit_the_category(self, attachment, user, media_root):
        with pytest.raises(ValidationError):
            services.upload_new_version(attachment, by=user, file=upload("a.pdf", PDF))

        assert attachment.versions.count() == 1 and len(files_in(media_root)) == 1

    def test_invalid_upload_creates_nothing(self, song, media_root):
        with pytest.raises(ValidationError):
            add(song, "a.mp3", b"texto")

        assert not Attachment.all_objects.exists() and not files_in(media_root)

    def test_database_failure_leaves_no_file(self, song, media_root, monkeypatch):
        def boom(self, *args, **kwargs):
            raise DatabaseError("falhou")

        monkeypatch.setattr(AttachmentVersion, "save", boom)
        with pytest.raises(DatabaseError):
            add(song)

        assert not files_in(media_root) and not Attachment.all_objects.exists()

    def test_version_is_immutable(self, attachment):
        version = attachment.current_version
        version.note = "outra"
        with pytest.raises(TypeError):
            version.save()

    def test_only_owner_trashes_and_restores(self, attachment, user, other_user):
        with pytest.raises((Http404, PermissionDenied)):
            services.trash_attachment(attachment, by=other_user)
        services.trash_attachment(attachment, by=user)
        with pytest.raises((Http404, PermissionDenied)):
            services.restore_attachment(attachment, by=other_user)
        services.restore_attachment(attachment, by=user)
        assert Attachment.objects.filter(pk=attachment.pk).exists()

    def test_storage_counts_versions_and_trash(self, song, attachment, user):
        services.upload_new_version(attachment, by=user, file=upload())
        services.trash_attachment(attachment, by=user)

        assert storage_used(song) == 2 * len(MP3)
        assert storage_used(CompositionFactory(by=user)) == 0

    def test_uploads_update_the_composition_date(self, song):
        before = song.updated_at
        add(song)
        assert Composition.objects.get(pk=song.pk).updated_at > before

    def test_groups_follow_category_order_without_n_plus_one(
        self, song, django_assert_max_num_queries
    ):
        add(song, "a.pdf", PDF, "document")
        for _ in range(5):
            add(song)

        with django_assert_max_num_queries(2):
            groups = attachments_by_category(song)
            for _label, items in groups:
                for item in items:
                    assert item.current_version.uploaded_by.profile.name

        assert [(str(label), len(items)) for label, items in groups] == [
            ("Demo", 5),
            ("Documento", 1),
        ]


class TestPurge:
    def test_purge_command_removes_files_of_all_versions(
        self, attachment, user, media_root, django_capture_on_commit_callbacks
    ):
        services.upload_new_version(attachment, by=user, file=upload())
        services.trash_attachment(attachment, by=user)
        assert len(files_in(media_root)) == 2

        with (
            time_machine.travel(timezone.now() + timedelta(days=31)),
            django_capture_on_commit_callbacks(execute=True),
        ):
            call_command("purge_trash", stdout=io.StringIO())

        assert not files_in(media_root) and not Attachment.all_objects.exists()

    def test_purging_the_composition_removes_files_even_from_trash(
        self, song, attachment, media_root, django_capture_on_commit_callbacks
    ):
        add(song)
        attachment.soft_delete()
        with django_capture_on_commit_callbacks(execute=True):
            song.hard_delete()

        assert not files_in(media_root)

    def test_missing_file_is_tolerated(
        self, attachment, media_root, django_capture_on_commit_callbacks
    ):
        files_in(media_root)[0].unlink()
        with django_capture_on_commit_callbacks(execute=True):
            attachment.hard_delete()

        assert not Attachment.all_objects.exists()


class TestOrphans:
    def run(self):
        output = io.StringIO()
        call_command("check_media_orphans", stdout=output)
        return output.getvalue()

    def test_lists_only_files_without_record(self, attachment, user, auth_client, media_root):
        auth_client.post(
            reverse("profiles:profile"), {"display_name": "Ana", "avatar": image_upload()}
        )
        attachment.soft_delete()  # na lixeira ainda tem registro
        assert "0 arquivo(s)" in self.run()
        orphan = media_root / "compositions" / "perdido.mp3"
        orphan.write_bytes(b"x")

        result = self.run()

        assert "compositions/perdido.mp3" in result and "1 arquivo(s)" in result
        assert orphan.exists()  # somente leitura

    def test_missing_media_root(self, settings, tmp_path):
        settings.MEDIA_ROOT = tmp_path / "nao-existe"
        assert "0 arquivo(s)" in self.run()


class TestServeFile:
    def test_audio_plays_inline_with_safe_headers(self, auth_client, attachment):
        response = auth_client.get(serve(attachment.current_version))

        assert (response.status_code, body(response)) == (200, MP3)
        assert response["Content-Type"] == "audio/mpeg"
        assert response["Accept-Ranges"] == "bytes"
        assert response["X-Content-Type-Options"] == "nosniff"
        assert response["Content-Disposition"].startswith("inline")
        assert "private" in response["Cache-Control"]

    def test_range(self, auth_client, attachment):
        path = serve(attachment.current_version)

        partial = auth_client.get(path, headers={"Range": "bytes=0-2"})
        assert (partial.status_code, body(partial)) == (206, b"ID3")
        assert auth_client.get(path, headers={"Range": "bytes=9999-"}).status_code == 416

    def test_download_uses_the_original_name(self, auth_client, song):
        version = add(song, 'Canção "final".mp3').current_version

        response = auth_client.get(serve(version), {"download": "1"})

        assert response["Content-Disposition"].startswith("attachment")
        assert quote("Canção") in response["Content-Disposition"]

    def test_zip_is_always_downloaded_and_image_opens(self, auth_client, song):
        zipped = add(song, "p.zip", ZIP, "daw_project").current_version
        cover = add(song, "c.png", image_bytes(), "cover").current_version

        assert auth_client.get(serve(zipped))["Content-Disposition"].startswith("attachment")
        assert auth_client.get(serve(cover))["Content-Disposition"].startswith("inline")

    def test_no_access(self, client, attachment, other_user):
        path = serve(attachment.current_version)
        anonymous = client.get(path)
        assert anonymous.status_code == 302 and "/conta/entrar/" in anonymous.url

        client.force_login(other_user)
        assert client.get(path).status_code == 404

    def test_old_version_stays_available(self, auth_client, attachment, user):
        first = attachment.current_version
        services.upload_new_version(attachment, by=user, file=upload("b.wav", wav_bytes(5)))

        assert body(auth_client.get(serve(first))) == MP3

    def test_trashed_attachment_or_composition_is_404(self, auth_client, song, attachment):
        path = serve(attachment.current_version)
        attachment.soft_delete()
        assert auth_client.get(path).status_code == 404
        attachment.restore()
        song.soft_delete()
        assert auth_client.get(path).status_code == 404

    def test_file_missing_on_disk_is_404(self, auth_client, attachment, media_root):
        files_in(media_root)[0].unlink()
        assert auth_client.get(serve(attachment.current_version)).status_code == 404

    def test_there_is_no_public_media_url(self, auth_client, attachment, settings):
        assert not settings.MEDIA_URL.strip("/")
        name = attachment.current_version.file.name
        for prefix in ("/media/", "/midia/", "/"):
            assert auth_client.get(f"{prefix}{name}").status_code == 404


class TestTab:
    def url(self, name, *args):
        return reverse(f"compositions:{name}", args=args)

    def data(self, **extra):
        return {"category": "demo", "title": "Guia", "file": upload(), "note": "", **extra}

    def test_empty(self, auth_client, song):
        page = auth_client.get(self.url("tab", song.pk, "arquivos"))
        assert "Nenhum arquivo ainda." in page.text and 'type="file"' in page.text

    def test_upload_and_player(self, auth_client, song):
        response = auth_client.post(
            self.url("attachment_add", song.pk), self.data(note="crua"), headers=HX
        )

        version = AttachmentVersion.objects.get()
        assert "<html" not in response.text and "Guia" in response.text
        assert f'src="{serve(version)}"' in response.text and "<audio" in response.text
        assert version.note == "crua"

    def test_only_audio_gets_a_player(self, auth_client, song):
        add(song, "a.pdf", PDF, "document")
        page = auth_client.get(self.url("tab", song.pk, "arquivos"))
        assert "<audio" not in page.text and 'target="_blank"' in page.text

    @pytest.mark.parametrize(
        ("changes", "message"),
        [
            ({"file": upload("t.mp3", b"texto puro")}, "não corresponde à extensão"),
            ({"file": upload("v.exe", b"MZ")}, "Tipo de arquivo não aceito"),
            ({"category": "cover"}, "aceita: .png"),
            ({"category": "xx"}, "Faça uma escolha válida"),
        ],
    )
    def test_invalid_upload_shows_the_reason(self, auth_client, song, changes, message):
        if "file" in changes:
            changes["file"].seek(0)
        response = auth_client.post(self.url("attachment_add", song.pk), self.data(**changes))

        assert message in response.text and not Attachment.objects.exists()

    def test_too_large(self, auth_client, song, settings):
        settings.MAX_UPLOAD_BYTES = 10
        response = auth_client.post(self.url("attachment_add", song.pk), self.data())

        assert "o limite é" in response.text and not Attachment.objects.exists()

    def test_new_version_and_history(self, auth_client, song, attachment):
        path = self.url("version_add", song.pk, attachment.pk)

        response = auth_client.post(path, {"file": upload("b.wav", wav_bytes(5)), "note": "v2"})
        assert "Versão 2" in response.text and "v2" in response.text
        assert response.text.count("?download=1") == 3  # atual + duas no histórico

        invalid = auth_client.post(path, {"file": upload("b.pdf", PDF)})
        assert "aceita: .mp3, .wav" in invalid.text
        assert 'class="collapse show"' in invalid.text
        assert attachment.versions.count() == 2

    def test_trash_and_restore_from_the_general_trash(self, auth_client, song, attachment):
        response = auth_client.post(self.url("attachment_trash", song.pk, attachment.pk))
        assert "Nenhum arquivo ainda." in response.text

        assert "Demo (Canção)" in auth_client.get(reverse("core:trash")).text
        restore = reverse("core:trash_restore", args=["compositions.attachment", attachment.pk])
        auth_client.post(restore)
        assert Attachment.objects.filter(pk=attachment.pk).exists()

    def test_files_of_a_trashed_composition_are_not_listed_alone(
        self, auth_client, song, attachment
    ):
        attachment.soft_delete()
        song.soft_delete()

        html = auth_client.get(reverse("core:trash")).text
        assert "Canção" in html and "Demo (Canção)" not in html

    def test_no_access(self, song, attachment, other_user):
        client = Client()
        client.force_login(other_user)

        assert client.get(self.url("tab", song.pk, "arquivos")).status_code == 404
        for name, args in [
            ("attachment_add", [song.pk]),
            ("version_add", [song.pk, attachment.pk]),
            ("attachment_trash", [song.pk, attachment.pk]),
        ]:
            assert client.post(self.url(name, *args), self.data()).status_code == 404
        restore = reverse("core:trash_restore", args=["compositions.attachment", attachment.pk])
        attachment.soft_delete()
        assert client.post(restore).status_code == 404
        assert attachment.versions.count() == 1

    def test_attachment_of_another_composition_is_404(self, auth_client, user, attachment):
        other = CompositionFactory(by=user)
        path = self.url("attachment_trash", other.pk, attachment.pk)
        assert auth_client.post(path).status_code == 404

    def test_viewer_listens_but_cannot_change(self, monkeypatch, auth_client, song, attachment):
        monkeypatch.setattr(permissions, "effective_role", lambda user, obj: Role.VIEWER)

        page = auth_client.get(self.url("tab", song.pk, "arquivos"))
        assert "<audio" in page.text and 'type="file"' not in page.text
        path = self.url("attachment_trash", song.pk, attachment.pk)
        assert auth_client.post(path).status_code == 403


def test_strings(attachment):
    assert str(attachment) == "Demo (Canção)"
    assert str(attachment.current_version) == "Demo v1"
