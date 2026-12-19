from datetime import timedelta

import pytest
import time_machine
from django.utils import timezone

from apps.core.tests.testapp.models import Note

pytestmark = pytest.mark.django_db


def test_timestamps_are_filled_on_create_and_update():
    note = Note.objects.create(title="Rascunho")
    created = note.created_at

    with time_machine.travel(timezone.now() + timedelta(hours=1)):
        note.title = "Versão final"
        note.save()

    assert note.created_at == created
    assert note.updated_at > created


def test_instance_delete_marks_instead_of_removing():
    note = Note.objects.create(title="Verso")

    result = note.delete()

    assert result == (1, {"core_testapp.Note": 1})
    assert note.is_deleted
    assert Note.all_objects.filter(pk=note.pk).exists()


def test_default_manager_hides_deleted_and_all_objects_shows_them():
    alive = Note.objects.create(title="Viva")
    gone = Note.objects.create(title="Excluída")
    gone.soft_delete()

    assert list(Note.objects.all()) == [alive]
    assert set(Note.all_objects.all()) == {alive, gone}
    assert list(Note.all_objects.alive()) == [alive]
    assert list(Note.all_objects.deleted()) == [gone]


def test_restore_brings_item_back():
    note = Note.objects.create(title="Ponte")
    note.soft_delete()

    note.restore()

    assert not note.is_deleted
    assert Note.objects.filter(pk=note.pk).exists()


def test_hard_delete_removes_row():
    note = Note.objects.create(title="Outro")

    note.hard_delete()

    assert not Note.all_objects.filter(pk=note.pk).exists()


def test_queryset_delete_and_restore_in_bulk():
    Note.objects.bulk_create([Note(title=f"Nota {i}") for i in range(3)])

    marked = Note.objects.filter(title__in=["Nota 0", "Nota 1"]).delete()

    assert marked == 2
    assert Note.objects.count() == 1
    assert Note.all_objects.count() == 3

    restored = Note.all_objects.deleted().restore()

    assert restored == 2
    assert Note.objects.count() == 3


def test_queryset_hard_delete_removes_rows():
    Note.objects.bulk_create([Note(title="A"), Note(title="B")])

    Note.all_objects.all().hard_delete()

    assert Note.all_objects.count() == 0


def test_older_than_uses_deleted_at():
    now = timezone.now()
    old = Note.objects.create(title="Antiga")
    recent = Note.objects.create(title="Recente")
    Note.all_objects.filter(pk=old.pk).update(deleted_at=now - timedelta(days=31))
    Note.all_objects.filter(pk=recent.pk).update(deleted_at=now - timedelta(days=29))

    assert list(Note.all_objects.deleted().older_than(30)) == [old]
    # Itens vivos nunca entram (deleted_at nulo não é "anterior" a nada).
    Note.objects.create(title="Viva")
    assert Note.all_objects.older_than(30).count() == 1
