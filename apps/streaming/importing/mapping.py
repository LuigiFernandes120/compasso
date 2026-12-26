"""Campos da importação e a ligação deles com as colunas do arquivo (12.4). Funções puras."""

from typing import NamedTuple

from django.utils.translation import gettext_lazy as _

from .text import fold


class Field(NamedTuple):
    name: str  # cabeçalho no template
    label: str
    required: bool
    synonyms: tuple[str, ...]


FIELDS = (
    Field("tipo_alvo", _("Tipo (música ou artista)"), True, ("tipo", "type", "target type")),
    Field(
        "alvo",
        _("Música ou artista"),
        True,
        ("musica", "titulo", "faixa", "cancao", "nome", "artista", "song", "track", "title")
        + ("track name", "song name", "nome da musica", "nome da faixa"),
    ),
    Field("id_alvo", _("Número (id) da música ou do artista"), False, ("id", "codigo")),
    Field("plataforma", _("Plataforma"), True, ("platform", "servico", "loja", "store", "dsp")),
    Field("metrica", _("Métrica"), True, ("metric", "indicador", "tipo de metrica")),
    Field(
        "granularidade", _("Granularidade"), False, ("granularity", "periodicidade", "frequencia")
    ),
    Field(
        "periodo_inicio",
        _("Início do período"),
        True,
        ("periodo", "mes", "data", "inicio", "month", "date", "period", "start date", "dia"),
    ),
    Field(
        "valor",
        _("Valor"),
        True,
        ("value", "streams", "reproducoes", "plays", "quantidade", "total", "numero", "count"),
    ),
)
FIELD_NAMES = tuple(field.name for field in FIELDS)
REQUIRED_FIELDS = tuple(field.name for field in FIELDS if field.required)


def template_mapping(headers: list[str]) -> dict[str, str] | None:
    """Mapeamento direto, se os cabeçalhos forem os do template (em qualquer ordem)."""
    by_name = {fold(header): header for header in headers}
    if len(headers) != len(FIELDS) or set(by_name) != {fold(name) for name in FIELD_NAMES}:
        return None
    return {name: by_name[fold(name)] for name in FIELD_NAMES}


def suggest_mapping(headers: list[str], remembered: dict | None = None) -> dict[str, str]:
    """
    Campo → coluna: o mapeamento usado da última vez vence; depois o nome do template; por
    fim, os sinônimos. Uma coluna nunca é sugerida para dois campos.
    """
    chosen: dict[str, str] = {}
    by_name: dict[str, str] = {}
    for header in headers:
        by_name.setdefault(fold(header), header)

    def choose(field, header):
        if header in headers and field not in chosen and header not in chosen.values():
            chosen[field] = header

    for name in FIELD_NAMES:
        choose(name, (remembered or {}).get(name))
    for name in FIELD_NAMES:
        choose(name, by_name.get(fold(name)))
    for field in FIELDS:
        for synonym in field.synonyms:
            choose(field.name, by_name.get(synonym))
    return chosen


def apply_mapping(row: dict[str, str], mapping: dict[str, str]) -> dict[str, str]:
    """Linha do arquivo → {campo do sistema: texto}; campo sem coluna fica vazio."""
    return {name: row.get(mapping.get(name, ""), "") for name in FIELD_NAMES}
