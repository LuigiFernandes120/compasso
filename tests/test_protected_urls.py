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
]


@pytest.mark.parametrize(("name", "kwargs"), PROTECTED_URLS)
def test_anonymous_is_redirected_to_login(client, name, kwargs):
    url = reverse(name, kwargs=kwargs)

    response = client.get(url)

    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:login')}?next={url}"


@pytest.mark.parametrize(("name", "kwargs"), PROTECTED_URLS)
def test_authenticated_user_gets_the_page(auth_client, name, kwargs):
    assert auth_client.get(reverse(name, kwargs=kwargs)).status_code == 200
