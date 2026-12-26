"""Exportação em CSV no formato que o Excel em português abre direto (`;` e BOM UTF-8)."""

import csv
from collections.abc import Iterable
from decimal import Decimal

from django.http import HttpResponse

# Tab e CR também iniciam fórmula em algumas versões do Excel.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value) -> str:
    """
    Texto seguro para abrir numa planilha.

    Uma célula que começa com `=` seria executada como fórmula por quem abre o arquivo; o
    apóstrofo faz o programa tratá-la como texto.
    """
    if isinstance(value, Decimal):
        # Número nosso, e não texto de alguém: o "-" não inicia fórmula. Vírgula decimal,
        # como o Excel em português espera.
        return str(value).replace(".", ",")
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(_FORMULA_START) else text


def csv_response(filename: str, rows: Iterable[Iterable]) -> HttpResponse:
    response = HttpResponse(
        content_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )
    # O BOM faz o Excel reconhecer UTF-8; sem ele, os acentos saem trocados.
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerows([safe_cell(cell) for cell in row] for row in rows)
    return response
