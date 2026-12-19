import importlib

import pytest
from django.apps import apps as django_apps
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.profiles.models import ArtistMember, Function, Genre, Profile
from apps.profiles.services import create_artist_profile

pytestmark = pytest.mark.django_db


def test_signal_creates_profile_with_display_name():
    user = User.objects.create_user("nova@exemplo.com", "x", full_name="Nova Pessoa")

    assert user.profile.display_name == "Nova Pessoa"
    assert Profile.objects.filter(user=user).count() == 1


def test_signal_does_not_duplicate_on_save(user):
    user.full_name = "Outro Nome"
    user.save()

    assert Profile.objects.filter(user=user).count() == 1


def test_backfill_migration_creates_missing_profiles(user, other_user):
    Profile.objects.filter(user=user).delete()
    backfill = importlib.import_module("apps.profiles.migrations.0003_backfill_profiles").backfill

    backfill(django_apps, None)

    assert Profile.objects.get(user=user).display_name == "Ana Souza"
    assert Profile.objects.filter(user=other_user).count() == 1


def test_profile_name_and_functions(user):
    profile = user.profile
    profile.display_name = ""
    profile.functions = [Function.COMPOSER, Function.PRODUCER]

    assert profile.name == "Ana Souza"
    assert str(profile) == "Ana Souza"
    assert profile.get_functions_display() == ["Compositor(a)", "Produtor(a)"]
    assert profile.avatar_url == ""


def test_genres_are_seeded():
    names = set(Genre.objects.values_list("name", flat=True))

    assert {"Rock", "MPB", "Forró", "Rap/Hip-hop", "Lo-fi", "Outros"} <= names
    assert len(names) >= 21
    assert Genre.objects.get(name="Forró").slug == "forro"
    assert str(Genre.objects.get(name="Rock")) == "Rock"


def test_database_blocks_second_owner(user, other_user):
    artist = create_artist_profile(owner=user, stage_name="Banda")

    with pytest.raises(IntegrityError), transaction.atomic():
        ArtistMember.objects.create(
            artist_profile=artist, user=other_user, role=ArtistMember.Role.OWNER
        )


def test_database_blocks_duplicate_membership(user):
    artist = create_artist_profile(owner=user, stage_name="Banda")

    with pytest.raises(IntegrityError), transaction.atomic():
        ArtistMember.objects.create(artist_profile=artist, user=user)


def test_str_representations(user):
    artist = create_artist_profile(owner=user, stage_name="Banda Azul")
    member = artist.memberships.get()

    assert str(artist) == "Banda Azul"
    assert "Responsável" in str(member)
    assert artist.photo_url == ""
