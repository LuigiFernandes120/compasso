"""Variáveis disponíveis em todos os templates (registradas em settings.TEMPLATES)."""

from django.conf import settings
from django.shortcuts import resolve_url

from .navigation import build_menu, reverse_or_none


def navigation(request):
    """
    Menu lateral, alvo da busca do topo e links de entrar/sair.

    - Visitantes não veem o menu: todas as telas dele exigem login.
    - A busca global só fica ativa quando a rota `core:search` existir (fase 04).
    - Entrar/sair usam as telas do Admin até a fase 02 criar as próprias (DA-004);
      quando `accounts:logout` existir, passa a ser usada sem mudar os templates.
    """
    context = {
        "login_url": resolve_url(settings.LOGIN_URL),
        "signup_url": reverse_or_none("accounts:signup"),
    }
    if not request.user.is_authenticated:
        return {**context, "nav_sections": [], "search_url": None, "logout_url": None}
    return {
        **context,
        "nav_sections": build_menu(request.path),
        "search_url": reverse_or_none("core:search"),
        "logout_url": reverse_or_none("accounts:logout") or reverse_or_none("admin:logout"),
    }
