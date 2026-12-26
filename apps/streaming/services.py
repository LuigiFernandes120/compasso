"""
Regras que gravam métricas.

Quem pode gravar depende do alvo (docs/permissoes.md §5): na composição, `EDIT`; no perfil
artístico, ser o responsável. A importação (`importing/batches.py`) grava muitas linhas de
uma vez por `lock_targets` e `write_imported`, com as mesmas validações.
"""

from collections.abc import Iterable
from datetime import date
from enum import StrEnum
from typing import NamedTuple

from django.db import transaction
from django.utils.translation import gettext as _

from apps.compositions.models import Composition
from apps.profiles.models import ArtistProfile
from apps.profiles.permissions import ArtistAction
from apps.projects.permissions import Action, require

from .models import ARTIST_METRICS, MAX_VALUE, TRACK_METRICS, MetricEntry, MetricType, Platform
from .periods import Granularity, PeriodError, check_not_future, normalize

METRICS_BY_FIELD = {"composition": TRACK_METRICS, "artist_profile": ARTIST_METRICS}
WRITE_BATCH_SIZE = 1000


class MetricError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


class WriteStatus(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    UNCHANGED = "unchanged"


class MetricWrite(NamedTuple):
    """Resultado de `set_metric`; `previous` é o valor substituído."""

    status: WriteStatus
    entry: MetricEntry
    previous: int | None


def _target_field(target) -> str:
    if isinstance(target, Composition):
        return "composition"
    if isinstance(target, ArtistProfile):
        return "artist_profile"
    raise TypeError(f"Alvo de métrica desconhecido: {type(target).__name__}")


def metrics_for(target) -> tuple[MetricType, ...]:
    """Métricas que fazem sentido para o alvo (D-042)."""
    return METRICS_BY_FIELD[_target_field(target)]


def require_edit(user, target) -> None:
    action = Action.EDIT if isinstance(target, Composition) else ArtistAction.EDIT_METRICS
    require(user, action, target)


def _lock(target, user):
    """
    Trava o alvo e confere a permissão.

    A trava é no alvo, e não na métrica: um registro que ainda não existe não pode ser
    travado, e duas gravações do mesmo período criariam duas linhas.
    """
    locked = type(target).all_objects.select_for_update().get(pk=target.pk)
    require_edit(user, locked)
    return locked


def _clean(allowed_metrics, metric, granularity, period_start: date, value) -> date:
    if metric not in allowed_metrics:
        raise MetricError(
            _("“%(metric)s” não é uma métrica deste tipo de item.")
            % {"metric": MetricType(metric).label if metric in MetricType.values else metric}
        )
    if granularity not in Granularity.values:
        raise MetricError(_("Granularidade inválida."))
    # bool é subclasse de int em Python: True não pode virar 1 stream.
    if isinstance(value, bool) or not isinstance(value, int):
        raise MetricError(_("O valor precisa ser um número inteiro."))
    if not 0 <= value <= MAX_VALUE:
        raise MetricError(_("O valor precisa ser zero ou positivo."))
    start = normalize(period_start, granularity)
    try:
        check_not_future(start)
    except PeriodError as exc:
        raise MetricError(str(exc)) from exc
    return start


def _write(target, platform, metric, granularity, start, value, user, source) -> MetricWrite:
    """Grava um valor já validado, com o alvo travado."""
    entry = MetricEntry.objects.filter(
        **{_target_field(target): target},
        platform=platform,
        metric=metric,
        granularity=granularity,
        period_start=start,
    ).first()
    if entry is None:
        entry = MetricEntry.objects.create(
            **{_target_field(target): target},
            platform=platform,
            metric=metric,
            granularity=granularity,
            period_start=start,
            value=value,
            source=source,
            created_by=user,
        )
        return MetricWrite(WriteStatus.CREATED, entry, None)
    if entry.value == value:
        return MetricWrite(WriteStatus.UNCHANGED, entry, value)
    previous = entry.value
    entry.value, entry.source = value, source
    # O registro deixa de ser do lote que o importou, que não pode mais desfazê-lo.
    entry.import_batch = None
    entry.save(update_fields=["value", "source", "import_batch", "updated_at"])
    return MetricWrite(WriteStatus.UPDATED, entry, previous)


@transaction.atomic
def set_metric(
    target,
    platform: Platform,
    metric: str,
    granularity: str,
    period_start: date,
    value: int,
    user,
    source: str = MetricEntry.Source.MANUAL,
) -> MetricWrite:
    """Cria ou substitui o valor do período (o período é normalizado aqui)."""
    target = _lock(target, user)
    start = _clean(metrics_for(target), metric, granularity, period_start, value)
    return _write(target, platform, metric, granularity, start, value, user, source)


@transaction.atomic
def set_metrics_bulk(
    target,
    platform: Platform,
    granularity: str,
    period_start: date,
    values: dict,
    user,
    source: str = MetricEntry.Source.MANUAL,
) -> dict[str, MetricWrite]:
    """
    Grava a grade de um período e plataforma: métrica → valor; `None` não grava.

    Tudo ou nada: tudo é validado antes da primeira gravação, e a transação desfaz o resto
    se algo falhar no meio.
    """
    target = _lock(target, user)
    filled = {metric: value for metric, value in values.items() if value is not None}
    if not filled:
        raise MetricError(_("Preencha ao menos um valor."))
    start = None
    for metric, value in filled.items():
        start = _clean(metrics_for(target), metric, granularity, period_start, value)
    return {
        metric: _write(target, platform, metric, granularity, start, value, user, source)
        for metric, value in filled.items()
    }


@transaction.atomic
def delete_metric(entry: MetricEntry, *, by) -> None:
    _lock(entry.target, by)
    entry.delete()


# --- Gravação em lote (importação) -----------------------------------------------------


class MetricKey(NamedTuple):
    """Identidade de um registro: a mesma das restrições únicas de `MetricEntry`."""

    field: str  # "composition" ou "artist_profile"
    target_id: int
    platform_id: int
    metric: str
    granularity: str
    period_start: date


def key_of(entry: MetricEntry) -> MetricKey:
    field = "composition" if entry.composition_id else "artist_profile"
    return MetricKey(
        field,
        getattr(entry, f"{field}_id"),
        entry.platform_id,
        entry.metric,
        entry.granularity,
        entry.period_start,
    )


def lock_targets(targets: Iterable[tuple[str, int]]) -> None:
    """
    Trava vários alvos `(campo, id)`, como `_lock` faz com um.

    Sempre na mesma ordem (composições, depois artistas, por id): duas importações com as
    mesmas músicas esperam uma pela outra, em vez de se travarem mutuamente.
    """
    ids = {"composition": set(), "artist_profile": set()}
    for field, pk in targets:
        ids[field].add(pk)
    for field, model in (("composition", Composition), ("artist_profile", ArtistProfile)):
        locked = model.all_objects.select_for_update().filter(pk__in=ids[field]).order_by("pk")
        list(locked.values_list("pk", flat=True))


def write_imported(
    values: dict[MetricKey, int], existing: dict[MetricKey, MetricEntry], *, user, batch
) -> dict[MetricKey, MetricEntry]:
    """
    Grava os valores de uma importação; os registros em `existing` são substituídos.

    Quem chama já travou os alvos (`lock_targets`), conferiu a permissão e leu `existing`
    com a trava. Chamar `set_metric` por linha faria mais de cem mil consultas numa
    planilha de 20 mil linhas.
    """
    created, updated = [], []
    for key, value in values.items():
        start = _clean(
            METRICS_BY_FIELD[key.field], key.metric, key.granularity, key.period_start, value
        )
        entry = existing.get(key)
        if entry is None:
            created.append(
                MetricEntry(
                    **{f"{key.field}_id": key.target_id},
                    platform_id=key.platform_id,
                    metric=key.metric,
                    granularity=key.granularity,
                    period_start=start,
                    value=value,
                    source=MetricEntry.Source.IMPORT,
                    import_batch=batch,
                    created_by=user,
                )
            )
        else:
            entry.value, entry.source = value, MetricEntry.Source.IMPORT
            entry.import_batch = batch
            updated.append(entry)
    MetricEntry.objects.bulk_create(created, batch_size=WRITE_BATCH_SIZE)
    update_entries(updated)
    return {key_of(entry): entry for entry in [*created, *updated]}


def update_entries(entries: list[MetricEntry]) -> None:
    """
    Regrava registros que já existem, com os alvos travados.

    "INSERT ... ON CONFLICT DO UPDATE" pelo id: o `bulk_update` monta um CASE por linha e
    levava dezenas de segundos numa planilha de 20 mil.
    """
    MetricEntry.objects.bulk_create(
        entries,
        batch_size=WRITE_BATCH_SIZE,
        update_conflicts=True,
        unique_fields=["id"],
        # updated_at é preenchido pelo auto_now, que vale também no bulk_create.
        update_fields=["value", "source", "import_batch", "updated_at"],
    )
