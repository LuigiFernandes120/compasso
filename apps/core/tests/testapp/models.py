from django.db import models

from apps.core.models import SoftDeleteModel, TimeStampedModel


class Note(TimeStampedModel, SoftDeleteModel):
    """Modelo concreto mínimo para exercitar timestamps, lixeira e busca."""

    title = models.CharField(max_length=100)

    class Meta:
        verbose_name = "nota"
        verbose_name_plural = "notas"

    def __str__(self):
        return self.title
