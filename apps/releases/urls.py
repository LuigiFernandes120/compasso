"""Rotas de lançamentos: caminhos em pt-BR, nomes em inglês com namespace `releases`."""

from django.urls import path

from . import views

app_name = "releases"

urlpatterns = [
    path("lancamentos/", views.list_view, name="list"),
    path("lancamentos/novo/", views.create, name="create"),
    path("lancamentos/<int:pk>/", views.detail, name="detail"),
    path("lancamentos/<int:pk>/editar/", views.edit, name="edit"),
    path("lancamentos/<int:pk>/excluir/", views.trash, name="trash"),
    path("lancamentos/<int:pk>/status/", views.status_change, name="status"),
    path("lancamentos/<int:pk>/links/", views.links, name="links"),
    # Tracklist (HTMX)
    path("lancamentos/<int:pk>/faixas/buscar/", views.track_search, name="track_search"),
    path("lancamentos/<int:pk>/faixas/adicionar/", views.track_add, name="track_add"),
    path("lancamentos/<int:pk>/faixas/ordem/", views.track_order, name="track_order"),
    path(
        "lancamentos/<int:pk>/faixas/<int:composition_pk>/remover/",
        views.track_remove,
        name="track_remove",
    ),
    # Aba do perfil artístico
    path("artistas/<int:pk>/lancamentos/", views.artist_releases, name="artist"),
]
