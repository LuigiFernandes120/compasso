"""
Regras que gravam métricas.

Quem pode gravar depende do alvo (docs/permissoes.md §5): na composição, `EDIT`; no perfil
artístico, ser o responsável. A importação da fase 12 reaproveita `set_metric`.
"""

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


class MetricError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


class WriteStatus(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    UNCHANGED = "unchanged"


class MetricWrite(NamedTuple):
    """Resultado de `set_metric`. `previous` serve para desfazer uma importação (fase 12)."""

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
    return TRACK_METRICS if _target_field(target) == "composition" else ARTIST_METRICS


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


def _clean(target, metric, granularity, period_start: date, value) -> date:
    if metric not in metrics_for(target):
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
    entry.save(update_fields=["value", "source", "updated_at"])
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
    start = _clean(target, metric, granularity, period_start, value)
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
        start = _clean(target, metric, granularity, period_start, value)
    return {
        metric: _write(target, platform, metric, granularity, start, value, user, source)
        for metric, value in filled.items()
    }


@transaction.atomic
def delete_metric(entry: MetricEntry, *, by) -> None:
    _lock(entry.target, by)
    entry.delete()
