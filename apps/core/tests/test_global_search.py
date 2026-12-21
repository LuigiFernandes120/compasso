import pytest
from django.urls import reverse

from apps.compositions import services
from apps.compositions.tests.factories import CompositionFactory
from apps.core import search
from apps.profiles.services import create_artist_profile, create_participant

pytestmark = pytest.mark.django_db

URL = "/busca/"


def groups(response):
    return {g["label"]: [r.title for r in g["results"]] for g in response.context["groups"]}


def test_groups_results_ignoring_accents(auth_client, user):
    song = CompositionFactory(by=user, title="Sem relação")
    services.set_lyrics(song, [{"kind": "verse", "text": "Meu coração bate"}], by=user)
    CompositionFactory(by=user, title="Coração")
    create_artist_profile(owner=user, stage_name="Banda Coração")
    create_participant(by=user, name="João Coração")

    response = auth_client.get(URL, {"q": "coracao"})

    assert list(groups(response)) == ["Composições", "Perfis artísticos", "Participantes"]
    assert sorted(groups(response)["Composições"]) == ["Coração", "Sem relação"]
    assert song.get_absolute_url() in response.text


@pytest.mark.parametrize("term", ["", "a", "  a  "])
def test_requires_two_characters(auth_client, user, term):
    CompositionFactory(by=user, title="Amar")

    response = auth_client.get(URL, {"q": term})

    assert response.context["groups"] == []
    assert "Digite pelo menos 2 caracteres." in response.text


def test_never_leaks_other_users_items(auth_client, user, other_user):
    CompositionFactory(by=other_user, title="Segredo", tags=["segredo"])
    create_artist_profile(owner=other_user, stage_name="Segredo")
    create_participant(by=other_user, name="Segredo")
    CompositionFactory(by=user, title="Segredo na lixeira").soft_delete()

    response = auth_client.get(URL, {"q": "segredo"})

    assert response.context["groups"] == []
    assert "Nenhum resultado encontrado." in response.text


def test_limits_each_group_and_links_to_the_full_list(auth_client, user):
    for n in range(11):
        CompositionFactory(by=user, title=f"Lote {n}")
        create_artist_profile(owner=user, stage_name=f"Lote {n}")

    response = auth_client.get(URL, {"q": "lote"})

    assert [len(titles) for titles in groups(response).values()] == [10, 10]
    assert f"{reverse('compositions:list')}?q=lote" in response.text
    assert "refine a busca" in response.text  # perfis artísticos não têm lista com busca


def test_top_bar_sends_to_the_search_page(auth_client):
    html = auth_client.get(URL, {"q": '"><script>'}).text

    assert f'action="{URL}"' in html
    assert '"><script>' not in html


def test_provider_names_are_unique():
    search.register_provider("Teste", lambda user, term, limit: [])
    try:
        with pytest.raises(ValueError):
            search.register_provider("Teste", lambda user, term, limit: [])
    finally:
        search.unregister_provider("Teste")
