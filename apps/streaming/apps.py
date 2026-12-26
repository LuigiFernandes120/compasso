from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class StreamingConfig(AppConfig):
    # O app vive dentro do pacote "apps", por isso o nome completo e o label curto
    # (o label é usado em AUTH_USER_MODEL, migrations e permissões do Admin).
    name = "apps.streaming"
    label = "streaming"
    verbose_name = _("Streaming")

    def ready(self):
        from apps.compositions.tabs import CompositionTab, register_tab

        from . import signals, views  # noqa: F401  (signals: só conecta os receptores)
        from .providers.stub import register_stubs

        register_tab(
            CompositionTab(
                slug="metricas",
                label=_("Métricas"),
                icon="graph-up",
                template="streaming/partials/metrics_panel.html",
                context=views.composition_metrics_context,
                order=65,
            )
        )
        register_stubs()
