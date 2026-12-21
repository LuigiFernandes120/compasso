"""Validação e normalização dos campos musicais (fase 04, tarefa 04.1)."""

import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

BPM_MIN = 20
BPM_MAX = 300

# País (2 letras) + registrante (3 alfanuméricos) + ano (2 dígitos) + código (5 dígitos).
# `\Z` em vez de `$`: em Python, `$` também aceita uma quebra de linha no fim. Pelo mesmo
# cuidado, `[0-9]` em vez de `\d`, que aceita algarismos de outros alfabetos.
validate_isrc = RegexValidator(
    r"^[A-Z]{2}[A-Z0-9]{3}[0-9]{2}[0-9]{5}\Z",
    _("Informe um ISRC válido, como BR-ABC-24-00001."),
    code="invalid_isrc",
)


def normalize_isrc(value: str | None) -> str:
    """
    "br-abc-24-00001" → "BRABC2400001".

    O ISRC costuma ser escrito com hífens só para facilitar a leitura; guardamos a forma
    compacta para que o mesmo código tenha sempre a mesma grafia.
    """
    return re.sub(r"[-\s]", "", value or "").upper()


def validate_not_future(value) -> None:
    # Data local (fuso do projeto): perto da meia-noite, a data UTC já seria "amanhã".
    if value > timezone.localdate():
        raise ValidationError(_("A data não pode estar no futuro."), code="future_date")
