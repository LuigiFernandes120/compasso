"""Sinais do app financeiro (conectados em FinanceConfig.ready)."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Expense


@receiver(post_delete, sender=Expense, dispatch_uid="finance_delete_receipt")
def delete_receipt_of_removed_expense(sender, instance, **kwargs):
    """Na exclusão definitiva, o comprovante sai junto, só depois do commit."""
    name, storage = instance.receipt.name, instance.receipt.storage
    if name:
        transaction.on_commit(lambda: storage.delete(name))
