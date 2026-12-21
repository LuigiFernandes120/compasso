"""Lançamentos em telas de outros apps: `{% load releases_tags %}`."""

from django import template

from ..selectors import releases_with

register = template.Library()


@register.simple_tag(takes_context=True)
def releases_of(context, composition):
    """`{% releases_of composition as releases %}`: só os que a pessoa logada vê."""
    return releases_with(context["request"].user, composition)
