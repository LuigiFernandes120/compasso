"""Dados de gráficos de dinheiro para `static/js/charts.js` (contrato em streaming/charts.py)."""

from collections.abc import Iterable, Sequence
from decimal import Decimal


def money_chart(
    kind: str,
    title: str,
    label: str,
    points: Iterable[tuple[str, Decimal | None]],
    colors: Sequence[str] = (),
) -> dict:
    """
    `kind`: "line", "bar" (deitada), "column" (em pé) ou "doughnut".

    `colors`: um tom por ponto (sufixo de `--cp-chart-*`), para a cor seguir a categoria, e
    não a posição. Decimal vai como texto no JSON: nada passa por float no servidor.
    """
    points = list(points)
    dataset = {"label": label, "data": [value for _label, value in points]}
    if colors:
        dataset["colors"] = list(colors)
    return {
        "type": kind,
        "title": title,
        "labels": [label for label, _value in points],
        "datasets": [dataset] if points else [],
        "empty": not points,
        "currency": "BRL",
    }
