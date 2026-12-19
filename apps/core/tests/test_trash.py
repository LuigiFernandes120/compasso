import pytest
from django.contrib.auth import get_user_model

from apps.core.tests.testapp.models import Note
from apps.core.trash import TrashRegistry

pytestmark = pytest.mark.django_db


def test_register_uses_safe_defaults(user):
    reg = TrashRegistry()
    entry = reg.register(Note)
    note = Note.objects.create(title="X")
    note.soft_delete()

    assert entry.label == "notas"  # verbose_name_plural do modelo
    assert reg.get(Note) is entry
    assert reg.entries() == [entry]
    # Sem regra própria ninguém vê nem restaura pela tela; o expurgo enxerga tudo.
    assert entry.queryset_for(user).count() == 0
    assert entry.can_restore(user, note) is False
    assert list(entry.deleted_queryset()) == [note]


def test_register_accepts_custom_rules(user):
    reg = TrashRegistry()
    entry = reg.register(
        Note,
        label="Minhas notas",
        queryset_for=lambda u: Note.all_objects.deleted(),
        can_restore=lambda u, obj: True,
    )

    assert entry.label == "Minhas notas"
    assert entry.can_restore(user, None) is True


def test_register_rejects_models_without_soft_delete():
    reg = TrashRegistry()

    with pytest.raises(TypeError):
        reg.register(get_user_model())


def test_register_twice_fails_and_unregister_is_idempotent():
    reg = TrashRegistry()
    reg.register(Note)

    with pytest.raises(ValueError):
        reg.register(Note)

    reg.unregister(Note)
    reg.unregister(Note)
    assert reg.get(Note) is None
