"""
Regras de negócio que gravam composições, letra, créditos e tags.

As views validam a entrada, conferem a permissão e chamam estas funções. Recusas
previsíveis viram `CompositionError`, com a mensagem pronta para a interface.

Toda alteração na letra ou nos créditos também atualiza `Composition.updated_at`: para
quem usa a lista ordenada por "atualizada em", mexer na letra **é** mexer na música.
"""

from collections.abc import Iterable
from pathlib import Path

from django.db import transaction
from django.db.models import F, Max
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext as _

from apps.projects.permissions import Action, require

from .models import Attachment, AttachmentVersion, Composition, Credit, LyricSection, Tag
from .uploads import validate_upload
from .validators import normalize_isrc


class CompositionError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


def _touch(composition: Composition) -> None:
    now = timezone.now()
    Composition.objects.filter(pk=composition.pk).update(updated_at=now)
    composition.updated_at = now


def _lock(composition: Composition) -> None:
    """
    Trava a linha da composição até o fim da transação.

    Usada por tudo que calcula posições da letra: sem a trava, dois pedidos simultâneos
    leriam o mesmo "último número" e gravariam duas seções na mesma posição.
    """
    Composition.objects.select_for_update().get(pk=composition.pk)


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
    return composition


@transaction.atomic
def update_composition(composition, *, tags=None, artist_profiles=None, **fields):
    """Atualiza só o que foi passado; `None` em tags/artistas mantém os atuais."""
    _apply(composition, fields)
    if tags is not None:
        set_tags(composition, tags)
    if artist_profiles is not None:
        composition.artist_profiles.set(artist_profiles)
    return composition


@transaction.atomic
def trash_composition(composition: Composition, *, by) -> None:
    require(by, Action.TRASH, composition)
    # Letra, créditos e tags continuam ligados à composição: restaurar traz tudo de volta.
    composition.soft_delete()


@transaction.atomic
def restore_composition(composition: Composition, *, by) -> None:
    require(by, Action.RESTORE, composition)
    composition.restore()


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


@transaction.atomic
def set_lyrics(composition: Composition, sections: Iterable[dict]) -> list[LyricSection]:
    """
    Substitui a letra inteira por `sections` (dicts com `kind`, `label` e `text`).

    A ordem recebida vira `position` 1, 2, 3... Usada quando a letra vem pronta (dados de
    demonstração, restauração de versões); o editor altera uma seção por vez.
    """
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
def add_section(composition, *, kind: str, label: str = "", text: str = "") -> LyricSection:
    """Acrescenta uma seção no fim da letra."""
    _lock(composition)
    last = composition.lyric_sections.aggregate(last=Max("position"))["last"] or 0
    section = composition.lyric_sections.create(
        kind=kind, label=label, text=text, position=last + 1
    )
    _touch(composition)
    return section


@transaction.atomic
def update_section(section: LyricSection, *, kind: str, label: str, text: str) -> LyricSection:
    section.kind, section.label, section.text = kind, label, text
    # Sem `position`: outra aba pode ter reordenado a letra enquanto o texto era editado.
    section.save(update_fields=["kind", "label", "text", "updated_at"])
    _touch(section.composition)
    return section


@transaction.atomic
def remove_section(section: LyricSection) -> None:
    composition = section.composition
    _lock(composition)
    # Relida depois da trava: a posição em memória pode estar velha.
    section.refresh_from_db(fields=["position"])
    position = section.position
    section.delete()
    # Fecha o buraco para `position` continuar contínuo.
    composition.lyric_sections.filter(position__gt=position).update(position=F("position") - 1)
    _touch(composition)


@transaction.atomic
def duplicate_section(section: LyricSection) -> LyricSection:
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
    return copy


@transaction.atomic
def reorder_sections(composition: Composition, ordered_ids: list[int]) -> None:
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


# --- Créditos --------------------------------------------------------------------------


@transaction.atomic
def add_credit(composition: Composition, *, participant, role: str) -> Credit:
    credit, created = Credit.objects.get_or_create(
        composition=composition, participant=participant, role=role
    )
    if not created:
        raise CompositionError(
            _("%(name)s já tem o crédito de %(role)s.")
            % {"name": participant.name, "role": credit.get_role_display()}
        )
    _touch(composition)
    return credit


@transaction.atomic
def remove_credit(credit: Credit) -> None:
    composition = credit.composition
    credit.delete()
    _touch(composition)


# --- Arquivos --------------------------------------------------------------------------


def _clean_original_name(name: str) -> str:
    """Só o nome, sem pastas nem caracteres de controle, preservando a extensão."""
    name = "".join(char for char in name.replace("\\", "/").split("/")[-1] if char.isprintable())
    path = Path(name)
    return f"{path.stem[: 255 - len(path.suffix)]}{path.suffix}"


def _create_version(attachment: Attachment, *, by, file, note: str) -> AttachmentVersion:
    # O tipo vem do conteúdo; o `Content-Type` informado pelo navegador é ignorado.
    info = validate_upload(file, attachment.category)
    last = attachment.versions.aggregate(last=Max("number"))["last"] or 0
    version = AttachmentVersion(
        attachment=attachment,
        number=last + 1,
        original_name=_clean_original_name(file.name),
        size=file.size,
        mime=info.mime,
        note=note,
        uploaded_by=by,
    )
    version.file.save(f"arquivo{info.extension}", file, save=False)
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
    return attachment


@transaction.atomic
def upload_new_version(attachment: Attachment, *, by, file, note: str = "") -> AttachmentVersion:
    # Trava o anexo: dois envios simultâneos não podem calcular o mesmo número.
    Attachment.objects.select_for_update().get(pk=attachment.pk)
    return _create_version(attachment, by=by, file=file, note=note)


@transaction.atomic
def trash_attachment(attachment: Attachment, *, by) -> None:
    require(by, Action.MANAGE_FILES, attachment.composition)
    attachment.soft_delete()
    _touch(attachment.composition)


@transaction.atomic
def restore_attachment(attachment: Attachment, *, by) -> None:
    require(by, Action.RESTORE, attachment.composition)
    attachment.restore()
    _touch(attachment.composition)
