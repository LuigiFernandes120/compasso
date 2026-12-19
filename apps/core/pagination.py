"""Paginação padrão das listas (20 itens, AGENTS.md §4)."""

from django.core.paginator import Page, Paginator

DEFAULT_PER_PAGE = 20


def paginate(request, queryset, per_page: int = DEFAULT_PER_PAGE, param: str = "page") -> Page:
    """
    Devolve a página pedida em `?page=N` como `page_obj` (usado por components/pagination.html).

    `Paginator.get_page` já trata valores inválidos: texto ou ausente → primeira página;
    número fora do intervalo (zero, negativo ou além do fim) → última página. Assim um
    link antigo nunca gera erro 404.
    O queryset deve vir ordenado, senão a ordem entre páginas não é garantida.
    """
    paginator = Paginator(queryset, per_page)
    return paginator.get_page(request.GET.get(param))
