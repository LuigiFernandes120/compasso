"""Rotas do assistente de primeiro acesso, em /bem-vindo/ (namespace `onboarding`)."""

from django.urls import path

from . import onboarding

app_name = "onboarding"

urlpatterns = [
    path("", onboarding.start, name="start"),
    path("funcoes/", onboarding.functions, name="functions"),
    path("artista/", onboarding.artist, name="artist"),
    path("primeiros-passos/", onboarding.first_steps, name="first_steps"),
    path("concluir/", onboarding.finish, name="finish"),
]
