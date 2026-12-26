"""Admin de direitos: só consulta. Divisões e receitas mudam pelos serviços."""

from django.contrib import admin

from apps.profiles.admin import ReadOnlyAdmin

from .models import RevenueDistribution, RevenueEntry, RightsShare, RightsSplit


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


class RevenueDistributionInline(admin.TabularInline):
    model = RevenueDistribution
    extra = 0
    # Sem o comprovante: o link do admin apontaria para uma URL pública, que não existe.
    fields = ("participant", "percentage", "amount", "amount_brl", "status", "paid_at")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(RevenueEntry)
class RevenueEntryAdmin(ReadOnlyAdmin):
    list_display = ("composition", "revenue_type", "platform", "period_start", "net", "currency")
    list_filter = ("revenue_type", "currency", "platform")
    list_select_related = ("composition", "platform")
    search_fields = ("composition__title",)
    inlines = [RevenueDistributionInline]
