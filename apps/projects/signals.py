"""Sinais do app de projetos (conectados em ProjectsConfig.ready)."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Comment, Project


@receiver(post_delete, sender=Project, dispatch_uid="projects_delete_cover")
def delete_cover_of_purged_project(sender, instance, **kwargs):
    """Exclusão definitiva: a capa sai do disco, após o commit (ver sinais de perfis)."""
    if instance.cover:
        name, storage = instance.cover.name, instance.cover.storage
        transaction.on_commit(lambda: storage.delete(name))


@receiver(post_delete, sender="compositions.Composition", dispatch_uid="projects_comments_song")
@receiver(post_delete, sender="compositions.Attachment", dispatch_uid="projects_comments_file")
@receiver(post_delete, sender="workflow.Task", dispatch_uid="projects_comments_task")
def delete_comments_of_purged_target(sender, instance, **kwargs):
    """
    Exclusão definitiva do alvo: os comentários dele saem junto.

    O alvo é genérico, sem chave estrangeira, então não há cascata no banco. Vale também
    para um anexo apagado em cascata pela composição.
    """
    # Os nomes dos tipos de alvo são os dos modelos.
    Comment.objects.filter(target_type=sender._meta.model_name, target_id=instance.pk).delete()
