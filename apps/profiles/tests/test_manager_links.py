import pytest
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.profiles import services
from apps.profiles.models import ManagerLink
from apps.profiles.services import ProfileError

pytestmark = pytest.mark.django_db
S = ManagerLink.Status


@pytest.fixture
def artist(user):
    return services.create_artist_profile(owner=user, stage_name="Banda Azul")


@pytest.fixture
def manager(other_user):
    return other_user


@pytest.fixture
def link(artist, user, manager):
    return services.invite_manager(artist, email=manager.email, by=user, can_view_metrics=True)


def _client(u):
    c = Client()
    c.force_login(u)
    return c


class TestStateMachine:
    def test_invite_creates_pending_with_flags(self, link, user, manager):
        assert link.status == S.PENDING
        assert link.manager == manager and link.invited_by == user
        assert (link.can_view_compositions, link.can_view_metrics, link.can_view_finance) == (
            False,
            True,
            False,
        )

    def test_accept_then_revoke(self, link, user, manager):
        link = services.accept_link(link, by=manager)
        assert link.status == S.ACTIVE and link.responded_at

        link = services.revoke_link(link, by=user)
        assert link.status == S.REVOKED
        assert link.revoked_by == user and link.revoked_at

    def test_decline(self, link, manager):
        link = services.decline_link(link, by=manager)

        assert link.status == S.DECLINED and link.responded_at

    def test_owner_can_cancel_pending(self, link, user):
        assert services.revoke_link(link, by=user).status == S.REVOKED

    @pytest.mark.parametrize("final", ["declined", "revoked"])
    def test_final_states_do_not_change(self, link, user, manager, final):
        ManagerLink.objects.filter(pk=link.pk).update(status=final)
        link.refresh_from_db()

        for action, actor in [
            (services.accept_link, manager),
            (services.decline_link, manager),
            (services.revoke_link, user),
        ]:
            with pytest.raises(ProfileError):
                action(link, by=actor)

    def test_active_cannot_be_accepted_again(self, link, manager):
        services.accept_link(link, by=manager)

        with pytest.raises(ProfileError, match="ativo"):
            services.accept_link(link, by=manager)

    def test_only_manager_answers(self, link, user):
        with pytest.raises(PermissionDenied):
            services.accept_link(link, by=user)
        with pytest.raises(PermissionDenied):
            services.decline_link(link, by=user)

    def test_only_owner_revokes(self, link, manager):
        with pytest.raises(PermissionDenied):
            services.revoke_link(link, by=manager)


class TestFlags:
    def test_owner_updates_flags(self, link, user):
        services.update_link_flags(link, by=user, can_view_finance=True)
        link.refresh_from_db()

        assert (link.can_view_compositions, link.can_view_metrics, link.can_view_finance) == (
            False,
            False,
            True,
        )

    def test_manager_cannot_edit_flags(self, link, manager):
        with pytest.raises(PermissionDenied):
            services.update_link_flags(link, by=manager, can_view_finance=True)

    def test_closed_link_flags_are_frozen(self, link, user):
        services.revoke_link(link, by=user)
        link.refresh_from_db()

        with pytest.raises(ProfileError):
            services.update_link_flags(link, by=user, can_view_finance=True)


class TestUniqueness:
    def test_second_open_invite_is_rejected(self, link, artist, user, manager):
        with pytest.raises(ProfileError, match="pendente ou ativo"):
            services.invite_manager(artist, email=manager.email, by=user)

    def test_database_enforces_single_open_link(self, link, artist, user, manager):
        with pytest.raises(IntegrityError), transaction.atomic():
            ManagerLink.objects.create(artist_profile=artist, manager=manager, invited_by=user)

    def test_new_invite_allowed_after_revoke_or_decline(self, link, artist, user, manager):
        services.decline_link(link, by=manager)
        again = services.invite_manager(artist, email=manager.email, by=user)
        services.revoke_link(again, by=user)

        third = services.invite_manager(artist, email=manager.email, by=user)

        assert third.status == S.PENDING
        assert artist.manager_links.count() == 3

    def test_invite_validation(self, artist, user, manager):
        with pytest.raises(ProfileError, match="Não há conta"):
            services.invite_manager(artist, email="ninguem@exemplo.com", by=user)
        with pytest.raises(ProfileError, match="se convidar"):
            services.invite_manager(artist, email=user.email, by=user)
        with pytest.raises(PermissionDenied):
            services.invite_manager(artist, email=user.email, by=manager)


class TestViews:
    def test_full_flow_reflected_on_both_screens(self, artist, user, manager):
        owner = _client(user)
        mgr = _client(manager)
        links_url = reverse("profiles:artist_links", args=[artist.pk])

        response = owner.post(
            links_url, {"email": manager.email, "can_view_compositions": "on"}, follow=True
        )
        assert "Convite enviado" in response.text
        link = ManagerLink.objects.get()

        inbox = mgr.get(reverse("profiles:manager_links"))
        assert "Banda Azul" in inbox.text and "Aceitar" in inbox.text

        mgr.post(reverse("profiles:link_accept", args=[link.pk]))
        link.refresh_from_db()
        assert link.status == S.ACTIVE
        inbox = mgr.get(reverse("profiles:manager_links"))
        assert "Artistas que você gerencia" in inbox.text and "Banda Azul" in inbox.text

        owner.post(
            reverse("profiles:link_flags", args=[artist.pk, link.pk]),
            {"can_view_metrics": "on", "can_view_finance": "on"},
        )
        link.refresh_from_db()
        assert (link.can_view_compositions, link.can_view_metrics, link.can_view_finance) == (
            False,
            True,
            True,
        )

        response = owner.post(
            reverse("profiles:link_revoke", args=[artist.pk, link.pk]), follow=True
        )
        assert "Vínculo revogado." in response.text
        link.refresh_from_db()
        assert link.status == S.REVOKED
        assert "Você ainda não gerencia" in mgr.get(reverse("profiles:manager_links")).text
        assert "Revogado em" in owner.get(links_url).text

    def test_decline_via_view(self, link, manager):
        response = _client(manager).post(
            reverse("profiles:link_decline", args=[link.pk]), follow=True
        )

        assert "Convite recusado." in response.text
        link.refresh_from_db()
        assert link.status == S.DECLINED

    def test_errors_are_shown(self, link, artist, user, manager):
        owner = _client(user)
        response = owner.post(
            reverse("profiles:artist_links", args=[artist.pk]), {"email": manager.email}
        )
        assert "pendente ou ativo" in response.text

        services.revoke_link(link, by=user)
        response = owner.post(
            reverse("profiles:link_revoke", args=[artist.pk, link.pk]), follow=True
        )
        assert "não pode mais ser alterado" in response.text
        response = owner.post(
            reverse("profiles:link_flags", args=[artist.pk, link.pk]), follow=True
        )
        assert "pendentes ou ativos" in response.text
        response = _client(manager).post(
            reverse("profiles:link_accept", args=[link.pk]), follow=True
        )
        assert "não pode mais ser alterado" in response.text
        response = _client(manager).post(
            reverse("profiles:link_decline", args=[link.pk]), follow=True
        )
        assert "não pode mais ser alterado" in response.text

    def test_manager_cannot_use_owner_screens(self, link, artist, manager):
        mgr = _client(manager)

        # O empresário não é membro: as telas do perfil dão 404.
        assert mgr.get(reverse("profiles:artist_links", args=[artist.pk])).status_code == 404
        assert (
            mgr.post(reverse("profiles:link_flags", args=[artist.pk, link.pk])).status_code == 404
        )

    def test_other_user_cannot_answer_invite(self, link):
        stranger = _client(UserFactory())

        assert stranger.post(reverse("profiles:link_accept", args=[link.pk])).status_code == 404

    def test_trashed_artist_links_are_hidden_from_manager(self, link, artist, manager):
        artist.soft_delete()

        assert "Banda Azul" not in _client(manager).get(reverse("profiles:manager_links")).text


class TestPersonalExpenses:
    """Cada membro autoriza, ou não, o empresário a ver as despesas pessoais dele (DA-156)."""

    @pytest.fixture
    def active(self, link, user, manager):
        services.update_link_flags(link, by=user, can_view_finance=True)
        return services.accept_link(link, by=manager)

    def url(self, link):
        return reverse("profiles:link_expenses", args=[link.artist_profile_id, link.pk])

    def page(self, client, artist):
        return client.get(reverse("profiles:artist_detail", args=[artist.pk])).text

    def test_member_allows_and_goes_back(self, artist, active, user):
        member = UserFactory()
        services.add_member(artist, email=member.email, by=user)
        client = _client(member)
        assert "Não vê suas despesas pessoais" in self.page(client, artist)

        assert client.post(self.url(active), {"allowed": "1"}).status_code == 302
        assert [item.user for item in active.expense_members.all()] == [member]
        assert "Deixar de mostrar" in self.page(client, artist)
        # A escolha de um não muda a do outro.
        assert "Não vê suas despesas pessoais" in self.page(_client(user), artist)

        client.post(self.url(active), {"allowed": "0"})
        assert not active.expense_members.exists()

    def test_card_only_with_an_active_finance_link(self, artist, link, user, manager):
        client = _client(user)
        assert "Suas despesas pessoais" not in self.page(client, artist)
        link = services.accept_link(link, by=manager)  # sem acesso ao financeiro
        assert "Suas despesas pessoais" not in self.page(client, artist)

        html = client.post(self.url(link), {"allowed": "1"}, follow=True).text
        assert "não dá acesso ao financeiro" in html
        assert not link.expense_members.exists()

    def test_only_members_decide(self, artist, active, manager):
        assert _client(manager).post(self.url(active), {"allowed": "1"}).status_code == 404
        with pytest.raises(PermissionDenied):
            services.share_personal_expenses(active, by=manager, allowed=True)

    def test_link_of_another_artist_is_404(self, active, user):
        mine = services.create_artist_profile(owner=user, stage_name="Outra")
        url = reverse("profiles:link_expenses", args=[mine.pk, active.pk])
        other = services.create_artist_profile(owner=UserFactory(), stage_name="Alheia")
        foreign = services.invite_manager(
            other, email=user.email, by=other.memberships.get().user, can_view_finance=True
        )
        assert _client(user).post(url, {"allowed": "1"}).status_code == 404
        url = reverse("profiles:link_expenses", args=[mine.pk, foreign.pk])
        assert _client(user).post(url, {"allowed": "1"}).status_code == 404
