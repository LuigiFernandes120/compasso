"""Plataformas de streaming (D-040). Métricas e importação chegam nas fases 11 e 12."""

from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class Platform(models.Model):
    """Editável no Admin; as seis iniciais vêm da migration de dados."""

    slug = models.SlugField(_("slug"), max_length=40, unique=True)
    name = models.CharField(_("nome"), max_length=60, unique=True)
    # Só o nome do ícone: ele vai para dentro de um atributo `class` nos templates.
    icon = models.CharField(
        _("ícone"),
        max_length=40,
        default="music-note",
        validators=[RegexValidator(r"^[a-z0-9-]+\Z", _("Use só letras minúsculas, números e -."))],
        help_text=_("Nome no Bootstrap Icons, sem o prefixo “bi-”. Ex.: spotify."),
    )

    class Meta:
        verbose_name = _("plataforma")
        verbose_name_plural = _("plataformas")
        ordering = ["name"]

    def __str__(self):
        return self.name
