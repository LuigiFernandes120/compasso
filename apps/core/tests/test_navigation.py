import pytest
from django.test import RequestFactory

from apps.core.context_processors import navigation
from apps.core.navigation import NAV_ITEMS, NavItem, build_menu, is_active

ITEMS = [
    NavItem("Início", "house", "core:home", "Principal"),
    NavItem("Inexistente", "x", "naoexiste:list", "Principal"),
    NavItem("Saúde", "heart", "core:health", "Outros"),
    NavItem("Também inexistente", "x", "core:naoexiste", "Vazia"),
]


def test_omits_items_whose_url_does_not_exist():
    menu = build_menu("/", ITEMS)

    labels = [item["label"] for section in menu for item in section["items"]]
    assert labels == ["Início", "Saúde"]
    # Uma seção sem nenhum item visível também some.
    assert [section["title"] for section in menu] == ["Principal", "Outros"]


def test_marks_active_item():
    menu = build_menu("/saude/", ITEMS)

    active = {item["label"]: item["active"] for section in menu for item in section["items"]}
    assert active == {"Início": False, "Saúde": True}


def test_home_is_active_only_on_root():
    menu = build_menu("/", ITEMS)

    assert menu[0]["items"][0]["active"] is True


@pytest.mark.parametrize(
    ("url", "path", "expected"),
    [
        ("/", "/", True),
        ("/", "/musicas/", False),
        ("/musicas/", "/musicas/", True),
        ("/musicas/", "/musicas/12/", True),
        ("/musicas/", "/projetos/", False),
    ],
)
def test_is_active(url, path, expected):
    assert is_active(url, path) is expected


def test_default_menu_shows_only_existing_routes():
    # Nesta fase só "Início" existe; as demais telas chegam nas próximas fases.
    menu = build_menu("/")

    assert [item["url_name"] for s in menu for item in s["items"]] == ["core:home"]
    assert len(NAV_ITEMS) == 10


@pytest.mark.django_db
def test_context_processor_for_authenticated_user(user):
    request = RequestFactory().get("/")
    request.user = user

    context = navigation(request)

    assert context["nav_sections"][0]["items"][0]["url_name"] == "core:home"
    assert context["search_url"] is None  # busca global só na fase 04
    assert context["logout_url"] == "/admin/logout/"
    assert context["login_url"] == "/admin/login/"


def test_context_processor_for_anonymous_user():
    from django.contrib.auth.models import AnonymousUser

    request = RequestFactory().get("/")
    request.user = AnonymousUser()

    context = navigation(request)

    assert context["nav_sections"] == []
    assert context["logout_url"] is None
    assert context["signup_url"] is None  # cadastro só na fase 02
