"""Consultas das notificações; todas partem do destinatário."""

from .models import Notification


def notifications_of(user):
    return Notification.objects.filter(recipient=user)


def unread_count(user) -> int:
    return notifications_of(user).unread().count()


def recent_notifications(user, limit: int = 10):
    return notifications_of(user)[:limit]
