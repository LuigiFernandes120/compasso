"""Admin de composições: consulta para suporte, sem edição (docs/permissoes.md §1)."""

from django.contrib import admin

from apps.profiles.admin import ReadOnlyAdmin

from .models import Composition, Credit, LyricSection


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class CreditInline(ReadOnlyInline):
    model = Credit
    fields = ("participant", "role")


class LyricSectionInline(ReadOnlyInline):
    model = LyricSection
    fields = ("position", "kind", "label", "text")


@admin.register(Composition)
class CompositionAdmin(ReadOnlyAdmin):
    list_display = ("title", "created_by", "status", "current_stage", "deleted_at", "updated_at")
    list_filter = ("status", "current_stage")
    list_select_related = ("created_by",)
    search_fields = ("title", "created_by__email", "isrc")
    inlines = [CreditInline, LyricSectionInline]

    def get_queryset(self, request):
        # O manager padrão esconde a lixeira; o suporte precisa ver tudo.
        return Composition.all_objects.all()
