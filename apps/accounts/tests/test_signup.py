import pytest
from django.urls import reverse

from apps.accounts.forms import SignUpForm
from apps.accounts.models import User

pytestmark = pytest.mark.django_db

STRONG = "melodia-forte-2026"


def _data(**overrides):
    data = {
        "email": "Nova.Pessoa@Exemplo.com",
        "full_name": "Nova Pessoa",
        "password1": STRONG,
        "password2": STRONG,
        "accept_terms": "on",
    }
    data.update(overrides)
    return data


def test_valid_signup_creates_user_logs_in_and_redirects(client):
    response = client.post(reverse("accounts:signup"), _data())

    assert response.status_code == 302
    assert response.url == "/"
    user = User.objects.get()
    assert user.email == "nova.pessoa@exemplo.com"  # normalizado em minúsculas
    assert user.full_name == "Nova Pessoa"
    assert user.check_password(STRONG)
    assert client.session["_auth_user_id"] == str(user.pk)


def test_signup_page_renders_in_portuguese(client):
    response = client.get(reverse("accounts:signup"))

    assert response.status_code == 200
    assert "Criar conta" in response.text
    assert "accounts/signup.html" in [t.name for t in response.templates]


@pytest.mark.parametrize("email", ["ana@exemplo.com", "ANA@Exemplo.com", " Ana@exemplo.com "])
def test_duplicate_email_with_any_case_is_rejected(user, email):
    form = SignUpForm(data=_data(email=email))

    assert not form.is_valid()
    assert "Já existe uma conta com este e-mail." in form.errors["email"]
    assert User.objects.count() == 1


@pytest.mark.parametrize(
    "password",
    [
        "123",  # curta
        "12345678901",  # só números
        "password123",  # senha comum
        "novapessoa1",  # parecida com o nome/e-mail
    ],
)
def test_weak_password_is_rejected(password):
    form = SignUpForm(data=_data(password1=password, password2=password))

    assert not form.is_valid()
    assert "password2" in form.errors
    assert not User.objects.exists()


def test_weak_password_message_is_translated():
    form = SignUpForm(data=_data(password1="123", password2="123"))
    form.is_valid()

    messages = " ".join(form.errors["password2"])
    assert "Esta senha é muito curta" in messages


def test_mismatched_passwords_are_rejected():
    form = SignUpForm(data=_data(password2="outra-senha-forte-99"))

    assert not form.is_valid()
    assert "password2" in form.errors


@pytest.mark.parametrize("field", ["email", "full_name"])
def test_required_fields(field):
    form = SignUpForm(data=_data(**{field: ""}))

    assert not form.is_valid()
    assert field in form.errors


def test_authenticated_user_is_redirected_away_from_signup(auth_client):
    response = auth_client.get(reverse("accounts:signup"))

    assert response.status_code == 302
    assert response.url == "/"


def test_signup_respects_safe_next(client):
    response = client.post(reverse("accounts:signup") + "?next=/composicoes/", _data())

    assert response.url == "/composicoes/"


def test_signup_ignores_external_next(client):
    response = client.post(
        reverse("accounts:signup"), {**_data(), "next": "https://externo.com/phishing"}
    )

    assert response.url == "/"


def test_signup_passes_safe_next_to_template(client):
    response = client.get(reverse("accounts:signup") + "?next=/composicoes/")

    assert response.context["next"] == "/composicoes/"
    assert 'name="next" value="/composicoes/"' in response.text
