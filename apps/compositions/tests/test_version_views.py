import pytest
from django.urls import reverse

from apps.compositions import services
from apps.projects import permissions
from apps.projects.permissions import Role

from .factories import CompositionFactory
from .test_versions import add_file, save, song  # noqa: F401 (song é uma fixture)

pytestmark = pytest.mark.django_db


def url(name, *args):
    return reverse(f"compositions:{name}", args=args)


@pytest.fixture
def changed(song, user):  # noqa: F811
    """v1 salva e, depois, BPM e letra alterados sem salvar."""
    save(song, user)
    services.update_composition(song, bpm=100, by=user)
    services.set_lyrics(song, [{"kind": "verse", "text": "o mar verde"}], by=user)
    return song


@pytest.fixture
def as_viewer(monkeypatch):
    monkeypatch.setattr(permissions, "effective_role", lambda user, obj: Role.VIEWER)


class TestTab:
    def test_empty(self, auth_client, user):
        composition = CompositionFactory(by=user)

        response = auth_client.get(url("tab", composition.pk, "versoes"))

        assert "Nenhuma versão salva" in response.text
        assert url("version_compare", composition.pk) not in response.text

    def test_create_and_list_with_summary(self, auth_client, changed):
        response = auth_client.post(
            url("version_create", changed.pk), {"note": "segunda"}, follow=True
        )

        assert "Versão 2 salva" in response.text
        assert "Primeira versão" in response.text and "BPM, letra" in response.text

    def test_summary_across_pages(self, auth_client, user):
        composition = CompositionFactory(by=user)
        for bpm in range(60, 82):
            services.update_composition(composition, bpm=bpm, by=user)
            save(composition, user)
        tab = url("tab", composition.pk, "versoes")

        first = auth_client.get(tab).context["page_obj"]
        second = auth_client.get(tab + "?page=2").context["page_obj"]

        assert [version.changes for version in first] == [["BPM"]] * 20
        assert [version.changes for version in second] == [["BPM"], None]

    @pytest.mark.parametrize(("note", "message"), [("x", "pelo menos 3"), ("x" * 256, "longa")])
    def test_invalid_note(self, auth_client, changed, note, message):
        response = auth_client.post(url("version_create", changed.pk), {"note": note}, follow=True)

        assert message in response.text
        assert changed.versions.count() == 1

    def test_unchanged_is_refused(self, auth_client, changed, user):
        save(changed, user)

        response = auth_client.post(
            url("version_create", changed.pk), {"note": "de novo"}, follow=True
        )

        assert "Nada mudou desde a versão 2" in response.text


class TestDetail:
    def test_shows_the_saved_content(self, auth_client, changed):
        text = auth_client.get(url("version_detail", changed.pk, 1)).text

        assert "o mar azul" in text and "o mar verde" not in text

    def test_links_files_that_still_exist(self, auth_client, changed, user, media_root):
        guide = add_file(changed, user)
        save(changed, user)
        page = url("version_detail", changed.pk, 2)
        link = reverse("files:serve", args=[guide.current_version.pk])

        assert link in auth_client.get(page).text
        services.trash_attachment(guide, by=user)
        text = auth_client.get(page).text
        assert link not in text and "excluído" in text


class TestCompare:
    def test_shows_exactly_what_changed(self, auth_client, changed, user):
        save(changed, user, "segunda")

        response = auth_client.get(url("version_compare", changed.pk) + "?a=1&b=2")

        comparison = response.context["comparison"]
        assert [str(row["label"]) for row in comparison["metadata"]] == ["BPM"]
        assert '<del class="cp-diff-word">azul</del>' in response.text
        assert '<ins class="cp-diff-word">verde</ins>' in response.text

    def test_defaults_to_latest_and_current(self, auth_client, changed):
        context = auth_client.get(url("version_compare", changed.pk)).context

        assert (context["before"], context["after"]) == ("1", "atual")
        assert context["comparison"]["metadata"][0]["after"] == "100"

    def test_escapes_html(self, auth_client, user, changed):
        services.set_lyrics(
            changed, [{"kind": "verse", "text": "<script>alert(1)</script>"}], by=user
        )
        services.update_composition(changed, title="<script>alert(2)</script>", by=user)

        text = auth_client.get(url("version_compare", changed.pk)).text

        assert "<script>alert" not in text and "&lt;" in text

    @pytest.mark.parametrize("query", ["a=99", "a=abc", "b=-1", "a=²", "a=" + "9" * 5000])
    def test_unknown_version(self, auth_client, changed, query):
        response = auth_client.get(url("version_compare", changed.pk) + "?" + query)

        assert response.status_code == 404

    def test_without_versions(self, auth_client, user):
        composition = CompositionFactory(by=user)

        response = auth_client.get(url("version_compare", composition.pk), follow=True)

        assert "Salve uma versão para poder comparar" in response.text


class TestRestore:
    def test_restore(self, auth_client, changed):
        page = url("version_restore", changed.pk, 1)

        response = auth_client.post(page, follow=True)

        changed.refresh_from_db()
        assert changed.bpm == 90
        assert "salvo como versão 3" in response.text
        assert "já está igual" in auth_client.post(page, follow=True).text

    def test_warns_about_what_is_gone(self, auth_client, changed, user, media_root):
        guide = add_file(changed, user)
        save(changed, user)
        guide.hard_delete()
        services.update_composition(changed, bpm=120, by=user)

        response = auth_client.post(url("version_restore", changed.pk, 2), follow=True)

        assert "Não foi possível recuperar" in response.text and "Guia" in response.text


class TestPermissions:
    def test_viewer_sees_and_compares(self, auth_client, changed, as_viewer):
        tab = auth_client.get(url("tab", changed.pk, "versoes"))
        detail = auth_client.get(url("version_detail", changed.pk, 1))
        compare = auth_client.get(url("version_compare", changed.pk))

        assert tab.status_code == detail.status_code == compare.status_code == 200
        assert "new-version-modal" not in tab.text
        assert "restore-version" not in detail.text

    def test_viewer_cannot_create_or_restore(self, auth_client, changed, as_viewer):
        create = auth_client.post(url("version_create", changed.pk), {"note": "nota"})
        restore = auth_client.post(url("version_restore", changed.pk, 1))

        assert create.status_code == restore.status_code == 403
        assert changed.versions.count() == 1

    def test_stranger_gets_404(self, client, other_user, changed):
        client.force_login(other_user)

        assert client.get(url("version_detail", changed.pk, 1)).status_code == 404
        assert client.get(url("version_compare", changed.pk)).status_code == 404
        assert client.post(url("version_create", changed.pk), {"note": "nota"}).status_code == 404
        assert client.post(url("version_restore", changed.pk, 1)).status_code == 404

    def test_version_of_another_composition(self, auth_client, changed, user):
        other = CompositionFactory(by=user)

        assert auth_client.get(url("version_detail", other.pk, 1)).status_code == 404
        assert auth_client.post(url("version_restore", other.pk, 1)).status_code == 404
