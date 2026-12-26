"""Rotas de direitos: caminhos em pt-BR, nomes em inglês com namespace `rights`."""

from django.urls import path

from . import views

app_name = "rights"
SPLIT = "composicoes/<int:pk>/direitos/<int:split_pk>"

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
]
