"""Admin da plataforma: painel, usuários e o que ninguém edita por ali."""

import pytest
from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, Permission
from django.urls import reverse
from django.utils import timezone

from apps.accounts import services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.compositions.models import Composition
from apps.compositions.services import upload_new_attachment
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import upload
from apps.notifications.services import notify
from apps.profiles.models import ArtistProfile, Genre
from apps.profiles.services import create_artist_profile
from apps.releases.tests.factories import ReleaseFactory
from apps.streaming.models import ImportBatch, Platform

pytestmark = pytest.mark.django_db

USERS = "admin:accounts_user_changelist"
SONGS = "admin:compositions_composition_changelist"


@pytest.fixture
def boss(client):
    boss = UserFactory(email="admin@exemplo.com", is_staff=True, is_superuser=True)
    client.force_login(boss)
    return boss


@pytest.fixture
def helper():
    """Da equipe, com permissão de alterar usuários, mas não superusuário."""
    person = UserFactory(email="equipe@exemplo.com", is_staff=True)
    person.user_permissions.set(
        Permission.objects.filter(codename__in=["view_user", "change_user", "view_composition"])
    )
    return person


def run(client, url_name, action, *objects):
    return client.post(
        reverse(url_name),
        {"action": action, "_selected_action": [obj.pk for obj in objects]},
        follow=True,
    )


# --- Modelos -----------------------------------------------------------------------------

EDITABLE = {Genre, Platform, User, Group}


def test_everything_else_is_read_only(rf, boss):
    request = rf.get("/")
    request.user = boss
    for model, model_admin in admin.site._registry.items():
        if model in EDITABLE:
            continue
        assert not model_admin.has_add_permission(request), model
        assert not model_admin.has_change_permission(request), model
        assert not model_admin.has_delete_permission(request), model


@pytest.mark.parametrize(
    "label",
    [
        "compositions.Composition",
        "compositions.Attachment",
        "rights.RightsSplit",
        "rights.RevenueEntry",
        "finance.Expense",
        "projects.Comment",
        "notifications.Notification",
        "admin.LogEntry",
    ],
)
def test_sensitive_models_are_listed(client, boss, label):
    assert (
        client.get(reverse(f"admin:{label.lower().replace('.', '_')}_changelist")).status_code
        == 200
    )


def test_composition_cannot_be_changed(client, boss, user):
    song = CompositionFactory(by=user, title="Original")
    address = reverse("admin:compositions_composition_change", args=[song.pk])

    assert client.get(address).status_code == 200
    assert client.post(address, {"title": "Outro"}).status_code == 403
    song.refresh_from_db()
    assert song.title == "Original"


def test_log_is_only_for_superusers(client, helper):
    helper.user_permissions.add(Permission.objects.get(codename="view_logentry"))
    client.force_login(helper)

    assert client.get(reverse("admin:admin_logentry_changelist")).status_code == 403


# --- Painel ------------------------------------------------------------------------------


def test_dashboard_has_exact_counts(client, boss, user, media_root):
    UserFactory(is_active=False)
    UserFactory(date_joined=timezone.now() - timezone.timedelta(days=31))
    CompositionFactory(by=user)
    CompositionFactory(by=user).soft_delete()
    ReleaseFactory(by=user)
    ArtistProfile.objects.update(is_public=True)
    create_artist_profile(owner=user, stage_name="Privado")
    ImportBatch.objects.create(user=user, original_name="x.csv")
    notify(user, "payment", "Pago")
    (media_root / "sub").mkdir()
    (media_root / "sub" / "x.bin").write_bytes(b"0" * 2048)

    response = client.get(reverse("admin:index"))

    values = {str(card["label"]): card["value"] for card in response.context["metrics"]}
    assert values == {
        "Usuários ativos": 3,
        "Usuários novos": 2,
        "Composições": 1,
        "Lançamentos": 1,
        "Perfis públicos": 1,
        "Arquivos": "2,0\xa0KB",
        "Importações": 1,
        "Notificações não lidas": 1,
    }
    assert "Compasso — Administração" in response.text
    assert "admin/compasso.css" in response.text


def test_other_admin_pages_do_not_count(client, boss):
    assert "metrics" not in client.get(reverse(USERS)).context


# --- Usuários ----------------------------------------------------------------------------


def test_filter_by_function(client, boss, user, other_user):
    user.profile.functions = ["producer"]
    user.profile.save()

    html = client.get(reverse(USERS), {"function": "producer"}).text

    assert "ana@exemplo.com" in html
    assert "bruno@exemplo.com" not in html


def test_users_are_not_created_or_deleted_here(client, boss, user):
    assert client.get(reverse("admin:accounts_user_add")).status_code == 403
    assert client.get(reverse("admin:accounts_user_delete", args=[user.pk])).status_code == 403


def test_password_cannot_be_seen_or_changed(client, boss, user):
    change = reverse("admin:accounts_user_change", args=[user.pk])

    assert user.password not in client.get(change).text
    assert client.get(reverse("admin:auth_user_password_change", args=[user.pk])).status_code == 403


def test_form_changes_only_what_is_allowed(client, boss, user):
    client.post(
        reverse("admin:accounts_user_change", args=[user.pk]),
        {"email": "outro@exemplo.com", "full_name": "Outro", "is_staff": "on"},
    )

    user.refresh_from_db()
    assert (user.email, user.full_name) == ("ana@exemplo.com", "Ana Souza")
    assert (user.is_active, user.is_staff) == (False, True)


def test_staff_cannot_promote_anyone(client, helper, user, boss):
    client.force_login(helper)
    data = {"is_active": "on", "is_staff": "on", "is_superuser": "on"}

    client.post(reverse("admin:accounts_user_change", args=[user.pk]), data)
    client.post(reverse("admin:accounts_user_change", args=[helper.pk]), data)
    refused = client.post(reverse("admin:accounts_user_change", args=[boss.pk]), {})
    run(client, USERS, "deactivate_users", boss)

    assert not User.objects.get(pk=user.pk).is_staff
    assert not User.objects.get(pk=helper.pk).is_superuser
    assert refused.status_code == 403
    assert User.objects.get(pk=boss.pk).is_active


def test_reactivate_skips_removed_accounts(client, boss, user, other_user):
    User.objects.filter(pk=user.pk).update(is_active=False)
    services.delete_account(other_user)

    html = run(client, USERS, "reactivate_users", user, other_user).text

    assert "1 usuário reativado." in html
    assert User.objects.get(pk=user.pk).is_active
    assert not User.objects.get(pk=other_user.pk).is_active
    assert LogEntry.objects.get(object_id=str(user.pk)).get_change_message() == "Reativado."


def test_password_reset_is_sent_by_email(client, boss, user, mailoutbox):
    run(client, USERS, "send_password_reset", user)

    assert [message.to for message in mailoutbox] == [["ana@exemplo.com"]]
    assert "/conta/senha/redefinir/" in mailoutbox[0].body


# --- Lixeira de composições ----------------------------------------------------------------


def test_superuser_trashes_and_restores_with_log(client, boss, user):
    song = CompositionFactory(by=user)

    run(client, SONGS, "trash_compositions", song)
    assert Composition.all_objects.get(pk=song.pk).is_deleted
    run(client, SONGS, "restore_compositions", song)

    assert not Composition.all_objects.get(pk=song.pk).is_deleted
    assert LogEntry.objects.filter(user=boss, object_id=str(song.pk)).count() == 2


def test_staff_cannot_trash(client, helper, user):
    song = CompositionFactory(by=user)
    client.force_login(helper)

    run(client, SONGS, "trash_compositions", song)

    assert Composition.objects.filter(pk=song.pk).exists()


def test_song_without_owner_is_not_restored(client, boss, user):
    song = CompositionFactory(by=user)
    services.delete_account(user)

    html = run(client, SONGS, "restore_compositions", song).text

    assert "conta dona foi excluída" in html
    assert Composition.all_objects.get(pk=song.pk).is_deleted


def test_attachment_page_has_no_file_link(client, boss, user, media_root):
    song = CompositionFactory(by=user)
    attachment = upload_new_attachment(song, category="demo", title="Demo", by=user, file=upload())

    html = client.get(reverse("admin:compositions_attachment_change", args=[attachment.pk])).text

    assert "demo.mp3" in html
    assert attachment.current_version.file.name not in html
