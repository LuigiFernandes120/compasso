"""Importação com banco: pré-visualizar, confirmar, desfazer, permissões e telas."""

from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.compositions.services import trash_composition
from apps.compositions.tests.factories import CompositionFactory
from apps.profiles.services import create_artist_profile
from apps.projects.models import Membership
from apps.projects.permissions import Role
from apps.projects.tests.factories import join
from apps.releases.tests.factories import join_artist
from apps.streaming import services
from apps.streaming.importing import batches
from apps.streaming.importing.mapping import FIELD_NAMES, template_mapping
from apps.streaming.importing.readers import read_table
from apps.streaming.models import ImportBatch, MetricEntry, Platform
from apps.streaming.services import MetricError

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("media_root")]

MARCH = date(2026, 3, 1)


@pytest.fixture
def spotify():
    return Platform.objects.get(slug="spotify")


@pytest.fixture
def song(user):
    return CompositionFactory(by=user, title="Maré")


def line(alvo="Maré", valor="10", periodo="03/2026", metrica="streams", tipo="musica", id_alvo=""):
    return [tipo, alvo, id_alvo, "spotify", metrica, "", periodo, valor]


def csv_file(*lines, headers=FIELD_NAMES, name="dados.csv"):
    text = "\n".join(";".join(cells) for cells in [headers, *lines])
    return SimpleUploadedFile(name, text.encode())


def preview(user, *lines):
    file = csv_file(*lines)
    table = read_table(file, file.name)
    return batches.create_batch(
        user=user, file=file, table=table, mapping=template_mapping(table.headers)
    )


def imported(user, *lines):
    return batches.confirm_batch(preview(user, *lines), by=user)


def manual(song, platform, value, user, start=MARCH):
    return services.set_metric(song, platform, "streams", "month", start, value, user).entry


def counts(batch):
    return batch.rows_total, batch.rows_ok, batch.rows_replaced, batch.rows_error


def url(name, batch):
    return reverse(f"streaming:import_{name}", args=[batch.pk])


# --- Pré-visualizar e confirmar --------------------------------------------------------


def test_fifty_valid_and_five_invalid_lines(user):
    for number in range(50):
        CompositionFactory(by=user, title=f"Faixa {number}")
    good = [line(f"Faixa {number}", str(number)) for number in range(50)]
    bad = [
        line("Inexistente"),
        line("Faixa 1", "-3"),
        line("Faixa 2", "1", "13/2026"),
        line("Faixa 3", "1", metrica="seguidores"),
        line("Faixa 4", "7"),
    ]
    batch = preview(user, *good, *bad)

    assert batch.status == "previewed" and counts(batch) == (55, 50, 0, 5)
    assert not MetricEntry.objects.exists()
    errors = batch.rows.filter(status="error")
    assert [row.line_number for row in errors] == [52, 53, 54, 55, 56]
    assert all(row.error_message for row in errors)

    batches.confirm_batch(batch, by=user)
    assert MetricEntry.objects.filter(source="import", import_batch=batch).count() == 50

    again = preview(user, *good, *bad)
    assert counts(again) == (55, 0, 50, 5)
    batches.confirm_batch(again, by=user)
    assert MetricEntry.objects.count() == 50


def test_confirm_records_what_changed(user, song, spotify):
    entry = manual(song, spotify, 5, user)
    before = (entry.created_at, entry.updated_at)
    batch = imported(user, line(valor="10"), line(valor="20", periodo="04/2026"))

    entry.refresh_from_db()
    assert entry.created_at == before[0] and entry.updated_at > before[1]
    assert (entry.value, entry.source, entry.import_batch) == (10, "import", batch)
    replaced, created = batch.rows.all()
    assert (replaced.entry, replaced.previous_value, replaced.previous_source) == (
        entry,
        5,
        "manual",
    )
    assert created.entry.value == 20 and created.previous_value is None
    assert created.entry.created_by == user
    assert batch.status == "confirmed" and batch.confirmed_at


def test_artist_metrics_need_the_owner(user, other_user):
    mine = create_artist_profile(owner=user, stage_name="Banda Azul")
    theirs = create_artist_profile(owner=other_user, stage_name="Trio")
    join_artist(theirs, user)
    batch = imported(
        user,
        line("Banda Azul", metrica="seguidores", tipo="artista"),
        line("Trio", metrica="seguidores", tipo="artista"),
    )

    assert counts(batch) == (2, 1, 0, 1)
    assert MetricEntry.objects.get().artist_profile == mine


@pytest.mark.parametrize(
    ("role", "valid"), [(Role.VIEWER, 0), (Role.COMMENTER, 0), (Role.EDITOR, 1)]
)
def test_only_editable_songs_are_found(user, other_user, role, valid):
    song = CompositionFactory(by=other_user, title="Maré")
    join(song, user, role)

    batch = preview(user, line(), line("Maré", id_alvo=str(song.pk), periodo="04/2026"))
    assert batch.rows_ok == valid * 2


def test_foreign_and_trashed_songs_look_the_same(user, other_user, song):
    foreign = CompositionFactory(by=other_user, title="Segredo")
    trash_composition(song, by=user)

    messages = [
        row.error_message.replace(str(foreign.pk), "N").replace(str(song.pk), "N")
        for row in preview(
            user, line("", id_alvo=str(foreign.pk)), line("", id_alvo=str(song.pk))
        ).rows.all()
    ]
    assert messages[0] == messages[1] and "Segredo" not in messages[0]


def test_confirm_only_once_and_only_by_the_owner(user, other_user, song):
    batch = preview(user, line())

    with pytest.raises(MetricError):
        batches.confirm_batch(batch, by=other_user)
    batches.confirm_batch(batch, by=user)
    for action in (batches.confirm_batch, batches.cancel_batch):
        with pytest.raises(MetricError):
            action(batch, by=user)


def test_confirm_without_valid_lines(user):
    with pytest.raises(MetricError, match="nenhuma linha válida"):
        batches.confirm_batch(preview(user, line("Nada")), by=user)


def test_value_created_after_the_preview_is_not_replaced_silently(user, song, spotify):
    batch = preview(user, line(valor="10"))
    entry = manual(song, spotify, 5, user)

    with pytest.raises(batches.PreviewChangedError):
        batches.confirm_batch(batch, by=user)
    entry.refresh_from_db()
    batch.refresh_from_db()
    assert entry.value == 5
    assert batch.status == "previewed" and counts(batch) == (1, 0, 1, 0)

    batches.confirm_batch(batch, by=user)
    entry.refresh_from_db()
    assert entry.value == 10


def test_access_lost_after_the_preview(user, other_user):
    song = CompositionFactory(by=other_user, title="Maré")
    join(song, user, Role.EDITOR)
    batch = preview(user, line())
    Membership.objects.filter(composition=song, user=user).delete()

    with pytest.raises(batches.PreviewChangedError):
        batches.confirm_batch(batch, by=user)
    batch.refresh_from_db()
    assert batch.rows_error == 1 and not MetricEntry.objects.exists()


def test_unexpected_error_saves_nothing(user, song, monkeypatch):
    batch = preview(user, line(), line(periodo="04/2026"))
    real = batches.write_imported

    def write_then_fail(*args, **kwargs):
        real(*args, **kwargs)
        assert MetricEntry.objects.count() == 2
        raise RuntimeError("disco cheio")

    monkeypatch.setattr(batches, "write_imported", write_then_fail)
    with pytest.raises(MetricError, match="nada foi gravado"):
        batches.confirm_batch(batch, by=user)

    batch.refresh_from_db()
    assert batch.status == "failed" and not MetricEntry.objects.exists()


def test_failed_creation_leaves_no_file(user, song, media_root, monkeypatch):
    def fail(*args):
        raise RuntimeError

    monkeypatch.setattr(batches, "_store_preview", fail)
    with pytest.raises(RuntimeError):
        preview(user, line())
    assert not ImportBatch.objects.exists()
    assert not [path for path in media_root.rglob("*") if path.is_file()]


def test_confirm_does_not_query_per_line(user, song, django_assert_max_num_queries):
    lines = [line(periodo=f"{day:02}/03/2026")[:5] + ["dia"] for day in range(1, 31)]
    lines = [[*cells, f"{day:02}/03/2026", "1"] for day, cells in enumerate(lines, start=1)]
    batch = preview(user, *lines)

    with django_assert_max_num_queries(30):
        batches.confirm_batch(batch, by=user)
    assert MetricEntry.objects.count() == 30


# --- Desfazer --------------------------------------------------------------------------


def test_undo_restores_the_previous_state(user, song, spotify):
    entry = manual(song, spotify, 5, user)
    batch = imported(user, line(valor="10"), line(periodo="04/2026"))

    batches.undo_batch(batch, by=user)

    left = MetricEntry.objects.get()
    assert (left.pk, left.value, left.source, left.import_batch) == (entry.pk, 5, "manual", None)
    batch.refresh_from_db()
    assert batch.status == "undone" and batch.undone_at
    with pytest.raises(MetricError):
        batches.undo_batch(batch, by=user)


def test_undo_is_refused_after_a_manual_edit(user, song, spotify):
    batch = imported(user, line(), line(periodo="04/2026"))
    manual(song, spotify, 99, user)

    with pytest.raises(batches.UndoConflictError) as caught:
        batches.undo_batch(batch, by=user)

    assert [conflict.row.line_number for conflict in caught.value.conflicts] == [2]
    assert "editado" in caught.value.conflicts[0].reason
    # Nem a linha sem conflito é desfeita.
    assert MetricEntry.objects.count() == 2
    batch.refresh_from_db()
    assert batch.status == "confirmed"


def test_saving_the_same_value_by_hand_is_not_an_edit(user, song, spotify):
    batch = imported(user, line(valor="10"))
    manual(song, spotify, 10, user)

    batches.undo_batch(batch, by=user)
    assert not MetricEntry.objects.exists()


def test_imports_are_undone_from_the_last_to_the_first(user, song):
    first = imported(user, line(valor="10"))
    # Mesmo valor: a segunda importação também passa a ser dona do registro.
    second = imported(user, line(valor="10"))

    with pytest.raises(batches.UndoConflictError) as caught:
        batches.undo_batch(first, by=user)
    assert "outra importação" in caught.value.conflicts[0].reason

    batches.undo_batch(second, by=user)
    entry = MetricEntry.objects.get()
    assert (entry.value, entry.source, entry.import_batch) == (10, "import", first)
    batches.undo_batch(first, by=user)
    assert not MetricEntry.objects.exists()


def test_undo_after_entries_were_deleted(user, song, spotify):
    created = imported(user, line(periodo="04/2026"))
    services.delete_metric(MetricEntry.objects.get(), by=user)
    batches.undo_batch(created, by=user)
    created.refresh_from_db()
    assert created.status == "undone"

    manual(song, spotify, 5, user)
    replaced = imported(user, line())
    services.delete_metric(MetricEntry.objects.get(), by=user)
    with pytest.raises(batches.UndoConflictError) as caught:
        batches.undo_batch(replaced, by=user)
    assert "excluído" in caught.value.conflicts[0].reason


def test_undo_needs_access_to_the_songs(user, song):
    batch = imported(user, line())
    trash_composition(song, by=user)

    with pytest.raises(batches.UndoConflictError) as caught:
        batches.undo_batch(batch, by=user)
    assert "não pode mais editar" in caught.value.conflicts[0].reason
    assert MetricEntry.objects.count() == 1


# --- Telas -----------------------------------------------------------------------------


def test_full_flow(auth_client, song, spotify, user):
    manual(song, spotify, 5, user)
    file = csv_file(line(valor="10"), line(periodo="04/2026"), line("Nada"))
    response = auth_client.post(reverse("streaming:import_new"), {"file": file})
    batch = ImportBatch.objects.get()

    assert response.url == url("detail", batch)
    page = auth_client.get(response.url).text
    assert "Importar 2 linhas" in page and "vai substituir um valor" in page
    assert "Todas (3)" in page and "Erro (1)" in page and "“Nada” não encontrado" in page
    only_errors = auth_client.get(response.url, {"situacao": "error"}).text
    assert "“Nada” não encontrado" in only_errors and "04/2026" not in only_errors
    assert "04/2026" in auth_client.get(response.url, {"situacao": "xyz"}).text

    page = auth_client.post(url("confirm", batch), follow=True).text
    assert "Importação concluída. Novas: 1. Substituídas: 1." in page
    assert "Valor anterior" in page and url("undo", batch) in page
    assert url("detail", batch) in auth_client.get(reverse("streaming:import_list")).text

    page = auth_client.post(url("undo", batch), follow=True).text
    assert "Importação desfeita" in page and url("undo", batch) not in page
    assert MetricEntry.objects.get().value == 5
    # Repetir não faz nada além de avisar.
    assert "não está mais disponível" in auth_client.post(url("undo", batch), follow=True).text
    assert "não está mais disponível" in auth_client.post(url("confirm", batch), follow=True).text


def test_undo_conflict_page(auth_client, song, spotify, user):
    batch = imported(user, line())
    manual(song, spotify, 99, user)

    response = auth_client.post(url("undo", batch))
    assert response.status_code == 409
    assert "Linha 2: Maré" in response.text and "editado depois" in response.text


def test_changed_preview_page(auth_client, song, spotify, user):
    batch = preview(user, line())
    manual(song, spotify, 5, user)

    assert "Os dados mudaram" in auth_client.post(url("confirm", batch), follow=True).text


def test_mapping_flow_and_memory(auth_client, song):
    headers = ["Tipo", "Song", "Mês", "Reproduções", "Loja", "Qual", "Obs"]
    cells = ["musica", "Maré", "2026-03-10", "1.234", "Spotify", "streams", "x"]

    def send():
        file = csv_file(cells, headers=headers)
        return auth_client.post(reverse("streaming:import_new"), {"file": file}).url

    target = send()
    batch = ImportBatch.objects.get()
    assert target == url("mapping", batch) and batch.status == "uploaded"
    assert auth_client.get(url("detail", batch)).url == target
    page = auth_client.get(target).text
    assert '<option value="Reproduções" selected>' in page and "Começo do arquivo" in page
    assert '<option value="Qual" selected>' not in page

    data = {
        "tipo_alvo": "Tipo",
        "alvo": "Song",
        "periodo_inicio": "Mês",
        "valor": "Reproduções",
        "plataforma": "Loja",
    }
    assert "obrigatório" in auth_client.post(target, data).text
    repeated = auth_client.post(target, data | {"metrica": "Loja"}).text
    assert "já foi escolhida" in repeated
    assert auth_client.post(target, data | {"metrica": "Qual"}).url == url("detail", batch)

    auth_client.post(url("confirm", batch))
    assert song.metrics.get().value == 1234
    assert auth_client.get(target).url == url("detail", batch)
    # Na segunda planilha, a coluna sem sinônimo já vem escolhida.
    assert '<option value="Qual" selected>' in auth_client.get(send()).text


def test_columns_can_be_changed_after_the_preview(auth_client, song, user):
    batch = preview(user, line())
    data = {name: name for name in FIELD_NAMES} | {"valor": "alvo", "alvo": "valor"}

    auth_client.post(url("mapping", batch), data)
    batch.refresh_from_db()
    assert counts(batch) == (1, 0, 0, 1) and batch.rows.count() == 1


def test_mapping_of_a_batch_confirmed_meanwhile(auth_client, song, user, monkeypatch):
    batch = preview(user, line())

    def refuse(*args, **kwargs):
        raise MetricError("não está mais disponível")

    monkeypatch.setattr(batches, "map_columns", refuse)
    data = {name: name for name in FIELD_NAMES}
    assert "disponível" in auth_client.post(url("mapping", batch), data, follow=True).text


def test_cancel_removes_batch_and_file(
    auth_client, user, song, media_root, django_capture_on_commit_callbacks
):
    batch = preview(user, line())
    assert [path for path in media_root.rglob("*.csv")]

    with django_capture_on_commit_callbacks(execute=True):
        response = auth_client.post(url("cancel", batch))
    assert response.url == reverse("streaming:import_list")
    assert not ImportBatch.objects.exists()
    assert not [path for path in media_root.rglob("*.csv")]

    done = imported(user, line())
    assert auth_client.post(url("cancel", done)).url == url("detail", done)
    assert ImportBatch.objects.filter(pk=done.pk).exists()


def test_other_people_get_404(client, other_user, user, song):
    batch = preview(user, line("Nada"), line())
    # Editar a mesma música não dá acesso ao lote.
    join(song, other_user, Role.EDITOR)
    client.force_login(other_user)

    for name in ("detail", "mapping", "original", "errors"):
        assert client.get(url(name, batch)).status_code == 404
    for name in ("confirm", "cancel", "undo", "mapping"):
        assert client.post(url(name, batch)).status_code == 404
    assert "dados.csv" not in client.get(reverse("streaming:import_list")).text


def test_login_and_methods(client, auth_client, user, song):
    batch = preview(user, line())
    for name in ("confirm", "cancel", "undo"):
        assert auth_client.get(url(name, batch)).status_code == 405
    client.logout()
    assert "/conta/entrar/" in client.get(url("original", batch)).url


def test_original_download_and_missing_file(auth_client, user, song):
    batch = preview(user, line())
    response = auth_client.get(url("original", batch))

    assert b"".join(response.streaming_content).startswith(b"tipo_alvo;alvo")
    assert 'filename="dados.csv"' in response["Content-Disposition"]
    assert batch.file.name.startswith(f"imports/{batch.pk}/") and "dados" not in batch.file.name

    batch.file.storage.delete(batch.file.name)
    assert auth_client.get(url("original", batch)).status_code == 404
    assert auth_client.get(url("mapping", batch)).status_code == 404


def test_error_report_is_safe_and_can_be_sent_again(auth_client, user, song):
    batch = preview(user, line("=HYPERLINK(1)"), line(), line(valor="-5"))
    response = auth_client.get(url("errors", batch))

    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("linha;tipo_alvo;alvo;") and len(lines) == 3
    assert ";'=HYPERLINK(1);" in lines[1] and lines[1].startswith("2;")
    assert ";'-5;" in lines[2]


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("a.xlsm", b"x", "macros"),
        ("a.pdf", b"%PDF-", "CSV ou XLSX"),
        ("a.csv", b"alvo;valor\n", "cabeçalho"),
        ("a.csv", b"", "vazio"),
    ],
)
def test_refused_uploads(auth_client, name, content, message):
    response = auth_client.post(
        reverse("streaming:import_new"), {"file": SimpleUploadedFile(name, content)}
    )
    assert response.status_code == 200 and message in response.text
    assert not ImportBatch.objects.exists()


def test_templates_and_empty_pages(auth_client):
    csv = auth_client.get(reverse("streaming:import_template", args=["csv"]))
    xlsx = auth_client.get(reverse("streaming:import_template", args=["xlsx"]))

    assert csv.content.startswith(b"\xef\xbb\xbftipo_alvo;") and xlsx.content.startswith(b"PK")
    assert auth_client.get(reverse("streaming:import_template", args=["ods"])).status_code == 404
    assert "Nenhuma importação ainda." in auth_client.get(reverse("streaming:import_list")).text
    assert "Modelo em Excel" in auth_client.get(reverse("streaming:import_new")).text


def test_preview_shows_only_the_first_lines(auth_client, user, monkeypatch):
    monkeypatch.setattr("apps.streaming.import_views.PREVIEW_ROWS", 2)
    batch = preview(user, *[line("Nada", str(n)) for n in range(3)])

    page = auth_client.get(url("detail", batch)).text
    assert "Mostrando as primeiras 2 de 3 linhas." in page
    assert "Nenhuma linha pode ser importada" in page and url("confirm", batch) not in page


def test_admin_shows_no_link_to_the_file(client, user, song):
    batch = preview(user, line())
    user.is_staff = user.is_superuser = True
    user.save()
    client.force_login(user)

    page = client.get(reverse("admin:streaming_importbatch_change", args=[batch.pk]))
    assert page.status_code == 200 and batch.file.name not in page.text
    assert str(batch) == "dados.csv" and str(batch.rows.get()) == f"{batch.pk}:2"
