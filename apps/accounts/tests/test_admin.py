import pytest
from django.urls import reverse

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_client(client):
    admin = User.objects.create_superuser("admin@exemplo.com", "senha-forte-123")
    client.force_login(admin)
    return client


def test_admin_login_with_email(client):
    User.objects.create_superuser("admin@exemplo.com", "senha-forte-123")

    response = client.post(
        reverse("admin:login"),
        {"username": "admin@exemplo.com", "password": "senha-forte-123", "next": "/admin/"},
    )

    assert response.status_code == 302
    assert response.url == "/admin/"


def test_user_changelist_and_change_page_load(staff_client, user):
    changelist = staff_client.get(reverse("admin:accounts_user_changelist"))
    change = staff_client.get(reverse("admin:accounts_user_change", args=[user.pk]))

    assert changelist.status_code == 200
    assert change.status_code == 200


def test_admin_add_user_by_email(staff_client):
    response = staff_client.post(
        reverse("admin:accounts_user_add"),
        {
            "email": "Nova@Exemplo.com",
            "full_name": "Nova Pessoa",
            "password1": "uma-senha-bem-forte-42",
            "password2": "uma-senha-bem-forte-42",
        },
    )

    assert response.status_code == 302
    created = User.objects.get(email="nova@exemplo.com")
    assert created.check_password("uma-senha-bem-forte-42")


def test_changelist_shows_last_login_and_filters(staff_client, user):
    response = staff_client.get(reverse("admin:accounts_user_changelist"))

    assert "Último login" in response.text or "último login" in response.text
    assert "?is_active__exact=" in response.text
    assert "?is_staff__exact=" in response.text


def test_search_by_email(staff_client, user, other_user):
    response = staff_client.get(reverse("admin:accounts_user_changelist"), {"q": "bruno"})

    assert "bruno@exemplo.com" in response.text
    assert "ana@exemplo.com" not in response.text


def test_deactivate_action_skips_own_account(staff_client, user, other_user):
    admin = User.objects.get(email="admin@exemplo.com")

    response = staff_client.post(
        reverse("admin:accounts_user_changelist"),
        {
            "action": "deactivate_users",
            "_selected_action": [user.pk, other_user.pk, admin.pk],
        },
        follow=True,
    )

    assert "2 usuários desativados." in response.text
    user.refresh_from_db()
    other_user.refresh_from_db()
    admin.refresh_from_db()
    assert not user.is_active
    assert not other_user.is_active
    assert admin.is_active
