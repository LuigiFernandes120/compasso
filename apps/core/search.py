"""
Busca textual sem acentos e registro da busca global (`/busca/`).

Cada app registra um **provedor** por tipo de resultado (no `ready()` do `AppConfig`). O
core não conhece os modelos dos outros apps; quem decide o que a pessoa pode ver é o
próprio provedor, que recebe o usuário.
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.db.models import QuerySet

MIN_TERM_LENGTH = 2
GROUP_LIMIT = 10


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


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    subtitle: str = ""


@dataclass(frozen=True)
class SearchProvider:
    label: str
    # (usuário, termo, limite) → resultados que o usuário pode ver.
    fn: Callable[[object, str, int], list[SearchResult]]
    icon: str
    order: int
    # termo → URL da lista completa ("ver todos"), quando o app tiver uma lista com busca.
    more_url: Callable[[str], str] | None


_providers: dict[str, SearchProvider] = {}


def register_provider(label, fn, *, icon="search", order=100, more_url=None) -> None:
    """
    Acrescenta um grupo à busca global. Grupos aparecem por `order`, e não pela ordem de
    `INSTALLED_APPS`, que existe por outros motivos.
    """
    key = str(label)
    if key in _providers:
        raise ValueError(f"Já existe um provedor de busca chamado {key!r}.")
    _providers[key] = SearchProvider(key, fn, icon, order, more_url)


def unregister_provider(label) -> None:
    _providers.pop(str(label), None)


def global_search(user, term: str | None, limit: int = GROUP_LIMIT) -> list[dict]:
    """
    Resultados agrupados por tipo; grupos vazios ficam de fora.

    Termos com menos de 2 caracteres não buscam nada: uma letra só casaria com quase tudo.
    """
    term = (term or "").strip()
    if len(term) < MIN_TERM_LENGTH:
        return []
    groups = []
    for provider in sorted(_providers.values(), key=lambda item: item.order):
        # Pede um a mais que o limite só para saber se existem outros, sem um COUNT.
        results = provider.fn(user, term, limit + 1)
        if not results:
            continue
        has_more = len(results) > limit
        groups.append(
            {
                "label": provider.label,
                "icon": provider.icon,
                "results": results[:limit],
                "has_more": has_more,
                "more_url": provider.more_url(term) if has_more and provider.more_url else None,
            }
        )
    return groups
