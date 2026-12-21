import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import ProtectedError
from django.http import Http404

from apps.compositions import services
from apps.compositions.models import Composition, Credit, LyricSection, Tag
from apps.compositions.services import CompositionError
from apps.profiles.services import create_artist_profile, create_participant
from apps.workflow.stages import Stage

from .factories import CompositionFactory

pytestmark = pytest.mark.django_db

SONG = [
    {"kind": "intro", "text": "La la"},
    {"kind": "verse", "label": "Verso 1", "text": "Primeiro"},
    {"kind": "chorus", "text": "Refrão"},
]


@pytest.fixture
def song(user):
    composition = CompositionFactory(by=user, title="Canção", tags=["rock"])
    services.set_lyrics(composition, SONG, by=user)
    return composition


def order(composition):
    return [(s.position, s.kind) for s in composition.lyric_sections.all()]


class TestComposition:
    def test_defaults(self, user):
        composition = CompositionFactory(by=user)

        assert composition.status == Composition.Status.DRAFT
        assert composition.current_stage == Stage.IDEA
        assert composition.created_by == user

    def test_create_normalizes_isrc_and_sets_relations(self, user):
        artist = create_artist_profile(owner=user, stage_name="Banda")

        composition = CompositionFactory(
            by=user, isrc="br-abc-24-00001", tags=["Pop"], artist_profiles=[artist]
        )

        assert composition.isrc == "BRABC2400001"
        assert list(composition.artist_profiles.all()) == [artist]
        assert [t.name for t in composition.tags.all()] == ["pop"]

    def test_invalid_create_leaves_nothing_behind(self, user):
        with pytest.raises(ValidationError):
            CompositionFactory(by=user, title="", tags=["nova"])

        assert not Composition.objects.exists() and not Tag.objects.exists()

    def test_update_keeps_what_was_not_sent(self, song):
        services.update_composition(song, title="Outro título", by=song.created_by)

        song.refresh_from_db()
        assert song.title == "Outro título"
        assert [t.name for t in song.tags.all()] == ["rock"]

    def test_trash_and_restore_keep_everything(self, song, user):
        services.add_credit(
            song, participant=create_participant(by=user, name="Bia"), role="composer", by=user
        )

        services.trash_composition(song, by=user)
        assert not Composition.objects.filter(pk=song.pk).exists()
        services.restore_composition(song, by=user)

        restored = Composition.objects.get(pk=song.pk)
        assert order(restored) == [(1, "intro"), (2, "verse"), (3, "chorus")]
        assert restored.credits.count() == 1 and restored.tags.count() == 1

    def test_only_owner_trashes_and_restores(self, song, user, other_user):
        with pytest.raises((Http404, PermissionDenied)):
            services.trash_composition(song, by=other_user)
        services.trash_composition(song, by=user)
        with pytest.raises((Http404, PermissionDenied)):
            services.restore_composition(song, by=other_user)
        assert Composition.all_objects.get(pk=song.pk).is_deleted


class TestTags:
    def test_normalizes_and_deduplicates(self, song):
        services.set_tags(song, ["#Rock", " rock ", "", "Voz  e Violão", "ROCK"])

        assert sorted(t.name for t in song.tags.all()) == ["rock", "voz e violão"]
        assert Tag.objects.filter(name="rock").count() == 1

    def test_replaces_previous_tags(self, song):
        services.set_tags(song, ["samba"])

        assert [t.name for t in song.tags.all()] == ["samba"]

    def test_slugs_stay_unique(self, song):
        services.set_tags(song, ["violão", "violao", "♪", "♫"])

        slugs = set(song.tags.values_list("slug", flat=True))
        assert slugs == {"violao", "violao-2", "tag", "tag-2"}


class TestLyrics:
    def test_set_lyrics_replaces_and_numbers_from_one(self, song):
        services.set_lyrics(song, [{"kind": "outro"}, {"kind": "verse"}], by=song.created_by)

        assert order(song) == [(1, "outro"), (2, "verse")]

    def test_set_lyrics_with_invalid_kind_changes_nothing(self, song):
        with pytest.raises(ValidationError):
            services.set_lyrics(song, [{"kind": "verse"}, {"kind": "solo"}], by=song.created_by)

        assert len(order(song)) == 3

    def test_add_goes_to_the_end(self, song):
        assert services.add_section(song, kind="outro", by=song.created_by).position == 4

    def test_first_section_of_empty_lyrics(self, user):
        assert (
            services.add_section(CompositionFactory(by=user), kind="intro", by=user).position == 1
        )

    def test_remove_closes_the_gap(self, song):
        services.remove_section(song.lyric_sections.get(kind="verse"), by=song.created_by)

        assert order(song) == [(1, "intro"), (2, "chorus")]

    def test_duplicate_goes_right_below(self, song):
        copy = services.duplicate_section(song.lyric_sections.get(kind="verse"), by=song.created_by)

        assert (copy.position, copy.label, copy.text) == (3, "Verso 1", "Primeiro")
        assert order(song) == [(1, "intro"), (2, "verse"), (3, "verse"), (4, "chorus")]

    def test_reorder(self, song):
        intro, verse, chorus = song.lyric_sections.all()

        services.reorder_sections(song, [chorus.pk, intro.pk, verse.pk], by=song.created_by)

        assert order(song) == [(1, "chorus"), (2, "intro"), (3, "verse")]

    @pytest.mark.parametrize("case", ["missing", "repeated", "foreign", "extra"])
    def test_invalid_order_changes_nothing(self, song, user, case):
        foreign = services.add_section(CompositionFactory(by=user), kind="verse", by=user).pk
        a, b, c = song.lyric_sections.values_list("pk", flat=True)
        ids = {
            "missing": [b, a],
            "repeated": [a, a, b],
            "foreign": [b, a, foreign],
            "extra": [a, b, c, foreign],
        }[case]

        with pytest.raises(CompositionError):
            services.reorder_sections(song, ids, by=user)

        assert order(song) == [(1, "intro"), (2, "verse"), (3, "chorus")]

    def test_editing_text_keeps_a_newer_position(self, song):
        stale = song.lyric_sections.get(kind="intro")
        ids = list(song.lyric_sections.values_list("pk", flat=True))
        services.reorder_sections(song, ids[::-1], by=song.created_by)

        services.update_section(stale, kind="intro", label="", text="Novo", by=song.created_by)

        stale.refresh_from_db()
        assert (stale.position, stale.text) == (3, "Novo")

    def test_lyric_changes_update_the_composition_date(self, song):
        before = song.updated_at

        services.add_section(song, kind="outro", by=song.created_by)

        assert Composition.objects.get(pk=song.pk).updated_at > before


class TestCredits:
    @pytest.fixture
    def participant(self, user):
        return create_participant(by=user, name="Bia")

    def test_same_person_can_have_several_roles_once_each(self, user, song, participant):
        services.add_credit(song, participant=participant, role="composer", by=user)
        credit = services.add_credit(song, participant=participant, role="performer", by=user)

        with pytest.raises(CompositionError, match="já tem o crédito"):
            services.add_credit(song, participant=participant, role="composer", by=user)

        assert str(credit) == "Bia (Intérprete)"
        assert song.credits.count() == 2

    def test_credited_participant_is_protected(self, user, song, participant):
        credit = services.add_credit(song, participant=participant, role="composer", by=user)
        with pytest.raises(ProtectedError):
            participant.delete()

        services.remove_credit(credit, by=user)
        participant.delete()
        assert not Credit.objects.exists()


def test_strings(song):
    assert str(song) == "Canção"
    assert str(song.tags.get()) == "rock"
    assert [str(s) for s in LyricSection.objects.all()] == ["Intro", "Verso 1", "Refrão"]
    assert [stage.number for stage in Stage] == list(range(1, 10))
