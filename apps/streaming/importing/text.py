"""Comparação de textos digitados em planilhas."""

import unicodedata


def fold(text: str) -> str:
    """ "  Período_Início " → "periodo inicio": sem acento, caixa, `_` nem espaço sobrando."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().replace("_", " ").split())
