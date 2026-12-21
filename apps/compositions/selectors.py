"""Consultas de leitura das composições: filtros da lista, busca e painel inicial."""

from django.contrib.postgres.lookups import Unaccent
from django.db.models import Exists, F, OuterRef, Prefetch, Q, QuerySet, Sum
from django.db.models.functions import Lower

from apps.projects.models import Membership
from apps.projects.permissions import Role

from .models import Attachment, AttachmentVersion, Composition, LyricSection, Tag

# Valor de `?sort=` → ordenação. O `pk` no fim desempata: sem ele, itens iguais poderiam
# trocar de página entre uma consulta e outra. Músicas sem BPM ficam sempre no final.
_TITLE = Lower(Unaccent(F("title")))
SORT_OPTIONS = {
    "-updated": [F("updated_at").desc(), "-pk"],
    "-created": [F("created_at").desc(), "-pk"],
    "created": [F("created_at").asc(), "pk"],
    "title": [_TITLE.asc(), "pk"],
    "-title": [_TITLE.desc(), "-pk"],
    "bpm": [F("bpm").asc(nulls_last=True), "pk"],
    "-bpm": [F("bpm").desc(nulls_last=True), "-pk"],
}
DEFAULT_SORT = "-updated"


def matching(qs: QuerySet, term: str) -> QuerySet:
    """
    Composições cujo título, tag ou letra contém `term`, sem diferenciar acentos e caixa.

    Tags e letra entram como subconsultas `EXISTS`, e não como JOIN: um JOIN repetiria a
    composição a cada seção encontrada e exigiria `distinct()`, que atrapalha a ordenação.
    """
    term = term.strip()
    if not term:
        return qs
    in_tags = Tag.objects.filter(compositions=OuterRef("pk"), name__unaccent__icontains=term)
    in_lyrics = LyricSection.objects.filter(
        composition=OuterRef("pk"), text__unaccent__icontains=term
    )
    return qs.filter(Q(title__unaccent__icontains=term) | Exists(in_tags) | Exists(in_lyrics))


def composition_list(
    user, *, q="", status="", stage="", genre=None, tag=None, shared=False, sort=""
) -> QuerySet:
    """Composições visíveis ao usuário, filtradas e ordenadas, prontas para a lista."""
    qs = matching(Composition.objects.visible_to(user), q)
    if shared:
        # "Compartilhadas comigo" = vejo, mas a propriedade direta é de outra pessoa.
        owned = Membership.objects.filter(user=user, role=Role.OWNER, composition=OuterRef("pk"))
        qs = qs.filter(~Exists(owned))
    if status:
        qs = qs.filter(status=status)
    if stage:
        qs = qs.filter(current_stage=stage)
    if genre:
        qs = qs.filter(genre=genre)
    if tag:
        qs = qs.filter(tags=tag)
    ordering = SORT_OPTIONS.get(sort, SORT_OPTIONS[DEFAULT_SORT])
    return qs.select_related("genre").prefetch_related("tags").order_by(*ordering)


def tags_for(user) -> QuerySet:
    """
    Tags das composições que o usuário vê, para filtros e sugestões.

    A tabela de tags é comum a todos, mas sugerir a lista inteira mostraria a uma pessoa
    palavras escritas por outras (DA-034).
    """
    return Tag.objects.filter(
        Exists(Composition.objects.visible_to(user).filter(tags=OuterRef("pk")))
    )


def in_progress(user, limit: int = 5) -> QuerySet:
    """Cartão "Músicas em andamento" do painel (D-034)."""
    return (
        Composition.objects.visible_to(user)
        .filter(status=Composition.Status.IN_PROGRESS)
        .order_by("-updated_at", "-pk")[:limit]
    )


def attachments_by_category(composition) -> list[tuple[str, list[Attachment]]]:
    """Anexos vivos agrupados por categoria, na ordem em que as categorias são declaradas."""
    versions = AttachmentVersion.objects.select_related("uploaded_by__profile")
    groups: dict[str, list[Attachment]] = {}
    for attachment in composition.attachments.prefetch_related(
        Prefetch("versions", queryset=versions)
    ):
        groups.setdefault(attachment.category, []).append(attachment)
    return [
        (label, groups[value]) for value, label in Attachment.Category.choices if value in groups
    ]


def storage_used(composition) -> int:
    """
    Bytes ocupados por todas as versões, inclusive de anexos na lixeira: enquanto não são
    apagados de vez, eles continuam no disco.
    """
    versions = AttachmentVersion.objects.filter(attachment__composition=composition)
    return versions.aggregate(total=Sum("size"))["total"] or 0


def visible_versions(user) -> QuerySet:
    """Versões que o usuário pode abrir: anexo fora da lixeira e composição visível."""
    return AttachmentVersion.objects.filter(
        attachment__deleted_at__isnull=True,
        attachment__composition__in=Composition.objects.visible_to(user),
    ).select_related("attachment__composition")


def current_file_versions(composition, snapshot: dict) -> dict[tuple[int, int], AttachmentVersion]:
    """
    Arquivos citados num snapshot que ainda podem ser abertos, por (anexo, número).

    Um anexo que foi para a lixeira ou foi apagado fica de fora.
    """
    wanted = {(item["attachment_id"], item["version_number"]) for item in snapshot["attachments"]}
    versions = AttachmentVersion.objects.filter(
        attachment__in=composition.attachments.filter(pk__in={pk for pk, _number in wanted})
    )
    return {
        (version.attachment_id, version.number): version
        for version in versions
        if (version.attachment_id, version.number) in wanted
    }


# --- Alvos de comentário (registrados em CompositionsConfig.ready) ---------------------


def composition_comment_target(pk: int) -> tuple:
    composition = Composition.objects.get(pk=pk)
    return composition, composition


def attachment_comment_target(pk: int) -> tuple:
    """Fora da lixeira, tanto o arquivo quanto a composição dele."""
    attachment = Attachment.objects.select_related("composition").get(
        pk=pk, composition__deleted_at__isnull=True
    )
    return attachment, attachment.composition
