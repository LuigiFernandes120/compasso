"""Modelo de planilha para baixar (12.2), em CSV e XLSX."""

import io

from django.utils.translation import gettext as _
from openpyxl import Workbook
from openpyxl.styles import Font

from .mapping import FIELD_NAMES
from .readers import INSTRUCTION_PREFIX


def example_rows(month) -> list[list[str]]:
    """Três exemplos no mês dado: música por mês, artista por mês e música por semana."""
    period, day = f"{month:%m/%Y}", f"{month:%d/%m/%Y}"
    return [
        ["musica", _("Minha música"), "", "spotify", "streams", "mes", period, "1.234"],
        ["artista", _("Meu artista"), "", "deezer", "seguidores", "mes", period, "560"],
        [
            "musica",
            _("Minha música"),
            "",
            "spotify",
            "streams",
            "semana",
            day,
            "310",
        ],
    ]


def instructions() -> list[str]:
    return [
        _("Apague as linhas de exemplo antes de importar."),
        _("tipo_alvo: musica ou artista."),
        _("alvo: título da música ou nome artístico, como está no Compasso."),
        _("id_alvo (opcional): número da música ou do artista, se houver nomes repetidos."),
        _("plataforma: nome ou slug, como spotify ou deezer."),
        _("metrica da música: streams, views, curtidas, salvamentos, compartilhamentos."),
        _("metrica do artista: ouvintes_mensais, seguidores."),
        _("granularidade: dia, semana ou mes (vazio = mes)."),
        _("periodo_inicio: dd/mm/aaaa, aaaa-mm-dd ou mm/aaaa (só para mes)."),
        _("valor: inteiro do período, não acumulado; 1234 ou 1.234."),
    ]


def csv_rows(month) -> list[list[str]]:
    """No CSV as instruções cabem numa linha só, que a leitura ignora."""
    note = f"{INSTRUCTION_PREFIX}: {' '.join(instructions())}"
    return [list(FIELD_NAMES), *example_rows(month), [note]]


def xlsx_bytes(month) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = _("Métricas")
    for row in [list(FIELD_NAMES), *example_rows(month)]:
        sheet.append(row)
    sheet.freeze_panes = "A2"
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        sheet.column_dimensions[cell.column_letter].width = 20
    # Formato texto no período e no valor: o Excel trocaria "03/2026" por uma data.
    for column in ("G", "H"):
        for cell in sheet[column][1:]:
            cell.number_format = "@"
    help_sheet = workbook.create_sheet(_("Instruções"))
    for line in instructions():
        help_sheet.append([line])
    help_sheet.column_dimensions["A"].width = 100
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
