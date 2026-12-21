"""Sinais do app de composições (conectados em CompositionsConfig.ready)."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import AttachmentVersion


@receiver(post_delete, sender=AttachmentVersion, dispatch_uid="compositions_delete_version_file")
def delete_file_of_purged_version(sender, instance, **kwargs):
    """
    Exclusão definitiva: o arquivo físico sai junto com o registro.

    É um sinal porque as versões quase sempre são apagadas em cascata (anexo ou composição
    expurgados), sem passar por um serviço. Só depois do commit, para um rollback não
    deixar o registro sem arquivo. Arquivo já ausente é tolerado pelo próprio storage.
    """
    name, storage = instance.file.name, instance.file.storage
    if name:
        transaction.on_commit(lambda: storage.delete(name))
