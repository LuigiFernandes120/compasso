"""Comando `seed_demo` (fase 20, tarefa 20.1)."""

import io
from collections import Counter

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.urls import reverse

from apps.compositions.models import AttachmentVersion, Composition
from apps.compositions.tests.factories import CompositionFactory
from apps.compositions.uploads import validate_receipt, validate_upload
from apps.core.demo import DEMO_PASSWORD, demo_email
from apps.core.demo.build import DemoBuilder
from apps.core.demo.reset import clear
from apps.finance.models import Expense
from apps.notifications.models import Notification
from apps.profiles.models import ArtistProfile, Participant
from apps.projects import services as projects
from apps.projects.models import ActivityLog, Comment, Membership
from apps.rights.models import RevenueDistribution, RevenueEntry, RightsSplit
from apps.workflow.models import StageChange, Task

pytestmark = pytest.mark.django_db
User = get_user_model()


def run(*args) -> str:
    out = io.StringIO()
    call_command("seed_demo", *args, stdout=out)
    return out.getvalue()


def rows() -> Counter:
    """Quantos registros há em cada tabela dos nossos apps."""
    models = [model for model in apps.get_models() if model.__module__.startswith("apps.")]
    return Counter({model._meta.label: model._base_manager.count() for model in models})


@pytest.fixture
def debug(settings):
    settings.DEBUG = True


def test_refuses_to_run_outside_development(settings):
    settings.DEBUG = False

    for option in ([], ["--reset"], ["--clear"]):
        with pytest.raises(CommandError, match="DEBUG=True"):
            run(*option)

    assert not User.objects.exists()


def test_clear_without_demo_data_is_harmless():
    assert clear() == 0


def test_seed_twice_then_clear(debug, media_root, django_capture_on_commit_callbacks):
    before = rows()

    first = run()
    seeded = rows()
    again = run()

    assert "Composições: 12" in first
    assert DEMO_PASSWORD in first and demo_email("ana") in first
    assert "já existem" in again
    assert rows() == seeded

    # Só o que é da demonstração sai: o que veio das migrations e de outras contas fica.
    mine = CompositionFactory(title="De verdade")
    kept = rows() - seeded
    with django_capture_on_commit_callbacks(execute=True):
        run("--clear")

    assert rows() == before + kept
    assert Composition.objects.get() == mine
    assert not [path for path in media_root.rglob("*") if path.is_file()]


def test_reset_recreates(debug, demo):
    old = set(User.objects.filter(email=demo_email("ana")).values_list("pk", flat=True))
    Composition.objects.filter(title="Farol").update(title="Mexida")

    run("--reset")

    assert Composition.objects.filter(title="Farol").count() == 1
    assert not Composition.objects.filter(title="Mexida").exists()
    assert User.objects.get(email=demo_email("ana")).pk not in old


def test_clear_stops_when_a_real_account_depends_on_the_demo(debug, demo, user):
    song = CompositionFactory(by=user)
    projects.add_member(song, user=demo.users["ana"], role="commenter", by=user)
    projects.add_comment("composition", song.pk, by=demo.users["ana"], body="Oi")

    with pytest.raises(CommandError, match="Nada foi apagado"):
        run("--clear")

    assert Composition.objects.filter(title="Farol").exists()
    assert User.objects.filter(email=demo_email("ana")).exists()


def test_same_data_every_time(demo, media_root):
    """A semente do sorteio é fixa: capturas de tela e números não mudam entre execuções."""
    first = list(RevenueEntry.objects.order_by("pk").values_list("gross", "exchange_rate"))
    clear()
    DemoBuilder().create()

    assert list(RevenueEntry.objects.order_by("pk").values_list("gross", "exchange_rate")) == first


def test_covers_every_feature(demo):
    """O que a tarefa 20.1 pede."""
    songs = Composition.objects.all()
    assert User.objects.count() == 4
    assert User.objects.filter(is_superuser=True).count() == 1
    assert songs.count() == 12
    assert len(set(songs.values_list("current_stage", flat=True))) >= 7
    assert set(songs.values_list("status", flat=True)) == set(Composition.Status.values)
    assert set(Membership.objects.values_list("role", flat=True)) == {
        "owner",
        "admin",
        "editor",
        "commenter",
        "viewer",
    }
    tasks = Task.objects.all()
    assert tasks.count() >= 20
    assert tasks.filter(status="todo", due_date__lt=demo.today).exists()
    assert tasks.filter(due_date__range=(demo.today, demo.today.replace(year=9999))).exists()
    assert {release.status for release in demo.releases.values()} >= {"scheduled", "planned"}
    assert set(RevenueEntry.objects.values_list("currency", flat=True)) == {"BRL", "USD"}
    assert set(RevenueDistribution.objects.values_list("status", flat=True)) == {"pending", "paid"}
    assert set(RightsSplit.objects.values_list("kind", flat=True)) == {"authorship", "master"}
    assert Participant.objects.filter(user=None).exists()
    assert Expense.objects.filter(scope="personal").exists()
    assert ArtistProfile.objects.filter(is_public=True).count() == 1
    for user in (demo.users["ana"], demo.users["bruno"], demo.users["carla"]):
        assert Notification.objects.filter(recipient=user, read_at=None).exists()


def test_revenue_is_fully_distributed(demo):
    for entry in RevenueEntry.objects.prefetch_related("distributions"):
        assert sum(part.amount for part in entry.distributions.all()) == entry.net


def test_generated_files_pass_the_upload_checks(demo):
    versions = AttachmentVersion.objects.select_related("attachment")
    assert versions.count() == 13
    for version in versions:
        with version.file.open() as file:
            assert validate_upload(file, version.attachment.category).mime == version.mime
    receipts = [item.receipt for item in Expense.objects.exclude(receipt="")]
    receipts += [item.receipt for item in RevenueDistribution.objects.exclude(receipt="")]
    assert receipts
    for receipt in receipts:
        with receipt.open() as file:
            validate_receipt(file)


def test_history_is_spread_over_time(demo):
    """Sem o ajuste de datas, tudo teria acontecido no mesmo segundo."""
    song = demo.songs["farol"]
    changes = list(StageChange.objects.filter(composition=song).order_by("changed_at"))
    logged = ActivityLog.objects.filter(composition=song, verb="stage_changed")

    assert (changes[-1].changed_at - changes[0].changed_at).days > 5
    # O histórico de etapas e a atividade contam a mesma história.
    assert [item.changed_at for item in changes[1:]] == list(
        logged.order_by("created_at").values_list("created_at", flat=True)
    )
    assert changes[-1].to_stage == Composition.objects.get(pk=song.pk).current_stage
    assert Comment.objects.filter(target_type="composition", target_id=song.pk).exists()


def test_password_works(demo, client):
    data = {"email": demo_email("ana"), "password": DEMO_PASSWORD}

    response = client.post(reverse("accounts:login"), data)

    assert response.status_code == 302
