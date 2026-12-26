"""Fumaça (fase 20): com os dados de demonstração, cada tela responde para a pessoa certa."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.core.middleware import CONTENT_SECURITY_POLICY
from apps.finance.models import Expense
from apps.rights.models import RevenueEntry

pytestmark = pytest.mark.django_db

LISTS = (
    "core:home",
    "core:search",
    "core:trash",
    "core:terms",
    "core:privacy",
    "compositions:list",
    "compositions:create",
    "projects:list",
    "projects:create",
    "projects:managed",
    "workflow:task_list",
    "releases:list",
    "releases:create",
    "profiles:profile",
    "profiles:artist_list",
    "profiles:artist_create",
    "profiles:manager_links",
    "profiles:participant_list",
    "profiles:participant_create",
    "profiles:public_directory",
    "streaming:dashboard",
    "streaming:import_list",
    "streaming:import_new",
    "rights:overview",
    "rights:earnings",
    "rights:report",
    "finance:overview",
    "finance:expenses",
    "finance:expense_create",
    "notifications:list",
    "notifications:calendar",
    "accounts:settings",
    "accounts:email_change",
    "accounts:password_change",
    "accounts:export",
    "accounts:delete",
)
TABS = (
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
)


def detail_urls(demo) -> list[str]:
    song, draft = demo.songs["janela"].pk, demo.songs["bilhete"].pk
    solo, project, release = demo.artists["solo"], demo.projects["ep"].pk, demo.releases["ep"].pk
    entry = RevenueEntry.objects.filter(composition=song).last().pk
    expense = Expense.objects.filter(release=release).first().pk
    routes = (
        ("compositions:edit", song),
        ("compositions:version_detail", song, 1),
        ("compositions:version_compare", song),
        ("compositions:lyrics_full", song),
        ("rights:split_create", song, "autoral"),
        ("rights:revenue_create", song),
        ("rights:revenue_edit", song, entry),
        ("profiles:artist_detail", solo.pk),
        ("profiles:artist_edit", solo.pk),
        ("profiles:artist_links", solo.pk),
        ("profiles:artist_platform_links", solo.pk),
        ("profiles:artist_public", solo.pk),
        ("profiles:artist_preview", solo.pk),
        ("profiles:public_page", solo.slug),
        ("profiles:participant_edit", demo.people["ana", "teo"].pk),
        ("streaming:artist", solo.pk),
        ("releases:artist", solo.pk),
        ("releases:detail", release),
        ("releases:edit", release),
        ("releases:links", release),
        ("finance:release", release),
        ("finance:expense_edit", expense),
        ("projects:detail", project),
        ("projects:activity", project),
        ("projects:edit", project),
        ("workflow:task", demo.tasks[0].pk),
    )
    urls = [reverse(name, args=args) for name, *args in routes]
    # Uma música cheia e uma vazia: os estados vazios também precisam funcionar.
    urls += [reverse("compositions:tab", args=[pk, tab]) for pk in (song, draft) for tab in TABS]
    return [*urls, reverse("workflow:task_list") + "?status=todo&vencidas=on"]


def check_page(response, url):
    assert response.status_code == 200, url
    assert response["Content-Security-Policy"] == CONTENT_SECURITY_POLICY
    html = response.text
    # A política proíbe scripts e eventos embutidos: um deles deixaria a tela sem função.
    assert not re.search(r"<script(?![^>]*\b(src|type)=)", html), url
    assert not re.search(r"\s(on[a-z]+|hx-on[^=\s]*)=", html), url
    # Uma migalha vazia é sinal de variável que a view não mandou.
    assert not re.search(r"breadcrumb-item[^>]*>\s*(<a [^>]*>)?\s*</", html), url
    # Toda ajuda citada por um campo existe na página.
    ids = set(re.findall(r'\sid="([^"]+)"', html))
    for described in re.findall(r'aria-describedby="([^"]+)"', html):
        assert set(described.split()) <= ids, (url, described)


def test_every_screen_opens_for_ana(client, demo):
    client.force_login(demo.users["ana"])

    for url in [*map(reverse, LISTS), *detail_urls(demo)]:
        check_page(client.get(url), url)


@pytest.mark.parametrize("person", ["bruno", "carla", "admin"])
def test_lists_open_for_everyone(client, demo, person):
    client.force_login(demo.users[person])

    for name in LISTS:
        # `follow`: quem não tem artista vai criar um antes do primeiro lançamento.
        check_page(client.get(reverse(name), follow=True), name)


def test_a_new_account_sees_only_empty_states(client, demo, user):
    client.force_login(user)

    for name in LISTS:
        response = client.get(reverse(name), follow=True)
        check_page(response, name)
        assert "Farol" not in response.text, name


def test_manager_sees_what_was_granted_and_nothing_else(client, demo):
    client.force_login(demo.users["carla"])
    tab = "compositions:tab"

    assert client.get(demo.songs["janela"].get_absolute_url()).status_code == 200
    assert client.get(reverse(tab, args=[demo.songs["janela"].pk, "receitas"])).status_code == 200
    # Da banda, ela não é empresária.
    assert client.get(demo.songs["sinal"].get_absolute_url()).status_code == 404


def test_visitor_opens_only_the_public_page(client, demo):
    assert client.get(reverse("profiles:public_page", args=["ana-ribeiro"])).status_code == 200
    assert client.get(reverse("profiles:public_page", args=["mare-baixa"])).status_code == 404
    assert client.get(demo.songs["farol"].get_absolute_url()).status_code == 302


def test_admin_index_and_lists_open(client, demo):
    client.force_login(demo.users["admin"])
    assert client.get(reverse("admin:index")).status_code == 200

    for model in ("accounts_user", "compositions_composition", "profiles_artistprofile"):
        assert client.get(reverse(f"admin:{model}_changelist")).status_code == 200
    assert get_user_model().objects.filter(is_staff=True).count() == 1
