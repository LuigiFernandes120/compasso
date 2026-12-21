from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ReleasesConfig(AppConfig):
    # O app vive dentro do pacote "apps", por isso o nome completo e o label curto
    # (o label é usado em AUTH_USER_MODEL, migrations e permissões do Admin).
    name = "apps.releases"
    label = "releases"
    verbose_name = _("Lançamentos")

    def ready(self):
        from apps.core import media
        from apps.core.trash import registry
        from apps.projects.permissions import can, register_policy

        from . import search, services, signals  # noqa: F401  (signals: conecta os receptores)
        from .models import Release
        from .permissions import ReleaseAction, allowed_actions, owned_q

        register_policy(Release, view=ReleaseAction.VIEW, allowed_actions=allowed_actions)
        search.register()
        # Como a dos projetos, a capa só é servida a quem vê o lançamento.
        media.register_image(
            "release",
            lambda pk: Release.objects.get(pk=pk).cover,
            queryset_for=lambda user: Release.objects.visible_to(user),
        )
        registry.register(
            Release,
            label=_("Lançamentos"),
            queryset_for=lambda user: Release.all_objects.deleted().filter(owned_q(user)),
            can_restore=lambda user, obj: can(user, ReleaseAction.DELETE, obj),
            restore=lambda obj, user: services.restore_release(obj, by=user),
        )
