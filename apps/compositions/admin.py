"""Admin de composições: consulta para suporte, sem edição (docs/permissoes.md §1)."""

from django.contrib import admin, messages
from django.utils.translation import gettext_lazy as _

from apps.profiles.admin import ReadOnlyAdmin
from apps.projects.permissions import Role

from .models import Attachment, AttachmentVersion, Composition, Credit, LyricSection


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

    actions = ["trash_compositions", "restore_compositions"]

    def get_queryset(self, request):
        # O manager padrão esconde a lixeira; o suporte precisa ver tudo.
        return Composition.all_objects.all()

    def has_trash_permission(self, request):
        return request.user.is_superuser

    @admin.action(description=_("Enviar para a lixeira"), permissions=["trash"])
    def trash_compositions(self, request, queryset):
        """
        A única exceção ao "somente leitura": socorro a quem perdeu uma música, ou retirada
        de conteúdo. Não passa pelo serviço, que exige ser dono; por isso o registro fica no
        histórico do Admin, e não na atividade que os membros leem.
        """
        found = list(queryset.alive())
        for composition in found:
            composition.soft_delete()
            self.log_change(request, composition, _("Enviada para a lixeira pelo Admin."))
        self.message_user(request, _("Enviadas para a lixeira: %(n)d.") % {"n": len(found)})

    @admin.action(description=_("Restaurar da lixeira"), permissions=["trash"])
    def restore_compositions(self, request, queryset):
        # Sem dono (conta excluída), ninguém teria como cuidar dela depois de restaurada.
        found = list(queryset.deleted().filter(memberships__role=Role.OWNER))
        skipped = queryset.deleted().count() - len(found)
        for composition in found:
            composition.restore()
            self.log_change(request, composition, _("Restaurada da lixeira pelo Admin."))
        self.message_user(request, _("Restauradas: %(n)d.") % {"n": len(found)})
        if skipped:
            self.message_user(
                request,
                _("Não restauradas, porque a conta dona foi excluída: %(n)d.") % {"n": skipped},
                messages.WARNING,
            )


class AttachmentVersionInline(ReadOnlyInline):
    model = AttachmentVersion
    # Sem o arquivo: o link do admin apontaria para uma URL pública, que não existe.
    fields = ("number", "original_name", "size", "mime", "uploaded_by", "created_at")
    readonly_fields = fields


@admin.register(Attachment)
class AttachmentAdmin(ReadOnlyAdmin):
    list_display = ("title", "category", "composition", "created_by", "deleted_at")
    list_filter = ("category",)
    list_select_related = ("composition", "created_by")
    search_fields = ("title", "composition__title")
    inlines = [AttachmentVersionInline]

    def get_queryset(self, request):
        # O manager padrão esconde a lixeira; o suporte precisa ver tudo.
        return Attachment.all_objects.all()
