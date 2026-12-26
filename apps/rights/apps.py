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

        from . import views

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
