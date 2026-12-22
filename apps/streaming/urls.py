"""Rotas de métricas: caminhos em pt-BR, nomes em inglês com namespace `streaming`."""

from django.urls import path

from . import views

app_name = "streaming"

urlpatterns = [
    # `kind`: "composicao" ou "artista".
    path("metricas/<str:kind>/<int:pk>/grade/", views.grid, name="grid"),
    path("metricas/registro/<int:pk>/excluir/", views.entry_delete, name="entry_delete"),
    path("artistas/<int:pk>/metricas/", views.artist_metrics, name="artist"),
]
