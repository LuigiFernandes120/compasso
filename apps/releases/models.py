"""
Lançamentos (D-046): o disco e a lista de faixas.

O lançamento pertence a um **perfil artístico**, e é dele que vem o acesso
(ver `permissions.py`). As regras de status e da tracklist ficam em `services.py`.
"""

import uuid
from pathlib import Path

from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from apps.compositions.models import Composition
from apps.core.media import image_url
from apps.core.models import SoftDeleteModel, SoftDeleteQuerySet, TimeStampedModel
from apps.profiles.models import ArtistProfile

from .permissions import visible_q
from .validators import validate_upc


def upload_cover(instance, filename):
    # Nome aleatório: o original pode ter dados pessoais (mesma regra dos avatares).
    return f"releases/covers/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class ReleaseQuerySet(SoftDeleteQuerySet):
    def visible_to(self, user):
        """Lançamentos vivos dos artistas do usuário ou que ele acompanha como empresário."""
        return self.alive().filter(visible_q(user))


class ReleaseManager(models.Manager.from_queryset(ReleaseQuerySet)):
    """Como o `AliveManager` do core (esconde a lixeira), mas com `visible_to`."""

    def get_queryset(self):
        return super().get_queryset().alive()


class Release(TimeStampedModel, SoftDeleteModel):
    class Kind(models.TextChoices):
        SINGLE = "single", _("Single")
        EP = "ep", _("EP")
        ALBUM = "album", _("Álbum")

    class Status(models.TextChoices):
        PLANNED = "planned", _("Planejado")
        SCHEDULED = "scheduled", _("Agendado")
        RELEASED = "released", _("Lançado")

    title = models.CharField(_("título"), max_length=200)
    kind = models.CharField(_("tipo"), max_length=10, choices=Kind.choices, default=Kind.SINGLE)
    # Apagar o perfil definitivamente (30 dias na lixeira) leva os lançamentos dele: sem o
    # perfil, ninguém teria acesso a eles.
    artist_profile = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="releases",
        verbose_name=_("perfil artístico"),
    )
    featured_artists = models.ManyToManyField(
        ArtistProfile,
        related_name="featured_releases",
        verbose_name=_("artistas participantes (feat.)"),
        blank=True,
    )
    release_date = models.DateField(_("data de lançamento"), null=True, blank=True)
    cover = models.ImageField(_("capa"), upload_to=upload_cover, blank=True)
    upc = models.CharField(_("UPC"), max_length=13, blank=True, validators=[validate_upc])
    distributor = models.CharField(_("distribuidora"), max_length=120, blank=True)
    # Só muda por `services.set_status`, que confere os requisitos de cada passo.
    status = models.CharField(
        _("status"), max_length=10, choices=Status.choices, default=Status.PLANNED
    )
    notes = models.TextField(_("notas"), blank=True)

    objects = ReleaseManager()
    all_objects = ReleaseQuerySet.as_manager()

    class Meta:
        verbose_name = _("lançamento")
        verbose_name_plural = _("lançamentos")
        ordering = [models.F("release_date").desc(nulls_first=True), "title", "pk"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("releases:detail", kwargs={"pk": self.pk})

    @property
    def cover_url(self) -> str:
        return image_url("release", self.pk, self.cover) if self.cover else ""


class ReleaseTrack(models.Model):
    release = models.ForeignKey(
        Release, on_delete=models.CASCADE, related_name="tracks", verbose_name=_("lançamento")
    )
    # Uma composição na lixeira continua na tracklist; só a exclusão definitiva a tira.
    composition = models.ForeignKey(
        Composition,
        on_delete=models.CASCADE,
        related_name="release_tracks",
        verbose_name=_("composição"),
    )
    position = models.PositiveSmallIntegerField(_("posição"))

    class Meta:
        verbose_name = _("faixa")
        verbose_name_plural = _("faixas")
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["release", "composition"], name="releases_track_unique_composition"
            ),
            # Conferida só no fim da transação: ao reordenar, duas faixas ocupam a mesma
            # posição por um instante.
            models.UniqueConstraint(
                fields=["release", "position"],
                name="releases_track_unique_position",
                deferrable=models.Deferrable.DEFERRED,
            ),
        ]

    def __str__(self):
        return f"{self.position}. {self.composition}"
