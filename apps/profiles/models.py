"""
Identidade das pessoas e dos artistas (D-011, D-015, D-017, D-018).

- `Profile`: dados de apresentação do usuário e suas funções criativas.
- `ArtistProfile` + `ArtistMember`: perfil artístico (solo ou banda) e seus membros.
- `ManagerLink`: vínculo entre um perfil artístico e um empresário (somente leitura).
- `Participant`: qualquer pessoa creditada ou titular de direitos, com ou sem conta.
- `Genre`: lista de gêneros editável pelo administrador.
- `PlatformLink`: endereço de um artista, lançamento ou composição numa plataforma.

Regras que envolvem mais de um registro (um único owner, transições do vínculo) ficam
em `services.py`; aqui ficam os campos e as restrições que o banco consegue garantir.
"""

import uuid
from pathlib import Path

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.validators import URLValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.core.media import image_url
from apps.core.models import SoftDeleteModel, TimeStampedModel


def upload_avatar(instance, filename):
    # Nome aleatório: o nome enviado nunca é usado no disco (pode conter dados pessoais).
    return f"profiles/avatars/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


def upload_artist_photo(instance, filename):
    return f"profiles/artists/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Function(models.TextChoices):
    """Funções criativas: identificam a pessoa, **não** concedem acesso (D-011)."""

    ARTIST = "artist", _("Artista")
    COMPOSER = "composer", _("Compositor(a)")
    PRODUCER = "producer", _("Produtor(a)")
    MANAGER = "manager", _("Empresário(a)")


class Profile(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="profile",
        verbose_name=_("usuário"),
    )
    display_name = models.CharField(_("nome de exibição"), max_length=100, blank=True)
    bio = models.TextField(_("biografia"), blank=True)
    avatar = models.ImageField(_("foto"), upload_to=upload_avatar, blank=True)
    functions = ArrayField(
        models.CharField(max_length=20, choices=Function.choices),
        verbose_name=_("funções"),
        default=list,
        blank=True,
    )

    class Meta:
        verbose_name = _("perfil")
        verbose_name_plural = _("perfis")

    def __str__(self):
        return self.name

    @property
    def name(self):
        """Como a pessoa aparece na interface: nome de exibição, nome ou e-mail."""
        return self.display_name or self.user.get_full_name()

    def get_functions_display(self):
        labels = dict(Function.choices)
        return [labels.get(value, value) for value in self.functions]

    @property
    def avatar_url(self):
        return image_url("avatar", self.pk, self.avatar) if self.avatar else ""


class Genre(TimeStampedModel):
    name = models.CharField(_("nome"), max_length=60, unique=True)
    slug = models.SlugField(_("slug"), max_length=60, unique=True)

    class Meta:
        verbose_name = _("gênero")
        verbose_name_plural = _("gêneros")
        ordering = ["name"]

    def __str__(self):
        return self.name


class ArtistProfile(TimeStampedModel, SoftDeleteModel):
    stage_name = models.CharField(_("nome artístico"), max_length=120)
    # Gerado a partir do nome artístico (services.unique_artist_slug); não muda quando o
    # nome muda (DA-024), só quando o responsável pede (services.update_public_page).
    slug = models.SlugField(_("endereço"), max_length=140, unique=True)
    bio = models.TextField(_("biografia"), blank=True)
    photo = models.ImageField(_("foto"), upload_to=upload_artist_photo, blank=True)
    genres = models.ManyToManyField(Genre, verbose_name=_("gêneros"), blank=True)
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="ArtistMember",
        related_name="artist_profiles",
        verbose_name=_("membros"),
    )
    # Página pública (/a/<slug>/) e o que ela mostra: nada, até o responsável escolher.
    is_public = models.BooleanField(_("perfil público"), default=False)
    show_photo = models.BooleanField(_("mostrar foto"), default=False)
    show_bio = models.BooleanField(_("mostrar biografia"), default=False)
    show_genres = models.BooleanField(_("mostrar gêneros"), default=False)
    show_discography = models.BooleanField(_("mostrar discografia"), default=False)
    show_links = models.BooleanField(_("mostrar links"), default=False)
    # Só a moderação (Django Admin) muda estes dois.
    moderated_hidden = models.BooleanField(_("ocultado pela moderação"), default=False)
    moderation_note = models.TextField(_("motivo da moderação"), blank=True)

    class Meta:
        verbose_name = _("perfil artístico")
        verbose_name_plural = _("perfis artísticos")
        ordering = ["stage_name"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(moderated_hidden=True, is_public=True),
                name="profiles_artist_hidden_is_not_public",
            )
        ]

    def __str__(self):
        return self.stage_name

    @property
    def photo_url(self):
        return image_url("artist", self.pk, self.photo) if self.photo else ""


class ArtistMember(TimeStampedModel):
    class Role(models.TextChoices):
        OWNER = "owner", _("Responsável")
        MEMBER = "member", _("Membro")

    artist_profile = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name=_("perfil artístico"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="artist_memberships",
        verbose_name=_("usuário"),
    )
    role = models.CharField(_("papel"), max_length=10, choices=Role.choices, default=Role.MEMBER)

    class Meta:
        verbose_name = _("membro do perfil artístico")
        verbose_name_plural = _("membros do perfil artístico")
        # "owner" > "member" em ordem alfabética invertida: o responsável vem primeiro.
        ordering = ["-role", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["artist_profile", "user"], name="profiles_member_unique_user"
            ),
            # No máximo um owner por perfil, garantido pelo banco. "Pelo menos um" é
            # garantido pelos serviços (criação e transferência na mesma transação).
            models.UniqueConstraint(
                fields=["artist_profile"],
                condition=Q(role="owner"),
                name="profiles_member_single_owner",
            ),
        ]

    def __str__(self):
        return f"{self.user} @ {self.artist_profile} ({self.get_role_display()})"

    @property
    def is_owner(self):
        return self.role == self.Role.OWNER


class ManagerLink(TimeStampedModel):
    """
    Vínculo artista → empresário (D-015). O empresário só **lê** o que as flags liberam.

    Estados: `pending` → `active` (aceito) ou `declined` (recusado); `pending`/`active`
    → `revoked` (o artista encerra). Transições em `services.py` (DA-025).
    """

    class Status(models.TextChoices):
        PENDING = "pending", _("Aguardando resposta")
        ACTIVE = "active", _("Ativo")
        DECLINED = "declined", _("Recusado")
        REVOKED = "revoked", _("Revogado")

    artist_profile = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        related_name="manager_links",
        verbose_name=_("perfil artístico"),
    )
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="managed_links",
        verbose_name=_("empresário(a)"),
    )
    status = models.CharField(
        _("situação"), max_length=10, choices=Status.choices, default=Status.PENDING
    )
    can_view_compositions = models.BooleanField(_("pode ver composições"), default=False)
    can_view_metrics = models.BooleanField(_("pode ver métricas"), default=False)
    can_view_finance = models.BooleanField(_("pode ver financeiro"), default=False)
    # Quem deixou este empresário ver as próprias despesas pessoais (DA-156). Aponta para o
    # vínculo da pessoa com o artista, e não para a conta: ao sair, a autorização some junto.
    expense_members = models.ManyToManyField(
        ArtistMember,
        blank=True,
        related_name="expense_links",
        verbose_name=_("membros que mostram as despesas pessoais"),
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("convidado por"),
    )
    responded_at = models.DateTimeField(_("respondido em"), null=True, blank=True)
    revoked_at = models.DateTimeField(_("revogado em"), null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("revogado por"),
    )

    class Meta:
        verbose_name = _("vínculo com empresário")
        verbose_name_plural = _("vínculos com empresários")
        ordering = ["-created_at"]
        constraints = [
            # Um só vínculo "vivo" (pendente ou ativo) por par artista/empresário; depois
            # de recusado ou revogado, um convite novo pode ser feito.
            models.UniqueConstraint(
                fields=["artist_profile", "manager"],
                condition=Q(status__in=["pending", "active"]),
                name="profiles_managerlink_single_open",
            ),
        ]

    def __str__(self):
        return f"{self.manager} → {self.artist_profile} ({self.get_status_display()})"

    @property
    def is_open(self):
        return self.status in (self.Status.PENDING, self.Status.ACTIVE)


class Participant(TimeStampedModel):
    """
    Pessoa creditada ou titular de direitos (D-018). Só nome e e-mail opcional: nunca
    CPF ou documentos (LGPD). Pode ser vinculada a uma conta com o mesmo e-mail.
    """

    name = models.CharField(_("nome"), max_length=150)
    email = models.EmailField(_("e-mail"), blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="participants",
        verbose_name=_("conta vinculada"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_participants",
        verbose_name=_("criado por"),
    )

    class Meta:
        verbose_name = _("participante")
        verbose_name_plural = _("participantes")
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} <{self.email}>" if self.email else self.name


class PlatformLink(TimeStampedModel):
    """Endereço de um artista, lançamento ou composição numa plataforma de streaming."""

    platform = models.ForeignKey(
        "streaming.Platform",
        on_delete=models.PROTECT,
        related_name="links",
        verbose_name=_("plataforma"),
    )
    # O domínio é livre (encurtadores e páginas de pré-save são comuns), mas o esquema
    # não: `javascript:` num href executaria código na página de quem clicasse.
    url = models.URLField(
        _("endereço"), max_length=500, validators=[URLValidator(schemes=["http", "https"])]
    )
    artist_profile = models.ForeignKey(
        ArtistProfile,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="platform_links",
        verbose_name=_("perfil artístico"),
    )
    release = models.ForeignKey(
        "releases.Release",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="platform_links",
        verbose_name=_("lançamento"),
    )
    composition = models.ForeignKey(
        "compositions.Composition",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="platform_links",
        verbose_name=_("composição"),
    )

    class Meta:
        verbose_name = _("link de plataforma")
        verbose_name_plural = _("links de plataformas")
        ordering = ["platform__name"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(artist_profile__isnull=False, release__isnull=True, composition__isnull=True)
                    | Q(
                        artist_profile__isnull=True, release__isnull=False, composition__isnull=True
                    )
                    | Q(
                        artist_profile__isnull=True, release__isnull=True, composition__isnull=False
                    )
                ),
                name="profiles_platformlink_single_target",
            ),
            # Um link por plataforma em cada alvo; valores nulos não contam como repetidos.
            models.UniqueConstraint(
                fields=["artist_profile", "platform"], name="profiles_platformlink_unique_artist"
            ),
            models.UniqueConstraint(
                fields=["release", "platform"], name="profiles_platformlink_unique_release"
            ),
            models.UniqueConstraint(
                fields=["composition", "platform"], name="profiles_platformlink_unique_song"
            ),
        ]

    def __str__(self):
        return f"{self.platform}: {self.url}"
