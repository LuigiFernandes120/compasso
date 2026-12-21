from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class WorkflowConfig(AppConfig):
    # O app vive dentro do pacote "apps", por isso o nome completo e o label curto
    # (o label é usado em AUTH_USER_MODEL, migrations e permissões do Admin).
    name = "apps.workflow"
    label = "workflow"
    verbose_name = _("Fluxo de produção")

    def ready(self):
        from apps.compositions.models import Composition
        from apps.compositions.tabs import CompositionTab, register_tab
        from apps.core.trash import registry
        from apps.projects.permissions import Action, action_q, can
        from apps.projects.services import register_comment_target

        from . import services, views
        from .models import Task
        from .selectors import task_comment_target

        register_comment_target("task", task_comment_target)
        # Como nos arquivos: restaurar é do proprietário da composição, e as tarefas de uma
        # composição que está na lixeira não aparecem soltas.
        registry.register(
            Task,
            label=_("Tarefas"),
            queryset_for=lambda user: (
                Task.all_objects.deleted()
                .filter(composition__in=Composition.objects.filter(action_q(user, Action.RESTORE)))
                .select_related("composition")
            ),
            can_restore=lambda user, obj: can(user, Action.RESTORE, obj.composition),
            restore=lambda obj, user: services.restore_task(obj, by=user),
        )
        register_tab(
            CompositionTab(
                slug="fluxo",
                label=_("Fluxo"),
                icon="signpost-split",
                template="workflow/partials/tab_flow.html",
                context=views.flow_context,
                order=50,
            )
        )
        register_tab(
            CompositionTab(
                slug="tarefas",
                label=_("Tarefas"),
                icon="kanban",
                template="workflow/partials/tab_tasks.html",
                context=views.tasks_context,
                order=60,
            )
        )
