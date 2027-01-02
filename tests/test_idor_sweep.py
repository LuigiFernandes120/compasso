"""
Varredura de segurança (IDOR): cada rota com id é aberta por quem não devia.

`ROUTES` é a tabela única das rotas que mexem em composições, arquivos, versões e
projetos. **Ao criar uma rota, acrescente-a aqui**: `test_table_is_complete` falha se
alguma ficar de fora. Para cada uma, conferimos:

- pessoa sem vínculo → 404, sem revelar que o objeto existe;
- leitor (`viewer`) → 200 na leitura e 403 na escrita;
- proprietário → funciona.

Os lançamentos têm tabela e papéis próprios (`RELEASE_ROUTES`), que vêm do artista; as
importações (`IMPORT_ROUTES`) são só de quem enviou; os direitos (`RIGHTS_ROUTES`) exigem editor
para ler e administrador para escrever; perfis artísticos, vínculos, participantes e lixeira estão
em `PEOPLE_ROUTES`. A tabela completa cobre **todos** os apps (fase 20): o que segue outra regra
fica em `EXEMPT`, com o teste que o cobre.
"""

from dataclasses import dataclass, field
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import URLResolver, get_resolver, reverse

from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import PDF, upload, wav_bytes
from apps.finance.tests.factories import spend
from apps.profiles.models import Participant
from apps.profiles.services import invite_manager
from apps.projects import services as projects
from apps.projects.permissions import Role
from apps.projects.tests.factories import ProjectFactory, join
from apps.releases.tests.factories import ReleaseFactory, join_artist, manage
from apps.rights.tests.factories import active, draft, person, revenue
from apps.streaming import services as streaming
from apps.streaming.models import ImportBatch, Platform
from apps.workflow import services as workflow

pytestmark = pytest.mark.django_db

READ, WRITE = "GET", "POST"


@dataclass(frozen=True)
class Route:
    name: str
    method: str
    # Nomes de atributos de `world` (ou textos fixos) que preenchem a URL.
    args: tuple = ("song",)
    data: dict = field(default_factory=dict)  # valores que começam com "@" vêm do `world`

    def __str__(self):
        return f"{self.name} {self.method} {'/'.join(self.args)}"


def sharing_routes(kind, target, member, invite):
    base = (f"={kind}", target)
    return [
        Route("projects:invite", WRITE, base, {"email": "novo@exemplo.com", "role": "viewer"}),
        Route("projects:member_role", WRITE, (*base, member), {"role": "editor"}),
        Route("projects:member_remove", WRITE, (*base, member)),
        Route("projects:transfer", WRITE, base, {"member": f"@{member}"}),
        Route("projects:invitation_cancel", WRITE, (*base, invite)),
        Route("projects:invitation_resend", WRITE, (*base, invite)),
    ]


SECTION = ("song", "section")
ATTACHMENT = ("song", "attachment")
SECTION_DATA = {"kind": "verse", "label": "", "text": "x"}
ROUTES = [
    Route("compositions:detail", READ),
    *(
        Route("compositions:tab", READ, ("song", f"={slug}"))
        for slug in (
            "resumo",
            "letra",
            "arquivos",
            "versoes",
            "fluxo",
            "tarefas",
            "metricas",
            "comentarios",
            "atividade",
            "compartilhamento",
        )
    ),
    Route("compositions:edit", WRITE, data={"title": "X", "status": "draft"}),
    Route("compositions:trash", WRITE),
    Route("compositions:credit_add", WRITE, data={"participant": "@person", "role": "composer"}),
    Route("compositions:credit_remove", WRITE, ("song", "credit")),
    Route("compositions:attachment_add", WRITE, data={"category": "demo", "title": "X"}),
    Route("compositions:version_add", WRITE, ATTACHMENT),
    Route("compositions:attachment_trash", WRITE, ATTACHMENT),
    Route("compositions:version_create", WRITE, data={"note": "outra"}),
    Route("compositions:version_compare", READ),
    Route("compositions:version_detail", READ, ("song", "=1")),
    Route("compositions:version_restore", WRITE, ("song", "=1")),
    Route("compositions:lyrics_editor", "GET-EDIT"),
    Route("compositions:lyrics_full", READ),
    Route("compositions:section_order", WRITE, data={"order": "@section"}),
    Route("compositions:section_add", WRITE, data={"kind": "verse"}),
    Route("compositions:section", WRITE, SECTION, SECTION_DATA),
    Route("compositions:section_edit", "GET-EDIT", SECTION),
    Route("compositions:section_remove", WRITE, SECTION),
    Route("compositions:section_duplicate", WRITE, SECTION),
    Route("files:serve", READ, ("file",)),
    Route("projects:detail", READ, ("project",)),
    Route("projects:activity", READ, ("project",)),
    Route("projects:edit", WRITE, ("project",), {"name": "X"}),
    Route("projects:trash", WRITE, ("project",)),
    Route("projects:composition_add", WRITE, ("project",), {"composition": "@loose"}),
    Route("projects:composition_remove", WRITE, ("song",)),
    Route("projects:comments", READ, ("=composicao", "song")),
    Route("projects:comments", WRITE, ("=composicao", "song"), {"body": "Oi"}),
    Route("projects:comments", READ, ("=arquivo", "attachment")),
    Route("projects:comments", WRITE, ("=arquivo", "attachment"), {"body": "Oi"}),
    Route("projects:comment", READ, ("comment",)),
    Route("projects:comment", WRITE, ("comment",), {"body": "Oi"}),
    Route("projects:comment_edit", "GET-EDIT", ("comment",)),
    Route("projects:comment_delete", WRITE, ("comment",)),
    Route("projects:comments", READ, ("=tarefa", "task")),
    Route("projects:comments", WRITE, ("=tarefa", "task"), {"body": "Oi"}),
    Route("workflow:stage_change", WRITE, data={"stage": "mixing"}),
    Route("streaming:grid", "GET-EDIT", ("=composicao", "song")),
    Route(
        "streaming:grid",
        WRITE,
        ("=composicao", "song"),
        {"platform": "@platform", "granularity": "month", "month": "2026-03", "streams": "9"},
    ),
    Route("streaming:entry_delete", WRITE, ("metric",)),
    Route("workflow:composition_tasks", READ),
    Route("workflow:task_create", "GET-EDIT"),
    Route("workflow:task_create", WRITE, data={"title": "X", "priority": "low"}),
    Route("workflow:task_quick_add", WRITE, data={"key": "lyrics"}),
    Route("workflow:task", READ, ("task",)),
    Route("workflow:task", WRITE, ("task",), {"title": "X", "priority": "low"}),
    Route("workflow:task_status", WRITE, ("task",), {"status": "done"}),
    Route("workflow:task_move", WRITE, ("task",), {"status": "done", "order": "@task"}),
    Route("workflow:task_trash", WRITE, ("task",)),
    *sharing_routes("composicao", "song", "song_member", "song_invite"),
    *sharing_routes("projeto", "project", "project_member", "project_invite"),
]

# Rotas com argumentos que seguem outra regra, com o teste que as cobre.
EXEMPT = {
    # Qualquer membro pode sair, inclusive o leitor (apps/projects/tests/test_views.py).
    "projects:leave",
    # Acesso pelo token do e-mail, e não pelo papel (test_views.py, TestInvitationPages).
    "projects:invitation",
    "projects:invitation_accept",
    "projects:invitation_decline",
    # Só do empresário vinculado (test_views.py, TestManagedArea).
    "projects:managed_artist",
}


@pytest.fixture
def world(user, media_root):
    """Uma composição com tudo dentro, num projeto, cada um com membro e convite."""
    song = CompositionFactory(by=user, title="Maré")
    person = Participant.objects.create(created_by=user, name="Rui")
    section = compositions.add_section(song, kind="verse", text="o mar", by=user)
    credit = compositions.add_credit(song, participant=person, role="producer", by=user)
    attachment = compositions.upload_new_attachment(
        song, by=user, file=upload("a.wav", wav_bytes()), title="Guia", category="demo"
    )
    compositions.create_version(song, author=user, note="primeira")
    # Muda algo depois da versão: restaurar e salvar outra precisam ter efeito.
    compositions.update_composition(song, bpm=100, by=user)
    project = ProjectFactory(by=user)
    projects.add_composition(project, song, by=user)

    def invite(target):
        return projects.invite(target, email="convite@exemplo.com", role=Role.VIEWER, by=user)

    objects = {
        "song": song,
        "loose": CompositionFactory(by=user),
        "person": person,
        "section": section,
        "credit": credit,
        "attachment": attachment,
        "file": attachment.current_version,
        "task": workflow.create_task(song, by=user, title="Mixar"),
        "platform": Platform.objects.get(slug="spotify"),
        "metric": streaming.set_metric(
            song,
            Platform.objects.get(slug="spotify"),
            "streams",
            "month",
            date(2026, 3, 1),
            1,
            user,
        ).entry,
        "comment": projects.add_comment("composition", song.pk, by=user, body="Gostei"),
        "project": project,
        "song_member": join(song, UserFactory(), Role.COMMENTER),
        "project_member": join(project, UserFactory(), Role.COMMENTER),
        "song_invite": invite(song),
        "project_invite": invite(project),
    }
    return {name: obj.pk for name, obj in objects.items()} | {"song_obj": song, "proj_obj": project}


def request(client, route, world):
    args = [arg[1:] if arg.startswith("=") else world[arg] for arg in route.args]
    url = reverse(route.name, args=args)
    if route.method != WRITE:
        return client.get(url)
    data = {
        key: world[value[1:]] if value.startswith("@") else value
        for key, value in route.data.items()
    }
    return client.post(url, data)


@pytest.mark.parametrize("route", ROUTES, ids=str)
def test_stranger_gets_404(client, other_user, world, route):
    client.force_login(other_user)

    assert request(client, route, world).status_code == 404


@pytest.mark.parametrize("route", ROUTES, ids=str)
def test_viewer_reads_but_does_not_write(client, other_user, world, route):
    join(world["song_obj"], other_user, Role.VIEWER)
    join(world["proj_obj"], other_user, Role.VIEWER)
    client.force_login(other_user)

    expected = 200 if route.method == READ else 403

    assert request(client, route, world).status_code == expected


@pytest.mark.parametrize("route", ROUTES, ids=str)
def test_owner_is_allowed(auth_client, world, route):
    assert request(auth_client, route, world).status_code in (200, 204, 302)


@pytest.mark.parametrize("route", ROUTES, ids=str)
def test_anonymous_goes_to_login(client, world, route):
    response = request(client, route, world)

    assert response.status_code == 302 and response.url.startswith(reverse("accounts:login"))


def test_child_of_another_target_gets_404(auth_client, user, world):
    """Ser proprietário de uma composição não abre os filhos de outra pela mesma rota."""
    mine = CompositionFactory(by=user).pk
    my_project = ProjectFactory(by=user).pk
    children = [route for route in ROUTES if len([a for a in route.args if a[0] != "="]) == 2]
    assert len(children) >= 12

    for route in children:
        target = my_project if route.args[1] == "project" else mine
        mixed = {**world, "song": mine, "project": target}
        assert request(auth_client, route, mixed).status_code == 404, route


# --- Lançamentos: o papel vem do perfil artístico --------------------------------------

RELEASE_ROUTES = [
    Route("releases:detail", READ, ("release",)),
    Route("releases:edit", WRITE, ("release",), {"title": "X", "kind": "ep"}),
    Route("releases:status", WRITE, ("release",), {"status": "scheduled"}),
    Route("releases:links", "GET-EDIT", ("release",)),
    Route("releases:links", WRITE, ("release",)),
    Route("releases:track_search", "GET-EDIT", ("release",)),
    Route("releases:track_add", WRITE, ("release",), {"composition": "@loose"}),
    Route("releases:track_remove", WRITE, ("release", "song")),
    Route("releases:track_order", WRITE, ("release",), {"order": "@song"}),
    Route("releases:trash", WRITE, ("release",)),
]
# Aba do perfil artístico, só para membros (releases/tests/test_views.py).
EXEMPT.add("releases:artist")
# Aba de métricas do perfil artístico, só para membros (streaming/tests/test_views.py).
EXEMPT.add("streaming:artist")


@pytest.fixture
def release_world(user):
    song, loose = CompositionFactory(by=user), CompositionFactory(by=user)
    release = ReleaseFactory(by=user, tracks=[song])
    return {"release": release.pk, "song": song.pk, "loose": loose.pk, "obj": release}


@pytest.mark.parametrize("route", RELEASE_ROUTES, ids=str)
def test_release_routes(client, user, release_world, route):
    artist = release_world["obj"].artist_profile
    manager, member = UserFactory(), UserFactory()
    manage(artist, manager, by=user, can_view_compositions=True)
    join_artist(artist, member)

    def status(person):
        client.force_login(person)
        return request(client, route, release_world).status_code

    assert request(client, route, release_world).status_code == 302  # login
    assert status(UserFactory()) == 404
    assert status(manager) == (200 if route.method == READ else 403)
    # O membro edita, mas não exclui nem põe no disco uma composição que não vê.
    refused = {"releases:trash": 403, "releases:track_add": 404}
    if route.name in refused:
        assert status(member) == refused[route.name]
        member = user
    assert status(member) in (200, 302)


# --- Importações: só de quem enviou a planilha -----------------------------------------

IMPORT_ROUTES = [
    Route("streaming:import_detail", READ, ("batch",)),
    Route("streaming:import_mapping", READ, ("batch",)),
    Route("streaming:import_mapping", WRITE, ("batch",)),
    Route("streaming:import_confirm", WRITE, ("batch",)),
    Route("streaming:import_cancel", WRITE, ("batch",)),
    Route("streaming:import_undo", WRITE, ("batch",)),
    Route("streaming:import_original", READ, ("batch",)),
    Route("streaming:import_errors", READ, ("batch",)),
]
# O argumento é o formato do modelo (csv ou xlsx), e não um id.
EXEMPT.add("streaming:import_template")
# O argumento é o nome do gráfico; quem vê o quê está em streaming/tests/test_dashboard.py.
EXEMPT.add("streaming:chart_data")


@pytest.mark.parametrize("route", IMPORT_ROUTES, ids=str)
def test_import_routes(client, user, other_user, media_root, route):
    song = CompositionFactory(by=user, title="Maré")
    # Editar as mesmas músicas não abre a importação de outra pessoa.
    join(song, other_user, Role.ADMIN)
    client.force_login(user)
    content = (
        "tipo_alvo;alvo;id_alvo;plataforma;metrica;granularidade;periodo_inicio;valor\n"
        "musica;Maré;;spotify;streams;mes;03/2026;10\n"
    )
    file = SimpleUploadedFile("a.csv", content.encode())
    client.post(reverse("streaming:import_new"), {"file": file})
    batch = ImportBatch.objects.get()
    world = {"batch": batch.pk}

    client.logout()
    assert request(client, route, world).url.startswith(reverse("accounts:login"))
    client.force_login(other_user)
    assert request(client, route, world).status_code == 404
    batch.refresh_from_db()
    assert batch.status == "previewed" and not song.metrics.exists()
    client.force_login(user)
    assert request(client, route, world).status_code in (200, 302)


# --- Direitos: o leitor não vê nem a leitura -------------------------------------------

SPLIT = ("song", "split")
SPLIT_DATA = {
    "effective_from": "2026-03-01",
    "shares-TOTAL_FORMS": "0",
    "shares-INITIAL_FORMS": "0",
}
RIGHTS_ROUTES = [
    Route("compositions:tab", READ, ("song", "=direitos")),
    Route("rights:split_create", "GET-EDIT", ("song", "=autoral")),
    Route("rights:split_create", WRITE, ("song", "=autoral"), SPLIT_DATA),
    Route("rights:share_row", "GET-EDIT", ("song", "=autoral")),
    Route("rights:split_edit", "GET-EDIT", SPLIT),
    Route("rights:split_edit", WRITE, SPLIT, SPLIT_DATA),
    Route("rights:split_submit", WRITE, SPLIT),
    Route("rights:split_withdraw", WRITE, SPLIT),
    Route("rights:split_delete", WRITE, SPLIT),
]
# Quem responde é o titular, sem papel na composição (rights/tests/test_views.py).
EXEMPT.add("rights:share_respond")


@pytest.mark.parametrize("route", RIGHTS_ROUTES, ids=str)
def test_rights_routes(client, user, other_user, route):
    song = CompositionFactory(by=user)
    split = draft(song, user, (person(user), "other", "100"))
    world = {"song": song.pk, "split": split.pk}

    assert request(client, route, world).url.startswith(reverse("accounts:login"))
    client.force_login(other_user)
    assert request(client, route, world).status_code == 404
    member = join(song, other_user, Role.VIEWER)
    assert request(client, route, world).status_code == (404 if route.method == READ else 403)
    member.role = Role.EDITOR
    member.save()
    assert request(client, route, world).status_code == (200 if route.method == READ else 403)
    client.force_login(user)
    if "split" in route.args:
        # A divisão de uma música não abre pela URL de outra.
        mixed = {**world, "song": CompositionFactory(by=user).pk}
        assert request(client, route, mixed).status_code == 404
    if route.name != "rights:share_row":  # precisa do contador do formulário (test_views.py)
        assert request(client, route, world).status_code in (200, 302)


# --- Receitas: só quem administra; o empresário só lê ----------------------------------

ENTRY, PART = ("song", "entry"), ("song", "part")
REVENUE_DATA = {
    "revenue_type": "publishing",
    "period_start": "2026-03-01",
    "period_end": "2026-03-31",
    "gross": "10",
    "currency": "BRL",
}
REVENUE_ROUTES = [
    Route("compositions:tab", READ, ("song", "=receitas")),
    Route("rights:revenue_create", "GET-EDIT"),
    Route("rights:revenue_create", WRITE, data=REVENUE_DATA),
    Route("rights:revenue_preview", "GET-EDIT"),
    Route("rights:revenue_edit", "GET-EDIT", ENTRY),
    Route("rights:revenue_edit", WRITE, ENTRY, REVENUE_DATA),
    Route("rights:revenue_delete", WRITE, ENTRY),
    Route("rights:part_pay", WRITE, PART, {"paid_at": "2026-03-01"}),
    Route("rights:part_unpay", WRITE, PART),
]
# Aberto também por quem recebeu, sem papel na composição (rights/tests/test_revenue_views.py).
EXEMPT.add("rights:receipt")
# O argumento é o nome do gráfico, e não um id.
EXEMPT.add("rights:report_chart")


@pytest.mark.parametrize("route", REVENUE_ROUTES, ids=str)
def test_revenue_routes(client, user, other_user, route):
    song = CompositionFactory(by=user)
    active(song, user)
    entry = revenue(song, user)
    world = {"song": song.pk, "entry": entry.pk, "part": entry.distributions.get().pk}

    assert request(client, route, world).url.startswith(reverse("accounts:login"))
    client.force_login(other_user)
    assert request(client, route, world).status_code == 404
    member = join(song, other_user, Role.VIEWER)
    for role in (Role.VIEWER, Role.EDITOR):
        member.role = role
        member.save()
        assert request(client, route, world).status_code == (404 if route.method == READ else 403)
    client.force_login(user)
    if len(route.args) == 2 and route.args[1] in world:
        mixed = {**world, "song": CompositionFactory(by=user).pk}
        assert request(client, route, mixed).status_code == 404
    assert request(client, route, world).status_code in (200, 302)


# --- Financeiro: o membro do artista vê o lançamento, mas não o dinheiro ----------------

EXPENSE = {
    "scope": "personal",
    "category": "studio",
    "description": "X",
    "amount": "1",
    "date": "2026-03-01",
}
FINANCE_ROUTES = [
    Route("finance:expense_edit", READ, ("expense",)),
    Route("finance:expense_edit", WRITE, ("expense",), EXPENSE),
    Route("finance:expense_trash", WRITE, ("expense",)),
    Route("finance:receipt", READ, ("expense",)),
    Route("finance:release", READ, ("release",)),
    Route("finance:budget_save", WRITE, ("release",)),
    Route("finance:budget_export", READ, ("release",)),
]
# O argumento é o nome do gráfico, e não um id.
EXEMPT.add("finance:chart_data")


@pytest.mark.parametrize("route", FINANCE_ROUTES, ids=str)
def test_finance_routes(client, user, other_user, media_root, route):
    """O empresário, que só lê, está em finance/tests/test_views.py."""
    release = ReleaseFactory(by=user)
    expense = spend(user, release=release, receipt=upload("a.pdf", PDF))
    world = {"release": release.pk, "expense": expense.pk}

    assert request(client, route, world).url.startswith(reverse("accounts:login"))
    client.force_login(other_user)
    assert request(client, route, world).status_code == 404
    join_artist(release.artist_profile, other_user)
    assert request(client, route, world).status_code == 404
    client.force_login(user)
    assert request(client, route, world).status_code in (200, 302)


# Cada pessoa abre só as próprias: notifications/tests/test_views.py.
EXEMPT.add("notifications:open")


# --- Perfis artísticos, vínculos, participantes e lixeira (fase 20) ---------------------

ARTIST, LINK = ("artist",), ("artist", "link")
OWNER, ANY_MEMBER, ADDRESSEE = "owner", "member", "addressee"
PEOPLE_ROUTES = [
    (Route("profiles:artist_detail", READ, ARTIST), ANY_MEMBER),
    (Route("releases:artist", READ, ARTIST), ANY_MEMBER),
    (Route("streaming:artist", READ, ARTIST), ANY_MEMBER),
    (Route("profiles:artist_edit", READ, ARTIST), OWNER),
    (Route("profiles:artist_edit", WRITE, ARTIST), OWNER),
    (Route("profiles:artist_platform_links", READ, ARTIST), OWNER),
    (Route("profiles:artist_platform_links", WRITE, ARTIST), OWNER),
    (Route("profiles:artist_public", READ, ARTIST), OWNER),
    (Route("profiles:artist_public", WRITE, ARTIST), OWNER),
    (Route("profiles:artist_preview", READ, ARTIST), OWNER),
    (Route("profiles:artist_links", READ, ARTIST), OWNER),
    (Route("profiles:artist_links", WRITE, ARTIST), OWNER),
    (Route("profiles:member_add", WRITE, ARTIST), OWNER),
    (Route("profiles:member_remove", WRITE, ("artist", "member")), OWNER),
    (Route("profiles:artist_transfer", WRITE, ARTIST), OWNER),
    (Route("profiles:artist_trash", WRITE, ARTIST), OWNER),
    (Route("profiles:artist_leave", WRITE, ARTIST), ANY_MEMBER),
    (Route("profiles:link_flags", WRITE, LINK), OWNER),
    (Route("profiles:link_revoke", WRITE, LINK), OWNER),
    # Cada membro decide sobre as próprias despesas.
    (Route("profiles:link_expenses", WRITE, LINK), ANY_MEMBER),
    # Só quem recebeu o convite responde; nem o responsável pelo artista aceita por ele.
    (Route("profiles:link_accept", WRITE, ("link",)), ADDRESSEE),
    (Route("profiles:link_decline", WRITE, ("link",)), ADDRESSEE),
    # Participantes e lixeira são de uma pessoa só: para o outro membro, nada disso existe.
    (Route("profiles:participant_edit", READ, ("person",)), "private"),
    (Route("profiles:participant_edit", WRITE, ("person",)), "private"),
    (Route("profiles:participant_link", WRITE, ("person",)), "private"),
    (Route("profiles:participant_unlink", WRITE, ("person",)), "private"),
    (Route("profiles:participant_delete", WRITE, ("person",)), "private"),
    (Route("core:trash_restore", WRITE, ("=compositions.composition", "trashed")), "private"),
    (Route("core:trash_purge", READ, ("=compositions.composition", "trashed")), "private"),
    (Route("core:trash_purge", WRITE, ("=compositions.composition", "trashed")), "private"),
]
EXEMPT -= {"releases:artist", "streaming:artist"}
EXEMPT |= {
    # Públicas de propósito, só do que o artista liberou (profiles/tests/test_public_pages.py).
    "profiles:public_page",
    "profiles:public_photo",
    "profiles:public_cover",
    # Acesso pelo token assinado, e não por id (accounts/tests).
    "accounts:password_reset_confirm",
    "accounts:email_change_confirm",
    # Fotos de perfil: qualquer pessoa logada; capas, só quem vê o disco (core/tests/test_media.py).
    "core:image",
    # Gráficos do próprio usuário: o argumento é o nome do gráfico (test_protected_urls.py).
    "streaming:chart_data",
    "rights:report_chart",
    "finance:chart_data",
}


@pytest.mark.parametrize(("route", "rule"), PEOPLE_ROUTES, ids=str)
def test_people_routes(client, user, route, rule):
    artist = ReleaseFactory(by=user).artist_profile
    member, addressee, stranger = UserFactory(), UserFactory(), UserFactory()
    trashed = CompositionFactory(by=user)
    trashed.soft_delete()
    world = {
        "artist": artist.pk,
        "member": join_artist(artist, member).pk,
        "link": invite_manager(artist, email=addressee.email, by=user).pk,
        "person": Participant.objects.create(created_by=user, name="Rui").pk,
        "trashed": trashed.pk,
    }

    def status(person):
        client.force_login(person)
        return request(client, route, world).status_code

    assert request(client, route, world).status_code == 302
    assert status(stranger) == 404
    if rule == ADDRESSEE:
        assert (status(user), status(member), status(addressee)) == (404, 404, 302)
        return
    done = 200 if route.method == READ else 302
    assert status(member) == {OWNER: 403, ANY_MEMBER: done, "private": 404}[rule]
    assert status(user) in (200, 302)


def test_link_of_another_artist_gets_404(auth_client, user):
    """Dono de um artista não alcança o vínculo ou o membro de outro trocando o id."""
    mine, other = ReleaseFactory(by=user).artist_profile, ReleaseFactory().artist_profile
    link = invite_manager(other, email=UserFactory().email, by=other.memberships.get().user)
    member = join_artist(other, UserFactory())

    for name, child in (
        ("link_flags", link),
        ("link_revoke", link),
        ("member_remove", member),
    ):
        url = reverse(f"profiles:{name}", args=[mine.pk, child.pk])
        assert auth_client.post(url).status_code == 404, name


# --- A tabela tem todas as rotas -------------------------------------------------------


def _routes(resolver, prefix=""):
    """Nome de cada rota que recebe argumento, incluindo os da parte incluída (`include`)."""
    for pattern in resolver.url_patterns:
        if isinstance(pattern, URLResolver):
            space = f"{prefix}{pattern.namespace}:" if pattern.namespace else prefix
            inherited = bool(pattern.pattern.converters)
            for name, has_args in _routes(pattern, space):
                yield name, has_args or inherited
        else:
            yield f"{prefix}{pattern.name}", bool(pattern.pattern.converters)


def test_table_is_complete():
    # O Admin tem regra própria: só superusuário (accounts/tests).
    names = {
        name
        for name, has_args in _routes(get_resolver())
        if has_args and not name.startswith("admin:")
    }

    swept = {
        route.name
        for route in ROUTES
        + RELEASE_ROUTES
        + IMPORT_ROUTES
        + RIGHTS_ROUTES
        + REVENUE_ROUTES
        + FINANCE_ROUTES
        + [route for route, _rule in PEOPLE_ROUTES]
    }
    assert names == swept | EXEMPT
    assert not swept & EXEMPT
