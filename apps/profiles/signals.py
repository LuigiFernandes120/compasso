"""Sinais do app de perfis (conectados em ProfilesConfig.ready)."""

from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from . import services


@receiver(post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="profiles_create_profile")
def create_profile_for_new_user(sender, instance, created, raw=False, **kwargs):
    """
    Todo usuário tem um `Profile` (1–1), criado junto com a conta.

    `raw=True` acontece ao carregar fixtures (`loaddata`): nesse caso os perfis vêm do
    próprio arquivo e não devem ser criados aqui.
    """
    if created and not raw:
        services.ensure_profile(instance)
