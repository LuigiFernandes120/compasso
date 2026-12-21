"""Admin de colaboração: consulta para suporte, sem edição (docs/permissoes.md §1)."""

from django.contrib import admin

from apps.profiles.admin import ReadOnlyAdmin

from .models import ActivityLog, Comment, Invitation, Membership, Project


@admin.register(Project)
class ProjectAdmin(ReadOnlyAdmin):
    list_display = ("name", "deleted_at", "updated_at")
    search_fields = ("name",)

    def get_queryset(self, request):
        # O manager padrão esconde a lixeira; o suporte precisa ver tudo.
        return Project.all_objects.all()


@admin.register(Membership)
class MembershipAdmin(ReadOnlyAdmin):
    list_display = ("user", "role", "composition", "project", "created_at")
    list_filter = ("role",)
    list_select_related = ("user", "composition", "project")
    search_fields = ("user__email", "composition__title", "project__name")


@admin.register(Invitation)
class InvitationAdmin(ReadOnlyAdmin):
    list_display = ("email", "role", "status", "composition", "project", "expires_at")
    list_filter = ("status", "role")
    list_select_related = ("composition", "project")
    search_fields = ("email",)
    # O link é pessoal: nem o suporte precisa dele.
    exclude = ("token",)


@admin.register(Comment)
class CommentAdmin(ReadOnlyAdmin):
    list_display = ("author", "target_type", "target_id", "created_at", "edited_at")
    list_filter = ("target_type",)
    list_select_related = ("author",)
    search_fields = ("author__email",)


@admin.register(ActivityLog)
class ActivityLogAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "summary", "verb", "composition", "project")
    list_filter = ("verb",)
    list_select_related = ("composition", "project")
    search_fields = ("actor__email", "composition__title", "project__name")
