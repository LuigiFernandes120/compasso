"""
Admin dos perfis (D-010).

- `Genre` é editável: a lista de gêneros é mantida pelo administrador.
- Perfis, perfis artísticos, vínculos e participantes ficam **somente leitura**: são
  dados das pessoas, alterados por elas na interface. A exceção é a moderação da página
  pública, feita por ações: ocultar exige um motivo e avisa o responsável, o que uma edição
  direta dos campos deixaria escapar.
"""

from django.contrib import admin, messages
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.template.response import TemplateResponse
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from . import services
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
    list_display = (
        "stage_name",
        "slug",
        "is_public",
        "moderated_hidden",
        "deleted_at",
        "created_at",
    )
    list_filter = ("is_public", "moderated_hidden")
    search_fields = ("stage_name", "slug")
    inlines = [ArtistMemberInline]
    actions = ["hide_artists", "unhide_artists"]

    def has_moderate_permission(self, request):
        # `has_change_permission` é sempre falso aqui; a permissão do Django continua valendo
        # para decidir quem, da equipe, modera.
        return request.user.has_perm("profiles.change_artistprofile")

    @admin.action(description=_("Ocultar perfis selecionados"), permissions=["moderate"])
    def hide_artists(self, request, queryset):
        """Primeiro mostra a página que pede o motivo; oculta quando ela volta preenchida."""
        note = request.POST.get("note", "").strip()
        if note:
            for artist in queryset:
                services.hide_artist(artist, note=note, by=request.user)
            count = len(queryset)
            self.message_user(
                request,
                ngettext("%(count)d perfil ocultado.", "%(count)d perfis ocultados.", count)
                % {"count": count},
                messages.SUCCESS,
            )
            return None
        context = {
            **self.admin_site.each_context(request),
            "title": _("Ocultar perfis públicos"),
            "opts": self.model._meta,
            "artists": queryset,
            "checkbox_name": ACTION_CHECKBOX_NAME,
            "missing_note": "note" in request.POST,
        }
        return TemplateResponse(request, "admin/profiles/hide_artists.html", context)

    @admin.action(description=_("Reexibir perfis selecionados"), permissions=["moderate"])
    def unhide_artists(self, request, queryset):
        hidden = list(queryset.filter(moderated_hidden=True))
        for artist in hidden:
            services.unhide_artist(artist, by=request.user)
        self.message_user(
            request,
            ngettext(
                "%(count)d perfil liberado. A pessoa responsável decide se publica de novo.",
                "%(count)d perfis liberados. As pessoas responsáveis decidem se publicam de novo.",
                len(hidden),
            )
            % {"count": len(hidden)},
            messages.SUCCESS,
        )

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
