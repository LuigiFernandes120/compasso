"""Rotas extras só para os testes das páginas de erro."""

from django.core.exceptions import PermissionDenied
from django.urls import include, path


def forbidden(request):
    raise PermissionDenied


def boom(request):
    raise RuntimeError("erro de teste")


urlpatterns = [
    path("proibido/", forbidden),
    path("quebra/", boom),
    path("", include("config.urls")),
]

handler403 = "apps.core.views.error_403"
handler404 = "apps.core.views.error_404"
handler500 = "apps.core.views.error_500"
