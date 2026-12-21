import factory

from apps.accounts.tests.factories import UserFactory
from apps.compositions import services


class CompositionFactory(factory.Factory):
    """Cria pela camada de serviços: `CompositionFactory(by=user, title=..., tags=[...])`."""

    class Meta:
        model = dict

    title = factory.Sequence(lambda n: f"Música {n}")
    by = factory.SubFactory(UserFactory)

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        return services.create_composition(**kwargs)
