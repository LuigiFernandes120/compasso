"""
Plataformas e métricas de streaming (D-040 a D-043).

O valor de cada `MetricEntry` é o **do período** (não acumulado). Somar meses dá o total
do intervalo; nunca se interpola um período sem registro.

`ImportBatch` e `ImportRow` guardam cada planilha importada e o que ela mudou, para que a
importação possa ser desfeita (D-044).
"""

import uuid
from pathlib import Path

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
    # Última importação que gravou este valor; uma edição manual a limpa. É assim que o
    # "desfazer" sabe se alguém mexeu no registro depois do lote.
    import_batch = models.ForeignKey(
        "ImportBatch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="entries",
        verbose_name=_("importação"),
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


def upload_import(instance, filename):
    """`imports/<lote>/<uuid>.<ext>`: o nome original nunca vira caminho."""
    return f"imports/{instance.pk}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class ImportBatch(TimeStampedModel):
    """Uma planilha enviada. Só quem enviou a vê (12.9)."""

    class Status(models.TextChoices):
        UPLOADED = "uploaded", _("Aguardando colunas")
        PREVIEWED = "previewed", _("Aguardando confirmação")
        CONFIRMED = "confirmed", _("Importada")
        UNDONE = "undone", _("Desfeita")
        FAILED = "failed", _("Falhou")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="metric_imports",
        verbose_name=_("importado por"),
    )
    file = models.FileField(_("arquivo"), upload_to=upload_import, max_length=200)
    # Só para exibir e baixar; nunca usado como caminho.
    original_name = models.CharField(_("nome original"), max_length=255)
    status = models.CharField(
        _("situação"), max_length=10, choices=Status.choices, default=Status.UPLOADED
    )
    rows_total = models.PositiveIntegerField(_("linhas"), default=0)
    rows_ok = models.PositiveIntegerField(_("novas"), default=0)
    rows_error = models.PositiveIntegerField(_("com erro"), default=0)
    rows_replaced = models.PositiveIntegerField(_("substituídas"), default=0)
    confirmed_at = models.DateTimeField(_("confirmada em"), null=True, blank=True)
    undone_at = models.DateTimeField(_("desfeita em"), null=True, blank=True)

    class Meta:
        verbose_name = _("importação de métricas")
        verbose_name_plural = _("importações de métricas")
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.original_name

    @property
    def rows_valid(self) -> int:
        return self.rows_ok + self.rows_replaced

    @property
    def is_pending(self) -> bool:
        """Ainda não gravou nada: pode ser remapeada ou cancelada."""
        return self.status in (self.Status.UPLOADED, self.Status.PREVIEWED)


class ImportRow(models.Model):
    """Uma linha da planilha, com o resultado da validação e o necessário para desfazê-la."""

    class Status(models.TextChoices):
        OK = "ok", _("Nova")
        REPLACED = "replaced", _("Substitui")
        ERROR = "error", _("Erro")

    batch = models.ForeignKey(
        ImportBatch, on_delete=models.CASCADE, related_name="rows", verbose_name=_("importação")
    )
    line_number = models.PositiveIntegerField(_("linha"))
    status = models.CharField(_("situação"), max_length=10, choices=Status.choices)
    error_message = models.TextField(_("erro"), blank=True)
    # Campo do sistema → texto lido do arquivo, já com o mapeamento de colunas aplicado.
    raw = models.JSONField(_("dados da linha"), default=dict)
    entry = models.ForeignKey(
        MetricEntry,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("métrica"),
    )
    # Estado do registro substituído. Valor nulo = a linha criou o registro.
    previous_value = models.PositiveBigIntegerField(_("valor anterior"), null=True, blank=True)
    previous_source = models.CharField(
        _("origem anterior"), max_length=10, choices=MetricEntry.Source.choices, blank=True
    )
    previous_batch = models.ForeignKey(
        ImportBatch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("importação anterior"),
    )

    class Meta:
        verbose_name = _("linha importada")
        verbose_name_plural = _("linhas importadas")
        ordering = ["line_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "line_number"], name="streaming_import_row_unique_line"
            )
        ]

    def __str__(self):
        return f"{self.batch_id}:{self.line_number}"
