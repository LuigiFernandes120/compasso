"""Admin: só o registro do envio. O conteúdo é particular (docs/permissoes.md §1)."""

from django.contrib import admin

from apps.profiles.admin import ReadOnlyAdmin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(ReadOnlyAdmin):
    list_display = ("pk", "recipient", "kind", "created_at", "read_at")
    list_filter = ("kind",)
    list_select_related = ("recipient",)
    fields = ("recipient", "kind", "created_at", "read_at")
