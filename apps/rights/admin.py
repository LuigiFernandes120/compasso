"""Admin de direitos: só consulta. As divisões mudam pelos serviços, com aceite e registro."""

from django.contrib import admin

from apps.profiles.admin import ReadOnlyAdmin

from .models import RightsShare, RightsSplit


class RightsShareInline(admin.TabularInline):
    model = RightsShare
    extra = 0
    fields = ("participant", "role", "percentage", "acceptance", "responded_at")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(RightsSplit)
class RightsSplitAdmin(ReadOnlyAdmin):
    list_display = ("composition", "kind", "effective_from", "status", "created_by")
    list_filter = ("kind", "status")
    list_select_related = ("composition", "created_by")
    search_fields = ("composition__title",)
    inlines = [RightsShareInline]
