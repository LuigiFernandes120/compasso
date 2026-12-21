"""
Registro das abas da tela de detalhe da composição.

Cada fase registra a sua (arquivos, versões, tarefas...) no `ready()` do próprio app, sem
mexer no template do detalhe. Uma aba que ninguém registrou simplesmente não aparece.
"""

from collections.abc import Callable
from dataclasses import dataclass

from apps.projects.permissions import Action, allowed_actions


@dataclass(frozen=True)
class CompositionTab:
    slug: str  # em pt-BR: aparece na URL (/composicoes/1/aba/letra/)
    label: str
    icon: str
    template: str
    # (request, composition) → contexto do template da aba.
    context: Callable[[object, object], dict]
    order: int
    # Ação exigida para ver a aba (ex.: a de direitos pedirá VIEW_RIGHTS).
    action: Action = Action.VIEW


_tabs: dict[str, CompositionTab] = {}


def register_tab(tab: CompositionTab) -> None:
    if tab.slug in _tabs:
        raise ValueError(f"A aba {tab.slug!r} já está registrada.")
    _tabs[tab.slug] = tab


def unregister_tab(slug: str) -> None:
    _tabs.pop(slug, None)


def tabs_for(user, composition) -> list[CompositionTab]:
    """Abas que o usuário pode abrir nesta composição, na ordem de exibição."""
    actions = allowed_actions(user, composition)
    allowed = (tab for tab in _tabs.values() if tab.action in actions)
    return sorted(allowed, key=lambda tab: tab.order)
