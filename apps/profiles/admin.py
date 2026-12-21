"""
Admin dos perfis (D-010).

- `Genre` é editável: a lista de gêneros é mantida pelo administrador.
- Perfis, perfis artísticos, vínculos e participantes ficam **somente leitura**: são
  dados das pessoas, alterados por elas na interface. Os campos de moderação dos perfis
  públicos chegam na fase 18.
"""

from django.contrib import admin

from .models import (
    ArtistMember,
    ArtistProfile,
    Genre,
    ManagerLink,
    Participant,
    PlatformLink,
    Profile,
)


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


class ReadOnlyAdmin(admin.ModelAdmin):
    """Consulta para suporte: sem criar, alterar ou apagar pelo Admin."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ArtistMemberInline(admin.TabularInline):
    model = ArtistMember
    extra = 0
    fields = ("user", "role", "created_at")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(ArtistProfile)
class ArtistProfileAdmin(ReadOnlyAdmin):
    list_display = ("stage_name", "slug", "is_public", "deleted_at", "created_at")
    list_filter = ("is_public",)
    search_fields = ("stage_name", "slug")
    inlines = [ArtistMemberInline]

    def get_queryset(self, request):
        # O manager padrão esconde a lixeira; o suporte precisa ver tudo.
        return ArtistProfile.all_objects.all()


@admin.register(Participant)
class ParticipantAdmin(ReadOnlyAdmin):
    list_display = ("name", "email", "user", "created_by", "created_at")
    search_fields = ("name", "email")


@admin.register(ManagerLink)
class ManagerLinkAdmin(ReadOnlyAdmin):
    list_display = ("artist_profile", "manager", "status", "created_at", "responded_at")
    list_filter = ("status",)


@admin.register(Profile)
class ProfileAdmin(ReadOnlyAdmin):
    list_display = ("user", "display_name", "functions")
    search_fields = ("user__email", "display_name")


@admin.register(PlatformLink)
class PlatformLinkAdmin(ReadOnlyAdmin):
    list_display = ("platform", "url", "artist_profile", "release", "composition")
    list_filter = ("platform",)
    list_select_related = ("platform", "artist_profile", "release", "composition")
    search_fields = ("url",)
