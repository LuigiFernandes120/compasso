from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.template import Context, Template
from django.test import RequestFactory
from django.utils import timezone

from apps.core.templatetags.core_tags import ago, date_br, money, percent


@pytest.mark.parametrize(
    ("value", "currency", "expected"),
    [
        (Decimal("1234.56"), "BRL", "R$ 1.234,56"),
        (Decimal("1234.56"), "USD", "US$ 1.234,56"),
        (Decimal("1234567.8"), "BRL", "R$ 1.234.567,80"),
        (Decimal("999.99"), "BRL", "R$ 999,99"),
        (Decimal("0"), "BRL", "R$ 0,00"),
        (Decimal("-1234.5"), "BRL", "-R$ 1.234,50"),
        (Decimal("-0.001"), "BRL", "R$ 0,00"),  # arredonda para zero: sem sinal
        (Decimal("2.005"), "BRL", "R$ 2,01"),  # arredondamento comercial (meio para cima)
        (10, "BRL", "R$ 10,00"),
        ("15.5", "usd", "US$ 15,50"),
        (Decimal("5"), "EUR", "EUR 5,00"),  # moeda desconhecida: usa o código
    ],
)
def test_money(value, currency, expected):
    assert money(value, currency) == expected


def test_money_defaults_to_brl():
    assert money(Decimal("1")) == "R$ 1,00"


@pytest.mark.parametrize("value", [None, "", "abc"])
def test_money_empty_or_invalid(value):
    assert money(value) == "—"


def test_money_float_does_not_leak_binary_error():
    # 0.1 + 0.2 em float = 0.30000000000000004; o filtro converte por str e arredonda.
    assert money(0.1 + 0.2) == "R$ 0,30"


@pytest.mark.parametrize(
    ("value", "places", "expected"),
    [
        (Decimal("12.5"), 2, "12,50%"),
        (Decimal("33.333"), 2, "33,33%"),
        (Decimal("100"), 0, "100%"),
        (Decimal("-5.25"), 1, "-5,3%"),
        (Decimal("1500"), 2, "1.500,00%"),
        (None, 2, "—"),
    ],
)
def test_percent(value, places, expected):
    assert percent(value, places) == expected


def test_date_br():
    manaus = ZoneInfo("America/Manaus")
    # 02:00 UTC de 01/03 ainda é 28/02 em Manaus (UTC-4): a data exibida é a local.
    aware = datetime(2026, 3, 1, 2, 0, tzinfo=ZoneInfo("UTC"))

    assert date_br(date(2026, 1, 5)) == "05/01/2026"
    assert date_br(aware) == "28/02/2026"
    assert date_br(datetime(2026, 7, 9, 12, 0, tzinfo=manaus)) == "09/07/2026"
    assert date_br(datetime(2026, 7, 9, 12, 0)) == "09/07/2026"  # sem fuso
    assert date_br(None) == ""
    assert date_br("texto") == ""


def _render(template_string, path="/", **context):
    request = RequestFactory().get(path)
    template = Template("{% load core_tags %}" + template_string)
    return template.render(Context({"request": request, **context}))


def test_query_string_replaces_and_keeps_other_params():
    result = _render("{% query_string page=3 %}", "/musicas/?q=amor&page=2")

    assert result == "?q=amor&amp;page=3"


def test_query_string_removes_param_with_none():
    result = _render("{% query_string page=None %}", "/musicas/?q=amor&page=2")

    assert result == "?q=amor"


def test_query_string_without_request_or_params():
    template = Template("{% load core_tags %}{% query_string page=None %}")

    assert template.render(Context({})) == "?"


def test_url_if_exists():
    assert _render('{% url_if_exists "core:health" %}') == "/saude/"
    assert _render('{% url_if_exists "nao:existe" %}') == ""


def test_ago():
    now = timezone.now()
    assert ago(now - timedelta(seconds=59)) == "agora"
    assert ago(now - timedelta(minutes=3)).replace("\xa0", " ") == "há 3 minutos"


def test_breadcrumbs_escape_and_mark_the_current_page():
    html = Template(
        "{% load core_tags %}{% breadcrumbs %}"
        '{% crumb "Composições" "compositions:list" %}{% crumb title %}{% endbreadcrumbs %}'
    ).render(Context({"title": "<b>Mar</b>"}))

    assert '<nav aria-label="Você está em">' in html
    assert '<a href="/composicoes/">Composições</a>' in html
    assert 'aria-current="page">&lt;b&gt;Mar&lt;/b&gt;</li>' in html
    assert html.count("<a ") == 1
