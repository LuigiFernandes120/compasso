import pytest
from django.core.exceptions import PermissionDenied

from apps.accounts.tests.factories import UserFactory
from apps.profiles import services
from apps.profiles.models import ArtistMember, ArtistProfile, Genre
from apps.profiles.services import ProfileError, create_artist_profile, unique_artist_slug

pytestmark = pytest.mark.django_db


def _owners(artist):
    return list(artist.memberships.filter(role=ArtistMember.Role.OWNER))


def test_create_sets_owner_slug_and_genres(user):
    rock = Genre.objects.get(name="Rock")

    artist = create_artist_profile(owner=user, stage_name="Banda Azul", genres=[rock])

    assert artist.slug == "banda-azul"
    assert [m.user for m in _owners(artist)] == [user]
    assert list(artist.genres.all()) == [rock]


def test_same_name_gets_different_slugs(user, other_user):
    first = create_artist_profile(owner=user, stage_name="Coração Valente")
    second = create_artist_profile(owner=other_user, stage_name="Coração Valente")
    third = create_artist_profile(owner=user, stage_name="CORAÇÃO valente")

    assert [first.slug, second.slug, third.slug] == [
        "coracao-valente",
        "coracao-valente-2",
        "coracao-valente-3",
    ]


def test_slug_considers_trashed_profiles(user):
    trashed = create_artist_profile(owner=user, stage_name="Fantasma")
    trashed.soft_delete()

    assert unique_artist_slug("Fantasma") == "fantasma-2"


@pytest.mark.parametrize("name", ["Admin", "API", "conta", "Painel", "mídia", "a"])
def test_reserved_words_are_never_used_as_slug(name):
    slug = unique_artist_slug(name)

    assert slug not in services.RESERVED_SLUGS
    assert slug.endswith("-2")


@pytest.mark.parametrize("name", ["!!!", "   ", "🎸🎸"])
def test_name_without_letters_gets_fallback_slug(name):
    assert unique_artist_slug(name) == "artista"


def test_slug_is_kept_when_name_changes(user):
    artist = create_artist_profile(owner=user, stage_name="Nome Antigo")
    artist.stage_name = "Nome Novo"
    artist.save()

    assert ArtistProfile.objects.get(pk=artist.pk).slug == "nome-antigo"


def test_add_member_requires_existing_active_user(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")

    member = services.add_member(artist, email="BRUNO@exemplo.com", by=user)

    assert member.user == other_user and member.role == ArtistMember.Role.MEMBER
    with pytest.raises(ProfileError, match="Não há conta"):
        services.add_member(artist, email="ninguem@exemplo.com", by=user)
    with pytest.raises(ProfileError, match="já é membro"):
        services.add_member(artist, email="bruno@exemplo.com", by=user)
    inactive = UserFactory(email="inativo@exemplo.com", is_active=False)
    with pytest.raises(ProfileError, match="Não há conta"):
        services.add_member(artist, email=inactive.email, by=user)


def test_only_owner_adds_or_removes_members(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")
    member = services.add_member(artist, email=other_user.email, by=user)
    third = UserFactory()

    with pytest.raises(PermissionDenied):
        services.add_member(artist, email=third.email, by=other_user)
    with pytest.raises(PermissionDenied):
        services.remove_member(artist, member, by=other_user)


def test_remove_member_and_owner_protection(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")
    member = services.add_member(artist, email=other_user.email, by=user)
    owner = _owners(artist)[0]

    with pytest.raises(ProfileError, match="responsável não pode ser removido"):
        services.remove_member(artist, owner, by=user)
    services.remove_member(artist, member, by=user)

    assert not artist.memberships.filter(user=other_user).exists()


def test_remove_member_of_other_profile_fails(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")
    other = create_artist_profile(owner=user, stage_name="Outra")
    foreign = services.add_member(other, email=other_user.email, by=user)

    with pytest.raises(ProfileError):
        services.remove_member(artist, foreign, by=user)


def test_leave(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")
    services.add_member(artist, email=other_user.email, by=user)

    with pytest.raises(ProfileError, match="não pode sair"):
        services.leave_artist(artist, user)
    services.leave_artist(artist, other_user)
    with pytest.raises(ProfileError, match="não é membro"):
        services.leave_artist(artist, other_user)


def test_transfer_keeps_exactly_one_owner(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")
    services.add_member(artist, email=other_user.email, by=user)

    services.transfer_ownership(artist, other_user, by=user)

    owners = _owners(artist)
    assert [m.user for m in owners] == [other_user]
    assert artist.memberships.get(user=user).role == ArtistMember.Role.MEMBER


def test_transfer_rules(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")
    outsider = UserFactory()

    with pytest.raises(ProfileError, match="precisa ser membro"):
        services.transfer_ownership(artist, outsider, by=user)
    with pytest.raises(ProfileError, match="já é a pessoa responsável"):
        services.transfer_ownership(artist, user, by=user)
    services.add_member(artist, email=other_user.email, by=user)
    with pytest.raises(PermissionDenied):
        services.transfer_ownership(artist, user, by=other_user)
    assert [m.user for m in _owners(artist)] == [user]


def test_trash_and_restore(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")
    services.add_member(artist, email=other_user.email, by=user)

    with pytest.raises(PermissionDenied):
        services.trash_artist(artist, by=other_user)
    services.trash_artist(artist, by=user)
    assert not ArtistProfile.objects.filter(pk=artist.pk).exists()

    with pytest.raises(PermissionDenied):
        services.restore_artist(artist, by=other_user)
    services.restore_artist(artist, by=user)
    assert ArtistProfile.objects.filter(pk=artist.pk).exists()


def test_trash_registry_entry(user, other_user):
    from apps.core.trash import registry

    artist = create_artist_profile(owner=user, stage_name="Banda")
    services.add_member(artist, email=other_user.email, by=user)
    artist.soft_delete()
    entry = registry.get(ArtistProfile)

    assert list(entry.queryset_for(user)) == [artist]
    assert list(entry.queryset_for(other_user)) == []
    assert entry.can_restore(user, artist) is True
    assert entry.can_restore(other_user, artist) is False


def test_slug_collision_retry(user, monkeypatch):
    create_artist_profile(owner=user, stage_name="Banda")
    calls = iter(["banda", "banda-2"])
    # Simula uma corrida: a 1ª geração devolve um slug que acabou de ser usado.
    monkeypatch.setattr(services, "unique_artist_slug", lambda name: next(calls))

    artist = create_artist_profile(owner=user, stage_name="Banda")

    assert artist.slug == "banda-2"


def test_slug_collision_gives_up(user, monkeypatch):
    create_artist_profile(owner=user, stage_name="Banda")
    monkeypatch.setattr(services, "unique_artist_slug", lambda name: "banda")

    with pytest.raises(ProfileError):
        create_artist_profile(owner=user, stage_name="Banda")
