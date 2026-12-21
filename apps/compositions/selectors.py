"""Consultas de leitura das composições: filtros da lista, busca e painel inicial."""

from django.contrib.postgres.lookups import Unaccent
from django.db.models import Exists, F, OuterRef, Q, QuerySet
from django.db.models.functions import Lower

from .models import Composition, LyricSection, Tag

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


def composition_list(user, *, q="", status="", stage="", genre=None, tag=None, sort="") -> QuerySet:
    """Composições visíveis ao usuário, filtradas e ordenadas, prontas para a lista."""
    qs = matching(Composition.objects.visible_to(user), q)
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
