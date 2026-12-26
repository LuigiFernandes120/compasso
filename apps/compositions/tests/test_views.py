import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.compositions import services, tabs
from apps.compositions.models import Composition, LyricSection
from apps.profiles.models import Genre
from apps.profiles.services import create_artist_profile, create_participant
from apps.projects import permissions
from apps.projects.permissions import Role

from .factories import CompositionFactory

pytestmark = pytest.mark.django_db

HX = {"HX-Request": "true"}
LIST = "/composicoes/"


@pytest.fixture
def song(user):
    composition = CompositionFactory(by=user, title="Coração", tags=["rock"], bpm=120)
    services.set_lyrics(
        composition,
        [
            {"kind": "intro", "text": "La la"},
            {"kind": "verse", "label": "Verso 1", "text": "Manhã de verão"},
            {"kind": "chorus", "text": "Refrão"},
        ],
        by=user,
    )
    return composition


@pytest.fixture
def section(song):
    return song.lyric_sections.get(kind="verse")


def url(name, *args):
    return reverse(f"compositions:{name}", args=args)


def titles(response):
    return [composition.title for composition in response.context["page_obj"]]


class TestAccess:
    """Quem não criou a composição recebe 404 em tudo, inclusive nos fragmentos HTMX."""

    def endpoints(self, song):
        section = song.lyric_sections.first()
        credit = services.add_credit(
            song,
            participant=create_participant(by=song.created_by, name="Bia"),
            role="composer",
            by=song.created_by,
        )
        return [
            ("get", url("detail", song.pk)),
            ("get", url("tab", song.pk, "letra")),
            ("get", url("edit", song.pk)),
            ("post", url("edit", song.pk)),
            ("post", url("trash", song.pk)),
            ("post", url("credit_add", song.pk)),
            ("post", url("credit_remove", song.pk, credit.pk)),
            ("get", url("lyrics_editor", song.pk)),
            ("get", url("lyrics_full", song.pk)),
            ("post", url("section_order", song.pk)),
            ("post", url("section_add", song.pk)),
            ("get", url("section", song.pk, section.pk)),
            ("post", url("section", song.pk, section.pk)),
            ("get", url("section_edit", song.pk, section.pk)),
            ("post", url("section_remove", song.pk, section.pk)),
            ("post", url("section_duplicate", song.pk, section.pk)),
        ]

    def test_other_user_gets_404_and_changes_nothing(self, song, other_user):
        client = Client()
        client.force_login(other_user)

        for method, path in self.endpoints(song):
            assert getattr(client, method)(path, headers=HX).status_code == 404, path

        song.refresh_from_db()
        assert not song.is_deleted
        assert song.lyric_sections.count() == 3 and song.credits.count() == 1

    def test_anonymous_goes_to_login(self, client, song):
        for method, path in self.endpoints(song):
            response = getattr(client, method)(path)
            assert response.status_code == 302 and "/conta/entrar/" in response.url, path

    def test_viewer_sees_but_cannot_edit(self, monkeypatch, song, auth_client):
        # Papel que só existirá na fase 07; aqui fixamos o 403 e a tela sem botões.
        monkeypatch.setattr(permissions, "effective_role", lambda user, obj: Role.VIEWER)

        page = auth_client.get(url("tab", song.pk, "letra"))
        assert "Manhã de verão" in page.text
        assert "Editar" not in page.text and "Adicionar seção" not in page.text
        assert "Adicionar" not in auth_client.get(url("detail", song.pk)).text
        assert auth_client.get(url("edit", song.pk)).status_code == 403
        assert auth_client.post(url("trash", song.pk)).status_code == 403

    def test_section_of_another_composition_is_404(self, auth_client, user, song, section):
        mine_too = CompositionFactory(by=user)

        response = auth_client.post(url("section_remove", mine_too.pk, section.pk))

        assert response.status_code == 404
        assert LyricSection.objects.filter(pk=section.pk).exists()


class TestList:
    def test_empty_state(self, auth_client):
        response = auth_client.get(LIST)

        assert "Nenhuma composição ainda." in response.text
        assert response.text.count(url("create")) >= 2

    def test_shows_only_mine(self, auth_client, song, other_user):
        CompositionFactory(by=other_user, title="De Outra Pessoa")

        response = auth_client.get(LIST)

        assert titles(response) == ["Coração"]
        assert "De Outra Pessoa" not in response.text

    @pytest.mark.parametrize("term", ["coracao", "CORAÇÃO", "manha de verao", "rock"])
    def test_text_filter_covers_title_lyrics_and_tags(self, auth_client, user, song, term):
        CompositionFactory(by=user, title="Outra")

        assert titles(auth_client.get(LIST, {"q": term})) == ["Coração"]

    def test_text_filter_does_not_repeat_results(self, auth_client, song):
        services.duplicate_section(song.lyric_sections.get(kind="verse"), by=song.created_by)

        assert titles(auth_client.get(LIST, {"q": "verao"})) == ["Coração"]

    def test_combined_filters(self, auth_client, user):
        rock, pop = Genre.objects.get(name="Rock"), Genre.objects.get(name="Pop")
        common = {"by": user, "status": "in_progress", "tags": ["verão"]}
        CompositionFactory(title="Certa", genre=rock, **common)
        CompositionFactory(title="Outro gênero", genre=pop, **common)
        CompositionFactory(title="Outra tag", genre=rock, by=user, status="in_progress")
        CompositionFactory(title="Outro status", genre=rock, by=user, tags=["verão"])
        released = CompositionFactory(title="Outra etapa", genre=rock, **common)
        Composition.objects.filter(pk=released.pk).update(current_stage="released")

        response = auth_client.get(
            LIST, {"status": "in_progress", "genre": rock.pk, "tag": "verao", "stage": "idea"}
        )

        assert titles(response) == ["Certa"]

    def test_invalid_filters_are_ignored(self, auth_client, song):
        params = {"status": "x", "stage": "x", "genre": "x", "tag": "x", "sort": "x"}

        assert titles(auth_client.get(LIST, params)) == ["Coração"]

    def test_no_results(self, auth_client, song):
        assert "Nenhuma composição encontrada." in auth_client.get(LIST, {"q": "zzz"}).text

    @pytest.mark.parametrize(
        ("sort", "expected"),
        [
            ("title", ["Água", "Barco", "casa"]),
            ("-title", ["casa", "Barco", "Água"]),
            ("created", ["casa", "Água", "Barco"]),
            ("-created", ["Barco", "Água", "casa"]),
            ("bpm", ["Barco", "casa", "Água"]),  # sem BPM sempre no fim
            ("-bpm", ["casa", "Barco", "Água"]),
            ("", ["casa", "Barco", "Água"]),  # padrão: atualizadas primeiro
        ],
    )
    def test_sorting(self, auth_client, user, sort, expected):
        first = CompositionFactory(by=user, title="casa", bpm=140)
        CompositionFactory(by=user, title="Água")
        CompositionFactory(by=user, title="Barco", bpm=90)
        services.update_composition(first, notes="mexida por último", by=user)

        assert titles(auth_client.get(LIST, {"sort": sort})) == expected

    def test_pagination_keeps_filters(self, auth_client, user):
        for _ in range(21):
            CompositionFactory(by=user, tags=["lote"])

        first = auth_client.get(LIST, {"tag": "lote", "sort": "title"})
        second = auth_client.get(LIST, {"tag": "lote", "sort": "title", "page": 2})

        assert len(titles(first)) == 20 and len(titles(second)) == 1
        assert "?tag=lote&amp;sort=title&amp;page=2" in first.text

    def test_query_count_does_not_grow(self, auth_client, user, django_assert_max_num_queries):
        rock = Genre.objects.get(name="Rock")
        for n in range(20):
            CompositionFactory(by=user, genre=rock, tags=[f"tag{n}", "comum"])

        with django_assert_max_num_queries(10):
            auth_client.get(LIST)


class TestCreateAndEdit:
    def data(self, **extra):
        return {
            "title": "Nova",
            "status": "in_progress",
            "composed_on": timezone.localdate().isoformat(),
            "language": "pt",
            **extra,
        }

    def test_create(self, auth_client, user):
        artist = create_artist_profile(owner=user, stage_name="Banda")

        response = auth_client.post(
            url("create"),
            self.data(
                key="C#m",
                bpm="90",
                isrc="br-abc-24-00001",
                tag_names="Rock, rock, Verão",
                artist_profiles=[artist.pk],
            ),
        )

        composition = Composition.objects.get()
        assert response.url == url("detail", composition.pk)
        assert (composition.key, composition.isrc) == ("C#m", "BRABC2400001")
        assert sorted(t.name for t in composition.tags.all()) == ["rock", "verão"]
        assert list(composition.artist_profiles.all()) == [artist]
        assert composition.created_by == user

    def test_invalid_shows_errors(self, auth_client):
        response = auth_client.post(url("create"), self.data(title="", bpm="10", isrc="XX"))

        assert response.status_code == 200 and not Composition.objects.exists()
        assert "Informe um ISRC válido" in response.text

    def test_cannot_use_someone_elses_artist(self, auth_client, other_user):
        artist = create_artist_profile(owner=other_user, stage_name="Alheia")

        response = auth_client.post(url("create"), self.data(artist_profiles=[artist.pk]))

        assert "artist_profiles" in response.context["form"].errors
        assert "Alheia" not in auth_client.get(url("create")).text

    def test_edit_loads_and_saves(self, auth_client, song):
        page = auth_client.get(url("edit", song.pk))
        assert 'value="rock"' in page.text
        assert f'value="{song.composed_on.isoformat()}"' in page.text

        auth_client.post(url("edit", song.pk), self.data(title="Editada", tag_names=""))

        song.refresh_from_db()
        assert song.title == "Editada" and not song.tags.exists()
        assert song.lyric_sections.count() == 3

    def test_edit_keeps_artist_the_user_left(self, auth_client, user, other_user, song):
        artist = create_artist_profile(owner=other_user, stage_name="Ex-banda")
        song.artist_profiles.add(artist)

        assert "Ex-banda" in auth_client.get(url("edit", song.pk)).text
        auth_client.post(url("edit", song.pk), self.data(artist_profiles=[artist.pk]))

        assert list(song.artist_profiles.all()) == [artist]

    def test_tag_suggestions_do_not_leak(self, auth_client, song, other_user):
        CompositionFactory(by=other_user, tags=["segredo"])

        page = auth_client.get(url("create"))

        assert 'data-tag="rock"' in page.text and "segredo" not in page.text
        assert "segredo" not in auth_client.get(LIST).text


class TestDetail:
    def test_full_page_with_first_tab(self, auth_client, song):
        response = auth_client.get(url("detail", song.pk))

        assert "<html" in response.text and "Coração" in response.text
        assert response.context["active_tab"].slug == "resumo"
        assert [tab.slug for tab in response.context["tabs"]] == [
            "resumo",
            "letra",
            "arquivos",
            "versoes",
            "fluxo",
            "tarefas",
            "metricas",
            "direitos",
            "receitas",
            "comentarios",
            "atividade",
            "compartilhamento",
        ]
        assert "HX-Request" in response["Vary"]

    def test_tab_by_htmx_returns_fragment(self, auth_client, song):
        response = auth_client.get(url("tab", song.pk, "letra"), headers=HX)

        assert "<html" not in response.text and "Manhã de verão" in response.text

    def test_history_restore_gets_the_full_page(self, auth_client, song):
        headers = {**HX, "HX-History-Restore-Request": "true"}

        assert "<html" in auth_client.get(url("tab", song.pk, "letra"), headers=headers).text

    def test_unknown_tab_is_404(self, auth_client, song):
        assert auth_client.get(url("tab", song.pk, "inexistente")).status_code == 404

    def test_other_apps_can_register_tabs(self, auth_client, song):
        extra = tabs.CompositionTab(
            slug="extra",
            label="Extra",
            icon="star",
            template="compositions/partials/lyrics_full.html",
            context=lambda request, composition: {},
            order=5,
        )
        tabs.register_tab(extra)
        try:
            response = auth_client.get(url("detail", song.pk))
            assert response.context["active_tab"] is extra  # menor `order` vem primeiro
            with pytest.raises(ValueError):
                tabs.register_tab(extra)
        finally:
            tabs.unregister_tab("extra")

    def test_trash(self, auth_client, song):
        response = auth_client.post(url("trash", song.pk), follow=True)

        assert "foi para a lixeira" in response.text
        assert auth_client.get(url("detail", song.pk)).status_code == 404
        assert auth_client.get(url("trash", song.pk)).status_code == 405


class TestLyricsEditor:
    def test_add_returns_card_in_edit_mode(self, auth_client, song):
        response = auth_client.post(
            url("section_add", song.pk), {"kind": "bridge", "label": "Ponte 1"}, headers=HX
        )

        section = song.lyric_sections.get(kind="bridge")
        assert section.position == 4
        assert f'data-section-id="{section.pk}"' in response.text and "<textarea" in response.text

    def test_add_invalid_is_400(self, auth_client, song):
        assert auth_client.post(url("section_add", song.pk), {"kind": "solo"}).status_code == 400
        assert song.lyric_sections.count() == 3

    def test_edit_save_and_cancel(self, auth_client, song, section):
        assert "<textarea" in auth_client.get(url("section_edit", song.pk, section.pk)).text
        path = url("section", song.pk, section.pk)

        saved = auth_client.post(path, {"kind": "verse", "label": "", "text": "<b>Novo</b>"})

        section.refresh_from_db()
        assert section.text == "<b>Novo</b>" and section.position == 2
        assert "&lt;b&gt;Novo" in saved.text and "<textarea" not in saved.text
        assert "<textarea" not in auth_client.get(path).text

    def test_invalid_edit_keeps_form_open(self, auth_client, song, section):
        response = auth_client.post(
            url("section", song.pk, section.pk), {"kind": "solo", "text": "x"}
        )

        section.refresh_from_db()
        assert "<textarea" in response.text and section.text == "Manhã de verão"

    def test_remove_and_duplicate(self, auth_client, song, section):
        copy = auth_client.post(url("section_duplicate", song.pk, section.pk))
        assert "Manhã de verão" in copy.text and song.lyric_sections.count() == 4

        removed = auth_client.post(url("section_remove", song.pk, section.pk))
        assert (removed.status_code, removed.content) == (200, b"")
        assert list(song.lyric_sections.values_list("position", flat=True)) == [1, 2, 3]

    def test_reorder_persists_after_reload(self, auth_client, song):
        ids = list(song.lyric_sections.values_list("pk", flat=True))[::-1]

        assert auth_client.post(url("section_order", song.pk), {"order": ids}).status_code == 204

        page = auth_client.get(url("tab", song.pk, "letra"))
        assert [section.pk for section in page.context["sections"]] == ids

    def test_invalid_order_is_400_and_changes_nothing(self, auth_client, user, song):
        foreign = services.add_section(CompositionFactory(by=user), kind="verse", by=user)
        ids = list(song.lyric_sections.values_list("pk", flat=True))

        for bad in ([*ids[1:], foreign.pk], ["x"], []):
            response = auth_client.post(url("section_order", song.pk), {"order": bad})
            assert response.status_code == 400

        assert list(song.lyric_sections.values_list("pk", flat=True)) == ids

    def test_full_lyrics_and_back(self, auth_client, song):
        full = auth_client.get(url("lyrics_full", song.pk)).text

        assert full.index("[Intro]") < full.index("[Verso 1]") < full.index("[Refrão]")
        assert "<textarea" not in full
        assert 'id="lyric-sections"' in auth_client.get(url("lyrics_editor", song.pk)).text


class TestCredits:
    @pytest.fixture
    def participant(self, user):
        return create_participant(by=user, name="Bia")

    def test_add_and_remove(self, auth_client, song, participant):
        data = {"participant": participant.pk, "role": "composer"}

        added = auth_client.post(url("credit_add", song.pk), data)
        assert "Compositor(a)" in added.text and "<html" not in added.text
        repeated = auth_client.post(url("credit_add", song.pk), data)
        assert "já tem o crédito" in repeated.text and song.credits.count() == 1

        credit = song.credits.get()
        auth_client.post(url("credit_remove", song.pk, credit.pk))
        assert not song.credits.exists()

    def test_someone_elses_participant_is_rejected(self, auth_client, song, other_user):
        foreign = create_participant(by=other_user, name="Alheio")

        response = auth_client.post(
            url("credit_add", song.pk), {"participant": foreign.pk, "role": "composer"}
        )

        assert "Alheio" not in response.text and not song.credits.exists()

    def test_missing_participant_shows_error(self, auth_client, song):
        response = auth_client.post(url("credit_add", song.pk), {"role": "composer"})

        assert "Escolha um participante." in response.text


def test_dashboard_shows_five_latest_in_progress(auth_client, user, other_user):
    for n in range(6):
        CompositionFactory(by=user, title=f"Andamento {n}", status="in_progress")
    CompositionFactory(by=user, title="Só rascunho")
    CompositionFactory(by=other_user, title="Alheia", status="in_progress")

    response = auth_client.get("/")

    # Pelo contexto: os títulos também aparecem no cartão de atividade recente.
    titles = [composition.title for composition in response.context["in_progress"]]
    assert titles == [f"Andamento {n}" for n in range(5, 0, -1)]
    assert "Alheia" not in response.text


def test_admin_is_read_only_and_shows_trash(client, song):
    admin = get_user_model().objects.create_superuser("root@exemplo.com", "senha-forte-123")
    client.force_login(admin)
    song.soft_delete()

    assert "Coração" in client.get(reverse("admin:compositions_composition_changelist")).text
    change = reverse("admin:compositions_composition_change", args=[song.pk])
    assert "Manhã de verão" in client.get(change).text
    assert client.post(change, {"title": "X"}).status_code == 403
    assert client.get(reverse("admin:compositions_composition_add")).status_code == 403
