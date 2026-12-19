import factory

from apps.accounts.models import User


class UserFactory(factory.django.DjangoModelFactory):
    """Usuário comum com senha conhecida ("senha-forte-123") para logins em testes."""

    class Meta:
        model = User
        # Usa o manager (create_user) para que a senha seja gravada com hash.
        django_get_or_create = ("email",)

    email = factory.Sequence(lambda n: f"usuario{n}@exemplo.com")
    full_name = factory.Faker("name", locale="pt_BR")
    password = "senha-forte-123"

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        manager = cls._get_manager(model_class)
        return manager.create_user(*args, **kwargs)
