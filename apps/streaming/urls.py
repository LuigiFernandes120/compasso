"""Rotas de métricas: caminhos em pt-BR, nomes em inglês com namespace `streaming`."""

from django.urls import path

from . import dashboard_views, import_views, views

app_name = "streaming"

urlpatterns = [
    path("painel/", dashboard_views.panel, name="dashboard"),
    path("painel/api/<str:name>/", dashboard_views.chart_data, name="chart_data"),
    path("painel/exportar/", dashboard_views.export, name="export"),
    # `kind`: "composicao" ou "artista".
    path("metricas/<str:kind>/<int:pk>/grade/", views.grid, name="grid"),
    path("metricas/registro/<int:pk>/excluir/", views.entry_delete, name="entry_delete"),
    path("artistas/<int:pk>/metricas/", views.artist_metrics, name="artist"),
    path("metricas/importacoes/", import_views.import_list, name="import_list"),
    path("metricas/importacoes/nova/", import_views.import_new, name="import_new"),
    path("metricas/importacoes/modelo.<str:fmt>", import_views.template, name="import_template"),
    path("metricas/importacoes/<int:pk>/", import_views.detail, name="import_detail"),
    path("metricas/importacoes/<int:pk>/colunas/", import_views.mapping, name="import_mapping"),
    path("metricas/importacoes/<int:pk>/confirmar/", import_views.confirm, name="import_confirm"),
    path("metricas/importacoes/<int:pk>/cancelar/", import_views.cancel, name="import_cancel"),
    path("metricas/importacoes/<int:pk>/desfazer/", import_views.undo, name="import_undo"),
    path("metricas/importacoes/<int:pk>/original/", import_views.original, name="import_original"),
    path("metricas/importacoes/<int:pk>/erros.csv", import_views.errors, name="import_errors"),
]
