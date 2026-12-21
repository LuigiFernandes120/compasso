"""
Composições: a unidade principal do Compasso (D-019 a D-023).

- `Composition`: metadados da música, com lixeira.
- `LyricSection`: a letra é a sequência ordenada das seções.
- `Credit`: quem fez o quê (independente da divisão de direitos, fase 14).
- `Tag`: etiquetas livres, compartilhadas por todas as composições.
- `CompositionVersion`: retratos manuais da composição inteira (D-025).
- `Attachment` + `AttachmentVersion`: arquivos anexados; cada envio é uma versão (D-025).

As regras que gravam mais de um registro ficam em `services.py`.
"""

import uuid
from pathlib import Path

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import SoftDeleteModel, SoftDeleteQuerySet, TimeStampedModel
from apps.projects.permissions import visible_q
from apps.workflow.stages import Stage

from .validators import BPM_MAX, BPM_MIN, validate_isrc, validate_not_future


class MusicalKey(models.TextChoices):
    """12 notas × maior/menor. O valor é a cifra usual ("C#m" = Dó sustenido menor)."""

    C = "C", _("Dó maior (C)")
    C_SHARP = "C#", _("Dó♯ maior (C#)")
    D = "D", _("Ré maior (D)")
    D_SHARP = "D#", _("Ré♯ maior (D#)")
    E = "E", _("Mi maior (E)")
    F = "F", _("Fá maior (F)")
    F_SHARP = "F#", _("Fá♯ maior (F#)")
    G = "G", _("Sol maior (G)")
    G_SHARP = "G#", _("Sol♯ maior (G#)")
    A = "A", _("Lá maior (A)")
    A_SHARP = "A#", _("Lá♯ maior (A#)")
    B = "B", _("Si maior (B)")
    C_MINOR = "Cm", _("Dó menor (Cm)")
    C_SHARP_MINOR = "C#m", _("Dó♯ menor (C#m)")
    D_MINOR = "Dm", _("Ré menor (Dm)")
    D_SHARP_MINOR = "D#m", _("Ré♯ menor (D#m)")
    E_MINOR = "Em", _("Mi menor (Em)")
    F_MINOR = "Fm", _("Fá menor (Fm)")
    F_SHARP_MINOR = "F#m", _("Fá♯ menor (F#m)")
    G_MINOR = "Gm", _("Sol menor (Gm)")
    G_SHARP_MINOR = "G#m", _("Sol♯ menor (G#m)")
    A_MINOR = "Am", _("Lá menor (Am)")
    A_SHARP_MINOR = "A#m", _("Lá♯ menor (A#m)")
    B_MINOR = "Bm", _("Si menor (Bm)")


class Language(models.TextChoices):
    """Idiomas mais comuns; "other" cobre o restante (DA-033)."""

    PORTUGUESE = "pt", _("Português")
    ENGLISH = "en", _("Inglês")
    SPANISH = "es", _("Espanhol")
    FRENCH = "fr", _("Francês")
    ITALIAN = "it", _("Italiano")
    INSTRUMENTAL = "instrumental", _("Instrumental (sem letra)")
    OTHER = "other", _("Outro")


class Tag(TimeStampedModel):
    # Sempre em minúsculas (services.set_tags): "Rock" e "rock" são a mesma etiqueta.
    name = models.CharField(_("nome"), max_length=40, unique=True)
    slug = models.SlugField(_("slug"), max_length=50, unique=True)

    class Meta:
        verbose_name = _("tag")
        verbose_name_plural = _("tags")
        ordering = ["name"]

    def __str__(self):
        return self.name


class CompositionQuerySet(SoftDeleteQuerySet):
    def visible_to(self, user):
        """Composições vivas em que o usuário tem algum papel (docs/permissoes.md §6)."""
        return self.alive().filter(visible_q(user))


class CompositionManager(models.Manager.from_queryset(CompositionQuerySet)):
    """Como o `AliveManager` do core (esconde a lixeira), mas com `visible_to`."""

    def get_queryset(self):
        return super().get_queryset().alive()


class Composition(TimeStampedModel, SoftDeleteModel):
    class Status(models.TextChoices):
        """Situação geral da música; é independente da etapa de produção (D-022)."""

        DRAFT = "draft", _("Rascunho")
        IN_PROGRESS = "in_progress", _("Em andamento")
        FINISHED = "finished", _("Finalizada")
        ARCHIVED = "archived", _("Arquivada")

    title = models.CharField(_("título"), max_length=200)
    # Coleção opcional (D-019). Os membros do projeto têm nela o mesmo papel.
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="compositions",
        verbose_name=_("projeto"),
    )
    # SET_NULL: o administrador pode remover um gênero da lista sem afetar as músicas.
    genre = models.ForeignKey(
        "profiles.Genre",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="compositions",
        verbose_name=_("gênero"),
    )
    tags = models.ManyToManyField(
        Tag, related_name="compositions", verbose_name=_("tags"), blank=True
    )
    status = models.CharField(
        _("status"), max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    composed_on = models.DateField(
        _("data de criação"), default=timezone.localdate, validators=[validate_not_future]
    )
    key = models.CharField(_("tom"), max_length=3, choices=MusicalKey.choices, blank=True)
    bpm = models.PositiveSmallIntegerField(
        _("BPM"),
        null=True,
        blank=True,
        validators=[MinValueValidator(BPM_MIN), MaxValueValidator(BPM_MAX)],
    )
    language = models.CharField(
        _("idioma"),
        max_length=20,
        choices=Language.choices,
        default=Language.PORTUGUESE,
        blank=True,
    )
    explicit = models.BooleanField(_("letra explícita"), default=False)
    isrc = models.CharField(_("ISRC"), max_length=12, blank=True, validators=[validate_isrc])
    notes = models.TextField(_("notas"), blank=True)
    references = models.TextField(_("referências"), blank=True)
    # Só o valor atual fica aqui; quem muda a etapa e guarda o histórico é `workflow`.
    current_stage = models.CharField(
        _("etapa"), max_length=20, choices=Stage.choices, default=Stage.IDEA, editable=False
    )
    artist_profiles = models.ManyToManyField(
        "profiles.ArtistProfile",
        related_name="compositions",
        verbose_name=_("artistas/intérpretes"),
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_compositions",
        verbose_name=_("criada por"),
    )

    # `objects` declarado primeiro: continua sendo o manager padrão (sem a lixeira).
    objects = CompositionManager()
    all_objects = CompositionQuerySet.as_manager()

    class Meta:
        verbose_name = _("composição")
        verbose_name_plural = _("composições")
        ordering = ["-updated_at", "-pk"]
        constraints = [
            # Repete o validador no banco: `update()` e importações não passam por ele.
            models.CheckConstraint(
                condition=Q(bpm__isnull=True) | Q(bpm__gte=BPM_MIN, bpm__lte=BPM_MAX),
                name="compositions_bpm_range",
            ),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("compositions:detail", kwargs={"pk": self.pk})


class Credit(TimeStampedModel):
    class Role(models.TextChoices):
        COMPOSER = "composer", _("Compositor(a)")
        LYRICIST = "lyricist", _("Letrista")
        PERFORMER = "performer", _("Intérprete")
        PRODUCER = "producer", _("Produtor(a)")
        ARRANGER = "arranger", _("Arranjador(a)")
        OTHER = "other", _("Outro")

    composition = models.ForeignKey(
        Composition,
        on_delete=models.CASCADE,
        related_name="credits",
        verbose_name=_("composição"),
    )
    # PROTECT: apagar um participante não pode sumir com créditos sem ninguém perceber.
    participant = models.ForeignKey(
        "profiles.Participant",
        on_delete=models.PROTECT,
        related_name="credits",
        verbose_name=_("participante"),
    )
    role = models.CharField(_("função"), max_length=20, choices=Role.choices)

    class Meta:
        verbose_name = _("crédito")
        verbose_name_plural = _("créditos")
        ordering = ["created_at", "pk"]
        constraints = [
            # A mesma pessoa pode ter várias funções, mas cada uma só uma vez.
            models.UniqueConstraint(
                fields=["composition", "participant", "role"],
                name="compositions_credit_unique",
            ),
        ]

    def __str__(self):
        return f"{self.participant.name} ({self.get_role_display()})"


class LyricSection(TimeStampedModel):
    class Kind(models.TextChoices):
        INTRO = "intro", _("Intro")
        VERSE = "verse", _("Verso")
        PRE_CHORUS = "pre_chorus", _("Pré-refrão")
        CHORUS = "chorus", _("Refrão")
        BRIDGE = "bridge", _("Ponte")
        OUTRO = "outro", _("Outro (final)")

    composition = models.ForeignKey(
        Composition,
        on_delete=models.CASCADE,
        related_name="lyric_sections",
        verbose_name=_("composição"),
    )
    kind = models.CharField(_("tipo"), max_length=20, choices=Kind.choices)
    label = models.CharField(_("rótulo"), max_length=60, blank=True)
    text = models.TextField(_("texto"), blank=True)
    position = models.PositiveIntegerField(_("posição"))

    class Meta:
        verbose_name = _("seção da letra")
        verbose_name_plural = _("seções da letra")
        ordering = ["position"]
        constraints = [
            # Adiada até o fim da transação: ao reordenar, duas seções trocam de posição
            # e, por um instante, ficam com o mesmo número.
            models.UniqueConstraint(
                fields=["composition", "position"],
                name="compositions_section_unique_position",
                deferrable=models.Deferrable.DEFERRED,
            ),
        ]

    def __str__(self):
        return self.heading

    @property
    def heading(self):
        """Título exibido: o rótulo livre ("Verso 2") ou, na falta dele, o tipo."""
        return self.label or self.get_kind_display()


def upload_attachment(instance, filename):
    """
    `compositions/<composição>/<uuid>.<ext>`. Do nome enviado só se aproveita a extensão,
    já validada: assim um nome como "../../x.mp3" não tem como influir no caminho.
    """
    extension = Path(filename).suffix.lower()
    return f"compositions/{instance.attachment.composition_id}/{uuid.uuid4().hex}{extension}"


class Attachment(TimeStampedModel, SoftDeleteModel):
    """Um arquivo da composição, com uma ou mais versões; a de maior número é a atual."""

    class Category(models.TextChoices):
        DEMO = "demo", _("Demo")
        INSTRUMENTAL = "instrumental", _("Instrumental")
        STEM = "stem", _("Stem")
        MASTER = "master", _("Master")
        COVER = "cover", _("Capa")
        DOCUMENT = "document", _("Documento")
        DAW_PROJECT = "daw_project", _("Projeto de DAW")

    composition = models.ForeignKey(
        Composition,
        on_delete=models.CASCADE,
        related_name="attachments",
        verbose_name=_("composição"),
    )
    category = models.CharField(_("categoria"), max_length=20, choices=Category.choices)
    title = models.CharField(_("título"), max_length=150)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_attachments",
        verbose_name=_("criado por"),
    )

    class Meta:
        verbose_name = _("arquivo")
        verbose_name_plural = _("arquivos")
        ordering = ["title", "pk"]

    def __str__(self):
        return f"{self.title} ({self.composition.title})"

    @property
    def current_version(self):
        # Usa a lista já carregada pelo prefetch (ordenada da mais nova para a mais velha)
        # em vez de uma consulta por anexo.
        return next(iter(self.versions.all()), None)


class AttachmentVersion(TimeStampedModel):
    """
    Um envio de arquivo. É imutável: corrigir um arquivo é enviar outra versão, para que
    o histórico (e os snapshots da fase 06) aponte sempre para o mesmo conteúdo.
    """

    attachment = models.ForeignKey(
        Attachment,
        on_delete=models.CASCADE,
        related_name="versions",
        verbose_name=_("arquivo"),
    )
    number = models.PositiveIntegerField(_("versão"))
    file = models.FileField(_("arquivo"), upload_to=upload_attachment, max_length=200)
    # Só para exibir e baixar; nunca usado como caminho.
    original_name = models.CharField(_("nome original"), max_length=255)
    size = models.PositiveBigIntegerField(_("tamanho"))
    mime = models.CharField(_("tipo"), max_length=50)
    note = models.CharField(_("nota"), max_length=255, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_versions",
        verbose_name=_("enviado por"),
    )

    class Meta:
        verbose_name = _("versão do arquivo")
        verbose_name_plural = _("versões do arquivo")
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(
                fields=["attachment", "number"], name="compositions_attachment_unique_number"
            ),
        ]

    def __str__(self):
        return f"{self.attachment.title} v{self.number}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError("AttachmentVersion é imutável: envie uma nova versão.")
        super().save(*args, **kwargs)

    @property
    def is_audio(self):
        return self.mime.startswith("audio/")

    @property
    def opens_in_browser(self):
        """ZIP só pode ser baixado; áudio, PDF e imagens o navegador sabe mostrar."""
        return self.mime != "application/zip"


class CompositionVersion(TimeStampedModel):
    """
    Retrato da composição salvo pela pessoa, com uma nota. É imutável: restaurar uma
    versão antiga cria outra no fim, e o histórico nunca é reescrito.
    """

    composition = models.ForeignKey(
        Composition,
        on_delete=models.CASCADE,
        related_name="versions",
        verbose_name=_("composição"),
    )
    number = models.PositiveIntegerField(_("número"))
    note = models.CharField(_("nota"), max_length=255)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="composition_versions",
        verbose_name=_("autor"),
    )
    # Formato definido em snapshots.build_snapshot.
    snapshot = models.JSONField(_("conteúdo"))

    class Meta:
        verbose_name = _("versão da composição")
        verbose_name_plural = _("versões da composição")
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(
                fields=["composition", "number"], name="compositions_version_unique_number"
            ),
        ]

    def __str__(self):
        return f"{self.composition.title} v{self.number}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError("CompositionVersion é imutável: salve uma nova versão.")
        super().save(*args, **kwargs)
