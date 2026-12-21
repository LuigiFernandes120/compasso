"""Rotas de composições, montadas em /composicoes/."""

from django.urls import path

from . import views

app_name = "compositions"

urlpatterns = [
    path("", views.composition_list, name="list"),
    path("nova/", views.composition_create, name="create"),
    path("<int:pk>/", views.composition_detail, name="detail"),
    path("<int:pk>/aba/<slug:tab_slug>/", views.composition_detail, name="tab"),
    path("<int:pk>/editar/", views.composition_edit, name="edit"),
    path("<int:pk>/excluir/", views.composition_trash, name="trash"),
    # Créditos
    path("<int:pk>/creditos/", views.credit_add, name="credit_add"),
    path("<int:pk>/creditos/<int:credit_pk>/remover/", views.credit_remove, name="credit_remove"),
    # Arquivos (o conteúdo é servido por media_urls.py)
    path("<int:pk>/arquivos/", views.attachment_add, name="attachment_add"),
    path(
        "<int:pk>/arquivos/<int:attachment_pk>/versoes/",
        views.version_add,
        name="version_add",
    ),
    path(
        "<int:pk>/arquivos/<int:attachment_pk>/excluir/",
        views.attachment_trash,
        name="attachment_trash",
    ),
    # Versões ("comparar" vem antes para não depender da ordem com <int:number>)
    path("<int:pk>/versoes/", views.version_create, name="version_create"),
    path("<int:pk>/versoes/comparar/", views.version_compare, name="version_compare"),
    path("<int:pk>/versoes/<int:number>/", views.version_detail, name="version_detail"),
    path("<int:pk>/versoes/<int:number>/restaurar/", views.version_restore, name="version_restore"),
    # Letra
    path("<int:pk>/letra/", views.lyrics_editor, name="lyrics_editor"),
    path("<int:pk>/letra/completa/", views.lyrics_full, name="lyrics_full"),
    path("<int:pk>/letra/ordem/", views.section_order, name="section_order"),
    path("<int:pk>/letra/secoes/", views.section_add, name="section_add"),
    path("<int:pk>/letra/secoes/<int:section_pk>/", views.section_detail, name="section"),
    path("<int:pk>/letra/secoes/<int:section_pk>/editar/", views.section_edit, name="section_edit"),
    path(
        "<int:pk>/letra/secoes/<int:section_pk>/remover/",
        views.section_remove,
        name="section_remove",
    ),
    path(
        "<int:pk>/letra/secoes/<int:section_pk>/duplicar/",
        views.section_duplicate,
        name="section_duplicate",
    ),
]
