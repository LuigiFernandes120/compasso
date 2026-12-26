"""Sinais do app de streaming (conectados em StreamingConfig.ready)."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import ImportBatch


@receiver(post_delete, sender=ImportBatch, dispatch_uid="streaming_delete_import_file")
def delete_file_of_removed_batch(sender, instance, **kwargs):
    """A planilha sai junto com o lote, só depois do commit (como nos anexos)."""
    name, storage = instance.file.name, instance.file.storage
    if name:
        transaction.on_commit(lambda: storage.delete(name))
