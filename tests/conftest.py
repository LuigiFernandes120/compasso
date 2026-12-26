"""Dados de demonstração para os testes transversais."""

import tempfile

import pytest
from django.db import transaction
from django.test import TestCase, override_settings

from apps.core.demo.build import DemoBuilder


@pytest.fixture(scope="module")
def demo(django_db_setup, django_db_blocker):
    """
    O cenário do `seed_demo`, criado uma vez por arquivo de teste (leva alguns segundos).

    Fica numa transação externa, desfeita no fim: cada teste abre a sua dentro dela, então um
    não vê o que o outro mudou.
    """
    with (
        tempfile.TemporaryDirectory(prefix="compasso-demo-") as folder,
        override_settings(MEDIA_ROOT=folder),
        django_db_blocker.unblock(),
        transaction.atomic(),
    ):
        builder = DemoBuilder()
        # Dentro de uma transação o `on_commit` não roda sozinho, e os avisos dependem dele.
        with TestCase.captureOnCommitCallbacks(execute=True):
            builder.create()
        builder.finish_notifications()
        yield builder
        transaction.set_rollback(True)
