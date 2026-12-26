"""Sinais do app de perfis (conectados em ProfilesConfig.ready)."""

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from . import services
from .models import ArtistProfile, Profile


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="profiles_create_profile")
def create_profile_for_new_user(sender, instance, created, raw=False, **kwargs):
    """
    Todo usuário tem um `Profile` (1–1), criado junto com a conta.

    `raw=True` acontece ao carregar fixtures (`loaddata`): nesse caso os perfis vêm do
    próprio arquivo e não devem ser criados aqui.
    """
    if created and not raw:
        services.ensure_profile(instance)


@receiver(post_delete, sender=ArtistProfile, dispatch_uid="profiles_delete_artist_photo")
def delete_photo_of_purged_artist(sender, instance, **kwargs):
    """
    Exclusão definitiva (tela da lixeira ou `purge_trash`): a foto sai do disco junto.

    Aqui um sinal é o caminho certo, porque o expurgo apaga em lote, sem passar por um
    serviço. Mandar para a lixeira não dispara `post_delete`. O arquivo só é apagado após
    o commit: se a transação falhar, o perfil continua existindo e precisa da foto.
    """
    if instance.photo:
        name, storage = instance.photo.name, instance.photo.storage
        transaction.on_commit(lambda: storage.delete(name))


@receiver(post_delete, sender=Profile, dispatch_uid="profiles_delete_avatar")
def delete_avatar(sender, instance, **kwargs):
    """O mesmo para a foto da conta: só sai do disco quando o perfil é apagado de vez."""
    if instance.avatar:
        storage, name = instance.avatar.storage, instance.avatar.name
        transaction.on_commit(lambda: storage.delete(name))
