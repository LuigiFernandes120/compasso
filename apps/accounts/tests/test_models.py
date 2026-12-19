import pytest
from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


class TestCreateUser:
    def test_creates_regular_user_with_hashed_password(self):
        user = User.objects.create_user("ana@exemplo.com", "senha-forte-123")

        assert user.pk is not None
        assert user.is_active
        assert not user.is_staff
        assert not user.is_superuser
        assert not user.onboarding_completed
        assert user.password != "senha-forte-123"
        assert user.check_password("senha-forte-123")

    def test_normalizes_email_to_lowercase_and_strips_spaces(self):
        user = User.objects.create_user("  Ana.Souza@Exemplo.COM ", "senha-forte-123")

        assert user.email == "ana.souza@exemplo.com"

    def test_requires_email(self):
        with pytest.raises(ValueError, match="e-mail é obrigatório"):
            User.objects.create_user("", "senha-forte-123")

    def test_rejects_invalid_email(self):
        with pytest.raises(ValidationError):
            User.objects.create_user("nao-e-email", "senha-forte-123")

    @pytest.mark.parametrize("password", [None, ""])
    def test_missing_or_empty_password_becomes_unusable(self, password):
        user = User.objects.create_user("ana@exemplo.com", password)

        assert not user.has_usable_password()
        assert not user.check_password("")

    def test_duplicate_email_with_different_case_fails(self):
        User.objects.create_user("A@x.com", "senha-forte-123")

        # O manager valida antes de salvar e acusa a duplicidade.
        with pytest.raises(ValidationError):
            User.objects.create_user("a@x.com", "senha-forte-123")

    def test_database_constraint_blocks_case_variant_bypassing_manager(self):
        User.objects.create_user("a@x.com", "senha-forte-123")
        other = User.objects.create_user("b@x.com", "senha-forte-123")

        # Mesmo gravando direto no banco, a UniqueConstraint(Lower("email")) impede.
        with pytest.raises(IntegrityError), transaction.atomic():
            User.objects.filter(pk=other.pk).update(email="A@X.COM")

    def test_str_and_names(self):
        user = User.objects.create_user("ana@exemplo.com", "x", full_name="Ana Souza")
        nameless = User.objects.create_user("bia@exemplo.com", "x")

        assert str(user) == "ana@exemplo.com"
        assert user.get_full_name() == "Ana Souza"
        assert user.get_short_name() == "Ana"
        assert nameless.get_full_name() == "bia@exemplo.com"
        assert nameless.get_short_name() == "bia@exemplo.com"


class TestCreateSuperuser:
    def test_creates_superuser(self):
        admin = User.objects.create_superuser("admin@exemplo.com", "senha-forte-123")

        assert admin.is_staff
        assert admin.is_superuser
        assert admin.check_password("senha-forte-123")

    @pytest.mark.parametrize("flag", ["is_staff", "is_superuser"])
    def test_superuser_flags_must_be_true(self, flag):
        with pytest.raises(ValueError, match=flag):
            User.objects.create_superuser("admin@exemplo.com", "senha-forte-123", **{flag: False})

    @pytest.mark.parametrize("password", [None, ""])
    def test_superuser_requires_password(self, password):
        with pytest.raises(ValueError, match="senha"):
            User.objects.create_superuser("admin@exemplo.com", password)


class TestAuthentication:
    def test_login_is_case_insensitive(self, user):
        assert authenticate(username="ANA@Exemplo.com", password="senha-forte-123") == user

    def test_wrong_password_fails(self, user):
        assert authenticate(username="ana@exemplo.com", password="errada") is None


def test_factory_creates_distinct_users():
    from apps.accounts.tests.factories import UserFactory

    first, second = UserFactory(), UserFactory()

    assert first.email != second.email
    assert first.check_password("senha-forte-123")
