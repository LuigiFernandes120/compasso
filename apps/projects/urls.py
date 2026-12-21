"""Rotas de projetos, compartilhamento, convites e área do empresário."""

from django.urls import include, path

from . import views

app_name = "projects"

project_patterns = [
    path("", views.list_view, name="list"),
    path("novo/", views.create, name="create"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/editar/", views.edit, name="edit"),
    path("<int:pk>/excluir/", views.trash, name="trash"),
    path("<int:pk>/composicoes/", views.composition_add, name="composition_add"),
    # O id é o da composição: ela só pode estar num projeto.
    path("composicoes/<int:pk>/tirar/", views.composition_remove, name="composition_remove"),
]

# `kind` é "composicao" ou "projeto".
sharing_patterns = [
    path("convidar/", views.invite, name="invite"),
    path("membros/<int:member_pk>/papel/", views.member_role, name="member_role"),
    path("membros/<int:member_pk>/remover/", views.member_remove, name="member_remove"),
    path("sair/", views.leave, name="leave"),
    path("transferir/", views.transfer, name="transfer"),
    path(
        "convites/<int:invitation_pk>/cancelar/", views.invitation_cancel, name="invitation_cancel"
    ),
    path(
        "convites/<int:invitation_pk>/reenviar/", views.invitation_resend, name="invitation_resend"
    ),
]

urlpatterns = [
    path("projetos/", include(project_patterns)),
    path("compartilhar/<str:kind>/<int:pk>/", include(sharing_patterns)),
    path("convites/<uuid:token>/", views.invitation, name="invitation"),
    path("convites/<uuid:token>/aceitar/", views.invitation_accept, name="invitation_accept"),
    path("convites/<uuid:token>/recusar/", views.invitation_decline, name="invitation_decline"),
    path("gerenciados/", views.managed, name="managed"),
    path("gerenciados/<int:artist_pk>/", views.managed_artist, name="managed_artist"),
]
