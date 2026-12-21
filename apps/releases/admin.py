"""Admin de lançamentos: consulta para suporte, sem edição (docs/permissoes.md §1)."""

from django.contrib import admin

from apps.profiles.admin import ReadOnlyAdmin

from .models import Release, ReleaseTrack


class ReleaseTrackInline(admin.TabularInline):
    model = ReleaseTrack
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Release)
class ReleaseAdmin(ReadOnlyAdmin):
    list_display = ("title", "artist_profile", "kind", "status", "release_date", "deleted_at")
    list_filter = ("status", "kind")
    list_select_related = ("artist_profile",)
    search_fields = ("title", "upc", "artist_profile__stage_name")
    inlines = [ReleaseTrackInline]

    def get_queryset(self, request):
        # O manager padrão esconde a lixeira; o suporte precisa ver tudo.
        return Release.all_objects.all()
