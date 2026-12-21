from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CompositionsConfig(AppConfig):
    # O app vive dentro do pacote "apps", por isso o nome completo e o label curto
    # (o label é usado em AUTH_USER_MODEL, migrations e permissões do Admin).
    name = "apps.compositions"
    label = "compositions"
    verbose_name = _("Composições")

    def ready(self):
        from apps.core.trash import registry
        from apps.projects.permissions import Action, can

        from . import search, views
        from .models import Composition
        from .tabs import CompositionTab, register_tab

        search.register()

        # Na fase 04 "quem criou" é o único dono; a fase 07 troca este filtro pelo papel.
        registry.register(
            Composition,
            label=_("Composições"),
            queryset_for=lambda user: Composition.all_objects.deleted().filter(created_by=user),
            can_restore=lambda user, obj: can(user, Action.RESTORE, obj),
        )

        register_tab(
            CompositionTab(
                slug="resumo",
                label=_("Resumo"),
                icon="info-circle",
                template="compositions/partials/tab_summary.html",
                context=views.summary_context,
                order=10,
            )
        )
        register_tab(
            CompositionTab(
                slug="letra",
                label=_("Letra"),
                icon="text-paragraph",
                template="compositions/partials/tab_lyrics.html",
                context=views.lyrics_context,
                order=20,
            )
        )
