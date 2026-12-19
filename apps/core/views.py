"""Views básicas do núcleo: página inicial mínima e verificação de saúde."""

import logging

from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

logger = logging.getLogger(__name__)


class HomeView(TemplateView):
    """Página inicial provisória; o painel de verdade chega nas próximas fases."""

    template_name = "core/home.html"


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
