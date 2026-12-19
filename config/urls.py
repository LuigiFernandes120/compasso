"""Rotas raiz do Compasso: caminhos em pt-BR, nomes com namespace em inglês."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
]
