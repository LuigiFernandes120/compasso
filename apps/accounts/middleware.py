"""Middleware do app de contas."""

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse

from apps.core.middleware import PUBLIC_PREFIXES


class OnboardingMiddleware:
    """
    Usuário logado que não concluiu o primeiro acesso vai para `/bem-vindo/`.

    Ficam liberados: o próprio assistente, as telas de conta em `/conta/` (sair, senha,
    configurações), convites recebidos, arquivos estáticos, o Admin, a verificação de saúde,
    as imagens, as páginas públicas, os termos e a política de privacidade.
    Requisições HTMX recebem `HX-Redirect`, para o navegador trocar a página inteira em
    vez de encaixar o assistente dentro de um fragmento.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # O caminho antes do usuário: consultar o usuário abre a sessão, e as páginas públicas
        # não podem depender dela (elas vão para caches compartilhados).
        if self._is_allowed(request.path):
            return self.get_response(request)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and not user.onboarding_completed:
            target = reverse("onboarding:start")
            if request.headers.get("HX-Request") == "true":
                response = HttpResponse(status=204)
                response["HX-Redirect"] = target
                return response
            return redirect(target)
        return self.get_response(request)

    @staticmethod
    def _is_allowed(path):
        static_url = "/" + settings.STATIC_URL.lstrip("/")
        allowed_prefixes = (
            reverse("onboarding:start"),
            "/conta/",
            "/convites/",
            "/admin/",
            reverse("core:health"),
            "/midia/",
            *PUBLIC_PREFIXES,
            reverse("core:terms"),
            reverse("core:privacy"),
            static_url,
        )
        return path.startswith(allowed_prefixes)
