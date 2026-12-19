from django.urls import path

from . import media, views

app_name = "core"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("saude/", views.health, name="health"),
    path("midia/imagem/<str:kind>/<int:pk>/", media.image_view, name="image"),
]
