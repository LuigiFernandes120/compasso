"""Views do núcleo: página inicial, verificação de saúde e páginas de erro."""

import logging

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection
from django.http import HttpResponseServerError, JsonResponse
from django.shortcuts import render
from django.template import loader
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

from .search import MIN_TERM_LENGTH, global_search

logger = logging.getLogger(__name__)


class LegalView(TemplateView):
    """Termos e política de privacidade, abertos a todos."""

    extra_context = {"terms_version": settings.TERMS_VERSION}


class HomeView(TemplateView):
    """
    `/`: apresentação para visitantes e painel inicial para quem está logado.

    Uma só rota com dois templates, em vez de redirecionar o visitante: o endereço
    da página inicial é o mesmo para todos. Os cartões do painel ganham conteúdo
    conforme as fases avançam (D-034); os demais são placeholders.
    """

    def get_template_names(self):
        if self.request.user.is_authenticated:
            return ["core/dashboard.html"]
        return ["core/landing.html"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.user.is_authenticated:
            # Import local: o painel reúne dados dos outros apps, mas o módulo do core
            # não deve depender deles para ser carregado.
            from apps.compositions.selectors import in_progress
            from apps.notifications.selectors import recent_notifications
            from apps.projects.selectors import recent_activity
            from apps.releases.selectors import upcoming_releases
            from apps.streaming.dashboard import home_summary
            from apps.workflow.selectors import my_pending_tasks, upcoming_deadlines

            context["in_progress"] = in_progress(self.request.user)
            context["my_tasks"] = my_pending_tasks(self.request.user)
            context["deadlines"] = upcoming_deadlines(self.request.user)
            context["notifications"] = recent_notifications(self.request.user, limit=5)
            context["releases"] = upcoming_releases(self.request.user)
            context["metrics"] = home_summary(self.request.user)
            context["recent_activity"] = recent_activity(self.request.user)
        return context


@require_GET
@login_required
def search(request):
    """Busca global: resultados agrupados por tipo, só com o que a pessoa pode ver."""
    term = request.GET.get("q", "").strip()
    return render(
        request,
        "core/search.html",
        {
            "q": term,
            "groups": global_search(request.user, term),
            "too_short": len(term) < MIN_TERM_LENGTH,
            "min_length": MIN_TERM_LENGTH,
        },
    )


@never_cache
@require_GET
def health(request):
    """
    Informa se a aplicação e o banco respondem, sem exigir login.

    Executa um `SELECT 1` (consulta fixa, sem parâmetros do usuário). Se o banco
    falhar, responde 503 para que um monitor ou script perceba o problema pelo
    código HTTP, sem precisar interpretar o corpo da resposta.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        # O detalhe vai para o log; a resposta pública não expõe a mensagem do banco.
        logger.exception("Falha ao consultar o banco na verificação de saúde.")
        return JsonResponse({"status": "error", "database": "error"}, status=503)
    return JsonResponse({"status": "ok", "database": "ok"})


# --- Páginas de erro -----------------------------------------------------------
# Ligadas em config/urls.py (handler403/404/500). Só são usadas com DEBUG=False; em
# desenvolvimento o Django mostra a página técnica de erro.


def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_404(request, exception=None):
    return render(request, "404.html", status=404)


def error_500(request):
    """
    Renderiza sem `RequestContext`: se o erro veio de um context processor ou do banco,
    usar o contexto completo provocaria um novo erro dentro da própria página de erro.
    """
    template = loader.get_template("500.html")
    return HttpResponseServerError(template.render())
