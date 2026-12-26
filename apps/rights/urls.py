"""Rotas de direitos: caminhos em pt-BR, nomes em inglês com namespace `rights`."""

from django.urls import path

from . import revenue_views, views

app_name = "rights"
SPLIT = "composicoes/<int:pk>/direitos/<int:split_pk>"
REVENUES = "composicoes/<int:pk>/receitas"
PART = f"{REVENUES}/partes/<int:part_pk>"

urlpatterns = [
    path("direitos/", views.overview, name="overview"),
    path("direitos/<int:pk>/responder/", views.share_respond, name="share_respond"),
    # `kind`: "autoral" ou "fonograma".
    path("composicoes/<int:pk>/direitos/nova/<str:kind>/", views.split_create, name="split_create"),
    path("composicoes/<int:pk>/direitos/linha/<str:kind>/", views.share_row, name="share_row"),
    path(f"{SPLIT}/editar/", views.split_edit, name="split_edit"),
    path(f"{SPLIT}/enviar/", views.split_submit, name="split_submit"),
    path(f"{SPLIT}/retirar/", views.split_withdraw, name="split_withdraw"),
    path(f"{SPLIT}/excluir/", views.split_delete, name="split_delete"),
    path(f"{REVENUES}/nova/", revenue_views.revenue_create, name="revenue_create"),
    path(f"{REVENUES}/previa/", revenue_views.revenue_preview, name="revenue_preview"),
    path(f"{REVENUES}/<int:entry_pk>/editar/", revenue_views.revenue_edit, name="revenue_edit"),
    path(
        f"{REVENUES}/<int:entry_pk>/excluir/", revenue_views.revenue_delete, name="revenue_delete"
    ),
    path(f"{PART}/pagar/", revenue_views.part_pay, name="part_pay"),
    path(f"{PART}/desfazer/", revenue_views.part_unpay, name="part_unpay"),
    path("recebimentos/", revenue_views.earnings, name="earnings"),
    path("recebimentos/<int:pk>/comprovante/", revenue_views.receipt, name="receipt"),
    path("direitos/receitas/", revenue_views.report, name="report"),
    path("direitos/receitas/csv/", revenue_views.report_export, name="report_export"),
    path("direitos/receitas/grafico/<str:name>/", revenue_views.report_chart, name="report_chart"),
]
