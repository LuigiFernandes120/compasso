import pytest
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.profiles.models import ArtistProfile, Genre

pytestmark = pytest.mark.django_db


@pytest.fixture
def newbie(client):
    user = UserFactory(
        email="novo@exemplo.com", full_name="Nova Pessoa", onboarding_completed=False
    )
    client.force_login(user)
    return user


class TestMiddleware:
    @pytest.mark.parametrize("path", ["/", "/artistas/", "/participantes/", "/perfil/"])
    def test_pending_user_is_sent_to_onboarding(self, client, newbie, path):
        response = client.get(path)

        assert response.status_code == 302
        assert response.url == reverse("onboarding:start")

    @pytest.mark.parametrize(
        "path",
        ["/bem-vindo/funcoes/", "/conta/configuracoes/", "/saude/", "/static/css/app.css"],
    )
    def test_allowed_paths(self, client, newbie, path):
        response = client.get(path)

        assert response.status_code != 302 or not response.url.startswith("/bem-vindo/")

    def test_logout_is_allowed(self, client, newbie):
        response = client.post(reverse("accounts:logout"))

        assert response.url == "/"
        assert "_auth_user_id" not in client.session

    def test_admin_is_allowed(self, client):
        admin = UserFactory(
            email="adm@exemplo.com", is_staff=True, is_superuser=True, onboarding_completed=False
        )
        client.force_login(admin)

        assert client.get("/admin/").status_code == 200

    def test_htmx_request_gets_hx_redirect(self, client, newbie):
        response = client.get("/participantes/", headers={"HX-Request": "true"})

        assert response.status_code == 204
        assert response["HX-Redirect"] == reverse("onboarding:start")

    def test_completed_and_anonymous_users_pass(self, client, auth_client):
        assert auth_client.get("/").status_code == 200
        client.logout()
        assert client.get("/").status_code == 200


class TestFlow:
    def test_start_goes_to_first_missing_step(self, client, newbie):
        assert client.get(reverse("onboarding:start")).url == reverse("onboarding:functions")
        newbie.profile.functions = ["artist"]
        newbie.profile.save()
        assert client.get(reverse("onboarding:start")).url == reverse("onboarding:artist")

    def test_later_steps_require_functions(self, client, newbie):
        for name in ["artist", "first_steps"]:
            assert client.get(reverse(f"onboarding:{name}")).url == reverse("onboarding:functions")
        assert client.post(reverse("onboarding:finish")).url == reverse("onboarding:functions")

    def test_functions_step_requires_one(self, client, newbie):
        response = client.post(reverse("onboarding:functions"), {})

        assert response.status_code == 200
        assert "Escolha pelo menos uma função." in response.text

    def test_full_flow_with_artist_profile(self, client, newbie):
        rock = Genre.objects.get(name="Rock")

        assert client.get(reverse("onboarding:functions")).status_code == 200
        r = client.post(reverse("onboarding:functions"), {"functions": ["artist", "composer"]})
        assert r.url == reverse("onboarding:artist")
        assert client.get(reverse("onboarding:artist")).status_code == 200
        r = client.post(
            reverse("onboarding:artist"), {"stage_name": "Nova Banda", "genres": [rock.pk]}
        )
        assert r.url == reverse("onboarding:first_steps")
        page = client.get(reverse("onboarding:first_steps"))
        assert "em breve" in page.text  # telas dos atalhos ainda não existem
        r = client.post(reverse("onboarding:finish"), follow=True)

        newbie.refresh_from_db()
        assert newbie.onboarding_completed
        assert newbie.profile.functions == ["artist", "composer"]
        artist = ArtistProfile.objects.get(stage_name="Nova Banda")
        assert artist.memberships.get().user == newbie
        assert r.redirect_chain[-1][0] == "/"
        assert "Tudo pronto!" in r.text

    def test_shortcut_finishes_and_opens_the_screen(self, client, newbie):
        client.post(reverse("onboarding:functions"), {"functions": ["composer"]})
        page = client.get(reverse("onboarding:first_steps"))
        assert 'name="next" value="compositions:create"' in page.text

        r = client.post(reverse("onboarding:finish"), {"next": "compositions:create"})

        newbie.refresh_from_db()
        assert newbie.onboarding_completed
        assert r.url == reverse("compositions:create")

    def test_unknown_shortcut_goes_to_the_dashboard(self, client, newbie):
        client.post(reverse("onboarding:functions"), {"functions": ["composer"]})

        r = client.post(reverse("onboarding:finish"), {"next": "https://externo.com"})

        assert r.url == "/"

    def test_skip_artist_step(self, client, newbie):
        client.post(reverse("onboarding:functions"), {"functions": ["producer"]})

        r = client.post(reverse("onboarding:artist"), {"skip": "1"})

        assert r.url == reverse("onboarding:first_steps")
        assert not ArtistProfile.objects.exists()

    def test_artist_step_invalid(self, client, newbie):
        client.post(reverse("onboarding:functions"), {"functions": ["artist"]})

        r = client.post(reverse("onboarding:artist"), {"stage_name": ""})

        assert r.status_code == 200 and not ArtistProfile.objects.exists()

    def test_does_not_return_after_completion(self, client, newbie):
        client.post(reverse("onboarding:functions"), {"functions": ["artist"]})
        client.post(reverse("onboarding:finish"))

        assert client.get("/").status_code == 200
        for name in ["start", "functions", "artist", "first_steps"]:
            assert client.get(reverse(f"onboarding:{name}")).url == "/"

    def test_signup_leads_to_onboarding(self, client, db):
        client.post(
            reverse("accounts:signup"),
            {
                "email": "recem@exemplo.com",
                "full_name": "Recém Chegada",
                "password1": "melodia-forte-2026",
                "password2": "melodia-forte-2026",
                "accept_terms": "on",
            },
        )

        response = client.get("/", follow=True)

        assert response.redirect_chain[-1][0] == reverse("onboarding:functions")
