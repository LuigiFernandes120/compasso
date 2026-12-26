"""
Leitura de CSV e XLSX: devolve só **texto**, sem interpretar nada (12.3).

Converter datas e números é papel de `validators`. Aqui só se desfaz o que o Excel já
converteu, de modo que a célula vire um texto que o validador entende sem ambiguidade.
"""

import csv
import io
import math
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path

from django.template.defaultfilters import filesizeformat
from django.utils.translation import gettext as _
from openpyxl import load_workbook

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000
# Um XLSX é um ZIP: 5 MB podem esconder gigabytes. Uma planilha de 20 mil linhas comuns
# não chega perto deste tamanho descompactada.
MAX_UNCOMPRESSED = 100 * 1024 * 1024
MAX_COLUMNS = 200
EXTENSIONS = (".csv", ".xlsx")
DELIMITERS = ";,\t"
# Linhas do template que explicam o preenchimento; não são dados.
INSTRUCTION_PREFIX = "# Instruções"


class ReadError(ValueError):
    """Arquivo recusado; `str(exc)` é a mensagem para a tela."""


@dataclass(frozen=True)
class Table:
    headers: list[str]
    # (número da linha no arquivo, {cabeçalho: texto})
    rows: list[tuple[int, dict[str, str]]]


def read_table(file, name: str) -> Table:
    """Lê o arquivo inteiro. Confere extensão, tamanho e conteúdo, nesta ordem."""
    extension = Path(name or "").suffix.lower()
    if extension == ".xlsm":
        raise ReadError(_("Planilhas com macros (.xlsm) não são aceitas. Salve como .xlsx."))
    if extension not in EXTENSIONS:
        raise ReadError(_("Tipo de arquivo não aceito. Envie CSV ou XLSX."))
    file.seek(0)
    # Um byte a mais que o limite basta para saber que ele foi passado.
    content = file.read(MAX_BYTES + 1)
    file.seek(0)
    if len(content) > MAX_BYTES:
        raise ReadError(
            _("O arquivo passa do limite de %(max)s.") % {"max": filesizeformat(MAX_BYTES)}
        )
    if not content.strip():
        raise ReadError(_("O arquivo está vazio."))
    lines = _csv_lines(content) if extension == ".csv" else _xlsx_lines(content)
    return _build_table(lines)


def _build_table(lines: Iterable[tuple[int, list[str]]]) -> Table:
    filled = ((number, cells) for number, cells in lines if any(cells))
    _number, header_cells = next(filled, (0, []))
    headers = _headers(header_cells)
    if not headers:
        raise ReadError(_("O arquivo está vazio."))
    rows = []
    for number, cells in filled:
        if cells[0].startswith(INSTRUCTION_PREFIX):
            continue
        if len(rows) == MAX_ROWS:
            raise ReadError(
                _("O arquivo passa do limite de %(max)s linhas. Divida-o em partes.")
                % {"max": f"{MAX_ROWS:,}".replace(",", ".")}
            )
        # Linhas curtas são comuns: o Excel não grava as células vazias do fim.
        padded = cells + [""] * (len(headers) - len(cells))
        rows.append((number, dict(zip(headers, padded, strict=False))))
    if not rows:
        raise ReadError(_("O arquivo só tem o cabeçalho; não há linhas para importar."))
    return Table(headers, rows)


def _headers(cells: list[str]) -> list[str]:
    """Nomes únicos: vazios viram "Coluna N" e repetidos ganham um número."""
    while cells and not cells[-1]:
        cells = cells[:-1]
    if len(cells) > MAX_COLUMNS:
        raise ReadError(
            _("O arquivo tem colunas demais (máximo de %(max)s).") % {"max": MAX_COLUMNS}
        )
    headers: list[str] = []
    for position, cell in enumerate(cells, start=1):
        base = name = cell or _("Coluna %(number)s") % {"number": position}
        repeat = 2
        while name in headers:
            name = f"{base} ({repeat})"
            repeat += 1
        headers.append(name)
    return headers


# --- CSV -------------------------------------------------------------------------------


def _csv_lines(content: bytes) -> Iterator[tuple[int, list[str]]]:
    # CSV não tem assinatura; um byte nulo indica arquivo binário (ou texto em UTF-16).
    if b"\x00" in content or content.startswith((b"PK\x03\x04", b"%PDF-")):
        raise ReadError(_("O conteúdo não é um CSV. Salve como “CSV UTF-8” e envie de novo."))
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Excel antigo em português; latin-1 aceita qualquer byte, então nunca falha.
        text = content.decode("latin-1")
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=_delimiter(text))
    start = 1
    try:
        for cells in reader:
            yield start, [cell.strip() for cell in cells]
            # Uma célula entre aspas pode ocupar várias linhas: vale a primeira.
            start = reader.line_num + 1
    except csv.Error as exc:
        raise ReadError(
            _("Não foi possível ler a linha %(line)s do CSV.") % {"line": start}
        ) from exc


def _delimiter(text: str) -> str:
    """Só o cabeçalho é examinado: títulos com vírgula nos dados confundiriam o Sniffer."""
    header = next((line for line in text.splitlines() if line.strip()), "")
    try:
        return csv.Sniffer().sniff(header, delimiters=DELIMITERS).delimiter
    except csv.Error:
        # max() fica com o primeiro em caso de empate: ";" é o padrão do Excel no Brasil.
        return max(DELIMITERS, key=header.count)


# --- XLSX ------------------------------------------------------------------------------


def _xlsx_lines(content: bytes) -> Iterator[tuple[int, list[str]]]:
    buffer = io.BytesIO(content)
    _check_archive(buffer)
    try:
        # data_only: lê o último valor calculado; fórmulas nunca são executadas.
        workbook = load_workbook(buffer, read_only=True, data_only=True)
        sheet = workbook.worksheets[0]
        # Alguns programas gravam a dimensão errada, e o openpyxl cortaria as colunas.
        sheet.reset_dimensions()
        for number, cells in enumerate(sheet.iter_rows(values_only=True), start=1):
            yield number, [cell_text(cell) for cell in cells]
    except Exception as exc:
        # Um arquivo corrompido faz o openpyxl lançar quase qualquer exceção (KeyError,
        # ValueError, ParseError, BadZipFile...).
        raise ReadError(_("A planilha está corrompida e não pôde ser aberta.")) from exc


def _check_archive(buffer) -> None:
    try:
        with zipfile.ZipFile(buffer) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile as exc:
        raise ReadError(_("O conteúdo do arquivo não é uma planilha XLSX.")) from exc
    names = {entry.filename.lower() for entry in entries}
    if "[content_types].xml" not in names:
        raise ReadError(_("O conteúdo do arquivo não é uma planilha XLSX."))
    # .xlsm renomeado para .xlsx.
    if any(name.endswith("vbaproject.bin") for name in names):
        raise ReadError(_("Planilhas com macros não são aceitas."))
    if sum(entry.file_size for entry in entries) > MAX_UNCOMPRESSED:
        raise ReadError(_("A planilha é grande demais depois de descompactada."))


def cell_text(value) -> str:
    """Célula do Excel → texto que o validador lê sem ambiguidade."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        # Datas do Excel chegam como datetime à meia-noite.
        return value.date().isoformat() if value.time() == time() else value.isoformat(" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and math.isfinite(value):
        if value.is_integer():
            return str(int(value))
        # Vírgula decimal: o número 1,234 escrito "1.234" seria lido como mil duzentos
        # e trinta e quatro.
        return str(value).replace(".", ",")
    # O PostgreSQL não guarda o caractere nulo em texto nem em JSON.
    return str(value).replace("\x00", "").strip()
