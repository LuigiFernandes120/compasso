"""Registro de atividades: cada serviço que registra, a visibilidade e as telas."""

from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.compositions import services as compositions
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.tests.files import image_bytes, upload, wav_bytes
from apps.profiles.models import Participant
from apps.projects import services
from apps.projects.models import ActivityLog
from apps.projects.permissions import Role
from apps.projects.services import log_activity

from .factories import ProjectFactory, join


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


@pytest.fixture
def project(user):
    return ProjectFactory(by=user, name="EP")


@pytest.fixture
def attachment(song, user, media_root):
    return compositions.upload_new_attachment(
        song, by=user, file=upload("a.wav", wav_bytes()), title="Guia", category="demo"
    )


@pytest.fixture
def new_events(db):
    """Devolve o que foi registrado desde a chamada anterior, do mais antigo ao mais novo."""
    seen = set()

    def collect():
        events = [event for event in ActivityLog.objects.order_by("pk") if event.pk not in seen]
        seen.update(event.pk for event in events)
        return [(event.verb, event.summary.removeprefix("Ana Souza ")) for event in events]

    return collect


class TestCompositionServices:
    def test_create(self, user, new_events):
        song = CompositionFactory(by=user)

        assert new_events() == [("created", "criou a composição")]
        event = ActivityLog.objects.get()
        assert (event.actor, event.composition, event.project) == (user, song, None)
        assert event.summary == "Ana Souza criou a composição"

    def test_update_names_what_changed(self, song, user, new_events):
        new_events()
        compositions.update_composition(song, by=user, title="Maré alta", bpm=90, tags=["mar"])
        [(verb, summary)] = new_events()
        assert verb == "updated" and summary.lower() == "alterou: título, bpm, tags"

        compositions.update_composition(song, by=user, title="Maré alta", tags=["mar"])
        assert new_events() == []

    def test_update_through_the_form(self, auth_client, song, new_events):
        """O formulário altera a instância antes do serviço; a mudança não pode sumir."""
        new_events()
        page = reverse("compositions:edit", args=[song.pk])
        initial = auth_client.get(page).context["form"].initial
        data = {key: value for key, value in initial.items() if value not in (None, [])}
        auth_client.post(page, {**data, "title": "Outro"})

        [(verb, summary)] = new_events()
        assert verb == "updated" and "título" in summary.lower()

    def test_trash_and_restore(self, song, user, new_events):
        new_events()
        compositions.trash_composition(song, by=user)
        compositions.restore_composition(song, by=user)
        assert new_events() == [
            ("deleted", "enviou a composição para a lixeira"),
            ("restored", "restaurou a composição"),
        ]

    def test_restore_from_the_trash_page(
        self, auth_client, user, song, project, attachment, new_events
    ):
        other = CompositionFactory(by=user)
        compositions.trash_attachment(attachment, by=user)
        compositions.trash_composition(other, by=user)
        services.trash_project(project, by=user)
        new_events()

        page = auth_client.get(reverse("core:trash")).text
        for obj in (attachment, other, project):
            url = reverse("core:trash_restore", args=[obj._meta.label_lower, obj.pk])
            assert url in page
            assert auth_client.post(url).status_code == 302

        assert new_events() == [
            ("file_restored", "restaurou o arquivo “Guia”"),
            ("restored", "restaurou a composição"),
            ("restored", "restaurou o projeto"),
        ]

    def test_every_lyrics_service(self, song, user, new_events):
        def sections():
            return list(song.lyric_sections.all())

        operations = [
            lambda: compositions.set_lyrics(song, [{"kind": "verse"}], by=user),
            lambda: compositions.add_section(song, by=user, kind="chorus"),
            lambda: compositions.update_section(
                sections()[0], by=user, kind="verse", label="", text="o mar"
            ),
            lambda: compositions.duplicate_section(sections()[0], by=user),
            lambda: compositions.reorder_sections(
                song, [section.pk for section in reversed(sections())], by=user
            ),
            lambda: compositions.remove_section(sections()[0], by=user),
        ]
        for operation in operations:
            # Sem o evento anterior, para a junção de eventos seguidos não o esconder.
            ActivityLog.objects.all().delete()
            operation()
            assert new_events() == [("lyrics_updated", "alterou a letra")]

    def test_lyrics_in_a_row_become_one_event(self, song, user, other_user, new_events):
        new_events()
        start = datetime(2027, 5, 10, 12, 0, tzinfo=UTC)
        with time_machine.travel(start, tick=False) as clock:
            section = compositions.add_section(song, by=user, kind="verse")
            clock.shift(timedelta(minutes=9))
            compositions.update_section(section, by=user, kind="verse", label="", text="o mar")
            assert len(new_events()) == 1
            assert ActivityLog.objects.first().created_at == start + timedelta(minutes=9)

            # Salvar sem mudar nada não conta, nem empurra a hora.
            clock.shift(timedelta(minutes=1))
            compositions.update_section(section, by=user, kind="verse", label="", text="o mar")
            assert ActivityLog.objects.first().created_at == start + timedelta(minutes=9)

            # Outra pessoa no meio, ou um intervalo maior: linha nova.
            compositions.add_section(song, by=other_user, kind="verse")
            clock.shift(timedelta(minutes=1))
            compositions.add_section(song, by=user, kind="verse")
            clock.shift(timedelta(minutes=10))
            compositions.add_section(song, by=user, kind="verse")
            assert len(new_events()) == 3

    def test_credits(self, song, user, new_events):
        rui = Participant.objects.create(created_by=user, name="Rui")
        new_events()
        credit = compositions.add_credit(song, participant=rui, role="performer", by=user)
        compositions.remove_credit(credit, by=user)
        assert new_events() == [
            ("credit_added", "adicionou o crédito de Rui (Intérprete)"),
            ("credit_removed", "removeu o crédito de Rui (Intérprete)"),
        ]

    def test_files(self, song, attachment, user, new_events):
        assert new_events()[-1] == ("file_uploaded", "enviou o arquivo “Guia”")
        compositions.upload_new_version(attachment, by=user, file=upload("b.wav", wav_bytes()))
        compositions.trash_attachment(attachment, by=user)
        compositions.restore_attachment(attachment, by=user)
        assert new_events() == [
            ("file_updated", "enviou a versão 2 do arquivo “Guia”"),
            ("file_deleted", "excluiu o arquivo “Guia”"),
            ("file_restored", "restaurou o arquivo “Guia”"),
        ]

    def test_versions_log_a_single_event(self, song, user, new_events):
        first = compositions.create_version(song, author=user, note="primeira")
        assert new_events()[-1] == ("version_created", "salvou a versão 1")
        compositions.update_composition(song, by=user, title="Outra", tags=["x"])
        compositions.add_section(song, by=user, kind="verse")
        new_events()

        compositions.restore_version(first, actor=user)

        assert new_events() == [
            ("version_restored", "restaurou a versão 1 (resultado salvo como versão 3)")
        ]

    def test_a_refused_operation_logs_nothing(self, song, user, new_events):
        compositions.create_version(song, author=user, note="primeira")
        new_events()
        with pytest.raises(compositions.CompositionError):
            compositions.create_version(song, author=user, note="segunda")
        assert new_events() == []


class TestProjectServices:
    def test_project(self, user, media_root, new_events):
        project = services.create_project(by=user, name="EP")
        cover = upload("capa.png", image_bytes())
        services.update_project(project, by=user, name="LP", description="", cover=cover)
        services.update_project(project, by=user, name="LP", description="")
        services.trash_project(project, by=user)
        services.restore_project(project, by=user)
        assert new_events() == [
            ("created", "criou o projeto"),
            ("updated", "alterou o projeto: nome, capa"),
            ("deleted", "enviou o projeto para a lixeira"),
            ("restored", "restaurou o projeto"),
        ]

    def test_composition_in_and_out(self, project, song, user, new_events):
        new_events()
        services.add_composition(project, song, by=user)
        services.add_composition(project, song, by=user)  # já está lá: nada acontece
        services.remove_composition(song, by=user)
        assert new_events() == [
            ("composition_added", "colocou “Maré” no projeto “EP”"),
            ("composition_removed", "tirou “Maré” do projeto “EP”"),
        ]
        event = ActivityLog.objects.first()
        assert (event.composition, event.project) == (song, project)

    def test_members(self, song, user, other_user, new_events):
        new_events()
        member = services.add_member(song, user=other_user, role=Role.VIEWER, by=user)
        services.change_role(member, role=Role.EDITOR, by=user)
        services.change_role(member, role=Role.EDITOR, by=user)  # mesmo papel: nada muda
        services.remove_member(member, by=user)
        services.add_member(song, user=other_user, role=Role.ADMIN, by=user)
        services.transfer_ownership(song, to=other_user, by=user)
        services.leave(song, user=user)

        viewer, editor, admin = (
            services.ROLE_LABELS[role] for role in (Role.VIEWER, Role.EDITOR, Role.ADMIN)
        )
        assert new_events() == [
            ("member_added", f"adicionou Bruno Lima como {viewer}"),
            ("role_changed", f"mudou o papel de Bruno Lima para {editor}"),
            ("member_removed", "removeu o acesso de Bruno Lima"),
            ("member_added", f"adicionou Bruno Lima como {admin}"),
            ("owner_changed", "transferiu a propriedade para Bruno Lima"),
            ("member_removed", "saiu"),
        ]

    def test_accepted_invitation(self, project, user, other_user, new_events):
        invitation = services.invite(project, email=other_user.email, role=Role.EDITOR, by=user)
        new_events()
        services.accept_invitation(invitation, user=other_user)
        label = services.ROLE_LABELS[Role.EDITOR]
        assert new_events() == [
            ("member_added", f"Bruno Lima aceitou o convite e entrou como {label}")
        ]


class TestLogActivity:
    def test_never_writes_the_email(self, song):
        nameless = UserFactory(email="secreto@exemplo.com", full_name="")
        nameless.profile.display_name = ""

        event = log_activity(nameless, "commented", "comentou", composition=song)

        assert event.summary == "Alguém comentou"

    def test_long_summary_is_cut(self, song, user):
        assert len(log_activity(user, "updated", "x" * 400, composition=song).summary) == 255

    def test_needs_a_target(self, user):
        with pytest.raises(IntegrityError), transaction.atomic():
            log_activity(user, "updated", "x")


def composition_feed(client, song, **params):
    return client.get(reverse("compositions:tab", args=[song.pk, "atividade"]), params)


def project_feed(client, project, **params):
    return client.get(reverse("projects:activity", args=[project.pk]), params)


class TestVisibility:
    def test_composition_member_does_not_learn_the_project(self, client, song, user, other_user):
        services.add_composition(ProjectFactory(by=user, name="Álbum secreto"), song, by=user)
        join(song, other_user, Role.VIEWER)
        client.force_login(other_user)

        html = composition_feed(client, song).text
        assert "criou a composição" in html and "secreto" not in html
        assert "secreto" not in client.get("/").text

    def test_project_feed_mixes_only_what_is_visible(self, client, song, project, user, other_user):
        services.add_composition(project, song, by=user)
        gone = CompositionFactory(by=user, title="Particular")
        services.add_composition(project, gone, by=user)
        services.remove_composition(gone, by=user)
        join(project, other_user, Role.VIEWER)
        client.force_login(other_user)

        html = project_feed(client, project).text
        assert "criou o projeto" in html and "criou a composição" in html and "Maré" in html
        assert "Particular" not in html

        compositions.trash_composition(song, by=user)
        assert "Maré" not in project_feed(client, project).text

    def test_strangers(self, client, song, project, other_user):
        client.force_login(other_user)
        assert composition_feed(client, song).status_code == 404
        assert project_feed(client, project).status_code == 404

    def test_home_shows_the_last_ten_visible(self, auth_client, song, user, other_user):
        CompositionFactory(by=other_user, title="Alheia")
        ProjectFactory(by=user)
        for number in range(12):
            log_activity(user, "updated", f"passo {number:02}", composition=song)

        response = auth_client.get("/")

        assert len(response.context["recent_activity"]) == 10
        assert "passo 11" in response.text and "passo 01" not in response.text
        assert "Alheia" not in response.text and "criou o projeto" not in response.text


class TestFeed:
    def test_groups_by_local_day(self, client, song, user):
        ActivityLog.objects.all().delete()
        # 02:30 UTC do dia 11 ainda são 22:30 do dia 10 em Manaus.
        for moment, text in (
            (datetime(2027, 5, 9, 15, 0, tzinfo=UTC), "primeiro"),
            (datetime(2027, 5, 10, 15, 0, tzinfo=UTC), "segundo"),
            (datetime(2027, 5, 11, 2, 30, tzinfo=UTC), "terceiro"),
            (datetime(2027, 5, 11, 15, 0, tzinfo=UTC), "quarto"),
        ):
            with time_machine.travel(moment, tick=False):
                log_activity(user, "updated", text, composition=song)

        with time_machine.travel(datetime(2027, 5, 11, 16, 0, tzinfo=UTC), tick=False):
            client.force_login(user)
            html = composition_feed(client, song).text

        order = [">Hoje<", "quarto", ">Ontem<", "terceiro", "22:30", "segundo", "09/05/2027"]
        positions = [html.index(text) for text in [*order, "primeiro"]]
        assert positions == sorted(positions) and html.count(">Ontem<") == 1

    def test_filters(self, client, song, user, other_user):
        join(song, other_user, Role.COMMENTER)
        services.add_comment("composition", song.pk, by=other_user, body="Oi")
        client.force_login(user)

        def summaries(**params):
            events = composition_feed(client, song, **params).context["events"]
            return [event.summary for event in events]

        everything = ["Bruno Lima comentou", "Ana Souza criou a composição"]
        assert summaries() == everything
        assert summaries(tipo="created") == everything[1:]
        assert summaries(pessoa=other_user.pk) == everything[:1]
        assert summaries(pessoa=other_user.pk, tipo="created") == []
        # Valores inválidos são ignorados, inclusive o id de quem não aparece na lista.
        assert summaries(tipo="nada", pessoa=UserFactory().pk) == everything
        form = composition_feed(client, song).context["activity_form"]
        values = [value for value, _label in form.fields["tipo"].choices]
        assert values == ["", "created", "commented"]

    def test_pages_and_queries_do_not_grow(
        self, client, song, project, user, django_assert_max_num_queries
    ):
        services.add_composition(project, song, by=user)
        for number in range(25):
            person = UserFactory(full_name=f"Pessoa {number:02}")
            log_activity(person, "updated", "mexeu", composition=song)
        client.force_login(user)

        for limit, page in (
            (14, reverse("compositions:tab", args=[song.pk, "atividade"])),
            (10, reverse("projects:activity", args=[project.pk])),
            (10, "/"),
        ):
            with django_assert_max_num_queries(limit):
                response = client.get(page)
            assert "Pessoa 24" in response.text
        response = composition_feed(client, song)
        assert len(response.context["events"]) == 20 and "?page=2" in response.text
