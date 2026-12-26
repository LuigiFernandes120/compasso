from decimal import Decimal, localcontext

import pytest
from hypothesis import given
from hypothesis import strategies as st

from apps.rights.allocation import allocate


def parts(net, *percentages):
    shares = [(index, Decimal(value)) for index, value in enumerate(percentages, start=1)]
    return [str(amount) for amount in allocate(Decimal(net), shares).values()]


@pytest.mark.parametrize(
    ("net", "percentages", "expected"),
    [
        ("850.00", ("50", "30", "20"), ["425.00", "255.00", "170.00"]),
        ("100.00", ("33.34", "33.33", "33.33"), ["33.34", "33.33", "33.33"]),
        # Um centavo só: maior percentual leva.
        ("0.01", ("33.33", "33.34", "33.33"), ["0.00", "0.01", "0.00"]),
        ("0.01", ("50", "50"), ["0.01", "0.00"]),
        # Restos 0,5 e 0,5 centavo: empate no resto, vence o maior percentual.
        ("0.10", ("15", "85"), ["0.01", "0.09"]),
        # Restos 0,99 / 0,01: vence o maior resto, e não o maior percentual.
        ("0.03", ("66.33", "33.67"), ["0.02", "0.01"]),
        ("1000.00", ("12.35", "87.65"), ["123.50", "876.50"]),
        ("1.00", ("0.01", "99.99"), ["0.00", "1.00"]),
        ("5000.00", ("0.01", "99.99"), ["0.50", "4999.50"]),
        ("0", ("50", "50"), ["0.00", "0.00"]),
        ("10", ("100",), ["10.00"]),
    ],
)
def test_fixed_cases(net, percentages, expected):
    assert parts(net, *percentages) == expected


def test_tie_goes_to_the_smallest_id_regardless_of_order():
    shares = [(9, Decimal("50")), (2, Decimal("50"))]
    assert allocate(Decimal("0.01"), shares) == {9: Decimal("0"), 2: Decimal("0.01")}


@pytest.mark.parametrize(
    ("net", "percentages"),
    [
        ("10", ("99.99",)),
        ("10", ("50", "50.01")),
        ("10", ()),
        ("-1", ("100",)),
        ("0.001", ("100",)),
        ("NaN", ("100",)),
        ("10", ("-10", "110")),
        ("10", ("33.333", "66.667")),
    ],
)
def test_invalid_input(net, percentages):
    with pytest.raises(ValueError):
        parts(net, *percentages)


def test_float_and_repeated_id_are_refused():
    with pytest.raises(ValueError):
        allocate(10.0, [(1, Decimal("100"))])
    with pytest.raises(ValueError):
        allocate(Decimal("10"), [(1, Decimal("50")), (1, Decimal("50"))])


@st.composite
def splits(draw):
    """Percentuais de 0,01 a 100,00 que somam 100: cortes distintos de 10.000 pontos."""
    cuts = sorted(draw(st.sets(st.integers(1, 9_999), max_size=30)))
    points = [end - start for start, end in zip([0, *cuts], [*cuts, 10_000], strict=True)]
    ids = draw(st.permutations(range(1, len(points) + 1)))
    return [(key, Decimal(value).scaleb(-2)) for key, value in zip(ids, points, strict=True)]


@given(st.integers(0, 10**14 - 1), splits())
def test_properties(cents, shares):
    net = Decimal(cents).scaleb(-2)
    result = allocate(net, shares)

    assert sum(result.values()) == net
    assert list(result) == [key for key, _percentage in shares]
    for key, percentage in shares:
        # Ninguém fica negativo nem a um centavo ou mais da cota exata.
        assert result[key] >= 0
        assert abs(result[key] - net * percentage / 100) < Decimal("0.01")
    # A ordem de entrada e a precisão do contexto não mudam o valor de ninguém.
    with localcontext() as context:
        context.prec = 40
        assert allocate(net, list(reversed(shares))) == result
