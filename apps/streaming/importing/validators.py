"""
Validação das linhas importadas (12.5). Funções puras: tudo o que vem do banco chega no
`Catalog` e em `existing`, já restrito ao que a pessoa pode editar.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime

from django.utils.translation import gettext as _

from ..models import MAX_VALUE, ImportRow, MetricType
from ..periods import Granularity, PeriodError, check_not_future, normalize
from ..services import METRICS_BY_FIELD, MetricKey
from .mapping import FIELDS, REQUIRED_FIELDS
from .text import fold

Status = ImportRow.Status
LABELS = {item.name: item.label for item in FIELDS}
TARGET_KINDS = {
    "musica": "composition",
    "composicao": "composition",
    "artista": "artist_profile",
}
METRICS = {
    "streams": MetricType.STREAMS,
    "views": MetricType.VIEWS,
    "visualizacoes": MetricType.VIEWS,
    "curtidas": MetricType.LIKES,
    "salvamentos": MetricType.SAVES,
    "compartilhamentos": MetricType.SHARES,
    "ouvintes mensais": MetricType.MONTHLY_LISTENERS,
    "seguidores": MetricType.FOLLOWERS,
}
GRANULARITIES = {"dia": Granularity.DAY, "semana": Granularity.WEEK, "mes": Granularity.MONTH}
FULL_DATES = ("%d/%m/%Y", "%Y-%m-%d")
MONTH_ONLY = "%m/%Y"
# "1.234" é milhar; "0.123" e "12.34" não são. [0-9], e não \d, que aceita algarismos de
# outros alfabetos.
_INTEGER = re.compile(r"[0-9]+|[1-9][0-9]{0,2}(\.[0-9]{3})+")
MAX_DIGITS = len(str(MAX_VALUE))
MAX_ID_DIGITS = 18


class RowError(ValueError):
    """Problema em um campo; `str(exc)` é a mensagem do relatório."""


@dataclass
class Catalog:
    """O que existe para esta pessoa: alvos em que ela edita métricas, e plataformas."""

    # campo do alvo → {id: nome}
    targets: dict[str, dict[int, str]]
    # slug ou nome normalizado → id
    platforms: dict[str, int]
    _by_name: dict[tuple[str, str], list[int]] = field(init=False, repr=False)

    def __post_init__(self):
        # Índice por nome: percorrer todas as músicas a cada linha seria lento.
        self._by_name = {}
        for kind, names in self.targets.items():
            for pk, name in names.items():
                self._by_name.setdefault((kind, fold(name)), []).append(pk)

    def named(self, kind: str, name: str) -> list[int]:
        return self._by_name.get((kind, fold(name)), [])


@dataclass
class RowResult:
    line_number: int
    raw: dict[str, str]
    status: str = Status.OK
    error_message: str = ""
    key: MetricKey | None = None
    value: int | None = None
    previous_value: int | None = None

    def fail(self, message: str) -> None:
        self.status, self.error_message = Status.ERROR, message
        self.key = self.value = None


def _quote(text: str) -> str:
    """Texto do arquivo dentro de uma mensagem, sem deixá-la enorme."""
    return text if len(text) <= 60 else f"{text[:60]}…"


def _choice(options: Mapping, text: str, message: str):
    try:
        return options[fold(text)]
    except KeyError:
        raise RowError(message % {"value": _quote(text)}) from None


def parse_kind(text: str) -> str:
    return _choice(TARGET_KINDS, text, _("Tipo “%(value)s” inválido: use “musica” ou “artista”."))


def parse_metric(text: str) -> MetricType:
    return _choice(METRICS, text, _("Métrica “%(value)s” desconhecida."))


def parse_granularity(text: str) -> Granularity:
    if not text:
        return Granularity.MONTH
    return _choice(
        GRANULARITIES, text, _("Granularidade “%(value)s” inválida: use dia, semana ou mes.")
    )


def parse_value(text: str) -> int:
    if re.fullmatch(r"[-−][0-9.]+", text):
        raise RowError(_("O valor não pode ser negativo."))
    if not _INTEGER.fullmatch(text):
        raise RowError(
            _("Valor “%(value)s” inválido: use um número inteiro, como 1234 ou 1.234.")
            % {"value": _quote(text)}
        )
    digits = text.replace(".", "").lstrip("0") or "0"
    # O tamanho primeiro: converter um número de milhares de algarismos é lento.
    if len(digits) > MAX_DIGITS or int(digits) > MAX_VALUE:
        raise RowError(_("O valor é grande demais."))
    return int(digits)


def _strptime(text: str, pattern: str) -> date | None:
    try:
        return datetime.strptime(text, pattern).date()
    except ValueError:
        return None


def parse_period(text: str, granularity: Granularity, today: date | None = None) -> date:
    """Início do período, já normalizado (dia 1 no mês, segunda-feira na semana)."""
    day = next((found for fmt in FULL_DATES if (found := _strptime(text, fmt))), None)
    if day is None:
        day = _strptime(text, MONTH_ONLY)
        if day is None:
            raise RowError(
                _("Data “%(value)s” inválida: use dd/mm/aaaa, aaaa-mm-dd ou mm/aaaa.")
                % {"value": _quote(text)}
            )
        if granularity != Granularity.MONTH:
            raise RowError(_("Para dia ou semana, informe a data completa (dd/mm/aaaa)."))
    start = normalize(day, granularity)
    try:
        check_not_future(start, today)
    except PeriodError as exc:
        raise RowError(str(exc)) from exc
    return start


def resolve_target(kind: str, name: str, target_id: str, catalog: Catalog) -> int:
    """
    Id do alvo, procurado só entre os que a pessoa pode editar.

    "Não encontrado" e "sem permissão" têm a mesma mensagem de propósito: separá-las
    revelaria que a música de outra pessoa existe.
    """
    missing = _("“%(name)s” não encontrado ou sem permissão para editar as métricas.")
    if target_id:
        if not re.fullmatch(rf"[0-9]{{1,{MAX_ID_DIGITS}}}", target_id):
            raise RowError(
                _("id_alvo “%(value)s” inválido: use só o número.") % {"value": _quote(target_id)}
            )
        pk = int(target_id)
        found = catalog.targets[kind].get(pk)
        if found is None:
            raise RowError(missing % {"name": f"id_alvo {pk}"})
        # Um id trocado gravaria os números na música errada sem ninguém perceber.
        if name and fold(name) != fold(found):
            raise RowError(
                _("O id_alvo %(id)s é de “%(found)s”, e não de “%(name)s”.")
                % {"id": pk, "found": _quote(found), "name": _quote(name)}
            )
        return pk
    matches = catalog.named(kind, name)
    if not matches:
        raise RowError(missing % {"name": _quote(name)})
    if len(matches) > 1:
        raise RowError(
            _("Título ambíguo: há %(count)s itens com esse nome (ids %(ids)s). Use id_alvo.")
            % {"count": len(matches), "ids": ", ".join(map(str, sorted(matches)[:5]))}
        )
    return matches[0]


def validate_row(line_number: int, raw: dict[str, str], catalog: Catalog, today=None) -> RowResult:
    """Confere todos os campos e junta as mensagens: um erro não esconde os outros."""
    result = RowResult(line_number, raw)
    errors: list[str] = []

    def attempt(parse, *args):
        try:
            return parse(*args)
        except RowError as exc:
            errors.append(str(exc))
            return None

    missing = {name for name in REQUIRED_FIELDS if not raw[name]}
    if raw["id_alvo"]:
        missing.discard("alvo")
    if missing:
        names = [str(LABELS[name]) for name in REQUIRED_FIELDS if name in missing]
        errors.append(_("Faltou preencher: %(fields)s.") % {"fields": ", ".join(names)})

    def given(name, parse, *args):
        return None if name in missing else attempt(parse, raw[name], *args)

    kind = given("tipo_alvo", parse_kind)
    metric = given("metrica", parse_metric)
    if kind and metric and metric not in METRICS_BY_FIELD[kind]:
        errors.append(
            _("“%(metric)s” não é uma métrica de %(kind)s.")
            % {
                "metric": metric.label,
                "kind": _("música") if kind == "composition" else _("artista"),
            }
        )
    target_id = None
    if kind and "alvo" not in missing:
        target_id = attempt(resolve_target, kind, raw["alvo"], raw["id_alvo"], catalog)
    platform_id = given(
        "plataforma",
        lambda text: _choice(catalog.platforms, text, _("Plataforma “%(value)s” desconhecida.")),
    )
    granularity = attempt(parse_granularity, raw["granularidade"])
    start = given("periodo_inicio", parse_period, granularity, today) if granularity else None
    value = given("valor", parse_value)

    if errors:
        result.fail(" ".join(errors))
    else:
        result.key = MetricKey(kind, target_id, platform_id, metric.value, granularity.value, start)
        result.value = value
    return result


def validate_rows(
    rows: Iterable[tuple[int, dict[str, str]]], catalog: Catalog, today=None
) -> list[RowResult]:
    """Valida todas as linhas; da segunda repetição da mesma chave em diante, é erro."""
    first_lines: dict[MetricKey, int] = {}
    results = []
    for line_number, raw in rows:
        result = validate_row(line_number, raw, catalog, today)
        if result.key:
            first = first_lines.setdefault(result.key, line_number)
            if first != line_number:
                result.fail(
                    _(
                        "Duplicada no arquivo: mesmo item, plataforma, métrica e período "
                        "da linha %(line)s."
                    )
                    % {"line": first}
                )
        results.append(result)
    return results


def mark_replacements(results: list[RowResult], existing: Mapping[MetricKey, int]) -> None:
    """Linhas cuja chave já tem valor passam a `replaced` (mesmo que o valor seja igual)."""
    for result in results:
        if result.key in existing:
            result.status = Status.REPLACED
            result.previous_value = existing[result.key]
