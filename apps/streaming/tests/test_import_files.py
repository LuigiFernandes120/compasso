"""Importação sem banco: leitura de arquivos, colunas, validação e CSV seguro."""

import io
import zipfile
from datetime import date, datetime

import pytest
from django.core.files.base import ContentFile
from openpyxl import Workbook, load_workbook

from apps.core.exports import csv_response, safe_cell
from apps.streaming.importing import readers
from apps.streaming.importing.mapping import (
    FIELD_NAMES,
    apply_mapping,
    suggest_mapping,
    template_mapping,
)
from apps.streaming.importing.readers import ReadError, cell_text, read_table
from apps.streaming.importing.template_file import csv_rows, xlsx_bytes
from apps.streaming.importing.validators import (
    Catalog,
    RowError,
    mark_replacements,
    parse_period,
    parse_value,
    validate_row,
    validate_rows,
)

TODAY = date(2026, 5, 20)


def read(content, name="dados.csv"):
    if isinstance(content, str):
        content = content.encode()
    return read_table(ContentFile(content), name)


def xlsx(*rows, extra=None):
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    if extra:
        workbook.create_sheet("Outra").append(extra)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


# --- CSV -------------------------------------------------------------------------------


@pytest.mark.parametrize("delimiter", [";", ",", "\t"])
def test_csv_delimiters(delimiter):
    table = read(f"alvo{delimiter}valor\nMaré{delimiter}10\n")

    assert table.headers == ["alvo", "valor"]
    assert table.rows == [(2, {"alvo": "Maré", "valor": "10"})]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "latin-1"])
def test_csv_encodings(encoding):
    table = read("título;mês\nCoração;março\n".encode(encoding))

    assert table.rows == [(2, {"título": "Coração", "mês": "março"})]


def test_csv_commas_in_the_data_do_not_change_the_delimiter():
    table = read("alvo;valor\nA, B, C, D;1\nE, F, G, H;2\n")

    assert [row["valor"] for _n, row in table.rows] == ["1", "2"]


def test_csv_line_numbers_skip_blank_and_instruction_lines():
    table = read('alvo;valor\n\n"duas\nlinhas";1\n;;\n# Instruções: apague;\nfim;2\n')

    assert [(number, row["valor"]) for number, row in table.rows] == [(3, "1"), (7, "2")]


def test_single_column_csv_and_short_rows():
    assert read("alvo\nMaré\n").headers == ["alvo"]
    assert read("a;b;c\n1\n").rows == [(2, {"a": "1", "b": "", "c": ""})]


def test_blank_and_repeated_headers_get_names():
    assert read("a;;a;\n1;2;3;\n").headers == ["a", "Coluna 2", "a (2)"]


@pytest.mark.parametrize(
    ("content", "name", "message"),
    [
        (b"", "a.csv", "vazio"),
        (b" \n ", "a.csv", "vazio"),
        (b";;\n;;\n", "a.csv", "vazio"),
        (b"alvo;valor\n", "a.csv", "cabeçalho"),
        (b"a;b\n1;2", "a.txt", "CSV ou XLSX"),
        (b"a;b\n1;2", "a.xlsm", "macros"),
        (b"PK\x03\x04abc", "a.csv", "não é um CSV"),
        ("a;b\n1;2".encode("utf-16"), "a.csv", "não é um CSV"),
        (b"a;b\n1;2", "a.xlsx", "não é uma planilha"),
        (b"a\n" + b"x" * 200_000, "a.csv", "linha 2"),
        (";".join(f"c{n}" for n in range(201)).encode() + b"\n1", "a.csv", "colunas demais"),
    ],
)
def test_refused_files(content, name, message):
    with pytest.raises(ReadError, match=message):
        read(content, name)


def test_size_and_row_limits(monkeypatch):
    monkeypatch.setattr(readers, "MAX_ROWS", 3)
    assert len(read("a\n1\n2\n3\n").rows) == 3
    with pytest.raises(ReadError, match="limite de 3 linhas"):
        read("a\n1\n2\n3\n4\n")

    monkeypatch.setattr(readers, "MAX_BYTES", 10)
    assert read("a\n1234567\n").rows
    with pytest.raises(ReadError, match="passa do limite"):
        read("a\n12345678\n")


# --- XLSX ------------------------------------------------------------------------------


def test_xlsx_reads_the_first_sheet_as_text():
    content = xlsx(
        ["alvo", "periodo", "valor"],
        ["Maré", datetime(2026, 3, 1), 1234],
        [None, None, None],
        ["Sol", "03/2026", "1.234"],
        ["Lua", date(2026, 4, 2), 12.0],
        extra=["ignorada"],
    )

    assert read(content, "a.xlsx").rows == [
        (2, {"alvo": "Maré", "periodo": "2026-03-01", "valor": "1234"}),
        (4, {"alvo": "Sol", "periodo": "03/2026", "valor": "1.234"}),
        (5, {"alvo": "Lua", "periodo": "2026-04-02", "valor": "12"}),
    ]


def test_formulas_are_not_executed():
    # Sem valor calculado em cache, a célula fica vazia: nada é avaliado aqui.
    table = read(xlsx(["alvo", "valor"], ["Maré", "=1+1"]), "a.xlsx")

    assert table.rows == [(2, {"alvo": "Maré", "valor": ""})]


def test_decimal_cell_is_not_read_as_thousands():
    assert cell_text(1.234) == "1,234"
    with pytest.raises(RowError):
        parse_value(cell_text(1.234))


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        (True, "True"),
        (float("inf"), "inf"),
        (datetime(2026, 3, 1, 8, 30), "2026-03-01 08:30:00"),
        (" a\x00b ", "ab"),
    ],
)
def test_other_cells(value, expected):
    assert cell_text(value) == expected


def zipped(**files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_strange_xlsx_archives(monkeypatch):
    types = {"[Content_Types].xml": "<x/>"}
    with pytest.raises(ReadError, match="não é uma planilha"):
        read(zipped(**{"leia.txt": "oi"}), "a.xlsx")
    with pytest.raises(ReadError, match="macros"):
        read(zipped(**types, **{"xl/vbaProject.bin": "x"}), "a.xlsx")
    with pytest.raises(ReadError, match="corrompida"):
        read(zipped(**types), "a.xlsx")
    monkeypatch.setattr(readers, "MAX_UNCOMPRESSED", 100)
    with pytest.raises(ReadError, match="grande demais"):
        read(zipped(**types, **{"xl/a.xml": "0" * 1000}), "a.xlsx")


# --- Template e colunas ----------------------------------------------------------------


def test_templates_are_read_back():
    month = date(2026, 4, 1)
    from_csv = read(csv_response("m.csv", csv_rows(month)).content)
    from_xlsx = read(xlsx_bytes(month), "m.xlsx")

    assert from_csv == from_xlsx
    assert from_csv.headers == list(FIELD_NAMES) and len(from_csv.rows) == 3
    assert load_workbook(io.BytesIO(xlsx_bytes(month))).sheetnames == ["Métricas", "Instruções"]
    # Os exemplos são válidos, a não ser pelos nomes inventados.
    catalog = make_catalog(songs={1: "Minha música"}, artists={2: "Meu artista"})
    rows = [(n, apply_mapping(row, template_mapping(from_csv.headers))) for n, row in from_csv.rows]
    assert [result.status for result in validate_rows(rows, catalog, TODAY)] == ["ok"] * 3


def test_template_mapping_ignores_order_case_and_accents():
    headers = ["Valor", *[name.upper() for name in FIELD_NAMES if name not in ("valor", "metrica")]]

    assert template_mapping(headers) is None
    assert template_mapping([*headers, "Métrica"])["metrica"] == "Métrica"
    assert template_mapping([*headers, "Métrica", "extra"]) is None


def test_suggestions_by_synonym_and_memory():
    headers = ["Song", "Mês", "Reproduções", "Loja", "Obs"]

    assert suggest_mapping(headers) == {
        "alvo": "Song",
        "periodo_inicio": "Mês",
        "valor": "Reproduções",
        "plataforma": "Loja",
    }
    remembered = suggest_mapping(headers, {"valor": "Obs", "alvo": "Sumiu"})
    assert remembered["valor"] == "Obs" and remembered["alvo"] == "Song"


def test_apply_mapping_fills_missing_fields():
    row = apply_mapping({"Song": "Maré", "Obs": "x"}, {"alvo": "Song"})

    assert row["alvo"] == "Maré" and row["id_alvo"] == "" and set(row) == set(FIELD_NAMES)


# --- Validação -------------------------------------------------------------------------


def make_catalog(songs=None, artists=None):
    return Catalog(
        targets={
            "composition": songs if songs is not None else {1: "Maré", 2: "Sol", 3: "SOL"},
            "artist_profile": artists if artists is not None else {7: "Banda Azul"},
        },
        platforms={"spotify": 1, "deezer": 2, "apple music": 3, "apple-music": 3},
    )


def raw(**changes):
    row = {
        "tipo_alvo": "musica",
        "alvo": "Maré",
        "id_alvo": "",
        "plataforma": "spotify",
        "metrica": "streams",
        "granularidade": "",
        "periodo_inicio": "03/2026",
        "valor": "10",
    }
    return row | changes


def test_valid_row():
    result = validate_row(
        2, raw(tipo_alvo="Música", alvo=" MARE ", plataforma="Spotify"), make_catalog(), TODAY
    )

    assert result.status == "ok" and result.value == 10
    assert result.key == ("composition", 1, 1, "streams", "month", date(2026, 3, 1))


def test_valid_artist_row():
    changes = {"tipo_alvo": "artista", "alvo": "banda azul", "metrica": "Ouvintes mensais"}
    result = validate_row(2, raw(**changes), make_catalog(), TODAY)

    assert result.key[:4] == ("artist_profile", 7, 1, "monthly_listeners")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"tipo_alvo": "disco"}, "Tipo “disco” inválido"),
        ({"alvo": "Outra"}, "“Outra” não encontrado ou sem permissão"),
        ({"alvo": "Sol"}, "Título ambíguo: há 2 itens com esse nome (ids 2, 3). Use id_alvo."),
        ({"id_alvo": "99"}, "“id_alvo 99” não encontrado ou sem permissão"),
        ({"id_alvo": "abc"}, "id_alvo “abc” inválido"),
        ({"id_alvo": "9" * 30}, "inválido"),
        ({"id_alvo": "2"}, "O id_alvo 2 é de “Sol”, e não de “Maré”."),
        ({"plataforma": "Orkut"}, "Plataforma “Orkut” desconhecida."),
        ({"metrica": "aplausos"}, "Métrica “aplausos” desconhecida."),
        ({"metrica": "seguidores"}, "“Seguidores” não é uma métrica de música."),
        ({"tipo_alvo": "artista", "alvo": "Banda Azul"}, "“Streams” não é uma métrica de artista."),
        ({"granularidade": "ano"}, "Granularidade “ano” inválida"),
        ({"periodo_inicio": "março"}, "Data “março” inválida"),
        ({"periodo_inicio": "31/02/2026"}, "Data “31/02/2026” inválida"),
        ({"periodo_inicio": "06/2026"}, "futuro"),
        ({"granularidade": "dia"}, "informe a data completa"),
        ({"valor": "-5"}, "negativo"),
        ({"valor": "1,5"}, "número inteiro"),
        ({"valor": "9" * 19}, None),
        ({"valor": "9" * 25}, "grande demais"),
        ({"valor": "x" * 100}, "x…"),
        ({"valor": "", "plataforma": ""}, "Faltou preencher: Plataforma, Valor."),
    ],
)
def test_row_errors(changes, message):
    result = validate_row(2, raw(**changes), make_catalog(), TODAY)

    if message is None:
        message = "grande demais"
    assert result.status == "error" and result.key is None and result.value is None
    assert message in result.error_message


def test_all_errors_of_a_row_are_reported():
    changes = {"alvo": "Nada", "plataforma": "Orkut", "valor": "dez"}
    message = validate_row(2, raw(**changes), make_catalog(), TODAY).error_message

    assert "Nada" in message and "Orkut" in message and "dez" in message


def test_id_solves_an_ambiguous_title_and_may_replace_it():
    catalog = make_catalog()

    assert validate_row(2, raw(alvo="Sol", id_alvo="3"), catalog, TODAY).key.target_id == 3
    assert validate_row(2, raw(alvo="", id_alvo="3"), catalog, TODAY).key.target_id == 3


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1234", 1234), ("1.234", 1234), ("1.234.567", 1234567), ("0", 0), ("007", 7)],
)
def test_accepted_values(text, expected):
    assert parse_value(text) == expected


@pytest.mark.parametrize("text", ["1,234", "12.34", "0.123", "1.23", "1 234", "1e3", "١٢", ""])
def test_refused_values(text):
    with pytest.raises(RowError):
        parse_value(text)


@pytest.mark.parametrize(
    ("text", "granularity", "expected"),
    [
        ("15/03/2026", "month", date(2026, 3, 1)),
        ("2026-03-15", "month", date(2026, 3, 1)),
        ("03/2026", "month", date(2026, 3, 1)),
        ("3/2026", "month", date(2026, 3, 1)),
        ("02/04/2026", "week", date(2026, 3, 30)),
        ("02/04/2026", "day", date(2026, 4, 2)),
        ("31/05/2026", "day", date(2026, 5, 31)),
    ],
)
def test_period_formats(text, granularity, expected):
    assert parse_period(text, granularity, TODAY) == expected


def test_duplicate_lines_in_the_file():
    rows = [
        (2, raw(valor="x")),
        (3, raw()),
        (4, raw(periodo_inicio="20/03/2026", valor="99")),
        (5, raw(periodo_inicio="04/2026")),
    ]
    results = validate_rows(rows, make_catalog(), TODAY)

    # A linha inválida não conta como a primeira ocorrência.
    assert [result.status for result in results] == ["error", "ok", "error", "ok"]
    assert "Duplicada no arquivo" in results[2].error_message
    assert "linha 3" in results[2].error_message


def test_existing_values_are_replacements_even_if_equal():
    results = validate_rows([(2, raw()), (3, raw(valor="x"))], make_catalog(), TODAY)
    mark_replacements(results, {results[0].key: 10})

    assert results[0].status == "replaced" and results[0].previous_value == 10
    assert results[1].status == "error"


# --- CSV de saída ----------------------------------------------------------------------


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@SOMA(A1)", "\t=1", "\r=1"])
def test_formula_cells_are_neutralised(text):
    assert safe_cell(text) == f"'{text}"


def test_common_cells_are_untouched():
    assert [safe_cell(value) for value in ("Maré", "a=b", 10, None)] == ["Maré", "a=b", "10", ""]


def test_csv_response_format():
    response = csv_response("a.csv", [["título", "=1"], ["a;b", 2]])

    assert response.content.decode() == '\ufefftítulo;\'=1\r\n"a;b";2\r\n'
    assert response["Content-Disposition"] == 'attachment; filename="a.csv"'
