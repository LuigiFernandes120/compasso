"""Etiquetas de etapa e formatação de duração: `{% load workflow_tags %}`."""

from datetime import timedelta

from django import template
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from ..stages import Stage

register = template.Library()


@register.inclusion_tag("workflow/partials/stage_badge.html")
def stage_badge(stage):
    """`{% stage_badge composition.current_stage %}`: ícone, nome e cor da etapa."""
    return {"stage": Stage(stage) if stage else None}


@register.inclusion_tag("workflow/partials/stepper.html")
def stage_stepper(composition, can_change):
    """As 9 etapas em sequência; com `can_change`, cada uma abre o modal de mudança."""
    current = Stage(composition.current_stage)
    return {
        "composition": composition,
        "can_change": can_change,
        "current": current,
        "steps": [
            {
                "stage": stage,
                "state": "past"
                if stage.number < current.number
                else ("current" if stage == current else "future"),
            }
            for stage in Stage
        ],
    }


@register.filter
def duration(value: timedelta) -> str:
    """As duas maiores unidades: "3 dias e 4 h", "2 h e 5 min", "12 min"."""
    minutes = int(value.total_seconds()) // 60
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    if days:
        text = ngettext("%(count)s dia", "%(count)s dias", days) % {"count": days}
        return f"{text} {_('e')} {hours} h" if hours else text
    if hours:
        return f"{hours} h {_('e')} {minutes} min" if minutes else f"{hours} h"
    return f"{minutes} min" if minutes else _("menos de 1 min")
