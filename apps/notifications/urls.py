"""Rotas das notificações e do calendário."""

from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("notificacoes/", views.notification_list, name="list"),
    path("notificacoes/contador/", views.badge, name="badge"),
    path("notificacoes/menu/", views.menu, name="menu"),
    path("notificacoes/lidas/", views.mark_all_read, name="mark_all_read"),
    path("notificacoes/<int:pk>/", views.open_notification, name="open"),
    path("calendario/", views.calendar, name="calendar"),
    path("calendario/dia/", views.calendar_day, name="calendar_day"),
]
