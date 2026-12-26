"""Excluir a conta: pendências, o que some, o que fica e em nome de quem."""

from datetime import timedelta

import pytest
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.accounts import deletion, services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.models import Composition
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import image_bytes
from apps.finance.models import Expense
from apps.finance.tests.factories import spend
from apps.notifications.models import Notification
from apps.profiles.models import ArtistMember, ArtistProfile, ManagerLink, Participant
from apps.profiles.services import create_artist_profile
from apps.projects import services as projects
from apps.projects.models import ActivityLog, Comment, Invitation, Membership, Project
from apps.projects.permissions import Role, effective_role
from apps.projects.tests.factories import ProjectFactory, join
from apps.releases.tests.factories import join_artist, manage
from apps.rights import services as rights
from apps.rights.models import RevenueDistribution, RightsSplit
from apps.rights.tests.factories import draft, person, revenue
from apps.streaming.models import ImportBatch
from apps.workflow.models import Task
from apps.workflow.services import create_task, set_task_status

pytestmark = pytest.mark.django_db

URL = "/conta/excluir/"
CONFIRM = {"password": "senha-forte-123", "confirm": "excluir"}
REMOVED = "Usuário removido"


def deleted(user) -> User:
    services.delete_account(user)
    return User.objects.get(pk=user.pk)


# --- Pendências ----------------------------------------------------------------------------


def shared_composition(user, other):
    song = CompositionFactory(by=user, title="Dividida")
    join(song, other, Role.EDITOR)
    return song


def shared_project(user, other):
    project = ProjectFactory(by=user, name="Dividido")
    join(project, other, Role.VIEWER)
    return project


def shared_artist(user, other):
    artist = create_artist_profile(owner=user, stage_name="Dividida")
    join_artist(artist, other)
    return artist


def song_in_shared_project(user, other):
    """Bruno não tem papel direto na música, só no projeto de outra pessoa que a contém."""
    third = UserFactory()
    project = ProjectFactory(by=third)
    join(project, user, Role.ADMIN)
    join(project, other, Role.EDITOR)
    song = CompositionFactory(by=user, title="Dividida pelo projeto")
    projects.add_composition(project, song, by=user)
    return song


SHARED = {
    "composition": shared_composition,
    "project": shared_project,
    "artist": shared_artist,
    "composition-by-project": song_in_shared_project,
}


@pytest.mark.parametrize("kind", SHARED)
def test_shared_items_block(auth_client, user, other_user, kind):
    SHARED[kind](user, other_user)

    page = auth_client.get(URL).text
    response = auth_client.post(URL, CONFIRM)

    assert "Dividid" in page
    assert 'name="password"' not in page
    assert response.status_code == 200
    with pytest.raises(services.DeletionError):
        services.delete_account(user)
    user.refresh_from_db()
    assert user.is_active
    assert user.email == "ana@exemplo.com"


@pytest.mark.parametrize("kind", SHARED)
def test_transfer_unblocks_and_the_item_survives(auth_client, user, other_user, kind):
    item = SHARED[kind](user, other_user)
    data = {"kind": kind.split("-")[0], "pk": item.pk, "to": other_user.pk}

    auth_client.post(reverse("accounts:delete_transfer"), data)

    if kind == "artist":
        assert item.memberships.get(role="owner").user == other_user
    else:
        assert effective_role(other_user, item) == Role.OWNER
    assert deletion.pending_items(user) == []
    deleted(user)
    assert type(item).objects.filter(pk=item.pk).exists()


@pytest.mark.parametrize("kind", SHARED)
def test_discard_unblocks(auth_client, user, other_user, kind):
    item = SHARED[kind](user, other_user)

    auth_client.post(
        reverse("accounts:delete_discard"), {"kind": kind.split("-")[0], "pk": item.pk}
    )

    assert not type(item).objects.filter(pk=item.pk).exists()
    assert deleted(user).is_removed


def test_transfer_needs_a_valid_active_member(auth_client, user, other_user):
    song = shared_composition(user, other_user)
    address = reverse("accounts:delete_transfer")
    stranger = UserFactory()

    for to in ("", "x", stranger.pk):
        data = {"kind": "composition", "pk": song.pk, "to": to}
        assert "Escolha quem" in auth_client.post(address, data, follow=True).text
    User.objects.filter(pk=other_user.pk).update(is_active=False)
    with pytest.raises(deletion.DeletionError):
        deletion.transfer_item(user, "composition", song.pk, other_user.pk)
    # Ainda bloqueia: a conta desativada pode voltar.
    assert deletion.pending_items(user)


@pytest.mark.parametrize("name", ["delete_transfer", "delete_discard"])
def test_items_of_others_are_404(client, user, other_user, name):
    song = shared_composition(user, other_user)
    client.force_login(other_user)
    address = reverse(f"accounts:{name}")

    for data in ({"kind": "composition", "pk": song.pk}, {"kind": "x", "pk": "y"}, {}):
        assert client.post(address, data).status_code == 404
    assert client.get(address).status_code == 405
    assert Composition.objects.filter(pk=song.pk).exists()


# --- Confirmação ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data", [{}, {**CONFIRM, "password": "errada"}, {**CONFIRM, "confirm": "sim"}]
)
def test_password_and_word_are_required(auth_client, user, data):
    assert auth_client.post(URL, data).status_code == 200

    user.refresh_from_db()
    assert user.is_active


def test_session_ends_and_login_is_impossible(client, auth_client, user):
    other_device = type(client)()
    other_device.force_login(user)

    response = auth_client.post(URL, CONFIRM, follow=True)

    assert "Conta excluída" in response.text
    assert "_auth_user_id" not in auth_client.session
    assert other_device.get("/conta/configuracoes/").status_code == 302
    for email in ("ana@exemplo.com", f"removido-{user.pk}@invalid.local"):
        assert not client.login(username=email, password="senha-forte-123")


def test_email_can_be_used_again(client, user):
    deleted(user)

    response = client.post(
        reverse("accounts:signup"),
        {
            "email": "ana@exemplo.com",
            "full_name": "Ana Nova",
            "password1": "melodia-forte-2026",
            "password2": "melodia-forte-2026",
            "accept_terms": "on",
        },
    )

    assert response.status_code == 302
    assert User.objects.get(email="ana@exemplo.com").pk != user.pk


def test_second_run_changes_nothing(user):
    first = deleted(user)
    second = deleted(user)

    assert first.email == second.email == f"removido-{user.pk}@invalid.local"
    assert first.password == second.password


# --- O que some ------------------------------------------------------------------------------


def test_account_is_anonymous(user, media_root, django_capture_on_commit_callbacks):
    user.is_staff = user.is_superuser = True
    user.last_login = timezone.now()
    user.save()
    profile = user.profile
    profile.bio, profile.functions = "Moro em Manaus", ["artist"]
    profile.avatar.save("a.png", ContentFile(image_bytes()), save=True)
    avatar = media_root / profile.avatar.name
    assert avatar.exists()

    with django_capture_on_commit_callbacks(execute=True):
        user = deleted(user)

    assert (user.full_name, user.profile.display_name) == (REMOVED, REMOVED)
    assert not (user.is_active or user.is_staff or user.is_superuser)
    assert not user.has_usable_password()
    assert user.last_login is None
    assert (user.profile.bio, user.profile.functions, user.profile.avatar.name) == ("", [], "")
    assert not avatar.exists()


def test_private_records_are_deleted(user, other_user):
    artist = create_artist_profile(owner=other_user, stage_name="De Bruno")
    join_artist(artist, user)
    manage(create_artist_profile(owner=other_user, stage_name="B"), user, by=other_user)
    song = CompositionFactory(by=other_user)
    join(song, user, Role.ADMIN)
    projects.invite(song, email="carla@exemplo.com", role=Role.VIEWER, by=user)
    projects.invite(ProjectFactory(by=other_user), email=user.email, role="viewer", by=other_user)
    spend(user, "10")
    spend(user, "20").soft_delete()
    spend(other_user, "30")
    ImportBatch.objects.create(user=user, original_name="minha.csv")
    Notification.objects.create(recipient=user, kind="payment", title="Oi")
    person(user, "Contato Solto", email="contato@exemplo.com")

    deleted(user)

    assert not ArtistMember.objects.filter(user=user).exists()
    assert not ManagerLink.objects.filter(manager=user).exists()
    assert not Membership.objects.filter(user=user).exists()
    assert not Invitation.objects.exists()
    assert Expense.all_objects.get().owner == other_user
    assert not ImportBatch.objects.exists()
    assert not Notification.objects.filter(recipient=user).exists()
    assert not Participant.objects.filter(created_by=user).exists()


def test_solo_items_go_to_trash_and_are_purged(
    user, media_root, django_capture_on_commit_callbacks
):
    song = CompositionFactory(by=user)
    contact = person(user, "Rui", email="rui@exemplo.com")
    compositions.add_credit(song, participant=contact, role="composer", by=user)
    ProjectFactory(by=user)
    artist = create_artist_profile(owner=user, stage_name="Solo")
    artist.photo.save("p.png", ContentFile(image_bytes()), save=True)
    ArtistProfile.objects.update(is_public=True)
    photo = media_root / artist.photo.name

    with django_capture_on_commit_callbacks(execute=True):
        deleted(user)

    trashed = [model.all_objects.get() for model in (Composition, Project, ArtistProfile)]
    assert all(item.is_deleted for item in trashed)
    assert not trashed[2].is_public
    assert not photo.exists()
    # Citado num crédito, o contato espera a música sair; o e-mail dele, não.
    assert Participant.objects.get().email == ""

    for item in trashed:
        type(item).all_objects.update(deleted_at=timezone.now() - timedelta(days=31))
    call_command("purge_trash", verbosity=0)
    for model in (Composition, Project, ArtistProfile):
        assert not model.all_objects.exists()
    assert not Participant.objects.exists()


# --- O que fica com os outros --------------------------------------------------------------


@pytest.fixture
def history(user, other_user):
    """Uma música de Bruno em que Ana trabalhou."""
    song = CompositionFactory(by=other_user, title="De Bruno")
    projects.add_member(song, user=user, role=Role.EDITOR, by=other_user)
    projects.add_comment("composition", song.pk, by=user, body="Gostei do refrão")
    compositions.add_section(song, by=user, kind="verse", text="Letra")
    compositions.create_version(song, author=user, note="Versão de Ana")
    done = create_task(song, by=other_user, title="Feita", assignee=user)
    set_task_status(done, Task.Status.DONE, by=user)
    create_task(song, by=other_user, title="Aberta", assignee=user)
    return song


def test_history_is_kept_without_the_name(history, user, django_capture_on_commit_callbacks):
    count = ActivityLog.objects.count()

    deleted(user)

    comment = Comment.objects.get()
    assert (comment.body, comment.author.profile.name) == ("Gostei do refrão", REMOVED)
    assert history.versions.get().author_id == user.pk
    assert ActivityLog.objects.count() == count
    summaries = list(ActivityLog.objects.values_list("summary", flat=True))
    assert f"Bruno Lima adicionou {REMOVED} como Editor(a)" in summaries
    assert f"{REMOVED} salvou a versão 1" in summaries
    assert f"Bruno Lima atribuiu a tarefa “Feita” a {REMOVED}" in summaries
    assert not [text for text in summaries if "Ana" in text]
    assert Task.objects.get(title="Feita").assignee_id == user.pk
    assert Task.objects.get(title="Aberta").assignee is None


def test_old_names_do_not_survive(history, user):
    user.profile.display_name = "Novo Nome"
    user.profile.save()
    User.objects.filter(pk=user.pk).update(full_name="Novo Nome")

    deleted(user)

    summaries = list(ActivityLog.objects.values_list("summary", flat=True))
    assert not [text for text in summaries if "Ana" in text or "Novo Nome" in text]
    assert any(text.startswith(f"{REMOVED}: ") for text in summaries)


def test_homonyms_are_untouched(history, user, other_user):
    twin = UserFactory(full_name="Ana Souza")
    projects.add_member(history, user=twin, role=Role.EDITOR, by=other_user)
    compositions.add_section(history, by=twin, kind="chorus", text="x")

    deleted(user)

    assert ActivityLog.objects.filter(actor=twin, summary__startswith="Ana Souza ").exists()
    assert ActivityLog.objects.filter(summary__contains="adicionou Ana Souza").count() == 1


def test_notices_sent_to_others_lose_the_name(
    history, user, other_user, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        projects.add_comment("composition", history.pk, by=user, body="Oi")
    assert Notification.objects.get(recipient=other_user).title.startswith("Ana Souza ")

    deleted(user)

    title = Notification.objects.get(recipient=other_user).title
    assert title == f"{REMOVED} comentou em “De Bruno”"


def test_rights_keep_the_credit_but_not_the_link(user, other_user):
    song = CompositionFactory(by=other_user)
    ana = person(other_user, "Ana Souza", user=user, email=user.email)
    split = rights.submit_split(draft(song, other_user, (ana, "lyricist", "100")), other_user)
    rights.respond_share(split.shares.get(), user, True)
    revenue(song, other_user)

    deleted(user)

    ana.refresh_from_db()
    assert (ana.name, ana.email, ana.user) == ("Ana Souza", "", None)
    assert RevenueDistribution.objects.get().participant == ana


def test_split_waiting_for_the_person_returns_to_draft(user, other_user):
    song = CompositionFactory(by=other_user)
    ana = person(other_user, "Ana Souza", user=user, email=user.email)
    split = rights.submit_split(draft(song, other_user, (ana, "lyricist", "100")), other_user)

    deleted(user)

    split.refresh_from_db()
    assert split.status == RightsSplit.Status.DRAFT
    # Reenviada, já fica ativa: o titular não tem mais conta para responder.
    assert rights.submit_split(split, other_user).status == RightsSplit.Status.ACTIVE


def test_shared_expense_stays(user, other_user):
    project = ProjectFactory(by=other_user)
    join(project, user, Role.ADMIN)
    expense = spend(user, "50", scope="project", project=project)

    deleted(user)

    expense.refresh_from_db()
    assert expense.owner.full_name == REMOVED


def test_email_is_nowhere_in_the_database(history, user, other_user):
    """Varre todas as tabelas, e não só as que lembramos de tratar."""
    invitation = projects.invite(
        ProjectFactory(by=other_user), email=user.email, role="viewer", by=other_user
    )
    projects.accept_invitation(invitation, user=user)
    person(other_user, "Ana Souza", user=user, email=user.email)
    LogEntry.objects.create(
        user=other_user,
        content_type=ContentType.objects.get_for_model(User),
        object_id=str(user.pk),
        object_repr=str(user),
        action_flag=CHANGE,
    )

    deleted(user)

    with connection.cursor() as cursor:
        for table in connection.introspection.table_names(cursor):
            name = connection.ops.quote_name(table)
            cursor.execute(f"SELECT count(*) FROM {name} t WHERE t::text ILIKE %s", ["%ana@%"])  # noqa: S608
            assert cursor.fetchone()[0] == 0, table


def test_failure_undoes_everything(history, user, monkeypatch):
    monkeypatch.setattr(deletion, "_anonymize", lambda *args: 1 / 0)

    with pytest.raises(ZeroDivisionError):
        services.delete_account(user)

    user.refresh_from_db()
    assert user.is_active
    assert Membership.objects.filter(user=user, composition=history).exists()
