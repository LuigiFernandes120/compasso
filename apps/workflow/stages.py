"""
Etapas fixas da produção (D-030), de 1 a 9.

Ficam em código, e não numa tabela, porque são as mesmas para todos e outras regras
dependem delas (ex.: marcar um lançamento como "lançado" leva a música a `released`).
Este módulo não importa modelos: `compositions` usa o enum sem depender do restante do
app `workflow`, que é quem vai reger as mudanças de etapa (fase 09).
"""

from django.db import models
from django.utils.translation import gettext_lazy as _


class Stage(models.TextChoices):
    # A ordem de declaração é a ordem da produção.
    IDEA = "idea", _("Ideia inicial")
    COMPOSITION = "composition", _("Composição")
    PRE_PRODUCTION = "pre_production", _("Pré-produção")
    RECORDING = "recording", _("Gravação")
    EDITING = "editing", _("Edição")
    MIXING = "mixing", _("Mixagem")
    MASTERING = "mastering", _("Masterização")
    FINISHED = "finished", _("Finalizada")
    RELEASED = "released", _("Lançada")

    @property
    def number(self) -> int:
        """Posição da etapa na produção, de 1 a 9."""
        return list(type(self)).index(self) + 1
