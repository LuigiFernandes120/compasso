"""Rotas de tarefas e da mudança de etapa."""

from django.urls import path

from . import views

app_name = "workflow"

urlpatterns = [
    path("tarefas/", views.task_list, name="task_list"),
    path("tarefas/<int:pk>/", views.task_detail, name="task"),
    path("tarefas/<int:pk>/status/", views.task_status, name="task_status"),
    path("tarefas/<int:pk>/mover/", views.task_move, name="task_move"),
    path("tarefas/<int:pk>/excluir/", views.task_trash, name="task_trash"),
    # Nestas o id é o da composição.
    path("composicoes/<int:pk>/tarefas/", views.composition_tasks_panel, name="composition_tasks"),
    path("composicoes/<int:pk>/tarefas/nova/", views.task_create, name="task_create"),
    path("composicoes/<int:pk>/tarefas/sugestao/", views.task_quick_add, name="task_quick_add"),
    path("composicoes/<int:pk>/etapa/", views.stage_change, name="stage_change"),
]
