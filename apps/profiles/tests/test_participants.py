import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.profiles import services
from apps.profiles.models import Participant
from apps.profiles.services import ProfileError

pytestmark = pytest.mark.django_db


@pytest.fixture
def participant(user):
    return services.create_participant(by=user, name="Bruno Lima", email="BRUNO@exemplo.com")


class TestServices:
    def test_create_normalizes_email(self, participant):
        assert participant.email == "bruno@exemplo.com"
        assert str(participant) == "Bruno Lima <bruno@exemplo.com>"
        assert str(Participant(name="Sem e-mail")) == "Sem e-mail"

    def test_link_only_with_same_email(self, participant, user, other_user):
        assert services.suggested_user(participant) == other_user

        services.link_participant(participant, by=user)

        assert participant.user == other_user
        assert services.suggested_user(participant) is None

    def test_link_requires_matching_account(self, user):
        nobody = services.create_participant(by=user, name="Sem Conta", email="x@exemplo.com")
        no_email = services.create_participant(by=user, name="Sem e-mail")

        for p in (nobody, no_email):
            with pytest.raises(ProfileError):
                services.link_participant(p, by=user)

    def test_link_requires_creator_confirmation(self, participant, other_user):
        with pytest.raises(PermissionDenied):
            services.link_participant(participant, by=other_user)
        with pytest.raises(PermissionDenied):
            services.unlink_participant(participant, by=other_user)

    def test_changing_email_unlinks(self, participant, user, other_user):
        services.link_participant(participant, by=user)

        services.update_participant(participant, name="Bruno", email="outro@exemplo.com")

        assert participant.user is None

    def test_keeping_email_keeps_link(self, participant, user, other_user):
        services.link_participant(participant, by=user)

        services.update_participant(participant, name="Bruno L.", email="Bruno@Exemplo.com")

        assert participant.user == other_user and participant.name == "Bruno L."

    def test_inactive_account_is_not_suggested(self, user):
        UserFactory(email="inativa@exemplo.com", is_active=False)
        p = services.create_participant(by=user, name="Ina", email="inativa@exemplo.com")

        assert services.suggested_user(p) is None


class TestViews:
    def test_list_shows_only_mine_with_link_suggestion(self, auth_client, participant, other_user):
        services.create_participant(by=other_user, name="De Outra Pessoa")

        response = auth_client.get(reverse("profiles:participant_list"))

        assert "Bruno Lima" in response.text
        assert "De Outra Pessoa" not in response.text
        assert "Vincular à conta de Bruno Lima" in response.text

    def test_delete_button_opens_its_modal(self, auth_client, participant):
        html = auth_client.get(reverse("profiles:participant_list")).text

        modal_id = f"delete-participant-{participant.pk}"
        assert f'data-bs-target="#{modal_id}"' in html and f'id="{modal_id}"' in html

    def test_search_ignores_accents(self, auth_client, user):
        services.create_participant(by=user, name="João Coração")
        services.create_participant(by=user, name="Maria")

        response = auth_client.get(reverse("profiles:participant_list"), {"q": "coracao"})

        assert "João Coração" in response.text and "Maria" not in response.text
        empty = auth_client.get(reverse("profiles:participant_list"), {"q": "zzz"})
        assert "Nenhum participante encontrado." in empty.text

    def test_empty_list(self, auth_client):
        response = auth_client.get(reverse("profiles:participant_list"))

        assert "Nenhum participante cadastrado." in response.text

    def test_create_edit_delete(self, auth_client, user):
        assert auth_client.get(reverse("profiles:participant_create")).status_code == 200
        auth_client.post(reverse("profiles:participant_create"), {"name": "Carla", "email": ""})
        p = Participant.objects.get(name="Carla")
        assert p.created_by == user

        edit_url = reverse("profiles:participant_edit", args=[p.pk])
        assert auth_client.get(edit_url).status_code == 200
        auth_client.post(edit_url, {"name": "Carla Dias", "email": "carla@exemplo.com"})
        p.refresh_from_db()
        assert (p.name, p.email) == ("Carla Dias", "carla@exemplo.com")

        auth_client.post(reverse("profiles:participant_delete", args=[p.pk]))
        assert not Participant.objects.filter(pk=p.pk).exists()

    def test_others_participants_are_404(self, participant, other_user):
        c = Client()
        c.force_login(other_user)

        assert c.get(reverse("profiles:participant_edit", args=[participant.pk])).status_code == 404
        for name in ["participant_delete", "participant_link", "participant_unlink"]:
            assert c.post(reverse(f"profiles:{name}", args=[participant.pk])).status_code == 404

    def test_link_and_unlink_via_views(self, auth_client, participant, other_user):
        response = auth_client.post(
            reverse("profiles:participant_link", args=[participant.pk]), follow=True
        )
        assert "foi vinculado à conta" in response.text
        participant.refresh_from_db()
        assert participant.user == other_user

        auth_client.post(reverse("profiles:participant_unlink", args=[participant.pk]))
        participant.refresh_from_db()
        assert participant.user is None

    def test_link_without_account_shows_error(self, auth_client, user):
        p = services.create_participant(by=user, name="Sem Conta", email="x@exemplo.com")

        response = auth_client.post(reverse("profiles:participant_link", args=[p.pk]), follow=True)

        assert "Não há conta" in response.text

    def test_protected_participant_cannot_be_deleted(self, auth_client, participant, monkeypatch):
        from django.db.models import ProtectedError

        def boom(self, *args, **kwargs):
            raise ProtectedError("em uso", set())

        monkeypatch.setattr(Participant, "delete", boom)

        response = auth_client.post(
            reverse("profiles:participant_delete", args=[participant.pk]), follow=True
        )

        assert "está em uso" in response.text


class TestHtmx:
    HX = {"HX-Request": "true"}

    def test_search_returns_options(self, auth_client, user):
        services.create_participant(by=user, name="Ana Clara")
        services.create_participant(by=user, name="Pedro")

        response = auth_client.get(
            reverse("profiles:participant_search"), {"q": "ana"}, headers=self.HX
        )

        assert response.status_code == 200
        assert "<option" in response.text and "Ana Clara" in response.text
        assert "Pedro" not in response.text

    def test_search_without_results(self, auth_client):
        response = auth_client.get(
            reverse("profiles:participant_search"), {"q": "zzz"}, headers=self.HX
        )

        assert "Nenhum participante encontrado" in response.text

    def test_quick_create_success_returns_selected_option_and_event(self, auth_client):
        response = auth_client.post(
            reverse("profiles:participant_create"), {"name": "Rápido"}, headers=self.HX
        )

        p = Participant.objects.get(name="Rápido")
        assert f'<option value="{p.pk}" selected>Rápido</option>' in response.text
        assert "participant-created" in response["HX-Trigger"]

    def test_quick_create_error_retargets_form(self, auth_client):
        response = auth_client.post(
            reverse("profiles:participant_create"), {"name": ""}, headers=self.HX
        )

        assert response["HX-Retarget"] == "#participant-quick-form"
        assert response["HX-Reswap"] == "outerHTML"
        assert 'id="participant-quick-form"' in response.text
        assert not Participant.objects.exists()
