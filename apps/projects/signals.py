"""Sinais do app de projetos (conectados em ProjectsConfig.ready)."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Project


@receiver(post_delete, sender=Project, dispatch_uid="projects_delete_cover")
def delete_cover_of_purged_project(sender, instance, **kwargs):
    """Exclusão definitiva: a capa sai do disco, após o commit (ver sinais de perfis)."""
    if instance.cover:
        name, storage = instance.cover.name, instance.cover.storage
        transaction.on_commit(lambda: storage.delete(name))
