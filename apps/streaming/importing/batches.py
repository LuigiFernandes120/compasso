"""
Lotes de importação: criar, pré-visualizar, confirmar, cancelar e desfazer.

A pré-visualização não reserva nada: entre ela e a confirmação, músicas e métricas podem
mudar. Por isso a confirmação valida tudo de novo, com os alvos travados, e só grava se o
resultado for o mesmo que a pessoa viu.
"""

import logging
from typing import NamedTuple

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.compositions.models import Composition
from apps.core.http import clean_file_name
from apps.profiles.permissions import artists_with_editable_metrics_for
from apps.projects.permissions import Action, action_q

from ..models import ImportBatch, ImportRow, MetricEntry, Platform
from ..services import (
    WRITE_BATCH_SIZE,
    MetricError,
    MetricKey,
    key_of,
    lock_targets,
    update_entries,
    write_imported,
)
from .mapping import apply_mapping
from .readers import Table, read_table
from .text import fold
from .validators import Catalog, RowResult, mark_replacements, validate_rows

logger = logging.getLogger(__name__)
Status = ImportBatch.Status


class PreviewChangedError(MetricError):
    """Os dados mudaram desde a pré-visualização, que já foi refeita."""


class UndoConflict(NamedTuple):
    row: ImportRow
    reason: str


class UndoConflictError(MetricError):
    def __init__(self, conflicts: list[UndoConflict]):
        super().__init__(
            _("Não foi possível desfazer: há registros que mudaram depois da importação.")
        )
        self.conflicts = conflicts


# --- Leitura do banco para os validadores ----------------------------------------------


def load_catalog(user) -> Catalog:
    """Só o que `user` pode editar: o resto nem chega aos validadores."""
    songs = Composition.objects.filter(action_q(user, Action.EDIT))
    artists = artists_with_editable_metrics_for(user)
    platforms = {}
    for pk, slug, name in Platform.objects.values_list("pk", "slug", "name"):
        platforms[fold(name)] = platforms[fold(slug)] = pk
    return Catalog(
        targets={
            "composition": dict(songs.values_list("pk", "title")),
            "artist_profile": dict(artists.values_list("pk", "stage_name")),
        },
        platforms=platforms,
    )


def _existing(results: list[RowResult]) -> dict[MetricKey, MetricEntry]:
    """Registros já gravados para as chaves das linhas válidas."""
    keys = {result.key for result in results if result.key}
    if not keys:
        return {}
    ids = {"composition": set(), "artist_profile": set()}
    for key in keys:
        ids[key.field].add(key.target_id)
    starts = [key.period_start for key in keys]
    # Traz um pouco a mais (o intervalo inteiro) e filtra aqui: uma condição por linha
    # daria uma consulta com milhares de ORs.
    entries = MetricEntry.objects.filter(
        Q(composition__in=ids["composition"]) | Q(artist_profile__in=ids["artist_profile"]),
        period_start__range=(min(starts), max(starts)),
    )
    return {key: entry for entry in entries if (key := key_of(entry)) in keys}


def _evaluate(rows, user) -> tuple[list[RowResult], dict[MetricKey, MetricEntry]]:
    results = validate_rows(rows, load_catalog(user))
    existing = _existing(results)
    mark_replacements(results, {key: entry.value for key, entry in existing.items()})
    return results, existing


# --- Criação e pré-visualização --------------------------------------------------------


def create_batch(*, user, file, table: Table, mapping: dict | None) -> ImportBatch:
    """
    Guarda a planilha. Com `mapping` (o arquivo é do template), já gera a pré-visualização;
    sem ele, o lote espera a escolha das colunas.
    """
    batch = ImportBatch(user=user, original_name=clean_file_name(file.name))
    try:
        with transaction.atomic():
            batch.save()  # o caminho do arquivo usa o id do lote
            batch.file.save(file.name, file)
            if mapping:
                _store_preview(batch, table, mapping)
    except Exception:
        # O rollback desfaz o registro, mas não o arquivo.
        if batch.file:
            batch.file.storage.delete(batch.file.name)
        raise
    return batch


def read_batch(batch: ImportBatch) -> Table:
    with batch.file.open("rb") as file:
        return read_table(file, batch.file.name)


@transaction.atomic
def map_columns(batch: ImportBatch, *, by, table: Table, mapping: dict) -> ImportBatch:
    """Aplica (ou refaz) a escolha de colunas de um lote que ainda não foi confirmado."""
    batch = _lock_batch(batch, by, Status.UPLOADED, Status.PREVIEWED)
    _store_preview(batch, table, mapping)
    return batch


def _store_preview(batch: ImportBatch, table: Table, mapping: dict) -> None:
    rows = [(number, apply_mapping(row, mapping)) for number, row in table.rows]
    results, _existing_entries = _evaluate(rows, batch.user)
    _save_results(batch, results)


def _save_results(batch: ImportBatch, results: list[RowResult]) -> None:
    batch.rows.all().delete()
    ImportRow.objects.bulk_create(
        [
            ImportRow(
                batch=batch,
                line_number=result.line_number,
                status=result.status,
                error_message=result.error_message,
                raw=result.raw,
                previous_value=result.previous_value,
            )
            for result in results
        ],
        batch_size=WRITE_BATCH_SIZE,
    )
    statuses = [result.status for result in results]
    batch.status = Status.PREVIEWED
    batch.rows_total = len(results)
    batch.rows_ok = statuses.count(ImportRow.Status.OK)
    batch.rows_replaced = statuses.count(ImportRow.Status.REPLACED)
    batch.rows_error = statuses.count(ImportRow.Status.ERROR)
    batch.save()


def _lock_batch(batch: ImportBatch, by, *statuses) -> ImportBatch:
    """Trava o lote: um clique duplo em "confirmar" ou "desfazer" só vale uma vez."""
    locked = ImportBatch.objects.select_for_update().filter(pk=batch.pk, user=by).first()
    if locked is None or locked.status not in statuses:
        raise MetricError(_("Esta importação não está mais disponível para essa ação."))
    return locked


# --- Confirmação -----------------------------------------------------------------------


def confirm_batch(batch: ImportBatch, *, by) -> ImportBatch:
    """
    Grava as linhas válidas, todas ou nenhuma. As linhas com erro só ficam listadas.

    Se algo mudou desde a pré-visualização, ela é refeita e nada é gravado
    (`PreviewChangedError`): substituir um valor sem avisar contrariaria o D-044.
    """
    try:
        with transaction.atomic():
            batch, applied = _confirm(batch, by)
    except MetricError:
        raise
    except Exception as exc:
        logger.exception("Falha ao confirmar a importação %s", batch.pk)
        ImportBatch.objects.filter(pk=batch.pk, status=Status.PREVIEWED).update(
            status=Status.FAILED, updated_at=timezone.now()
        )
        raise MetricError(
            _("A importação falhou e nada foi gravado. Envie o arquivo de novo.")
        ) from exc
    # Fora da transação: a exceção desfaria a pré-visualização nova.
    if not applied:
        raise PreviewChangedError(
            _("Os dados mudaram desde a pré-visualização. Confira de novo antes de confirmar.")
        )
    return batch


def _confirm(batch: ImportBatch, by) -> tuple[ImportBatch, bool]:
    batch = _lock_batch(batch, by, Status.PREVIEWED)
    if not batch.rows_valid:
        raise MetricError(_("Não há nenhuma linha válida para importar."))
    rows = list(batch.rows.all())
    raw = [(row.line_number, row.raw) for row in rows]
    # A primeira avaliação só descobre quais alvos travar; a que vale é a segunda.
    results, _unused = _evaluate(raw, by)
    lock_targets({result.key[:2] for result in results if result.key})
    results, existing = _evaluate(raw, by)

    seen = [(row.status, row.previous_value) for row in rows]
    if seen != [(result.status, result.previous_value) for result in results]:
        _save_results(batch, results)
        return batch, False

    # Antes de gravar: write_imported altera os registros de `existing`.
    before = {key: (entry.source, entry.import_batch_id) for key, entry in existing.items()}
    values = {result.key: result.value for result in results if result.key}
    written = write_imported(values, existing, user=by, batch=batch)
    applied = []
    for row, result in zip(rows, results, strict=True):
        if result.key:
            row.entry = written[result.key]
            row.previous_source, row.previous_batch_id = before.get(result.key, ("", None))
            applied.append(row)
    # Upsert pelo id, pelo mesmo motivo de `update_entries`.
    ImportRow.objects.bulk_create(
        applied,
        batch_size=WRITE_BATCH_SIZE,
        update_conflicts=True,
        unique_fields=["id"],
        update_fields=["entry", "previous_source", "previous_batch"],
    )
    batch.status, batch.confirmed_at = Status.CONFIRMED, timezone.now()
    batch.save(update_fields=["status", "confirmed_at", "updated_at"])
    return batch, True


@transaction.atomic
def cancel_batch(batch: ImportBatch, *, by) -> None:
    """Apaga o lote que ainda não gravou nada; o arquivo sai junto (signals.py)."""
    _lock_batch(batch, by, Status.UPLOADED, Status.PREVIEWED).delete()


# --- Desfazer --------------------------------------------------------------------------


@transaction.atomic
def undo_batch(batch: ImportBatch, *, by) -> ImportBatch:
    """
    Volta ao estado anterior: apaga o que o lote criou e restaura o que ele substituiu.

    Tudo ou nada: se algum registro mudou depois, `UndoConflictError` diz quais.
    """
    batch = _lock_batch(batch, by, Status.CONFIRMED)
    rows = list(batch.rows.exclude(status=ImportRow.Status.ERROR))
    entry_ids = [row.entry_id for row in rows if row.entry_id]
    lock_targets({key_of(entry)[:2] for entry in MetricEntry.objects.filter(pk__in=entry_ids)})
    # Lidos de novo, agora com a trava.
    entries = MetricEntry.objects.in_bulk(entry_ids)
    catalog = load_catalog(by)

    conflicts, created, restored = [], [], []
    for row in rows:
        entry = entries.get(row.entry_id)
        was_created = row.previous_value is None
        if entry is None:
            # O que o lote criou e alguém já apagou está como antes da importação.
            if not was_created:
                conflicts.append(UndoConflict(row, _("O registro foi excluído depois.")))
            continue
        key = key_of(entry)
        if entry.import_batch_id != batch.pk:
            reason = (
                _("O valor foi substituído por outra importação; desfaça-a primeiro.")
                if entry.import_batch_id
                else _("O valor foi editado depois.")
            )
            conflicts.append(UndoConflict(row, reason))
        elif key.target_id not in catalog.targets[key.field]:
            conflicts.append(
                UndoConflict(row, _("Você não pode mais editar as métricas deste item."))
            )
        elif was_created:
            created.append(entry.pk)
        else:
            entry.value, entry.source = row.previous_value, row.previous_source
            entry.import_batch_id = row.previous_batch_id
            restored.append(entry)
    if conflicts:
        raise UndoConflictError(conflicts)

    MetricEntry.objects.filter(pk__in=created).delete()
    update_entries(restored)
    batch.status, batch.undone_at = Status.UNDONE, timezone.now()
    batch.save(update_fields=["status", "undone_at", "updated_at"])
    return batch
