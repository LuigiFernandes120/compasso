from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ProjectsConfig(AppConfig):
    # O app vive dentro do pacote "apps", por isso o nome completo e o label curto
    # (o label é usado em AUTH_USER_MODEL, migrations e permissões do Admin).
    name = "apps.projects"
    label = "projects"
    verbose_name = _("Projetos e colaboração")

    def ready(self):
        from apps.core import media
        from apps.core.trash import registry

        from . import search, services, signals  # noqa: F401  (signals: conecta os receptores)
        from .models import Project
        from .permissions import Action, Role, can, project_role_q

        search.register()
        # Ao contrário das fotos de perfil, a capa só é servida a quem vê o projeto.
        media.register_image(
            "project",
            lambda pk: Project.objects.get(pk=pk).cover,
            queryset_for=lambda user: Project.objects.visible_to(user),
        )
        registry.register(
            Project,
            label=_("Projetos"),
            queryset_for=lambda user: Project.all_objects.deleted().filter(
                project_role_q(user, Role.OWNER)
            ),
            can_restore=lambda user, obj: can(user, Action.RESTORE, obj),
            restore=lambda obj, user: services.restore_project(obj, by=user),
        )
