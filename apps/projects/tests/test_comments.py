"""Comentários: regras de escrita, texto exibido e telas."""

import pytest
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.urls import reverse
from django.utils.safestring import mark_safe

from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import upload, wav_bytes
from apps.core.templatetags.core_tags import user_text
from apps.projects import services
from apps.projects.models import ActivityLog, Comment
from apps.projects.permissions import Role
from apps.projects.services import CollaborationError

from .factories import join


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


@pytest.fixture
def attachment(song, user, media_root):
    return compositions.upload_new_attachment(
        song, by=user, file=upload("a.wav", wav_bytes()), title="Guia", category="demo"
    )


def member(target, role):
    person = UserFactory()
    join(target, person, role)
    return person


def comment_on(song, by, body="Gostei"):
    return services.add_comment("composition", song.pk, by=by, body=body)


def panel(target, kind="composicao"):
    return reverse("projects:comments", args=[kind, target.pk])


class TestAdd:
    @pytest.mark.parametrize("role", [Role.COMMENTER, Role.EDITOR, Role.ADMIN])
    def test_commenter_and_above(self, song, role):
        person = member(song, role)

        comment = comment_on(song, person, "  Gostei\r\nmuito  ")

        assert (comment.author, comment.body, comment.edited_at) == (person, "Gostei\nmuito", None)

    def test_viewer_and_stranger_do_not_comment(self, song, other_user):
        with pytest.raises(PermissionDenied):
            comment_on(song, member(song, Role.VIEWER))
        with pytest.raises(Http404):
            comment_on(song, other_user)
        assert not Comment.objects.exists()

    @pytest.mark.parametrize("body", ["", "  \n\t ", "x" * 2001, "a\0b"])
    def test_invalid_body(self, song, user, body):
        with pytest.raises(CollaborationError):
            comment_on(song, user, body)
        assert not Comment.objects.exists()

    def test_limit_counts_line_breaks_once(self, song, user):
        assert len(comment_on(song, user, "x" * 1998 + "\r\nx").body) == 2000

    def test_task_and_unknown_targets_do_not_exist_yet(self, song, user):
        for target_type in ("task", "nada"):
            with pytest.raises(Http404):
                services.add_comment(target_type, song.pk, by=user, body="Oi")

    def test_target_in_the_trash(self, song, attachment, user):
        compositions.trash_attachment(attachment, by=user)
        with pytest.raises(Http404):
            services.add_comment("attachment", attachment.pk, by=user, body="Oi")

        compositions.restore_attachment(attachment, by=user)
        compositions.trash_composition(song, by=user)
        for target_type, pk in (("attachment", attachment.pk), ("composition", song.pk)):
            with pytest.raises(Http404):
                services.add_comment(target_type, pk, by=user, body="Oi")


class TestEditAndDelete:
    def test_only_the_author_edits(self, song, user, other_user):
        author = member(song, Role.COMMENTER)
        comment = comment_on(song, author)

        for person in (user, member(song, Role.ADMIN), member(song, Role.EDITOR)):
            with pytest.raises(PermissionDenied):
                services.edit_comment(comment, by=person, body="Outro")
        with pytest.raises(Http404):
            services.edit_comment(comment, by=other_user, body="Outro")

        services.edit_comment(comment, by=author, body="Mudei")
        comment.refresh_from_db()
        assert comment.body == "Mudei" and comment.edited_at

    def test_saving_the_same_text_is_not_an_edit(self, song, user):
        comment = comment_on(song, user)
        services.edit_comment(comment, by=user, body=" Gostei ")
        assert comment.edited_at is None

    def test_author_demoted_to_viewer_can_delete_but_not_edit(self, song):
        author = member(song, Role.COMMENTER)
        comment = comment_on(song, author)
        song.memberships.filter(user=author).update(role=Role.VIEWER)

        with pytest.raises(PermissionDenied):
            services.edit_comment(comment, by=author, body="Mudei")
        services.delete_comment(comment, by=author)
        assert not Comment.objects.exists()

    def test_who_deletes_comments_of_others(self, song, user, other_user):
        author = member(song, Role.COMMENTER)
        comment = comment_on(song, author)
        for person in (member(song, Role.EDITOR), member(song, Role.COMMENTER)):
            with pytest.raises(PermissionDenied):
                services.delete_comment(comment, by=person)
        with pytest.raises(Http404):
            services.delete_comment(comment, by=other_user)

        services.delete_comment(comment, by=member(song, Role.ADMIN))
        services.delete_comment(comment_on(song, author), by=user)
        assert not Comment.objects.exists()

    def test_author_who_lost_access(self, song):
        author = member(song, Role.COMMENTER)
        comment = comment_on(song, author)
        song.memberships.filter(user=author).delete()

        with pytest.raises(Http404):
            services.delete_comment(comment, by=author)

    def test_purge_removes_the_comments(self, song, attachment, user):
        kept = comment_on(CompositionFactory(by=user), user)
        comment_on(song, user)
        services.add_comment("attachment", attachment.pk, by=user, body="Oi")

        song.hard_delete()

        assert list(Comment.objects.all()) == [kept]


class TestText:
    def test_html_is_shown_as_text(self):
        html = user_text('<script>alert(1)</script> <b onclick="x()">oi</b>')

        assert "<script" not in html and "<b" not in html
        assert "&lt;script&gt;" in html and "onclick=&quot;" in html

    def test_links_open_in_another_tab(self):
        html = user_text("veja https://exemplo.com/a?b=1&c=2.")

        assert 'href="https://exemplo.com/a?b=1&amp;c=2"' in html
        assert 'rel="nofollow noopener"' in html and 'target="_blank"' in html

    @pytest.mark.parametrize(
        "text",
        [
            "javascript:alert(1)",
            "data:text/html,<script>",
            'https://x.com/"onclick="alert(1)',
            "https://x.com/'onclick='alert(1)",
            "https://x.com/<img/src=x/onerror=alert(1)>",
        ],
    )
    def test_no_way_out_of_the_link(self, text):
        html = user_text(text)

        assert 'href="javascript' not in html and 'href="data' not in html
        # Só sobram as tags que nós geramos: um parágrafo e, talvez, um link.
        assert html.count("<") == 2 + 2 * html.count('<a href="https://x.com/')
        assert 'onclick="' not in html

    def test_safe_mark_is_ignored(self):
        assert "<b>" not in user_text(mark_safe("<b>x</b>"))

    def test_paragraphs(self):
        assert user_text("a\nb\n\nc") == "<p>a<br>b</p>\n\n<p>c</p>"


class TestPages:
    def test_comment_edit_and_delete(self, auth_client, song):
        response = auth_client.post(panel(song), {"body": "<script>alert(1)</script>"})
        assert "&lt;script&gt;" in response.text and "<html" not in response.text
        comment = Comment.objects.get()

        form = auth_client.get(reverse("projects:comment_edit", args=[comment.pk]))
        assert "<textarea" in form.text and "&lt;script&gt;" in form.text

        page = reverse("projects:comment", args=[comment.pk])
        assert "editado" in auth_client.post(page, {"body": "Melhorou"}).text
        assert "Melhorou" in auth_client.get(page).text

        response = auth_client.post(reverse("projects:comment_delete", args=[comment.pk]))
        assert "Nenhum comentário ainda" in response.text and not Comment.objects.exists()

    def test_errors_keep_the_text(self, auth_client, song, user):
        response = auth_client.post(panel(song), {"body": "y" * 2001})
        assert "passa de 2000 caracteres" in response.text and "y" * 2001 in response.text

        comment = comment_on(song, user)
        response = auth_client.post(reverse("projects:comment", args=[comment.pk]), {"body": " "})
        assert "Escreva alguma coisa" in response.text and "<textarea" in response.text

    def test_viewer_reads_without_form(self, client, song, user):
        comment_on(song, user)
        client.force_login(member(song, Role.VIEWER))

        for page in (panel(song), reverse("compositions:tab", args=[song.pk, "comentarios"])):
            html = client.get(page).text
            assert "Gostei" in html and "comment-body-" not in html
            assert "hx-confirm" not in html
        assert client.post(panel(song), {"body": "Oi"}).status_code == 403

    @pytest.mark.parametrize(("role", "delete_buttons"), [(Role.EDITOR, 0), (Role.ADMIN, 1)])
    def test_buttons_follow_the_role(self, client, song, user, role, delete_buttons):
        comment = comment_on(song, user)
        client.force_login(member(song, role))

        html = client.get(panel(song)).text

        assert html.count("hx-confirm") == delete_buttons
        assert reverse("projects:comment_edit", args=[comment.pk]) not in html

    def test_another_member_gets_403_on_edit(self, client, song, user):
        comment = comment_on(song, user)
        client.force_login(member(song, Role.ADMIN))

        edit = reverse("projects:comment_edit", args=[comment.pk])
        save = reverse("projects:comment", args=[comment.pk])
        assert client.get(edit).status_code == 403
        assert client.post(save, {"body": "x"}).status_code == 403

    @pytest.mark.parametrize("kind", ["tarefa", "nada"])
    def test_unknown_kinds(self, auth_client, song, kind):
        assert auth_client.get(panel(song, kind)).status_code == 404

    def test_attachment_panel_and_counter(self, auth_client, song, attachment):
        response = auth_client.post(panel(attachment, "arquivo"), {"body": "Subir a voz"})
        assert f'id="comment-count-{attachment.pk}" hx-swap-oob="true">1<' in response.text

        files = auth_client.get(reverse("compositions:tab", args=[song.pk, "arquivos"]))
        assert f'id="comment-count-{attachment.pk}">1<' in files.text
        # A conversa do arquivo não se mistura com a da composição.
        assert "Subir a voz" not in auth_client.get(panel(song)).text

    def test_long_conversation(self, auth_client, song, user, django_assert_max_num_queries):
        for number in range(23):
            comment_on(song, user, f"comentário {number:02}")

        with django_assert_max_num_queries(9):
            html = auth_client.get(panel(song)).text
        assert "comentário 02" not in html and "comentário 03" in html
        assert "Ver 3 comentários anteriores" in html
        html = auth_client.get(panel(song), {"todos": "1"}).text
        assert html.index("comentário 00") < html.index("comentário 22")
        assert "anteriores" not in html


def test_comment_is_logged_without_its_text(song, attachment, user):
    ActivityLog.objects.all().delete()
    comment = comment_on(song, user, "segredo")
    services.add_comment("attachment", attachment.pk, by=user, body="segredo")

    second, first = ActivityLog.objects.all()
    assert (first.verb, first.composition) == ("commented", song)
    assert (first.summary, first.data) == ("Ana Souza comentou", {"comment": comment.pk})
    assert second.summary == "Ana Souza comentou em “Guia”"
