"""Admin do fluxo de produção: consulta para suporte, sem edição (docs/permissoes.md §1)."""

from django.contrib import admin

from apps.profiles.admin import ReadOnlyAdmin

from .models import StageChange, Task


@admin.register(StageChange)
class StageChangeAdmin(ReadOnlyAdmin):
    list_display = ("composition", "from_stage", "to_stage", "changed_by", "changed_at")
    list_filter = ("to_stage",)
    list_select_related = ("composition", "changed_by")
    search_fields = ("composition__title",)


@admin.register(Task)
class TaskAdmin(ReadOnlyAdmin):
    list_display = ("title", "composition", "assignee", "status", "due_date", "deleted_at")
    list_filter = ("status", "priority")
    list_select_related = ("composition", "assignee")
    search_fields = ("title", "composition__title", "assignee__email")

    def get_queryset(self, request):
        # O manager padrão esconde a lixeira; o suporte precisa ver tudo.
        return Task.all_objects.all()
