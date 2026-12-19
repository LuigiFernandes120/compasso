import pytest

from apps.core.search import icontains_unaccent
from apps.core.tests.testapp.models import Note

pytestmark = pytest.mark.django_db


@pytest.fixture
def notes():
    return {
        "coracao": Note.objects.create(title="Coração Partido"),
        "acao": Note.objects.create(title="Ação e Reação"),
        "outra": Note.objects.create(title="Noite Fria"),
    }


@pytest.mark.parametrize("term", ["coracao", "CORAÇÃO", "Coração", "coRaÇao", "partido"])
def test_ignores_accents_and_case(notes, term):
    result = icontains_unaccent(Note.objects.all(), "title", term)

    assert list(result) == [notes["coracao"]]


def test_accented_term_matches_plain_text():
    plain = Note.objects.create(title="Cancao sem acento")

    result = icontains_unaccent(Note.objects.all(), "title", "Canção")

    assert list(result) == [plain]


@pytest.mark.parametrize("term", ["", "   ", None])
def test_blank_term_returns_queryset_unchanged(notes, term):
    result = icontains_unaccent(Note.objects.all(), "title", term)

    assert result.count() == 3


def test_no_match(notes):
    assert not icontains_unaccent(Note.objects.all(), "title", "inexistente").exists()
