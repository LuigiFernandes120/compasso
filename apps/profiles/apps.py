from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ProfilesConfig(AppConfig):
    # O app vive dentro do pacote "apps", por isso o nome completo e o label curto
    # (o label é usado em AUTH_USER_MODEL, migrations e permissões do Admin).
    name = "apps.profiles"
    label = "profiles"
    verbose_name = _("Perfis")

    def ready(self):
        from apps.core import media
        from apps.core.trash import registry

        from . import search, signals  # noqa: F401  (signals: conecta os receptores)
        from .models import ArtistMember, ArtistProfile, Profile

        # Imagens servidas por /midia/imagem/<tipo>/<id>/ (só para usuários logados).
        media.register_image("avatar", lambda pk: Profile.objects.get(pk=pk).avatar)
        # `objects` exclui a lixeira: a foto de um perfil excluído deixa de ser servida.
        media.register_image("artist", lambda pk: ArtistProfile.objects.get(pk=pk).photo)

        # Lixeira (fase 01): só o responsável vê e restaura os próprios perfis excluídos.
        def owner_trash(user):
            return ArtistProfile.all_objects.deleted().filter(
                memberships__user=user, memberships__role=ArtistMember.Role.OWNER
            )

        def owner_can_restore(user, artist):
            return artist.memberships.filter(user=user, role=ArtistMember.Role.OWNER).exists()

        registry.register(
            ArtistProfile,
            label=_("Perfis artísticos"),
            queryset_for=owner_trash,
            can_restore=owner_can_restore,
        )
        search.register()

        from apps.projects.permissions import register_policy

        from .permissions import ArtistAction, allowed_artist_actions

        register_policy(
            ArtistProfile,
            view=ArtistAction.VIEW_METRICS,
            allowed_actions=allowed_artist_actions,
        )
