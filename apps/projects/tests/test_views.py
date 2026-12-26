import gc
import re

import pytest
from django.core import mail
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import image_bytes, upload
from apps.core.search import global_search
from apps.profiles import services as profile_services
from apps.projects import services
from apps.projects.models import Invitation, Project
from apps.projects.permissions import Role, effective_role

from .factories import ProjectFactory, join

pytestmark = pytest.mark.django_db


def url(name, *args):
    return reverse(f"projects:{name}", args=args)


def sharing_tab(song):
    return reverse("compositions:tab", args=[song.pk, "compartilhamento"])


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


@pytest.fixture
def project(user):
    return ProjectFactory(by=user, name="Álbum Azul")


class TestProjects:
    def test_create_edit_and_cover(
        self, auth_client, user, media_root, django_capture_on_commit_callbacks
    ):
        cover = upload("capa.png", image_bytes())
        auth_client.post(url("create"), {"name": "EP", "description": "", "cover": cover})
        project = Project.objects.get()
        first = project.cover.name
        assert effective_role(user, project) == Role.OWNER and first
        assert auth_client.get(project.cover_url).status_code == 200
        # Fecha o arquivo da resposta: no Windows, um arquivo aberto não pode ser apagado.
        gc.collect()

        page = url("edit", project.pk)
        assert auth_client.get(page).status_code == 200
        auth_client.post(page, {"name": "EP 2", "description": "x"})
        project.refresh_from_db()
        assert (project.name, project.cover.name) == ("EP 2", first)

        # A capa antiga só sai do disco depois do commit.
        with django_capture_on_commit_callbacks(execute=True):
            auth_client.post(page, {"name": "EP 2", "cover": upload("nova.png", image_bytes())})
        project.refresh_from_db()
        assert project.cover.name != first
        assert not (media_root / first).exists()

        with django_capture_on_commit_callbacks(execute=True):
            auth_client.post(page, {"name": "EP 2", "cover-clear": "on"})
        project.refresh_from_db()
        assert not project.cover and not [p for p in media_root.rglob("*") if p.is_file()]

    def test_cover_only_for_members(self, client, other_user, user, media_root):
        project = services.create_project(
            by=user, name="X", cover=upload("capa.png", image_bytes())
        )
        client.force_login(other_user)
        assert client.get(project.cover_url).status_code == 404
        join(project, other_user, Role.VIEWER)
        assert client.get(project.cover_url).status_code == 200

    def test_purge_deletes_the_cover(self, user, media_root, django_capture_on_commit_callbacks):
        project = services.create_project(
            by=user, name="X", cover=upload("capa.png", image_bytes())
        )
        with django_capture_on_commit_callbacks(execute=True):
            project.hard_delete()
        assert not [path for path in media_root.rglob("*") if path.is_file()]

    def test_list_and_search(self, auth_client, project, other_user):
        ProjectFactory(by=other_user, name="Álbum Alheio")

        assert "Álbum Azul" in auth_client.get(url("list"), {"q": "album"}).text
        assert "Alheio" not in auth_client.get(url("list")).text
        assert "Nenhum projeto encontrado" in auth_client.get(url("list"), {"q": "zz"}).text

    def test_global_search(self, user, project, other_user):
        [group] = global_search(user, "album")
        assert [result.title for result in group["results"]] == ["Álbum Azul"]
        assert global_search(other_user, "album") == []

    def test_list_queries_do_not_grow(self, auth_client, user, django_assert_max_num_queries):
        for _ in range(8):
            services.add_composition(ProjectFactory(by=user), CompositionFactory(by=user), by=user)
        with django_assert_max_num_queries(8):
            auth_client.get(url("list"))

    def test_add_and_remove_composition(self, auth_client, project, song):
        response = auth_client.post(
            url("composition_add", project.pk), {"composition": song.pk}, follow=True
        )
        assert "entrou no projeto" in response.text and "Maré" in response.text
        response = auth_client.post(
            url("composition_add", project.pk), {"composition": song.pk}, follow=True
        )
        assert "Escolha uma composição sua" in response.text

        response = auth_client.post(url("composition_remove", song.pk), follow=True)
        assert "saiu do projeto" in response.text
        assert response.redirect_chain[-1][0] == project.get_absolute_url()

    def test_removing_without_seeing_the_project(self, client, user, other_user, song):
        theirs = ProjectFactory(by=other_user, name="Secreto")
        member = join(theirs, user, Role.EDITOR)
        services.add_composition(theirs, song, by=user)
        member.delete()
        client.force_login(user)

        # A pessoa pode tirar a música, mas não vê mais o nome do projeto.
        page = client.get(sharing_tab(song)).text
        assert "Secreto" not in page and "Tirar do projeto" in page
        response = client.post(url("composition_remove", song.pk))
        assert response.url == song.get_absolute_url()

    def test_trash_and_restore(self, auth_client, client, user, project, song, other_user):
        services.add_composition(project, song, by=user)
        join(project, other_user, Role.ADMIN)
        auth_client.post(url("trash", project.pk))

        assert auth_client.get(project.get_absolute_url()).status_code == 404
        assert auth_client.get(song.get_absolute_url()).status_code == 200
        assert "Álbum Azul" in auth_client.get(reverse("core:trash")).text
        restore = reverse("core:trash_restore", args=["projects.project", project.pk])
        auth_client.post(restore)
        assert auth_client.get(project.get_absolute_url()).status_code == 200

        services.trash_project(project, by=user)
        client.force_login(other_user)
        assert "Álbum Azul" not in client.get(reverse("core:trash")).text
        assert client.post(restore).status_code == 404


class TestTrashFollowsTheRole:
    def test_after_a_transfer(self, client, user, other_user, song):
        join(song, other_user, Role.EDITOR)
        services.transfer_ownership(song, to=other_user, by=user)
        song.soft_delete()

        client.force_login(user)  # quem criou, mas já não é proprietário
        assert "Maré" not in client.get(reverse("core:trash")).text
        client.force_login(other_user)
        assert "Maré" in client.get(reverse("core:trash")).text


class TestSharing:
    def test_role_and_origin(self, client, user, other_user, song, project):
        services.add_composition(project, song, by=user)
        join(project, other_user, Role.EDITOR)
        client.force_login(other_user)

        page = client.get(sharing_tab(song))

        assert "Seu papel: Editor(a)" in page.text
        assert "herdado do projeto Álbum Azul" in page.text
        # O editor não gerencia membros: sem formulários nem e-mails das outras pessoas.
        assert "Convidar por e-mail" not in page.text
        assert f'<div class="small text-body-secondary">{user.email}' not in page.text

    def test_inherited_role_cannot_be_removed_in_the_composition(
        self, auth_client, user, other_user, song, project
    ):
        services.add_composition(project, song, by=user)
        member = join(project, other_user, Role.EDITOR)

        remove = url("member_remove", "composicao", song.pk, member.pk)

        assert remove not in auth_client.get(sharing_tab(song)).text
        assert auth_client.post(remove).status_code == 404
        song.refresh_from_db()
        assert effective_role(other_user, song) == Role.EDITOR

    def test_change_and_remove_member(self, auth_client, other_user, song):
        member = join(song, other_user, Role.VIEWER)
        page = url("member_role", "composicao", song.pk, member.pk)

        assert "Papel atualizado" in auth_client.post(page, {"role": "editor"}, follow=True).text
        assert effective_role(other_user, song) == Role.EDITOR
        assert "Papel inválido" in auth_client.post(page, {"role": "rei"}, follow=True).text
        response = auth_client.post(page, {"role": "owner"}, follow=True)
        assert "transferência" in response.text
        auth_client.post(url("member_remove", "composicao", song.pk, member.pk))
        assert effective_role(other_user, song) is None

    def test_admin_gets_403_when_promoting(self, client, other_user, song):
        join(song, other_user, Role.ADMIN)
        member = join(song, UserFactory(), Role.VIEWER)
        client.force_login(other_user)

        page = url("member_role", "composicao", song.pk, member.pk)

        assert client.post(page, {"role": "admin"}).status_code == 403

    @pytest.mark.parametrize("kind", ["composicao", "projeto"])
    def test_leave(self, client, user, other_user, song, project, kind):
        target = song if kind == "composicao" else project
        join(target, other_user, Role.VIEWER)
        client.force_login(other_user)

        response = client.post(url("leave", kind, target.pk), follow=True)

        assert response.status_code == 200 and "Você saiu" in response.text
        assert client.post(url("leave", kind, target.pk)).status_code == 404
        client.force_login(user)
        response = client.post(url("leave", kind, target.pk), follow=True)
        assert "proprietário não pode sair" in response.text

    def test_transfer(self, auth_client, user, other_user, song):
        member = join(song, other_user, Role.VIEWER)
        page = url("transfer", "composicao", song.pk)

        for wrong in ("", "abc", "999999", "9" * 40):
            assert auth_client.post(page, {"member": wrong}).status_code == 404
        auth_client.post(page, {"member": member.pk})

        assert effective_role(other_user, song) == Role.OWNER
        assert effective_role(user, song) == Role.ADMIN

    def test_unknown_kind(self, auth_client, song):
        assert auth_client.post(url("leave", "outro", song.pk)).status_code == 404

    def test_shared_with_me_filter(self, client, user, other_user, song):
        mine = CompositionFactory(by=other_user, title="Só minha")
        join(song, other_user, Role.VIEWER)
        client.force_login(other_user)

        both = client.get(reverse("compositions:list"))
        shared = client.get(reverse("compositions:list"), {"shared": "on"})

        assert set(both.context["page_obj"]) == {song, mine}
        assert list(shared.context["page_obj"]) == [song]


class TestInvite:
    def test_sends_text_and_html(self, auth_client, song):
        page = url("invite", "composicao", song.pk)
        response = auth_client.post(page, {"email": "Bia@x.com", "role": "editor"}, follow=True)

        invitation = Invitation.objects.get()
        [message] = mail.outbox
        link = f"http://testserver{invitation.get_absolute_url()}"
        assert message.to == ["bia@x.com"] and "Maré" in message.subject
        assert link in message.body and link in message.alternatives[0][0]
        assert "bia@x.com" in response.text
        # O link é pessoal: quem convida não o vê.
        assert str(invitation.token) not in response.text

    def test_line_break_in_the_title(self, auth_client, song):
        type(song).objects.filter(pk=song.pk).update(title="Maré\nBcc: x@x.com")
        auth_client.post(
            url("invite", "composicao", song.pk), {"email": "b@x.com", "role": "viewer"}
        )
        assert "\n" not in mail.outbox[0].subject

    @pytest.mark.parametrize(
        "data", [{"email": "x", "role": "viewer"}, {"email": "a@x.com", "role": "owner"}]
    )
    def test_invalid(self, auth_client, song, data):
        page = url("invite", "composicao", song.pk)
        assert "e-mail válido" in auth_client.post(page, data, follow=True).text
        assert not mail.outbox

    def test_resend_and_cancel(self, auth_client, user, project):
        invitation = services.invite(project, email="b@x.com", role=Role.VIEWER, by=user)
        args = ("projeto", project.pk, invitation.pk)

        auth_client.post(url("invitation_resend", *args))
        assert len(mail.outbox) == 1
        auth_client.post(url("invitation_cancel", *args))
        response = auth_client.post(url("invitation_resend", *args), follow=True)
        assert "não vale mais" in response.text and len(mail.outbox) == 1


class TestInvitationPages:
    @pytest.fixture
    def invitation(self, user, song):
        return services.invite(song, email="nova@exemplo.com", role=Role.EDITOR, by=user)

    def test_person_without_account(self, client, song, invitation):
        """Do link ao papel combinado, passando pelo cadastro e pelo primeiro acesso."""
        page = client.get(invitation.get_absolute_url())
        signup = re.search(r'href="(/conta/cadastro/\?convite=[^"]+)"', page.text)[1]
        form = client.get(signup)
        assert 'value="nova@exemplo.com"' in form.text and "disabled" in form.text

        data = {
            # O campo é fixo: um e-mail trocado no navegador é ignorado.
            "email": "outro@exemplo.com",
            "full_name": "Nova Pessoa",
            "password1": "Violeta-9182x",
            "password2": "Violeta-9182x",
            "accept_terms": "on",
        }
        response = client.post(signup, data)
        assert response.url == invitation.get_absolute_url()
        person = User.objects.get(full_name="Nova Pessoa")
        assert person.email == "nova@exemplo.com"

        assert "Aceitar convite" in client.get(response.url).text
        client.post(url("invitation_accept", invitation.token))
        assert effective_role(person, song) == Role.EDITOR

        # O assistente vem antes, e no fim leva à composição compartilhada.
        client.post(reverse("onboarding:functions"), {"functions": ["artist"]})
        finish = client.post(reverse("onboarding:finish"))
        assert finish.url == song.get_absolute_url()
        assert "Seu papel: Editor(a)" in client.get(finish.url).text

    def test_other_account(self, auth_client, invitation, user, song):
        page = auth_client.get(invitation.get_absolute_url())
        assert "Sair desta conta" in page.text and "Aceitar convite" not in page.text
        response = auth_client.post(url("invitation_accept", invitation.token), follow=True)
        assert "outro e-mail" in response.text

    def test_accept_requires_login_and_post(self, client, invitation):
        accept = url("invitation_accept", invitation.token)
        assert reverse("accounts:login") in client.post(accept).url
        assert client.get(accept).status_code == 405

    def test_decline(self, client, invitation):
        client.force_login(UserFactory(email="nova@exemplo.com"))
        decline = url("invitation_decline", invitation.token)
        assert "foi recusado" in client.post(decline, follow=True).text
        assert "não vale mais" in client.post(decline, follow=True).text

    @pytest.mark.parametrize("status", ["accepted", "declined", "expired", "cancelled"])
    def test_closed_invitation(self, client, invitation, status):
        Invitation.objects.filter(pk=invitation.pk).update(status=status)

        assert "Criar conta" not in client.get(invitation.get_absolute_url()).text
        # E o cadastro com o token vencido é um cadastro comum.
        signup = client.get(reverse("accounts:signup"), {"convite": invitation.token})
        assert "nova@exemplo.com" not in signup.text

    def test_trashed_target_and_bad_tokens(self, client, invitation, song):
        song.soft_delete()
        assert "não está mais disponível" in client.get(invitation.get_absolute_url()).text
        unknown = url("invitation", "00000000-0000-4000-8000-000000000000")
        assert client.get(unknown).status_code == 404
        assert client.get(reverse("accounts:signup"), {"convite": "xyz"}).status_code == 200


class TestManagedArea:
    def test_only_with_the_flag(self, client, user, other_user, song):
        artist = profile_services.create_artist_profile(owner=user, stage_name="Lia")
        song.artist_profiles.add(artist)
        link = profile_services.invite_manager(artist, email=other_user.email, by=user)
        page = url("managed_artist", artist.pk)
        client.force_login(other_user)
        assert "não gerencia nenhum artista" in client.get(url("managed")).text

        profile_services.accept_link(link, by=other_user)
        assert "não liberadas" in client.get(url("managed")).text
        assert client.get(page).status_code == 404
        assert client.get(song.get_absolute_url()).status_code == 404

        link.refresh_from_db()
        profile_services.update_link_flags(link, by=user, can_view_compositions=True)
        assert "Ver composições" in client.get(url("managed")).text
        assert "Maré" in client.get(page).text
        detail = client.get(song.get_absolute_url())
        assert "Seu papel: Leitor(a)" in detail.text
        assert client.post(reverse("compositions:trash", args=[song.pk])).status_code == 403


def test_admin_never_shows_the_token(client, user, song):
    invitation = services.invite(song, email="b@x.com", role=Role.VIEWER, by=user)
    client.force_login(UserFactory(is_staff=True, is_superuser=True))

    for model, pk in (("invitation", invitation.pk), ("membership", song.memberships.get().pk)):
        page = client.get(reverse(f"admin:projects_{model}_change", args=[pk]))
        assert page.status_code == 200 and str(invitation.token) not in page.text
    assert client.get(reverse("admin:projects_project_changelist")).status_code == 200
