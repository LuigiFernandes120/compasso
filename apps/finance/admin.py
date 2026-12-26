"""Admin financeiro: só consulta, sem as despesas pessoais (docs/permissoes.md §1)."""

from django.contrib import admin

from apps.profiles.admin import ReadOnlyAdmin

from .models import Budget, Expense


@admin.register(Expense)
class ExpenseAdmin(ReadOnlyAdmin):
    list_display = ("description", "scope", "category", "amount", "date", "deleted_at")
    list_filter = ("scope", "category")
    search_fields = ("description",)
    # O link do admin para o arquivo apontaria para uma URL pública, que não existe.
    exclude = ("receipt",)

    def get_queryset(self, request):
        return Expense.all_objects.exclude(scope=Expense.Scope.PERSONAL)


@admin.register(Budget)
class BudgetAdmin(ReadOnlyAdmin):
    list_display = ("release", "category", "planned_amount")
    list_filter = ("category",)
    list_select_related = ("release",)
