"""
Divisão exata de um valor pelos percentuais (D-053): funções puras, sem banco.

Método do maior resto: cada parte é truncada para centavos, e os centavos que sobram vão
para as partes que mais perderam no corte. Arredondar cada parte por conta própria faria a
soma passar ou faltar.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal

FULL_POINTS = 10_000  # 100,00% em centésimos


def _hundredths(value: Decimal) -> int:
    """Valor em centésimos inteiros; recusa o que não couber exatamente em duas casas."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("O valor precisa ser um Decimal finito.")
    scaled = value.scaleb(2)
    if scaled != int(scaled) or scaled < 0:
        raise ValueError("O valor precisa ser positivo e ter até duas casas decimais.")
    return int(scaled)


def allocate(net: Decimal, shares: Iterable[tuple[int, Decimal]]) -> Mapping[int, Decimal]:
    """
    `{id: valor}` com soma exatamente igual a `net`, na ordem recebida.

    Empate no resto: maior percentual e, depois, menor id. As contas são em inteiros, então
    nada depende da precisão do contexto decimal.
    """
    cents = _hundredths(net)
    points = {}
    for key, percentage in shares:
        if key in points:
            raise ValueError("Cada id só pode aparecer uma vez.")
        points[key] = _hundredths(percentage)
    if sum(points.values()) != FULL_POINTS:
        raise ValueError("Os percentuais precisam somar 100,00.")
    # O divisor é positivo e os valores também: `//` trunca, como ROUND_DOWN.
    amounts = {key: cents * share // FULL_POINTS for key, share in points.items()}
    remainders = {key: cents * share % FULL_POINTS for key, share in points.items()}
    leftover = cents - sum(amounts.values())
    by_remainder = sorted(points, key=lambda key: (-remainders[key], -points[key], key))
    for key in by_remainder[:leftover]:
        amounts[key] += 1
    return {key: Decimal(amount).scaleb(-2) for key, amount in amounts.items()}
