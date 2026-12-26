"""
Toda tela que exige login redireciona o visitante para o login, com `next`.

Lista mantida à mão e ampliada a cada fase (fase 02, tarefa 02.7): ao criar uma tela
protegida, acrescente o nome da rota (e os argumentos, se houver) aqui.
"""

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db

PROTECTED_URLS = [
    ("accounts:settings", {}),
    ("accounts:password_change", {}),
    ("accounts:password_change_done", {}),
    ("accounts:email_change", {}),
    ("accounts:export", {}),
    ("accounts:delete", {}),
    ("onboarding:start", {}),
    ("onboarding:functions", {}),
    ("onboarding:artist", {}),
    ("onboarding:first_steps", {}),
    ("profiles:profile", {}),
    ("profiles:artist_list", {}),
    ("profiles:artist_create", {}),
    ("profiles:manager_links", {}),
    ("profiles:participant_list", {}),
    ("profiles:participant_create", {}),
    ("profiles:participant_search", {}),
    ("compositions:list", {}),
    ("compositions:create", {}),
    ("projects:list", {}),
    ("projects:create", {}),
    ("projects:managed", {}),
    ("workflow:task_list", {}),
    ("releases:list", {}),
    ("releases:create", {}),
    ("streaming:dashboard", {}),
    ("streaming:chart_data", {"name": "evolucao"}),
    ("streaming:export", {}),
    ("streaming:import_list", {}),
    ("streaming:import_new", {}),
    ("notifications:list", {}),
    ("notifications:menu", {}),
    ("notifications:calendar", {}),
    ("finance:overview", {}),
    ("finance:report_export", {}),
    ("finance:chart_data", {"name": "saldo"}),
    ("finance:expenses", {}),
    ("finance:expense_export", {}),
    ("finance:expense_create", {}),
    ("rights:overview", {}),
    ("rights:earnings", {}),
    ("rights:report", {}),
    ("rights:report_chart", {"name": "periodo"}),
    ("rights:report_export", {}),
    ("core:search", {}),
    ("core:trash", {}),
]


@pytest.mark.parametrize(("name", "kwargs"), PROTECTED_URLS)
def test_anonymous_is_redirected_to_login(client, name, kwargs):
    url = reverse(name, kwargs=kwargs)

    response = client.get(url)

    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:login')}?next={url}"


@pytest.mark.parametrize(("name", "kwargs"), PROTECTED_URLS)
def test_authenticated_user_gets_the_page(auth_client, name, kwargs):
    # 302 é aceito para as telas do assistente, que mandam ao painel quem já o concluiu.
    assert auth_client.get(reverse(name, kwargs=kwargs)).status_code in (200, 302)
