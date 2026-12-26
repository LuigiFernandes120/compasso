"""Cada evento avisa as pessoas certas, e só elas (tabela da fase 17)."""

from datetime import date

import pytest
from django.db import transaction

from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import upload, wav_bytes
from apps.notifications import events
from apps.notifications.models import Notification
from apps.profiles import services as profiles
from apps.projects import services as projects
from apps.projects.models import Membership
from apps.projects.permissions import Role
from apps.projects.tests.factories import ProjectFactory, join
from apps.releases.tests.factories import ReleaseFactory, join_artist
from apps.rights import services as rights
from apps.rights.tests.factories import draft, person, revenue
from apps.workflow import services as workflow

pytestmark = pytest.mark.django_db


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


@pytest.fixture
def team(song):
    """Uma pessoa por papel; a editora entra pelo projeto."""
    team = {role: UserFactory(full_name=f"Pessoa {role}") for role in Role if role != Role.OWNER}
    project = ProjectFactory()
    song.project = project
    song.save()
    for role, person_ in team.items():
        join(project if role == Role.EDITOR else song, person_, role)
    team["project_owner"] = Membership.objects.get(project=project, role=Role.OWNER).user
    # Está no projeto na lixeira ou fora de tudo: nunca é avisada.
    UserFactory()
    return team


@pytest.fixture
def sent(django_capture_on_commit_callbacks):
    """`sent(função, ...)` executa e devolve as notificações criadas, por destinatário."""

    def sent(action, *args, **kwargs):
        Notification.objects.all().delete()
        with django_capture_on_commit_callbacks(execute=True):
            action(*args, **kwargs)
        return {item.recipient: item for item in Notification.objects.all()}

    return sent


def tab(song, slug):
    return f"/composicoes/{song.pk}/aba/{slug}/"


class TestTasks:
    def test_assigned(self, sent, song, user, team):
        commenter = team[Role.COMMENTER]
        found = sent(workflow.create_task, song, by=user, title="Voz", assignee=commenter)
        assert set(found) == {commenter}
        notice, task = found[commenter], song.tasks.get()
        assert notice.title == "Ana Souza atribuiu a você a tarefa “Voz”"
        assert (notice.kind, notice.body) == ("task_assigned", "Maré")
        assert notice.url == tab(song, "tarefas") + f"?tarefa={task.pk}"

        assert set(sent(workflow.assign_task, task, team[Role.EDITOR], by=user)) == {
            team[Role.EDITOR]
        }
        assert not sent(workflow.assign_task, task, user, by=user)  # atribuiu a si
        assert not sent(workflow.assign_task, task, None, by=user)

    def test_completed(self, sent, song, user, team):
        editor, commenter = team[Role.EDITOR], team[Role.COMMENTER]
        task = workflow.create_task(song, by=editor, title="Voz", assignee=commenter)
        managers = {user, team[Role.ADMIN], team["project_owner"]}
        assert not sent(workflow.set_task_status, task, "doing", by=commenter)
        found = sent(workflow.set_task_status, task, "done", by=commenter)
        assert set(found) == managers | {editor}
        assert found[user].title == "Pessoa commenter concluiu a tarefa “Voz”"
        workflow.set_task_status(task, "todo", by=user)
        # Quem criou perdeu o acesso; quem conclui não avisa a si.
        Membership.objects.filter(user=editor).delete()
        assert set(sent(workflow.set_task_status, task, "done", by=user)) == managers - {user}

    def test_stage(self, sent, song, user, team):
        found = sent(workflow.change_stage, song, "mixing", user)
        assert set(found) == {team[Role.ADMIN], team[Role.EDITOR], team["project_owner"]}
        notice = found[team[Role.EDITOR]]
        assert notice.title == "Ana Souza mudou a etapa de “Maré”"
        assert (notice.body, notice.url) == ("Ideia inicial → Mixagem", tab(song, "fluxo"))


class TestCollaboration:
    def test_comment(self, sent, song, user, team):
        author = team[Role.COMMENTER]
        found = sent(projects.add_comment, "composition", song.pk, by=author, body="Segredo")
        assert set(found) == {user, team[Role.ADMIN], team[Role.EDITOR], team["project_owner"]}
        assert found[user].title == "Pessoa commenter comentou em “Maré”"
        assert (found[user].body, found[user].url) == ("", tab(song, "comentarios"))

    def test_comment_on_task_and_file(self, sent, song, user, team, media_root):
        task = workflow.create_task(song, by=user, title="100% voz")
        notice = sent(projects.add_comment, "task", task.pk, by=user, body="x")[team[Role.EDITOR]]
        assert (notice.body, notice.url) == ("Na tarefa “100% voz”", task.get_absolute_url())
        attachment = compositions.upload_new_attachment(
            song, by=user, category="demo", title="Guia", file=upload("a.wav", wav_bytes())
        )
        notice = sent(projects.add_comment, "attachment", attachment.pk, by=user, body="x")
        assert notice[team[Role.EDITOR]].body == "No arquivo “Guia”"
        assert notice[team[Role.EDITOR]].url == tab(song, "arquivos")

    def test_invitation_reveals_neither_the_link_nor_the_title(self, sent, song, user, other_user):
        """O cadastro não confirma o e-mail: a prova é o link recebido nele (DA-051)."""
        email = other_user.email.upper()
        notice = sent(projects.invite, song, email=email, role=Role.EDITOR, by=user)[other_user]
        invitation = song.invitations.get()
        assert notice.title == "Ana Souza convidou você para uma composição"
        text = f"{notice.title} {notice.body} {notice.url}"
        assert notice.url == "" and "Maré" not in text and str(invitation.token) not in text

        project = ProjectFactory(by=user)
        found = sent(projects.invite, project, email=other_user.email, role=Role.VIEWER, by=user)
        assert found[other_user].title.endswith("para um projeto")

    def test_invitation_without_account(self, sent, song, user):
        invite = {"email": "nova@exemplo.com", "role": Role.EDITOR, "by": user}
        assert not sent(projects.invite, song, **invite)


class TestManagers:
    def test_request_and_answer(self, sent, user, other_user):
        artist = ReleaseFactory(by=user).artist_profile
        join_artist(artist, UserFactory())  # membro comum não é avisado
        found = sent(profiles.invite_manager, artist, email=other_user.email, by=user)
        assert set(found) == {other_user} and found[other_user].url == "/vinculos/"
        link = artist.manager_links.get()
        found = sent(profiles.decline_link, link, by=other_user)
        assert set(found) == {user} and "Bruno Lima recusou" in found[user].title
        profiles.invite_manager(artist, email=other_user.email, by=user)
        link = artist.manager_links.get(status="pending")
        found = sent(profiles.accept_link, link, by=other_user)
        assert set(found) == {user} and "Bruno Lima aceitou" in found[user].title


class TestRights:
    @pytest.fixture
    def split(self, song, user, other_user):
        bruno = person(user, "Bruno", other_user)
        return draft(
            song,
            user,
            (person(user, "Ana", user), "lyricist", "50"),
            (bruno, "melodist", "20"),
            (bruno, "arranger", "20"),
            (person(user, "Rui"), "other", "10"),
        )

    def test_request_and_answers(self, sent, song, split, user, other_user):
        found = sent(rights.submit_split, split, user)
        assert set(found) == {other_user}  # uma vez, com dois papéis; sem conta, ninguém
        assert "pede seu aceite" in found[other_user].title
        assert found[other_user].url == "/direitos/"

        first, second = split.shares.filter(participant__user=other_user)
        found = sent(rights.respond_share, first, other_user, True)
        assert set(found) == {user} and "Bruno Lima aceitou" in found[user].title
        assert found[user].url == tab(song, "direitos")
        found = sent(rights.respond_share, second, other_user, False)
        assert "Bruno Lima recusou" in found[user].title

    def test_author_without_access(self, sent, song, split, user, other_user):
        rights.submit_split(split, user)
        Membership.objects.filter(user=user).update(user=UserFactory())
        share = split.shares.filter(participant__user=other_user).first()
        assert not sent(rights.respond_share, share, other_user, True)

    def test_payment(self, sent, song, split, user, other_user):
        rights.submit_split(split, user)
        for share in split.shares.exclude(participant__user=None):
            rights.respond_share(share, share.participant.user, True)
        entry = revenue(song, user, gross="100")

        def pay(name):
            part = entry.distributions.get(participant__name=name)
            return sent(rights.mark_paid, part, date(2026, 4, 1), user=user)

        found = pay("Bruno")
        assert set(found) == {other_user}
        assert found[other_user].title == "Pagamento de “Maré” registrado"
        assert found[other_user].body.replace("\xa0", " ") == "R$ 40,00"
        assert found[other_user].url == "/recebimentos/"
        assert not pay("Rui") and not pay("Ana")  # sem conta; quem marcou


class TestAfterCommit:
    def test_nothing_is_sent_when_the_action_is_undone(self, sent, song, user, other_user):
        join(song, other_user, Role.EDITOR)

        def undone():
            with pytest.raises(RuntimeError), transaction.atomic():
                workflow.change_stage(song, "mixing", user)
                raise RuntimeError

        assert not sent(undone)

    def test_waits_for_the_commit(self, song, user, other_user):
        join(song, other_user, Role.EDITOR)
        workflow.change_stage(song, "mixing", user)
        assert not Notification.objects.exists()

    def test_failure_does_not_reach_the_caller(self, sent, song, user, monkeypatch, caplog):
        def broken(*args):
            raise RuntimeError("quebrou")

        monkeypatch.setattr(events, "members_who_can", broken)
        assert not sent(workflow.change_stage, song, "mixing", user)
        song.refresh_from_db()
        assert song.current_stage == "mixing" and "Falha no aviso stage_changed" in caplog.text
