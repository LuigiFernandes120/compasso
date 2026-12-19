import pytest

from apps.core.tests.testapp.models import Note
from apps.core.trash import registry


@pytest.fixture
def registered_note():
    """Registra o modelo de teste na lixeira só durante o teste (o registro é global)."""
    entry = registry.register(Note, label="Notas")
    yield entry
    registry.unregister(Note)
