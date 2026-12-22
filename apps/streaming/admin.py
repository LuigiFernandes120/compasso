"""
Admin de streaming.

Das plataformas, só nome e ícone mudam: o slug identifica a plataforma na importação, e
apagar uma já usada em métricas seria recusado pelo banco. Métricas são dados das pessoas:
o Admin só consulta.
"""

from django.contrib import admin

from apps.profiles.admin import ReadOnlyAdmin

from .models import MetricEntry, Platform


@admin.register(Platform)
class PlatformAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "icon")
    search_fields = ("name",)
    readonly_fields = ("slug",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MetricEntry)
class MetricEntryAdmin(ReadOnlyAdmin):
    list_display = ("period_start", "granularity", "metric", "value", "platform", "target")
    list_filter = ("platform", "metric", "granularity", "source")
    list_select_related = ("platform", "composition", "artist_profile")
    search_fields = ("composition__title", "artist_profile__stage_name")
    date_hierarchy = "period_start"
