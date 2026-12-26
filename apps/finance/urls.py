"""Rotas do financeiro, montadas em /financeiro/."""

from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("", views.overview, name="overview"),
    path("csv/", views.report_export, name="report_export"),
    path("grafico/<str:name>/", views.chart_data, name="chart_data"),
    path("despesas/", views.expenses, name="expenses"),
    path("despesas/csv/", views.expense_export, name="expense_export"),
    path("despesas/nova/", views.expense_create, name="expense_create"),
    path("despesas/<int:pk>/", views.expense_edit, name="expense_edit"),
    path("despesas/<int:pk>/excluir/", views.expense_trash, name="expense_trash"),
    path("despesas/<int:pk>/comprovante/", views.receipt, name="receipt"),
    path("lancamentos/<int:pk>/", views.release_finance, name="release"),
    path("lancamentos/<int:pk>/orcamento/", views.budget_save, name="budget_save"),
    path("lancamentos/<int:pk>/csv/", views.budget_export, name="budget_export"),
]
