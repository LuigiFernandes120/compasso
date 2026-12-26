"""
Itens da barra lateral.

O menu é definido aqui, num só lugar, e montado pelo context processor
`apps.core.context_processors.navigation`. Um item cujo `url_name` ainda não existe
(a tela chega numa fase futura) **não aparece**: assim cada fase só precisa criar a
rota com o nome previsto abaixo para o item surgir no menu. Se uma fase escolher outro
nome de rota, basta ajustar o `url_name` aqui (DA-010).
"""

from dataclasses import dataclass

from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class NavItem:
    label: str
    icon: str  # nome do ícone do Bootstrap Icons, sem o prefixo "bi-"
    url_name: str
    section: str
    # Outros caminhos que também marcam o item como ativo.
    extra_paths: tuple[str, ...] = ()


SECTION_MAIN = _("Produção")
SECTION_BUSINESS = _("Negócios")
SECTION_TOOLS = _("Organização")

NAV_ITEMS: list[NavItem] = [
    NavItem(_("Início"), "house", "core:home", SECTION_MAIN),
    NavItem(_("Composições"), "music-note-list", "compositions:list", SECTION_MAIN),
    NavItem(_("Projetos"), "collection", "projects:list", SECTION_MAIN),
    NavItem(_("Tarefas"), "kanban", "workflow:task_list", SECTION_MAIN),
    NavItem(_("Lançamentos"), "vinyl", "releases:list", SECTION_MAIN),
    NavItem(_("Artistas"), "person-badge", "profiles:artist_list", SECTION_MAIN),
    NavItem(_("Painel"), "graph-up", "streaming:dashboard", SECTION_BUSINESS),
    NavItem(_("Importações"), "file-earmark-arrow-up", "streaming:import_list", SECTION_BUSINESS),
    NavItem(
        _("Direitos"), "file-earmark-text", "rights:overview", SECTION_BUSINESS, ("/recebimentos/",)
    ),
    NavItem(_("Financeiro"), "cash-coin", "finance:overview", SECTION_BUSINESS),
    NavItem(_("Participantes"), "people", "profiles:participant_list", SECTION_TOOLS),
    NavItem(_("Vínculos"), "link-45deg", "profiles:manager_links", SECTION_TOOLS),
    NavItem(_("Calendário"), "calendar3", "notifications:calendar", SECTION_TOOLS),
    NavItem(_("Lixeira"), "trash3", "core:trash", SECTION_TOOLS),
]


def reverse_or_none(url_name: str) -> str | None:
    """URL da rota ou `None` se ela ainda não existe (sem exceção)."""
    try:
        return reverse(url_name)
    except NoReverseMatch:
        return None


def is_active(url: str, path: str) -> bool:
    """
    Item ativo = a página atual é a do item ou está "dentro" dela.

    A raiz "/" só vale quando é exatamente a página atual; senão "Início" ficaria
    ativo em todas as telas, já que todo caminho começa com "/".
    """
    if url == "/":
        return path == "/"
    return path == url or path.startswith(url)


def build_menu(path: str, items: list[NavItem] | None = None) -> list[dict]:
    """
    Agrupa os itens existentes por seção, na ordem declarada.

    Devolve `[{"title": seção, "items": [{"label", "icon", "url", "active"}, ...]}, ...]`.
    Seções sem nenhum item visível são omitidas.
    """
    sections: dict[str, list[dict]] = {}
    for item in NAV_ITEMS if items is None else items:
        url = reverse_or_none(item.url_name)
        if url is None:
            continue
        sections.setdefault(str(item.section), []).append(
            {
                "label": item.label,
                "icon": item.icon,
                "url": url,
                "url_name": item.url_name,
                "active": any(is_active(start, path) for start in (url, *item.extra_paths)),
            }
        )
    return [{"title": title, "items": entries} for title, entries in sections.items()]
