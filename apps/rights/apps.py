from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class RightsConfig(AppConfig):
    # O app vive dentro do pacote "apps", por isso o nome completo e o label curto
    # (o label é usado em AUTH_USER_MODEL, migrations e permissões do Admin).
    name = "apps.rights"
    label = "rights"
    verbose_name = _("Direitos e royalties")

    def ready(self):
        from apps.compositions.tabs import CompositionTab, register_tab
        from apps.projects.permissions import Action

        from . import revenue_views, signals, views  # noqa: F401

        register_tab(
            CompositionTab(
                slug="direitos",
                label=_("Direitos"),
                icon="file-earmark-text",
                template="rights/partials/tab.html",
                context=views.tab_context,
                order=67,
                action=Action.VIEW_RIGHTS,
            )
        )
        register_tab(
            CompositionTab(
                slug="receitas",
                label=_("Receitas"),
                icon="cash-coin",
                template="rights/partials/revenue_tab.html",
                context=revenue_views.tab_context,
                order=68,
                action=Action.VIEW_FINANCE,
            )
        )
