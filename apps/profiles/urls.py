"""Rotas de perfis: caminhos em pt-BR, nomes em inglês com namespace `profiles`."""

from django.urls import path

from . import public_views, views

app_name = "profiles"

urlpatterns = [
    path("perfil/", views.ProfileEditView.as_view(), name="profile"),
    # Perfis artísticos
    path("artistas/", views.artist_list, name="artist_list"),
    path("artistas/novo/", views.artist_create, name="artist_create"),
    path("artistas/<int:pk>/", views.artist_detail, name="artist_detail"),
    path("artistas/<int:pk>/editar/", views.artist_edit, name="artist_edit"),
    path("artistas/<int:pk>/excluir/", views.artist_trash, name="artist_trash"),
    path("artistas/<int:pk>/membros/", views.member_add, name="member_add"),
    path(
        "artistas/<int:pk>/membros/<int:member_pk>/remover/",
        views.member_remove,
        name="member_remove",
    ),
    path("artistas/<int:pk>/sair/", views.artist_leave, name="artist_leave"),
    path("artistas/<int:pk>/transferir/", views.artist_transfer, name="artist_transfer"),
    path("artistas/<int:pk>/links/", views.artist_platform_links, name="artist_platform_links"),
    # Página pública: configuração (responsável) e o que o visitante vê
    path("artistas/<int:pk>/publico/", views.artist_public, name="artist_public"),
    path("artistas/<int:pk>/publico/previa/", views.artist_preview, name="artist_preview"),
    path("artistas-publicos/", public_views.directory, name="public_directory"),
    path("a/<slug:slug>/", public_views.page, name="public_page"),
    path("midia/publico/<slug:slug>/foto/", public_views.photo, name="public_photo"),
    path(
        "midia/publico/<slug:slug>/capa/<int:release_pk>/", public_views.cover, name="public_cover"
    ),
    # Vínculos com empresários (lado do artista)
    path("artistas/<int:pk>/vinculos/", views.artist_links, name="artist_links"),
    path(
        "artistas/<int:pk>/vinculos/<int:link_pk>/permissoes/",
        views.link_flags,
        name="link_flags",
    ),
    path(
        "artistas/<int:pk>/vinculos/<int:link_pk>/revogar/",
        views.link_revoke,
        name="link_revoke",
    ),
    # Vínculos (lado do empresário)
    path(
        "artistas/<int:pk>/vinculos/<int:link_pk>/despesas/",
        views.link_expenses,
        name="link_expenses",
    ),
    path("vinculos/", views.manager_links, name="manager_links"),
    path("vinculos/<int:link_pk>/aceitar/", views.link_accept, name="link_accept"),
    path("vinculos/<int:link_pk>/recusar/", views.link_decline, name="link_decline"),
    # Participantes
    path("participantes/", views.participant_list, name="participant_list"),
    path("participantes/novo/", views.participant_create, name="participant_create"),
    path("participantes/buscar/", views.participant_search, name="participant_search"),
    path("participantes/<int:pk>/editar/", views.participant_edit, name="participant_edit"),
    path("participantes/<int:pk>/excluir/", views.participant_delete, name="participant_delete"),
    path("participantes/<int:pk>/vincular/", views.participant_link, name="participant_link"),
    path(
        "participantes/<int:pk>/desvincular/",
        views.participant_unlink,
        name="participant_unlink",
    ),
]
