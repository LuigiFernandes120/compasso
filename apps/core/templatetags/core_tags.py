"""
Filtros e tags de uso geral: `{% load core_tags %}`.

A formatação de dinheiro e percentual é feita aqui, e não pelo `localize` do Django,
para garantir sempre o padrão brasileiro (R$ 1.234,56), independente do idioma do
navegador, e para nunca passar por `float` (D-062, AGENTS.md §4).
"""

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django import template
from django.http import QueryDict
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.utils.html import Urlizer, format_html, linebreaks
from django.utils.safestring import mark_safe
from django.utils.timesince import timesince
from django.utils.translation import gettext as _

register = template.Library()

CURRENCY_SYMBOLS = {"BRL": "R$", "USD": "US$"}
EMPTY = "—"


def _to_decimal(value) -> Decimal | None:
    """Converte para Decimal sem passar por float binário; inválido → None."""
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    try:
        # str() primeiro: Decimal(0.1) guardaria o erro do float (0.1000000000000000055...).
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _format_br(value: Decimal, places: int) -> str:
    """1234.5 → '1.234,50' (milhar com ponto, decimais com vírgula), sem sinal."""
    quantum = Decimal(1).scaleb(-places)  # places=2 → Decimal("0.01")
    rounded = abs(value).quantize(quantum, rounding=ROUND_HALF_UP)
    # Formata no padrão en-US e troca os separadores: não depende do locale do sistema.
    us = f"{rounded:,.{places}f}"
    return us.replace(",", "_").replace(".", ",").replace("_", ".")


@register.filter
def ago(value):
    """`{{ quando|ago }}` → "há 3 minutos"; no primeiro minuto, "agora"."""
    if timezone.now() - value < timedelta(minutes=1):
        return _("agora")
    return _("há %(time)s") % {"time": timesince(value)}


@register.filter
def money(value, currency="BRL"):
    """
    `{{ valor|money }}` → "R$ 1.234,56"; `{{ valor|money:"USD" }}` → "US$ 1.234,56".

    Negativos ficam com o sinal antes do símbolo ("-R$ 10,00"). Valores vazios ou
    inválidos viram "—", para não quebrar a página.
    """
    amount = _to_decimal(value)
    if amount is None:
        return EMPTY
    symbol = CURRENCY_SYMBOLS.get(str(currency).upper(), str(currency))
    rounded = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Um valor que arredonda para zero (ex.: -0,001) não deve exibir "-R$ 0,00".
    sign = "-" if rounded < 0 else ""
    return f"{sign}{symbol} {_format_br(amount, 2)}"


@register.filter
def percent(value, places=2):
    """`{{ 12.5|percent }}` → "12,50%"; `{{ 33|percent:0 }}` → "33%"."""
    number = _to_decimal(value)
    if number is None:
        return EMPTY
    places = int(places)
    rounded = number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    sign = "-" if rounded < 0 else ""
    return f"{sign}{_format_br(number, places)}%"


@register.filter
def date_br(value):
    """`{{ data|date_br }}` → "dd/mm/aaaa". Datas com hora são convertidas ao fuso local."""
    if not value:
        return ""
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        value = value.date()
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    return ""


@register.simple_tag(takes_context=True)
def query_string(context, **changes):
    """
    Copia a querystring atual alterando só o que for passado.

    `{% query_string page=3 %}` em `/musicas/?q=amor&page=2` → `?q=amor&page=3`.
    Passar `None` ou "" remove o parâmetro (`{% query_string page=None %}`). Usado pela
    paginação para manter filtros e busca ao trocar de página.
    """
    request = context.get("request")
    params = request.GET.copy() if request is not None else QueryDict(mutable=True)
    for key, value in changes.items():
        if value is None or value == "":
            params.pop(key, None)
        else:
            params[key] = str(value)
    encoded = params.urlencode()
    return f"?{encoded}" if encoded else "?"


@register.simple_tag
def url_if_exists(url_name, *args, **kwargs):
    """
    URL da rota ou "" se ela ainda não existe.

    Permite que templates apontem para telas de fases futuras (termos, cadastro)
    sem quebrar: `{% url_if_exists "accounts:signup" as signup_url %}`.
    """
    try:
        return reverse(url_name, args=args, kwargs=kwargs)
    except NoReverseMatch:
        return ""


class _ExternalUrlizer(Urlizer):
    """
    `urlize` do Django com os links abrindo em outra aba.

    `noopener` impede a página aberta de mexer na nossa, e `nofollow` tira o ganho de usar
    comentários para divulgar endereços.
    """

    url_template = '<a href="{href}" rel="nofollow noopener" target="_blank"{attrs}>{url}</a>'


_external_urlizer = _ExternalUrlizer()


@register.filter
def user_text(value):
    """
    `{{ comment.body|user_text }}`: texto de pessoas, com parágrafos e links clicáveis.

    Todo HTML digitado aparece como texto. Só http(s), "www." e e-mails viram link, então
    `javascript:` continua sendo texto.
    """
    # `"".join` descarta uma eventual marca de "seguro", que aqui nunca seria verdadeira.
    linked = _external_urlizer("".join(str(value)), autoescape=True)
    # Já está escapado: `autoescape=False` evita escapar os links que acabaram de ser criados.
    return mark_safe(linebreaks(linked, autoescape=False))


@register.simple_block_tag
def breadcrumbs(content):
    """
    Migalhas de pão, para as telas abaixo de um item do menu. Uma `{% crumb %}` por nível:

        {% block breadcrumbs %}{% breadcrumbs %}
          {% crumb _("Projetos") "projects:list" %}
          {% crumb project.name %}
        {% endbreadcrumbs %}{% endblock %}
    """
    return format_html(
        '<nav aria-label="{}"><ol class="breadcrumb small mb-2">{}</ol></nav>',
        _("Você está em"),
        content,
    )


@register.simple_tag
def crumb(label, url_name=None, *args):
    """Um nível. Sem rota, é a página atual: vem por último e não tem link."""
    if url_name is None:
        return format_html(
            '<li class="breadcrumb-item active text-break" aria-current="page">{}</li>', label
        )
    return format_html(
        '<li class="breadcrumb-item"><a href="{}">{}</a></li>', reverse(url_name, args=args), label
    )
