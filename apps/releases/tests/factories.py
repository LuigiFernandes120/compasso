"""Atalhos para montar artistas e lançamentos nos testes, sempre pela camada de serviços."""

import factory

from apps.accounts.tests.factories import UserFactory
from apps.profiles.models import ArtistMember
from apps.profiles.services import accept_link, create_artist_profile, invite_manager
from apps.releases import services


class ReleaseFactory(factory.Factory):
    """`ReleaseFactory(by=user, tracks=[song], ...)`; sem `artist_profile`, cria um."""

    class Meta:
        model = dict

    title = factory.Sequence(lambda n: f"Disco {n}")
    by = factory.SubFactory(UserFactory)

    @classmethod
    def _create(cls, model_class, *args, by, tracks=(), **kwargs):
        if "artist_profile" not in kwargs:
            kwargs["artist_profile"] = create_artist_profile(owner=by, stage_name="Banda Azul")
        release = services.create_release(by=by, **kwargs)
        if tracks:
            services.set_tracklist(release, tracks, by=by)
        return release


def join_artist(artist, user, role=ArtistMember.Role.MEMBER) -> ArtistMember:
    return ArtistMember.objects.create(artist_profile=artist, user=user, role=role)


def manage(artist, manager, *, by, **flags):
    """Vínculo de empresário já aceito."""
    return accept_link(invite_manager(artist, email=manager.email, by=by, **flags), by=manager)
