"""
Regras de negócio que gravam dados de perfis, perfis artísticos, vínculos e participantes.

As views só validam a entrada e chamam estas funções. Erros previsíveis (e-mail sem
conta, transição de estado inválida...) são lançados como `ProfileError`, com uma
mensagem pronta para a interface.
"""

import re

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext as _

from apps.notifications import events

from .models import (
    ArtistMember,
    ArtistProfile,
    ManagerLink,
    Participant,
    PlatformLink,
    Profile,
)

User = get_user_model()

# Endereços que não podem virar slug de perfil artístico: colidiriam com rotas do site
# (o perfil público da fase 18 fica em /a/<slug>/, mas evitar estes nomes deixa espaço
# para mudar o prefixo sem conflito) ou confundiriam as pessoas.
RESERVED_SLUGS = frozenset(
    {
        "a",
        "admin",
        "api",
        "artistas",
        "artistas-publicos",
        "bem-vindo",
        "busca",
        "compasso",
        "composicoes",
        "conta",
        "editar",
        "excluir",
        "lixeira",
        "media",
        "midia",
        "musicas",
        "novo",
        "painel",
        "participantes",
        "perfil",
        "projetos",
        "saude",
        "static",
        "tarefas",
        "vinculos",
    }
)
SLUG_MAX_LENGTH = 140


class ProfileError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


# --- Perfil do usuário ---------------------------------------------------------------


def ensure_profile(user) -> Profile:
    """Garante que o usuário tem `Profile` (chamado pelo sinal de criação do usuário)."""
    profile, _created = Profile.objects.get_or_create(
        user=user, defaults={"display_name": user.full_name}
    )
    return profile


def complete_onboarding(user) -> None:
    user.onboarding_completed = True
    user.save(update_fields=["onboarding_completed"])


# --- Perfil artístico ------------------------------------------------------------------


def unique_artist_slug(stage_name: str) -> str:
    """
    Slug a partir do nome artístico, único entre **todos** os perfis (inclusive os da
    lixeira, que podem ser restaurados) e fora da lista de palavras reservadas.

    "Banda Azul" → "banda-azul"; se já existir → "banda-azul-2", "banda-azul-3"...
    """
    base = slugify(stage_name)[: SLUG_MAX_LENGTH - 6] or "artista"
    taken = set(
        ArtistProfile.all_objects.filter(slug__startswith=base).values_list("slug", flat=True)
    )
    candidate = base
    number = 1
    while candidate in taken or candidate in RESERVED_SLUGS:
        number += 1
        candidate = f"{base}-{number}"
    return candidate


@transaction.atomic
def create_artist_profile(*, owner, stage_name, bio="", genres=(), photo=None) -> ArtistProfile:
    """Cria o perfil e o vínculo de `owner` como responsável, numa única transação."""
    for _attempt in range(3):
        try:
            # Savepoint: se outro cadastro simultâneo levar o mesmo slug, só esta
            # tentativa é desfeita e geramos outro slug.
            with transaction.atomic():
                artist = ArtistProfile.objects.create(
                    stage_name=stage_name,
                    slug=unique_artist_slug(stage_name),
                    bio=bio,
                    photo=photo or "",
                )
            break
        except IntegrityError:
            continue
    else:
        raise ProfileError(_("Não foi possível gerar um endereço para este perfil. Tente de novo."))
    if genres:
        artist.genres.set(genres)
    ArtistMember.objects.create(artist_profile=artist, user=owner, role=ArtistMember.Role.OWNER)
    return artist


# O que o responsável liga e desliga na página pública, na ordem em que aparece.
PUBLIC_BLOCKS = ("show_photo", "show_bio", "show_genres", "show_discography", "show_links")
_SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def clean_artist_slug(slug: str, artist: ArtistProfile) -> str:
    """Endereço escolhido à mão, com as mesmas garantias do gerado (`unique_artist_slug`)."""
    slug = slug.strip().lower()
    if slug == artist.slug:
        return slug
    if not _SLUG.fullmatch(slug) or len(slug) > SLUG_MAX_LENGTH:
        raise ProfileError(
            _("Use só letras minúsculas sem acento, números e hífens entre eles (ex.: banda-azul).")
        )
    if slug in RESERVED_SLUGS:
        raise ProfileError(_("Este endereço é reservado. Escolha outro."))
    if ArtistProfile.all_objects.filter(slug=slug).exclude(pk=artist.pk).exists():
        raise ProfileError(_("Este endereço já está em uso."))
    return slug


def update_public_page(artist: ArtistProfile, *, by, is_public, slug, **blocks) -> ArtistProfile:
    """Publica ou despublica, escolhe os blocos (`PUBLIC_BLOCKS`) e troca o endereço."""
    _require_owner(artist, by)
    try:
        with transaction.atomic():
            # Relido com trava: a moderação pode ter acabado de ocultar o perfil.
            artist = ArtistProfile.objects.select_for_update().get(pk=artist.pk)
            if is_public and artist.moderated_hidden:
                raise ProfileError(
                    _("Este perfil foi ocultado pela moderação e não pode ser publicado.")
                )
            artist.slug = clean_artist_slug(slug, artist)
            artist.is_public = is_public
            for name in PUBLIC_BLOCKS:
                setattr(artist, name, blocks[name])
            artist.save(update_fields=["slug", "is_public", *PUBLIC_BLOCKS, "updated_at"])
    except IntegrityError as exc:
        # Outro perfil levou o mesmo endereço entre a conferência e a gravação.
        raise ProfileError(_("Este endereço já está em uso.")) from exc
    return artist


@transaction.atomic
def hide_artist(artist: ArtistProfile, *, note: str, by) -> None:
    """Moderação: tira do ar e impede publicar. O responsável lê o motivo."""
    note = note.strip()
    if not note:
        raise ProfileError(_("Informe o motivo."))
    artist.moderated_hidden, artist.is_public, artist.moderation_note = True, False, note
    artist.save(update_fields=["moderated_hidden", "is_public", "moderation_note", "updated_at"])
    events.artist_hidden(artist, by=by)


@transaction.atomic
def unhide_artist(artist: ArtistProfile, *, by) -> None:
    """Devolve a escolha ao responsável; o perfil não volta ao ar sozinho."""
    artist.moderated_hidden, artist.moderation_note = False, ""
    artist.save(update_fields=["moderated_hidden", "moderation_note", "updated_at"])
    events.artist_unhidden(artist, by=by)


def save_platform_links(target, links: dict) -> None:
    """
    Grava os links de um artista ou lançamento (plataforma → endereço). Vazio remove;
    plataforma ausente não muda. Quem chama confere a permissão.
    """
    field = "artist_profile" if isinstance(target, ArtistProfile) else "release"
    for platform, url in links.items():
        current = target.platform_links.filter(platform=platform).first()
        if not url:
            if current:
                current.delete()
            continue
        link = current or PlatformLink(platform=platform, **{field: target})
        link.url = url
        # O formulário já validou, mas um esquema perigoso não pode entrar por outro caminho.
        link.full_clean()
        link.save()


@transaction.atomic
def set_artist_links(artist: ArtistProfile, links: dict, *, by) -> None:
    _require_owner(artist, by)
    save_platform_links(artist, links)


def add_member(artist: ArtistProfile, *, email: str, by) -> ArtistMember:
    """
    Adiciona um usuário **já cadastrado** como membro (D-017: bandas têm vários membros).

    Não existe convite por e-mail para perfil artístico nesta versão: quem não tem conta
    precisa criar uma antes (a mensagem orienta).
    """
    _require_owner(artist, by)
    email = User.objects.normalize_email(email)
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is None:
        raise ProfileError(
            _(
                "Não há conta com o e-mail %(email)s. Peça para a pessoa criar uma conta "
                "no Compasso e tente de novo."
            )
            % {"email": email}
        )
    if artist.memberships.filter(user=user).exists():
        raise ProfileError(_("%(name)s já é membro deste perfil.") % {"name": user.get_full_name()})
    return ArtistMember.objects.create(artist_profile=artist, user=user)


def remove_member(artist: ArtistProfile, member: ArtistMember, *, by) -> None:
    _require_owner(artist, by)
    if member.artist_profile_id != artist.pk:
        raise ProfileError(_("Este membro não pertence a este perfil."))
    if member.is_owner:
        raise ProfileError(
            _("O responsável não pode ser removido. Transfira a responsabilidade antes.")
        )
    member.delete()


def leave_artist(artist: ArtistProfile, user) -> None:
    member = artist.memberships.filter(user=user).first()
    if member is None:
        raise ProfileError(_("Você não é membro deste perfil."))
    if member.is_owner:
        raise ProfileError(
            _("O responsável não pode sair do perfil. Transfira a responsabilidade antes.")
        )
    member.delete()


@transaction.atomic
def transfer_ownership(artist: ArtistProfile, new_owner, *, by) -> None:
    """
    Passa a responsabilidade a outro membro; o antigo responsável vira membro.

    As linhas são travadas (`select_for_update`) e o antigo responsável é rebaixado
    **antes** de promover o novo: a restrição do banco não aceita dois owners nem por
    um instante. Ao final existe exatamente um owner.
    """
    memberships = list(artist.memberships.select_for_update().order_by("pk"))
    current = next((m for m in memberships if m.is_owner), None)
    if current is None or current.user_id != by.pk:
        raise PermissionDenied
    target = next((m for m in memberships if m.user_id == new_owner.pk), None)
    if target is None:
        raise ProfileError(_("A nova pessoa responsável precisa ser membro do perfil."))
    if target.pk == current.pk:
        raise ProfileError(_("Você já é a pessoa responsável por este perfil."))
    current.role = ArtistMember.Role.MEMBER
    current.save(update_fields=["role", "updated_at"])
    target.role = ArtistMember.Role.OWNER
    target.save(update_fields=["role", "updated_at"])


def trash_artist(artist: ArtistProfile, *, by) -> None:
    _require_owner(artist, by)
    artist.soft_delete()


def _require_owner(artist: ArtistProfile, user) -> None:
    if not artist.memberships.filter(user=user, role=ArtistMember.Role.OWNER).exists():
        raise PermissionDenied


# --- Vínculo com empresário ------------------------------------------------------------

FLAG_FIELDS = ("can_view_compositions", "can_view_metrics", "can_view_finance")


def invite_manager(artist: ArtistProfile, *, email: str, by, **flags) -> ManagerLink:
    _require_owner(artist, by)
    email = User.objects.normalize_email(email)
    manager = User.objects.filter(email__iexact=email, is_active=True).first()
    if manager is None:
        raise ProfileError(
            _(
                "Não há conta com o e-mail %(email)s. Peça para a pessoa criar uma conta "
                "no Compasso e tente de novo."
            )
            % {"email": email}
        )
    if manager.pk == by.pk:
        raise ProfileError(_("Você não pode se convidar como empresário(a)."))
    if artist.manager_links.filter(
        manager=manager, status__in=[ManagerLink.Status.PENDING, ManagerLink.Status.ACTIVE]
    ).exists():
        raise ProfileError(
            _("Já existe um vínculo pendente ou ativo com %(name)s.")
            % {"name": manager.get_full_name()}
        )
    link = ManagerLink.objects.create(
        artist_profile=artist,
        manager=manager,
        invited_by=by,
        **{name: bool(flags.get(name)) for name in FLAG_FIELDS},
    )
    events.manager_invited(link, by=by)
    return link


def _transition(link: ManagerLink, allowed_from, new_status, **fields) -> ManagerLink:
    """Aplica uma transição de estado com trava de linha (evita respostas duplicadas)."""
    with transaction.atomic():
        locked = ManagerLink.objects.select_for_update().get(pk=link.pk)
        if locked.status not in allowed_from:
            raise ProfileError(
                _("Este vínculo está %(status)s e não pode mais ser alterado assim.")
                % {"status": locked.get_status_display().lower()}
            )
        locked.status = new_status
        for name, value in fields.items():
            setattr(locked, name, value)
        locked.save()
    return locked


def accept_link(link: ManagerLink, *, by) -> ManagerLink:
    if link.manager_id != by.pk:
        raise PermissionDenied
    link = _transition(
        link, [ManagerLink.Status.PENDING], ManagerLink.Status.ACTIVE, responded_at=timezone.now()
    )
    events.manager_answered(link, by=by)
    return link


def decline_link(link: ManagerLink, *, by) -> ManagerLink:
    if link.manager_id != by.pk:
        raise PermissionDenied
    link = _transition(
        link,
        [ManagerLink.Status.PENDING],
        ManagerLink.Status.DECLINED,
        responded_at=timezone.now(),
    )
    events.manager_answered(link, by=by)
    return link


def revoke_link(link: ManagerLink, *, by) -> ManagerLink:
    """O artista encerra o vínculo a qualquer momento (pendente = cancela o convite)."""
    _require_owner(link.artist_profile, by)
    return _transition(
        link,
        [ManagerLink.Status.PENDING, ManagerLink.Status.ACTIVE],
        ManagerLink.Status.REVOKED,
        revoked_at=timezone.now(),
        revoked_by=by,
    )


def update_link_flags(link: ManagerLink, *, by, **flags) -> ManagerLink:
    """Só o responsável pelo perfil artístico altera o que o empresário pode ver."""
    _require_owner(link.artist_profile, by)
    if not link.is_open:
        raise ProfileError(_("Só é possível alterar vínculos pendentes ou ativos."))
    for name in FLAG_FIELDS:
        setattr(link, name, bool(flags.get(name)))
    link.save(update_fields=[*FLAG_FIELDS, "updated_at"])
    return link


def share_personal_expenses(link: ManagerLink, *, by, allowed: bool) -> None:
    """
    Cada membro decide se este empresário vê as despesas pessoais dele (DA-156).

    Ninguém decide por outro, nem o responsável pelo artista. Desautorizar é sempre aceito.
    """
    member = ArtistMember.objects.filter(artist_profile=link.artist_profile_id, user=by).first()
    if member is None:
        raise PermissionDenied
    if not allowed:
        link.expense_members.remove(member)
        return
    if link.status != ManagerLink.Status.ACTIVE or not link.can_view_finance:
        raise ProfileError(_("Este vínculo não dá acesso ao financeiro."))
    link.expense_members.add(member)


# --- Participantes ---------------------------------------------------------------------


def create_participant(*, by, name: str, email: str = "") -> Participant:
    email = User.objects.normalize_email(email) if email else ""
    return Participant.objects.create(name=name.strip(), email=email, created_by=by)


def update_participant(participant: Participant, *, name: str, email: str = "") -> Participant:
    """
    Atualiza nome e e-mail. Se o e-mail deixar de ser o da conta vinculada, o vínculo é
    desfeito: a regra é que só se vincula a uma conta com o **mesmo** e-mail.
    """
    participant.name = name.strip()
    participant.email = User.objects.normalize_email(email) if email else ""
    if participant.user_id and participant.user.email != participant.email:
        participant.user = None
    participant.save()
    return participant


def suggested_user(participant: Participant):
    """Conta com o mesmo e-mail do participante, ainda não vinculada (ou `None`)."""
    if participant.user_id or not participant.email:
        return None
    return User.objects.filter(email__iexact=participant.email, is_active=True).first()


def link_participant(participant: Participant, *, by) -> Participant:
    """Vincula à conta de mesmo e-mail; precisa da confirmação de quem criou o participante."""
    if participant.created_by_id != by.pk:
        raise PermissionDenied
    user = suggested_user(participant)
    if user is None:
        raise ProfileError(_("Não há conta com o mesmo e-mail deste participante."))
    participant.user = user
    participant.save(update_fields=["user", "updated_at"])
    return participant


def unlink_participant(participant: Participant, *, by) -> Participant:
    if participant.created_by_id != by.pk:
        raise PermissionDenied
    participant.user = None
    participant.save(update_fields=["user", "updated_at"])
    return participant


def delete_unused_participants(created_by) -> int:
    """
    Apaga os participantes criados por `created_by` (contas) que nenhum registro cita.

    Quem excluiu a conta não volta para limpar a própria lista de contatos, que tem nomes e
    e-mails de outras pessoas. Os que assinam um crédito ou recebem direitos ficam.
    """
    unused = Participant.objects.filter(
        created_by__in=created_by,
        credits__isnull=True,
        rights_shares__isnull=True,
        distributions__isnull=True,
        expenses__isnull=True,
    )
    return unused.delete()[0]
