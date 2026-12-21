"""
Regras de negócio que gravam composições, letra, créditos e tags.

`by` é quem faz a ação: ela vai para o registro de atividades (`log_activity`).

As views validam a entrada, conferem a permissão e chamam estas funções. Recusas
previsíveis viram `CompositionError`, com a mensagem pronta para a interface.

Toda alteração na letra ou nos créditos também atualiza `Composition.updated_at`: para
quem usa a lista ordenada por "atualizada em", mexer na letra **é** mexer na música.
"""

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Max
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext as _

from apps.profiles.models import ArtistProfile, Genre, Participant
from apps.projects.models import ActivityLog, Membership
from apps.projects.permissions import Action, Role, require
from apps.projects.services import log_activity
from apps.workflow.services import start_stage_history

from .models import (
    Attachment,
    AttachmentVersion,
    Composition,
    CompositionVersion,
    Credit,
    LyricSection,
    Tag,
)
from .snapshots import PLAIN_FIELDS, TEXT_FIELDS, build_snapshot, same_content
from .uploads import validate_upload
from .validators import normalize_isrc

logger = logging.getLogger(__name__)

Verb = ActivityLog.Verb

NOTE_MIN_LENGTH = 3


class CompositionError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


def _touch(composition: Composition) -> None:
    now = timezone.now()
    Composition.objects.filter(pk=composition.pk).update(updated_at=now)
    composition.updated_at = now


def _lock(composition: Composition) -> Composition:
    """
    Trava a linha da composição até o fim da transação e a devolve relida.

    Usada por tudo que calcula "o próximo número" (posições da letra, versões): sem a
    trava, dois pedidos simultâneos leriam o mesmo último número e gravariam repetido.
    """
    return Composition.objects.select_for_update().get(pk=composition.pk)


# --- Composição ------------------------------------------------------------------------


def _apply(composition: Composition, fields: dict) -> None:
    if "isrc" in fields:
        fields["isrc"] = normalize_isrc(fields["isrc"])
    for name, value in fields.items():
        setattr(composition, name, value)
    # O serviço também valida (não só o formulário): outras origens, como a restauração
    # de versões e os dados de demonstração, passam por aqui sem formulário.
    composition.full_clean()
    composition.save()


@transaction.atomic
def create_composition(*, by, tags: Iterable[str] = (), artist_profiles=(), **fields):
    composition = Composition(created_by=by)
    _apply(composition, fields)
    set_tags(composition, tags)
    composition.artist_profiles.set(artist_profiles)
    Membership.objects.create(composition=composition, user=by, role=Role.OWNER)
    start_stage_history(composition, by=by)
    log_activity(by, Verb.CREATED, _("criou a composição"), composition=composition)
    return composition


def _update(composition, *, tags=None, artist_profiles=None, **fields) -> list[str]:
    """Atualiza só o que foi passado e devolve os nomes, para a tela, do que mudou."""
    # Relida do banco: o formulário já pôs os valores novos na instância recebida.
    before = Composition.objects.get(pk=composition.pk)
    _apply(composition, fields)
    changed = [
        str(Composition._meta.get_field(name).verbose_name)
        for name in fields
        if getattr(before, name) != getattr(composition, name)
    ]
    if tags is not None:
        old = set(composition.tags.all())
        if old != set(set_tags(composition, tags)):
            changed.append(_("tags"))
    if artist_profiles is not None:
        old = set(composition.artist_profiles.all())
        composition.artist_profiles.set(artist_profiles)
        if old != set(artist_profiles):
            changed.append(_("artistas"))
    return changed


@transaction.atomic
def update_composition(composition, *, by, tags=None, artist_profiles=None, **fields):
    """Atualiza só o que foi passado; `None` em tags/artistas mantém os atuais."""
    changed = _update(composition, tags=tags, artist_profiles=artist_profiles, **fields)
    if changed:
        log_activity(
            by,
            Verb.UPDATED,
            _("alterou: %(fields)s") % {"fields": ", ".join(changed)},
            composition=composition,
        )
    return composition


@transaction.atomic
def trash_composition(composition: Composition, *, by) -> None:
    require(by, Action.TRASH, composition)
    # Letra, créditos e tags continuam ligados à composição: restaurar traz tudo de volta.
    composition.soft_delete()
    log_activity(by, Verb.DELETED, _("enviou a composição para a lixeira"), composition=composition)


@transaction.atomic
def restore_composition(composition: Composition, *, by) -> None:
    require(by, Action.RESTORE, composition)
    composition.restore()
    log_activity(by, Verb.RESTORED, _("restaurou a composição"), composition=composition)


# --- Tags ------------------------------------------------------------------------------


def normalize_tags(names: Iterable[str]) -> list[str]:
    """
    Minúsculas, sem "#" inicial nem espaços sobrando, sem repetidas, na ordem digitada.

    ["#Rock", " rock ", "", "Voz  e Violão"] → ["rock", "voz e violão"]
    """
    cleaned = (" ".join(name.split()).lstrip("#").strip().lower() for name in names)
    # dict.fromkeys remove repetidas mantendo a ordem (um set a perderia).
    return list(dict.fromkeys(name for name in cleaned if name))


def _unique_tag_slug(name: str) -> str:
    # "violão" e "violao" são tags diferentes com o mesmo slug: a segunda ganha sufixo.
    base = slugify(name)[:42] or "tag"
    taken = set(Tag.objects.filter(slug__startswith=base).values_list("slug", flat=True))
    candidate, number = base, 1
    while candidate in taken:
        number += 1
        candidate = f"{base}-{number}"
    return candidate


@transaction.atomic
def set_tags(composition: Composition, names: Iterable[str]) -> list[Tag]:
    """Deixa a composição exatamente com estas tags, criando as que ainda não existem."""
    names = normalize_tags(names)
    existing = {tag.name: tag for tag in Tag.objects.filter(name__in=names)}
    tags = [
        existing.get(name)
        or Tag.objects.get_or_create(name=name, defaults={"slug": _unique_tag_slug(name)})[0]
        for name in names
    ]
    composition.tags.set(tags)
    return tags


# --- Letra -----------------------------------------------------------------------------


def _log_lyrics(composition: Composition, by) -> None:
    # O editor salva uma seção por vez: sem `merge`, uma revisão encheria a lista.
    log_activity(by, Verb.LYRICS_UPDATED, _("alterou a letra"), composition=composition, merge=True)


@transaction.atomic
def set_lyrics(composition: Composition, sections: Iterable[dict], *, by) -> list[LyricSection]:
    """
    Substitui a letra inteira por `sections` (dicts com `kind`, `label` e `text`).

    A ordem recebida vira `position` 1, 2, 3... Usada quando a letra vem pronta (dados de
    demonstração); o editor altera uma seção por vez.
    """
    created = _replace_lyrics(composition, sections)
    _log_lyrics(composition, by)
    return created


def _replace_lyrics(composition, sections) -> list[LyricSection]:
    """Exige uma transação aberta por quem chama."""
    _lock(composition)
    composition.lyric_sections.all().delete()
    created = []
    for position, data in enumerate(sections, start=1):
        section = LyricSection(
            composition=composition,
            position=position,
            kind=data["kind"],
            label=data.get("label", ""),
            text=data.get("text", ""),
        )
        # A composição já existe e está travada: validar a FK custaria uma consulta por seção.
        section.full_clean(exclude=["composition"], validate_constraints=False)
        created.append(section)
    LyricSection.objects.bulk_create(created)
    _touch(composition)
    return created


@transaction.atomic
def add_section(composition, *, by, kind: str, label: str = "", text: str = "") -> LyricSection:
    """Acrescenta uma seção no fim da letra."""
    _lock(composition)
    last = composition.lyric_sections.aggregate(last=Max("position"))["last"] or 0
    section = composition.lyric_sections.create(
        kind=kind, label=label, text=text, position=last + 1
    )
    _touch(composition)
    _log_lyrics(composition, by)
    return section


@transaction.atomic
def update_section(section: LyricSection, *, by, kind: str, label: str, text: str) -> LyricSection:
    # Relida do banco, como em `_update`. Salvar sem mudar nada não vira atividade.
    before = LyricSection.objects.values_list("kind", "label", "text").get(pk=section.pk)
    section.kind, section.label, section.text = kind, label, text
    # Sem `position`: outra aba pode ter reordenado a letra enquanto o texto era editado.
    section.save(update_fields=["kind", "label", "text", "updated_at"])
    _touch(section.composition)
    if before != (kind, label, text):
        _log_lyrics(section.composition, by)
    return section


@transaction.atomic
def remove_section(section: LyricSection, *, by) -> None:
    composition = section.composition
    _lock(composition)
    # Relida depois da trava: a posição em memória pode estar velha.
    section.refresh_from_db(fields=["position"])
    position = section.position
    section.delete()
    # Fecha o buraco para `position` continuar contínuo.
    composition.lyric_sections.filter(position__gt=position).update(position=F("position") - 1)
    _touch(composition)
    _log_lyrics(composition, by)


@transaction.atomic
def duplicate_section(section: LyricSection, *, by) -> LyricSection:
    """Copia a seção logo abaixo da original (refrões repetidos); depois é só arrastar."""
    composition = section.composition
    _lock(composition)
    section.refresh_from_db(fields=["position"])
    composition.lyric_sections.filter(position__gt=section.position).update(
        position=F("position") + 1
    )
    copy = composition.lyric_sections.create(
        kind=section.kind,
        label=section.label,
        text=section.text,
        position=section.position + 1,
    )
    _touch(composition)
    _log_lyrics(composition, by)
    return copy


@transaction.atomic
def reorder_sections(composition: Composition, ordered_ids: list[int], *, by) -> None:
    """
    Aplica a ordem enviada pelo arrastar e soltar.

    A lista precisa conter **exatamente** as seções da composição, uma vez cada. Id
    faltando, repetido ou de outra composição recusa tudo, sem alterar nada: aplicar uma
    ordem parcial deixaria a letra num estado que ninguém pediu.
    """
    _lock(composition)
    sections = {section.pk: section for section in composition.lyric_sections.all()}
    if len(ordered_ids) != len(sections) or set(ordered_ids) != set(sections):
        raise CompositionError(_("A letra mudou em outro lugar. Recarregue a página."))
    for position, pk in enumerate(ordered_ids, start=1):
        sections[pk].position = position
    LyricSection.objects.bulk_update(sections.values(), ["position"])
    _touch(composition)
    _log_lyrics(composition, by)


# --- Créditos --------------------------------------------------------------------------


def _log_credit(by, verb, template: str, credit: Credit) -> None:
    values = {"name": credit.participant.name, "role": credit.get_role_display()}
    log_activity(by, verb, template % values, composition=credit.composition)


@transaction.atomic
def add_credit(composition: Composition, *, participant, role: str, by) -> Credit:
    credit, created = Credit.objects.get_or_create(
        composition=composition, participant=participant, role=role
    )
    if not created:
        raise CompositionError(
            _("%(name)s já tem o crédito de %(role)s.")
            % {"name": participant.name, "role": credit.get_role_display()}
        )
    _touch(composition)
    _log_credit(by, Verb.CREDIT_ADDED, _("adicionou o crédito de %(name)s (%(role)s)"), credit)
    return credit


@transaction.atomic
def remove_credit(credit: Credit, *, by) -> None:
    composition = credit.composition
    _log_credit(by, Verb.CREDIT_REMOVED, _("removeu o crédito de %(name)s (%(role)s)"), credit)
    credit.delete()
    _touch(composition)


# --- Arquivos --------------------------------------------------------------------------


def _log_file(by, verb, template: str, attachment: Attachment, **values) -> None:
    log_activity(
        by,
        verb,
        template % {"title": attachment.title, **values},
        composition=attachment.composition,
        data={"attachment": attachment.pk},
    )


def _clean_original_name(name: str) -> str:
    """Só o nome, sem pastas nem caracteres de controle, preservando a extensão."""
    name = "".join(char for char in name.replace("\\", "/").split("/")[-1] if char.isprintable())
    path = Path(name)
    return f"{path.stem[: 255 - len(path.suffix)]}{path.suffix}"


def _create_version(attachment: Attachment, *, by, file, note: str) -> AttachmentVersion:
    # O tipo vem do conteúdo; o `Content-Type` informado pelo navegador é ignorado.
    info = validate_upload(file, attachment.category)
    return _store_version(
        attachment,
        by=by,
        file=file,
        extension=info.extension,
        original_name=_clean_original_name(file.name),
        mime=info.mime,
        note=note,
    )


def _store_version(
    attachment: Attachment, *, by, file, extension: str, original_name: str, mime: str, note: str
) -> AttachmentVersion:
    last = attachment.versions.aggregate(last=Max("number"))["last"] or 0
    version = AttachmentVersion(
        attachment=attachment,
        number=last + 1,
        original_name=original_name,
        size=file.size,
        mime=mime,
        note=note,
        uploaded_by=by,
    )
    version.file.save(f"arquivo{extension}", file, save=False)
    try:
        # Savepoint: se o banco recusar o registro, o arquivo recém-gravado não pode
        # ficar perdido no disco.
        with transaction.atomic():
            version.save()
    except Exception:
        version.file.storage.delete(version.file.name)
        raise
    _touch(attachment.composition)
    return version


@transaction.atomic
def upload_new_attachment(
    composition: Composition, *, by, category: str, title: str, file, note: str = ""
) -> Attachment:
    attachment = Attachment.objects.create(
        composition=composition, category=category, title=title, created_by=by
    )
    _create_version(attachment, by=by, file=file, note=note)
    _log_file(by, Verb.FILE_UPLOADED, _("enviou o arquivo “%(title)s”"), attachment)
    return attachment


@transaction.atomic
def upload_new_version(attachment: Attachment, *, by, file, note: str = "") -> AttachmentVersion:
    # Trava o anexo: dois envios simultâneos não podem calcular o mesmo número.
    Attachment.objects.select_for_update().get(pk=attachment.pk)
    version = _create_version(attachment, by=by, file=file, note=note)
    template = _("enviou a versão %(number)s do arquivo “%(title)s”")
    _log_file(by, Verb.FILE_UPDATED, template, attachment, number=version.number)
    return version


@transaction.atomic
def trash_attachment(attachment: Attachment, *, by) -> None:
    require(by, Action.MANAGE_FILES, attachment.composition)
    attachment.soft_delete()
    _touch(attachment.composition)
    _log_file(by, Verb.FILE_DELETED, _("excluiu o arquivo “%(title)s”"), attachment)


@transaction.atomic
def restore_attachment(attachment: Attachment, *, by) -> None:
    require(by, Action.RESTORE, attachment.composition)
    attachment.restore()
    _touch(attachment.composition)
    _log_file(by, Verb.FILE_RESTORED, _("restaurou o arquivo “%(title)s”"), attachment)


# --- Versões da composição -------------------------------------------------------------


def _save_version(composition, *, author, note: str) -> CompositionVersion | None:
    """
    Grava uma versão do estado atual, ou devolve `None` se ele é igual ao da última.

    Exige a composição já travada por `_lock`.
    """
    last = composition.versions.first()
    snapshot = build_snapshot(composition)
    if last and same_content(last.snapshot, snapshot):
        return None
    return CompositionVersion.objects.create(
        composition=composition,
        number=last.number + 1 if last else 1,
        note=note,
        author=author,
        snapshot=snapshot,
    )


@transaction.atomic
def create_version(composition: Composition, *, author, note: str) -> CompositionVersion:
    note = note.strip()
    if len(note) < NOTE_MIN_LENGTH:
        raise CompositionError(
            _("Escreva uma nota com pelo menos %(min)s caracteres.") % {"min": NOTE_MIN_LENGTH}
        )
    composition = _lock(composition)
    version = _save_version(composition, author=author, note=note)
    if version is None:
        raise CompositionError(
            _("Nada mudou desde a versão %(number)s.")
            % {"number": composition.versions.first().number}
        )
    log_activity(
        author,
        Verb.VERSION_CREATED,
        _("salvou a versão %(number)s") % {"number": version.number},
        composition=composition,
        data={"version": version.number},
    )
    return version


@dataclass
class RestoreResult:
    version: CompositionVersion
    # O que não pôde ser restaurado porque foi apagado definitivamente.
    warnings: list[str] = field(default_factory=list)


def restore_version(version: CompositionVersion, *, actor) -> RestoreResult:
    """
    Volta a composição ao estado de `version` sem perder nada do que existe hoje.

    Salva antes uma versão de segurança e, no fim, uma versão com o resultado. Tudo numa
    transação: se algo falhar, nada muda. Os arquivos copiados não fazem parte da
    transação do banco, então são apagados aqui em caso de falha.
    """
    copied_files = []
    try:
        with transaction.atomic():
            return _restore(version, actor, copied_files)
    except Exception as exc:
        for file in copied_files:
            file.storage.delete(file.name)
        if isinstance(exc, ValidationError):
            # Só aconteceria se as regras de um campo mudassem depois de salva a versão.
            raise CompositionError(" ".join(exc.messages)) from exc
        raise


def _restore(version: CompositionVersion, actor, copied_files: list) -> RestoreResult:
    composition = _lock(version.composition)
    _save_version(
        composition,
        author=actor,
        note=_("Antes de restaurar a versão %(number)s") % {"number": version.number},
    )
    snapshot, warnings = version.snapshot, []
    _restore_metadata(composition, snapshot, warnings)
    _restore_credits(composition, snapshot, warnings)
    _replace_lyrics(composition, snapshot["sections"])
    for item in snapshot["attachments"]:
        _restore_attachment_version(composition, item, actor, copied_files, warnings)

    result = _save_version(
        composition,
        author=actor,
        note=_("Restaurada a partir da versão %(number)s") % {"number": version.number},
    )
    if result is None and warnings:
        raise CompositionError(
            _("Nada a restaurar: o que falta não existe mais (%(items)s).")
            % {"items": ", ".join(warnings)}
        )
    if result is None:
        raise CompositionError(
            _("A composição já está igual à versão %(number)s.") % {"number": version.number}
        )
    # Um evento só: as funções internas usadas acima não registram letra, dados e arquivos
    # um a um, porque para quem lê foi uma única ação.
    log_activity(
        actor,
        Verb.VERSION_RESTORED,
        _("restaurou a versão %(old)s (resultado salvo como versão %(new)s)")
        % {"old": version.number, "new": result.number},
        composition=composition,
        data={"version": result.number, "restored_from": version.number},
    )
    return RestoreResult(version=result, warnings=warnings)


def _restore_metadata(composition, snapshot, warnings) -> None:
    metadata, labels = snapshot["metadata"], snapshot["labels"]
    # A etapa não volta: ela conta o andamento da produção, tem histórico próprio (fase 09)
    # e não faz parte do conteúdo da música (DA-045).
    names = [name for name in (*PLAIN_FIELDS, *TEXT_FIELDS) if name != "current_stage"]
    genre = Genre.objects.filter(pk=metadata["genre"]).first()
    if metadata["genre"] and genre is None:
        warnings.append(_("Gênero “%(name)s”") % {"name": labels["genre"]})
    wanted = metadata["artist_profile_ids"]
    artists = list(ArtistProfile.objects.filter(pk__in=wanted))
    found = {artist.pk for artist in artists}
    warnings += [
        _("Artista “%(name)s”") % {"name": labels["artists"][str(pk)]}
        for pk in wanted
        if pk not in found
    ]
    _update(
        composition,
        tags=metadata["tags"],
        artist_profiles=artists,
        genre=genre,
        composed_on=date.fromisoformat(metadata["composed_on"]),
        **{name: metadata[name] for name in names},
    )


def _restore_credits(composition, snapshot, warnings) -> None:
    wanted = {(item["participant_id"], item["role"]) for item in snapshot["credits"]}
    current = {(credit.participant_id, credit.role): credit for credit in composition.credits.all()}
    for key, credit in current.items():
        if key not in wanted:
            credit.delete()
    existing = set(
        Participant.objects.filter(pk__in={pk for pk, _role in wanted}).values_list("pk", flat=True)
    )
    for participant_id, role in sorted(wanted - set(current)):
        if participant_id in existing:
            composition.credits.create(participant_id=participant_id, role=role)
        else:
            name = snapshot["labels"]["participants"][str(participant_id)]
            warnings.append(_("Crédito de “%(name)s”") % {"name": name})


def _restore_attachment_version(composition, item, actor, copied_files, warnings) -> None:
    """
    Deixa o anexo com o conteúdo que tinha na versão restaurada.

    Um anexo na lixeira volta; se ele recebeu versões depois, o arquivo antigo é copiado
    como versão nova, porque as existentes são imutáveis. Anexos criados depois não são
    tocados (nem aparecem em `item`).
    """
    missing = _("Arquivo “%(title)s”") % {"title": item["title"]}
    attachment = Attachment.all_objects.filter(
        pk=item["attachment_id"], composition=composition
    ).first()
    if attachment is None:
        warnings.append(missing)
        return
    if attachment.is_deleted:
        attachment.restore()
    old = attachment.versions.get(number=item["version_number"])
    if attachment.versions.first().number == old.number:
        return
    try:
        with old.file.open("rb") as content:
            copy = _store_version(
                attachment,
                by=actor,
                file=content,
                extension=Path(old.file.name).suffix,
                original_name=old.original_name,
                mime=old.mime,
                note=_("Restaurada da versão %(number)s") % {"number": old.number},
            )
    except FileNotFoundError:
        # O registro existe, mas o arquivo sumiu do disco. Não impede de recuperar o resto.
        logger.error("Arquivo da versão de anexo %s não está no disco.", old.pk)
        warnings.append(missing)
        return
    copied_files.append(copy.file)
