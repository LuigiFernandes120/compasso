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
        from apps.projects.permissions import Action, Role, can, role_q
        from apps.projects.services import register_comment_target

        from . import search, selectors, services, signals, views  # noqa: F401  (signals: conecta os receptores)
        from .models import Attachment, Composition
        from .tabs import CompositionTab, register_tab

        search.register()
        register_comment_target("composition", selectors.composition_comment_target)
        register_comment_target("attachment", selectors.attachment_comment_target)

        registry.register(
            Composition,
            label=_("Composições"),
            queryset_for=lambda user: Composition.all_objects.deleted().filter(
                role_q(user, Role.OWNER)
            ),
            can_restore=lambda user, obj: can(user, Action.RESTORE, obj),
            restore=lambda obj, user: services.restore_composition(obj, by=user),
        )

        # Restaurar é ação do dono da composição, mesmo que outra pessoa tenha enviado o
        # arquivo. Se a própria composição está na lixeira, é ela que deve ser restaurada:
        # seus arquivos não aparecem soltos.
        registry.register(
            Attachment,
            label=_("Arquivos"),
            queryset_for=lambda user: (
                Attachment.all_objects.deleted()
                .filter(composition__in=Composition.objects.filter(role_q(user, Role.OWNER)))
                .select_related("composition")
            ),
            can_restore=lambda user, obj: can(user, Action.RESTORE, obj.composition),
            restore=lambda obj, user: services.restore_attachment(obj, by=user),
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
        register_tab(
            CompositionTab(
                slug="arquivos",
                label=_("Arquivos"),
                icon="paperclip",
                template="compositions/partials/tab_files.html",
                context=views.files_context,
                order=30,
            )
        )
        register_tab(
            CompositionTab(
                slug="versoes",
                label=_("Versões"),
                icon="clock-history",
                template="compositions/partials/tab_versions.html",
                context=views.versions_context,
                order=40,
            )
        )
        register_tab(
            CompositionTab(
                slug="comentarios",
                label=_("Comentários"),
                icon="chat-left-text",
                template="compositions/partials/tab_comments.html",
                context=views.comments_context,
                order=70,
            )
        )
        register_tab(
            CompositionTab(
                slug="atividade",
                label=_("Atividade"),
                icon="activity",
                template="compositions/partials/tab_activity.html",
                context=views.activity_context,
                order=80,
            )
        )
        register_tab(
            CompositionTab(
                slug="compartilhamento",
                label=_("Compartilhamento"),
                icon="people",
                template="compositions/partials/tab_sharing.html",
                context=views.sharing_tab_context,
                order=90,
            )
        )
