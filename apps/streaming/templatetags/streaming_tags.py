"""Métricas em telas de outros apps e rótulos de período: `{% load streaming_tags %}`."""

from django import template
from django.template.defaultfilters import date as date_filter
from django.utils.translation import gettext as _

from ..periods import Granularity
from ..selectors import release_streams as streams_of

register = template.Library()


@register.filter
def period_label(entry) -> str:
    """ "03/2026", "semana de 02/03/2026" ou "15/03/2026", conforme a granularidade."""
    if entry.granularity == Granularity.MONTH:
        return date_filter(entry.period_start, "m/Y")
    day = date_filter(entry.period_start, "d/m/Y")
    if entry.granularity == Granularity.WEEK:
        return _("semana de %(day)s") % {"day": day}
    return day


@register.simple_tag(takes_context=True)
def release_streams(context, release):
    """`{% release_streams release as streams %}`: só as faixas que a pessoa logada vê."""
    return streams_of(context["request"].user, release)
