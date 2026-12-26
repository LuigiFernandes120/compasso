"""Rotas raiz do Compasso: caminhos em pt-BR, nomes com namespace em inglês."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("conta/", include("apps.accounts.urls")),
    path("bem-vindo/", include("apps.accounts.onboarding_urls")),
    path("composicoes/", include("apps.compositions.urls")),
    path("midia/", include("apps.compositions.media_urls")),
    path("", include("apps.profiles.urls")),
    path("", include("apps.projects.urls")),
    path("", include("apps.workflow.urls")),
    path("", include("apps.releases.urls")),
    path("", include("apps.streaming.urls")),
    path("", include("apps.rights.urls")),
    path("financeiro/", include("apps.finance.urls")),
    path("", include("apps.notifications.urls")),
    path("", include("apps.core.urls")),
]

# Páginas de erro em pt-BR, dentro do layout (só valem com DEBUG=False).
handler403 = "apps.core.views.error_403"
handler404 = "apps.core.views.error_404"
handler500 = "apps.core.views.error_500"
