"""Validação e normalização do UPC (fase 10, tarefa 10.4)."""

import re

from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _

# `\Z` e `[0-9]` pelos mesmos motivos do ISRC (ver compositions/validators.py).
validate_upc = RegexValidator(
    r"^[0-9]{12,13}\Z", _("O UPC tem 12 ou 13 dígitos."), code="invalid_upc"
)


def normalize_upc(value: str | None) -> str:
    """Tira espaços e hífens, que só ajudam a leitura: "7891234-567895" → "7891234567895"."""
    return re.sub(r"[-\s]", "", value or "")
