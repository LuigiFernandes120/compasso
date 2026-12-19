from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ProjectsConfig(AppConfig):
    # O app vive dentro do pacote "apps", por isso o nome completo e o label curto
    # (o label é usado em AUTH_USER_MODEL, migrations e permissões do Admin).
    name = "apps.projects"
    label = "projects"
    verbose_name = _("Projetos e colaboração")
