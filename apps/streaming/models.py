"""
Plataformas e métricas de streaming (D-040 a D-043).

O valor de cada `MetricEntry` é o **do período** (não acumulado). Somar meses dá o total
do intervalo; nunca se interpola um período sem registro. A importação chega na fase 12.
"""

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel

from .periods import Granularity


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


class MetricLevel(models.TextChoices):
    TRACK = "track", _("Música")
    ARTIST = "artist", _("Artista")


class MetricType(models.TextChoices):
    STREAMS = "streams", _("Streams")
    VIEWS = "views", _("Visualizações")
    LIKES = "likes", _("Curtidas")
    SAVES = "saves", _("Salvamentos")
    SHARES = "shares", _("Compartilhamentos")
    MONTHLY_LISTENERS = "monthly_listeners", _("Ouvintes mensais")
    FOLLOWERS = "followers", _("Seguidores")

    @property
    def level(self) -> MetricLevel:
        return MetricLevel.ARTIST if self in ARTIST_METRICS else MetricLevel.TRACK


TRACK_METRICS = (
    MetricType.STREAMS,
    MetricType.VIEWS,
    MetricType.LIKES,
    MetricType.SAVES,
    MetricType.SHARES,
)
ARTIST_METRICS = (MetricType.MONTHLY_LISTENERS, MetricType.FOLLOWERS)
# Teto do PositiveBigIntegerField no PostgreSQL (bigint).
MAX_VALUE = 2**63 - 1


class MetricEntry(TimeStampedModel):
    class Source(models.TextChoices):
        MANUAL = "manual", _("Manual")
        IMPORT = "import", _("Importação")

    composition = models.ForeignKey(
        "compositions.Composition",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="metrics",
        verbose_name=_("composição"),
    )
    artist_profile = models.ForeignKey(
        "profiles.ArtistProfile",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="metrics",
        verbose_name=_("perfil artístico"),
    )
    platform = models.ForeignKey(
        Platform, on_delete=models.PROTECT, related_name="metrics", verbose_name=_("plataforma")
    )
    metric = models.CharField(_("métrica"), max_length=20, choices=MetricType.choices)
    granularity = models.CharField(
        _("granularidade"), max_length=5, choices=Granularity.choices, default=Granularity.MONTH
    )
    # Sempre normalizado (periods.normalize): dia 1 no mês, segunda-feira na semana.
    period_start = models.DateField(_("início do período"))
    value = models.PositiveBigIntegerField(_("valor"))
    source = models.CharField(
        _("origem"), max_length=10, choices=Source.choices, default=Source.MANUAL
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("registrado por"),
    )

    class Meta:
        verbose_name = _("métrica")
        verbose_name_plural = _("métricas")
        ordering = ["-period_start", "platform__name", "metric"]
        constraints = [
            # Um alvo só, e a métrica precisa ser do nível dele: seguidores são do artista,
            # streams são da música.
            models.CheckConstraint(
                condition=(
                    Q(
                        composition__isnull=False,
                        artist_profile__isnull=True,
                        metric__in=[metric.value for metric in TRACK_METRICS],
                    )
                    | Q(
                        composition__isnull=True,
                        artist_profile__isnull=False,
                        metric__in=[metric.value for metric in ARTIST_METRICS],
                    )
                ),
                name="streaming_metric_target_matches_metric",
            ),
            models.UniqueConstraint(
                fields=["composition", "platform", "metric", "granularity", "period_start"],
                condition=Q(composition__isnull=False),
                name="streaming_metric_unique_song_period",
            ),
            models.UniqueConstraint(
                fields=["artist_profile", "platform", "metric", "granularity", "period_start"],
                condition=Q(artist_profile__isnull=False),
                name="streaming_metric_unique_artist_period",
            ),
        ]
        indexes = [
            models.Index(
                fields=["platform", "metric", "period_start"], name="streaming_metric_pmp"
            ),
            models.Index(fields=["composition", "period_start"], name="streaming_metric_song"),
            models.Index(fields=["artist_profile", "period_start"], name="streaming_metric_artist"),
        ]

    def __str__(self):
        return (
            f"{self.target} · {self.platform} · {self.get_metric_display()} ({self.period_start})"
        )

    @property
    def target(self):
        return self.composition or self.artist_profile
