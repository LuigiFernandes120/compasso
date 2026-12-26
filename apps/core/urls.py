from django.urls import path

from . import media, trash_views, views

app_name = "core"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("busca/", views.search, name="search"),
    path("lixeira/", trash_views.trash_list, name="trash"),
    path("lixeira/<str:key>/<int:pk>/restaurar/", trash_views.trash_restore, name="trash_restore"),
    path("lixeira/<str:key>/<int:pk>/excluir/", trash_views.trash_purge, name="trash_purge"),
    path("termos/", views.LegalView.as_view(template_name="core/terms.html"), name="terms"),
    path(
        "privacidade/", views.LegalView.as_view(template_name="core/privacy.html"), name="privacy"
    ),
    path("saude/", views.health, name="health"),
    path("midia/imagem/<str:kind>/<int:pk>/", media.image_view, name="image"),
]
