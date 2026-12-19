"""Ajudantes de busca textual usados pelas listas e pela busca global (fase 04)."""

from django.db.models import QuerySet


def icontains_unaccent(qs: QuerySet, field: str, term: str | None) -> QuerySet:
    """
    Filtra `qs` pelos registros cujo `field` contém `term`, ignorando acentos e caixa.

    "coracao" encontra "Coração" e "CORAÇÃO". Usa o lookup `unaccent` do
    `django.contrib.postgres` (exige a extensão criada na migration 0001 do core).

    `field` aceita caminhos com relacionamento (`"project__name"`). Termo vazio ou só
    com espaços devolve o queryset sem filtro: uma caixa de busca vazia mostra tudo.
    """
    term = (term or "").strip()
    if not term:
        return qs
    return qs.filter(**{f"{field}__unaccent__icontains": term})
