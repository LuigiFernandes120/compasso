"""Sinais do app de lançamentos (conectados em ReleasesConfig.ready)."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Release


@receiver(post_delete, sender=Release, dispatch_uid="releases_delete_cover")
def delete_cover_of_purged_release(sender, instance, **kwargs):
    """Exclusão definitiva (também em cascata pelo artista): a capa sai após o commit."""
    if instance.cover:
        name, storage = instance.cover.name, instance.cover.storage
        transaction.on_commit(lambda: storage.delete(name))
