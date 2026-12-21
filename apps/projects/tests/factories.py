import factory

from apps.accounts.tests.factories import UserFactory
from apps.projects import services
from apps.projects.models import Membership, Project


class ProjectFactory(factory.Factory):
    """Cria pela camada de serviços: `ProjectFactory(by=user, name=...)`."""

    class Meta:
        model = dict

    name = factory.Sequence(lambda n: f"Projeto {n}")
    by = factory.SubFactory(UserFactory)

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        return services.create_project(**kwargs)


def join(target, user, role) -> Membership:
    """Papel direto, gravado sem passar pelas regras de quem pode conceder."""
    field = "project" if isinstance(target, Project) else "composition"
    return Membership.objects.create(**{field: target}, user=user, role=role)
