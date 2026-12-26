from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class FinanceConfig(AppConfig):
    # O app vive dentro do pacote "apps", por isso o nome completo e o label curto
    # (o label é usado em AUTH_USER_MODEL, migrations e permissões do Admin).
    name = "apps.finance"
    label = "finance"
    verbose_name = _("Financeiro")

    def ready(self):
        from apps.core.trash import registry
        from apps.projects.permissions import can, register_policy

        from . import services, signals  # noqa: F401  (signals: conecta os receptores)
        from .models import Expense
        from .permissions import ExpenseAction, allowed_expense_actions
        from .selectors import expenses_in_trash

        register_policy(Expense, view=ExpenseAction.VIEW, allowed_actions=allowed_expense_actions)
        registry.register(
            Expense,
            label=_("Despesas"),
            queryset_for=expenses_in_trash,
            can_restore=lambda user, obj: can(user, ExpenseAction.DELETE, obj),
            restore=lambda obj, user: services.restore_expense(obj, user=user),
        )
