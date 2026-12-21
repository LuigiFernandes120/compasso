"""Entrega dos arquivos anexados, montada em /midia/ (nunca por URL pública, D-072)."""

from django.urls import path

from . import views

app_name = "files"

urlpatterns = [path("arquivo/<int:pk>/", views.attachment_file, name="serve")]
