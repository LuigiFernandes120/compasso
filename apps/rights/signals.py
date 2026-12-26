"""Sinais do app de direitos (conectados em RightsConfig.ready)."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import RevenueDistribution


@receiver(post_delete, sender=RevenueDistribution, dispatch_uid="rights_delete_receipt")
def delete_receipt_of_removed_distribution(sender, instance, **kwargs):
    """O comprovante sai junto quando a composição é apagada de vez, só depois do commit."""
    name, storage = instance.receipt.name, instance.receipt.storage
    if name:
        transaction.on_commit(lambda: storage.delete(name))
