"""
Regras que gravam lançamentos.

Todas conferem a permissão com a linha do lançamento travada: o status depende da data e
da tracklist, e as duas podem mudar ao mesmo tempo em outra aba.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from django.db import transaction
from django.http import Http404
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.compositions.models import Composition
from apps.core.images import delete_replaced_file
from apps.profiles.models import PlatformLink
from apps.profiles.permissions import get_membership_or_404
from apps.projects.permissions import Action, can, require
from apps.workflow.services import change_stage
from apps.workflow.stages import Stage

from .models import Release, ReleaseTrack
from .permissions import ReleaseAction
from .validators import normalize_upc, validate_upc

Status = Release.Status

# Um passo por vez, para frente ou para trás.
TRANSITIONS = {
    Status.PLANNED: {Status.SCHEDULED},
    Status.SCHEDULED: {Status.PLANNED, Status.RELEASED},
    Status.RELEASED: {Status.SCHEDULED},
}


class ReleaseError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


def _lock(release: Release, action: ReleaseAction, user) -> Release:
    """Trava e relê o lançamento, mesmo na lixeira, e confere a permissão."""
    locked = Release.all_objects.select_for_update().get(pk=release.pk)
    require(user, action, locked)
    return locked


def _clean_upc(value: str) -> str:
    upc = normalize_upc(value)
    if upc:
        validate_upc(upc)
    return upc


def _check_requirements(status: str, release_date, *, has_tracks: bool) -> None:
    """
    O que cada status exige. Vale ao mudar de status **e** ao editar depois: um lançamento
    agendado não pode perder a data nem ficar sem faixas.
    """
    if status == Status.PLANNED:
        return
    if release_date is None:
        raise ReleaseError(_("Informe a data de lançamento antes de agendar."))
    if not has_tracks:
        raise ReleaseError(_("Um lançamento agendado ou lançado precisa de ao menos uma faixa."))
    if status == Status.RELEASED and release_date > timezone.localdate():
        raise ReleaseError(_("Data de lançamento no futuro: não dá para marcar como lançado."))


# --- Dados -----------------------------------------------------------------------------


@transaction.atomic
def create_release(
    *,
    by,
    artist_profile,
    title: str,
    kind: str = Release.Kind.SINGLE,
    release_date=None,
    upc: str = "",
    distributor: str = "",
    notes: str = "",
    featured_artists: Iterable = (),
    cover=None,
) -> Release:
    get_membership_or_404(by, artist_profile.pk)
    release = Release.objects.create(
        artist_profile=artist_profile,
        title=title,
        kind=kind,
        release_date=release_date,
        upc=_clean_upc(upc),
        distributor=distributor,
        notes=notes,
        cover=cover or "",
    )
    release.featured_artists.set(featured_artists)
    return release


@transaction.atomic
def update_release(
    release: Release,
    *,
    by,
    title: str,
    kind: str,
    release_date=None,
    upc: str = "",
    distributor: str = "",
    notes: str = "",
    featured_artists: Iterable = (),
    cover=None,
) -> Release:
    """
    `cover`: arquivo novo troca a capa, `False` a remove e `None` mantém a atual.

    O perfil artístico não muda depois de criado: um membro comum poderia mover o
    lançamento para um perfil próprio e virar responsável por ele (DA-068).
    """
    release = _lock(release, ReleaseAction.EDIT, by)
    _check_requirements(release.status, release_date, has_tracks=release.tracks.exists())
    old_cover = release.cover.name
    release.title, release.kind, release.release_date = title, kind, release_date
    release.upc, release.distributor, release.notes = _clean_upc(upc), distributor, notes
    if cover is not None:
        release.cover = cover or ""
    release.save()
    release.featured_artists.set(featured_artists)
    # Depois do commit: se a gravação falhar, o lançamento ainda precisa da capa antiga.
    transaction.on_commit(lambda: delete_replaced_file(old_cover, release.cover))
    return release


@transaction.atomic
def trash_release(release: Release, *, by) -> None:
    _lock(release, ReleaseAction.DELETE, by).soft_delete()


@transaction.atomic
def restore_release(release: Release, *, by) -> None:
    _lock(release, ReleaseAction.DELETE, by).restore()


# --- Tracklist -------------------------------------------------------------------------


def _track_ids(release: Release) -> list[int]:
    return list(release.tracks.values_list("composition_id", flat=True))


def _write_tracklist(release: Release, composition_ids: list[int], user) -> None:
    """Grava a lista inteira, com posições de 1 em diante. Exige o lançamento travado."""
    if len(set(composition_ids)) != len(composition_ids):
        raise ReleaseError(_("Esta composição já está na tracklist."))
    tracks = {track.composition_id: track for track in release.tracks.all()}
    added = set(composition_ids) - set(tracks)
    # Só as faixas novas exigem ver a composição: quem perdeu o acesso a uma antiga ainda
    # precisa conseguir reordenar o disco.
    if Composition.objects.visible_to(user).filter(pk__in=added).count() != len(added):
        raise Http404
    _check_requirements(release.status, release.release_date, has_tracks=bool(composition_ids))

    release.tracks.exclude(composition_id__in=composition_ids).delete()
    for position, pk in enumerate(composition_ids, start=1):
        track = tracks.get(pk) or ReleaseTrack(release=release, composition_id=pk)
        if track.position != position:
            track.position = position
            track.save()


@transaction.atomic
def set_tracklist(release: Release, compositions: Iterable[Composition], *, by) -> None:
    """Define as faixas e a ordem delas."""
    release = _lock(release, ReleaseAction.EDIT, by)
    _write_tracklist(release, [composition.pk for composition in compositions], by)


@transaction.atomic
def add_track(release: Release, composition_id: int, *, by) -> None:
    release = _lock(release, ReleaseAction.EDIT, by)
    _write_tracklist(release, [*_track_ids(release), composition_id], by)


@transaction.atomic
def remove_track(release: Release, composition_id: int, *, by) -> None:
    release = _lock(release, ReleaseAction.EDIT, by)
    current = _track_ids(release)
    if composition_id not in current:
        raise Http404
    _write_tracklist(release, [pk for pk in current if pk != composition_id], by)


@transaction.atomic
def reorder_tracks(release: Release, composition_ids: list[int], *, by) -> None:
    """Só muda a ordem: uma tela desatualizada não pode incluir nem tirar faixas."""
    release = _lock(release, ReleaseAction.EDIT, by)
    if sorted(composition_ids) != sorted(_track_ids(release)):
        raise ReleaseError(_("A tracklist mudou em outra tela. Confira a lista atual."))
    _write_tracklist(release, composition_ids, by)


# --- Links -----------------------------------------------------------------------------


@transaction.atomic
def set_links(release: Release, links: dict, *, by) -> None:
    """`links`: plataforma → endereço. Vazio remove o link; plataforma ausente não muda."""
    release = _lock(release, ReleaseAction.EDIT, by)
    for platform, url in links.items():
        current = release.platform_links.filter(platform=platform).first()
        if not url:
            if current:
                current.delete()
            continue
        link = current or PlatformLink(release=release, platform=platform)
        link.url = url
        # O formulário já validou, mas um esquema perigoso não pode entrar por outro caminho.
        link.full_clean()
        link.save()


# --- Status ----------------------------------------------------------------------------


@dataclass
class StatusResult:
    """O que `set_status` fez com as etapas das músicas (só ao marcar como lançado)."""

    release: Release
    advanced: list[Composition] = field(default_factory=list)
    # Sem permissão de mudar a etapa (ou na lixeira): ficaram como estavam.
    skipped: list[Composition] = field(default_factory=list)


@transaction.atomic
def set_status(release: Release, status: str, *, by) -> StatusResult:
    release = _lock(release, ReleaseAction.EDIT, by)
    if status not in Status.values:
        raise ReleaseError(_("Status inválido."))
    if status not in TRANSITIONS[release.status]:
        raise ReleaseError(
            _("Não dá para passar de “%(old)s” para “%(new)s”.")
            % {"old": release.get_status_display(), "new": Status(status).label}
        )
    if release.status == Status.RELEASED:
        # As etapas das músicas não voltam: desfazer aqui poderia apagar mudanças feitas
        # depois, e a pessoa pode voltar cada uma pela própria composição (DA-070).
        require(by, ReleaseAction.REVERT, release)
    _check_requirements(status, release.release_date, has_tracks=release.tracks.exists())
    release.status = status
    release.save(update_fields=["status", "updated_at"])
    result = StatusResult(release)
    if status == Status.RELEASED:
        _advance_stages(result, by)
    return result


def _advance_stages(result: StatusResult, user) -> None:
    """Leva as músicas à etapa "Lançada" com as permissões de quem marcou (DA-069)."""
    release = result.release
    track_ids = _track_ids(release)
    # Travadas de uma vez e em ordem de id: dois lançamentos simultâneos com as mesmas
    # músicas em ordens diferentes ficariam esperando um pelo outro.
    compositions = Composition.all_objects.select_for_update().order_by("pk").in_bulk(track_ids)
    for pk in track_ids:
        composition = compositions[pk]
        if composition.current_stage == Stage.RELEASED:
            continue
        if not can(user, Action.CHANGE_STAGE, composition):
            result.skipped.append(composition)
            continue
        note = _("Lançada em %(title)s") % {"title": release.title}
        change_stage(composition, Stage.RELEASED, user, note=note)
        result.advanced.append(composition)
