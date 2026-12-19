from datetime import timedelta
from io import StringIO
from unittest import mock

import pytest
from django.core.management import CommandError, call_command
from django.db.models import ProtectedError
from django.utils import timezone

from apps.core.tests.testapp.models import Note

pytestmark = pytest.mark.django_db


def _note(title, deleted_days_ago=None):
    note = Note.objects.create(title=title)
    if deleted_days_ago is not None:
        Note.all_objects.filter(pk=note.pk).update(
            deleted_at=timezone.now() - timedelta(days=deleted_days_ago)
        )
    return note


def _run(*args):
    out, err = StringIO(), StringIO()
    call_command("purge_trash", *args, stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


def test_removes_only_items_older_than_30_days(registered_note):
    old = _note("Antiga", deleted_days_ago=31)
    recent = _note("Recente", deleted_days_ago=10)
    alive = _note("Viva")

    out, _ = _run()

    remaining = set(Note.all_objects.values_list("pk", flat=True))
    assert remaining == {recent.pk, alive.pk}
    assert old.pk not in remaining
    assert "Notas: 1 item(ns) removido(s)" in out
    assert "Total: 1" in out


def test_dry_run_does_not_remove(registered_note):
    _note("Antiga", deleted_days_ago=40)

    out, _ = _run("--dry-run")

    assert Note.all_objects.count() == 1
    assert "[simulação] Notas: 1 item(ns) seriam removidos" in out


def test_days_option(registered_note):
    _note("Semana passada", deleted_days_ago=8)

    _run("--days", "7")

    assert Note.all_objects.count() == 0


def test_nothing_to_remove(registered_note):
    _note("Recente", deleted_days_ago=1)

    out, _ = _run()

    assert "Notas: nenhum item a remover" in out
    assert Note.all_objects.count() == 1


def test_no_models_registered():
    from apps.core.trash import registry

    # Os apps reais registram modelos no ready(); aqui o registro fica vazio só no teste.
    with mock.patch.object(registry, "_entries", {}):
        out, _ = _run()

    assert "Nenhum modelo registrado" in out


def test_negative_days_is_an_error(registered_note):
    with pytest.raises(CommandError):
        _run("--days", "-1")


def test_protected_rows_are_kept_and_reported(registered_note):
    _note("Protegida", deleted_days_ago=60)

    with mock.patch(
        "apps.core.models.SoftDeleteQuerySet.hard_delete",
        side_effect=ProtectedError("registros financeiros apontam para ela", set()),
    ):
        out, err = _run()

    assert Note.all_objects.count() == 1
    assert "nada removido" in err
    assert "Total: 0" in out
