import importlib
import re
import threading
from datetime import timedelta

import pytest
from django.apps import apps as django_apps
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.http import Http404
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.compositions.models import Composition
from apps.compositions.tests.factories import CompositionFactory
from apps.projects import services
from apps.projects.models import Invitation, Membership, Project
from apps.projects.permissions import Role, effective_role
from apps.projects.services import CollaborationError

from .factories import ProjectFactory, join

pytestmark = pytest.mark.django_db


@pytest.fixture(params=["composition", "project"])
def target(request, user):
    """As regras de membros e convites são as mesmas para os dois tipos de alvo."""
    return (CompositionFactory if request.param == "composition" else ProjectFactory)(by=user)


@pytest.fixture
def composition(user):
    return CompositionFactory(by=user)


@pytest.fixture
def admin(target):
    person = UserFactory(email="admin@exemplo.com")
    join(target, person, Role.ADMIN)
    return person


def owners(target):
    return [m.user for m in target.memberships.filter(role=Role.OWNER)]


class TestConstraints:
    def test_exactly_one_target(self, user, composition):
        project = ProjectFactory(by=UserFactory())
        for fields in ({}, {"composition": CompositionFactory(), "project": project}):
            with pytest.raises(IntegrityError), transaction.atomic():
                Membership.objects.create(user=user, role=Role.VIEWER, **fields)

    def test_one_role_per_person_and_one_owner(self, target, user, other_user):
        for person, role in ((user, Role.VIEWER), (other_user, Role.OWNER)):
            with pytest.raises(IntegrityError), transaction.atomic():
                join(target, person, role)


class TestMembers:
    def test_owner_manages_every_role(self, target, user, other_user):
        member = services.add_member(target, user=other_user, role=Role.ADMIN, by=user)
        services.change_role(member, role=Role.VIEWER, by=user)
        member.refresh_from_db()
        assert member.role == Role.VIEWER

        services.remove_member(member, by=user)
        assert effective_role(other_user, target) is None

    def test_admin_manages_lower_roles(self, target, admin, other_user):
        member = services.add_member(target, user=other_user, role=Role.VIEWER, by=admin)
        services.change_role(member, role=Role.EDITOR, by=admin)
        services.remove_member(member, by=admin)

    def test_admin_cannot_create_promote_or_touch_admins(self, target, admin, other_user):
        with pytest.raises(PermissionDenied):
            services.add_member(target, user=other_user, role=Role.ADMIN, by=admin)
        member = join(target, other_user, Role.EDITOR)
        with pytest.raises(PermissionDenied):
            services.change_role(member, role=Role.ADMIN, by=admin)
        Membership.objects.filter(pk=member.pk).update(role=Role.ADMIN)
        with pytest.raises(PermissionDenied):
            services.change_role(member, role=Role.VIEWER, by=admin)
        with pytest.raises(PermissionDenied):
            services.remove_member(member, by=admin)

    def test_nobody_changes_or_removes_the_owner(self, target, user, admin):
        owner = target.memberships.get(role=Role.OWNER)
        for person in (user, admin):
            with pytest.raises(CollaborationError):
                services.change_role(owner, role=Role.VIEWER, by=person)
            with pytest.raises(CollaborationError):
                services.remove_member(owner, by=person)
        assert owners(target) == [user]

    def test_nobody_is_promoted_to_owner(self, target, user, other_user):
        member = join(target, other_user, Role.EDITOR)
        with pytest.raises(CollaborationError):
            services.change_role(member, role=Role.OWNER, by=user)

    @pytest.mark.parametrize("role", [Role.EDITOR, Role.COMMENTER, Role.VIEWER])
    def test_other_roles_cannot_manage(self, target, other_user, role):
        join(target, other_user, role)
        with pytest.raises(PermissionDenied):
            services.add_member(target, user=UserFactory(), role=Role.VIEWER, by=other_user)

    def test_stranger_gets_404(self, target, other_user):
        with pytest.raises(Http404):
            services.add_member(target, user=other_user, role=Role.VIEWER, by=other_user)

    def test_duplicate_and_vanished_member(self, target, user, other_user):
        member = join(target, other_user, Role.VIEWER)
        with pytest.raises(CollaborationError, match="já é membro"):
            services.add_member(target, user=other_user, role=Role.EDITOR, by=user)
        Membership.objects.filter(pk=member.pk).delete()
        with pytest.raises(CollaborationError, match="não é mais membro"):
            services.remove_member(member, by=user)

    def test_leave(self, target, user, other_user):
        with pytest.raises(CollaborationError, match="não é membro"):
            services.leave(target, user=other_user)
        join(target, other_user, Role.VIEWER)
        services.leave(target, user=other_user)
        assert effective_role(other_user, target) is None

        with pytest.raises(CollaborationError, match="proprietário não pode sair"):
            services.leave(target, user=user)


class TestTransfer:
    def test_keeps_exactly_one_owner(self, target, user, other_user):
        join(target, other_user, Role.VIEWER)

        services.transfer_ownership(target, to=other_user, by=user)

        assert owners(target) == [other_user]
        assert effective_role(user, target) == Role.ADMIN

    def test_requires_a_direct_member(self, target, user, other_user):
        with pytest.raises(CollaborationError, match="membro direto"):
            services.transfer_ownership(target, to=other_user, by=user)
        with pytest.raises(CollaborationError, match="já é a proprietária"):
            services.transfer_ownership(target, to=user, by=user)

    def test_admin_cannot_transfer(self, target, user, admin):
        with pytest.raises(PermissionDenied):
            services.transfer_ownership(target, to=admin, by=admin)
        assert owners(target) == [user]

    @pytest.mark.django_db(transaction=True)
    def test_simultaneous_transfers_leave_one_owner(self, user):
        composition = CompositionFactory(by=user)
        people = [UserFactory(), UserFactory()]
        for person in people:
            join(composition, person, Role.EDITOR)
        barrier, errors = threading.Barrier(2), []

        def work(person):
            try:
                barrier.wait(timeout=10)
                services.transfer_ownership(composition, to=person, by=user)
            except PermissionDenied as exc:
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=work, args=(person,)) for person in people]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)

        # Quem chegou depois já não é proprietário e é recusado.
        assert len(owners(composition)) == 1 and len(errors) == 1


class TestProjectCompositions:
    def test_owner_adds_and_members_inherit(self, composition, user, other_user):
        project = ProjectFactory(by=user)
        join(project, other_user, Role.EDITOR)

        services.add_composition(project, composition, by=user)
        services.add_composition(project, composition, by=user)  # repetir não muda nada

        composition.refresh_from_db()
        assert effective_role(other_user, composition) == Role.EDITOR

        services.remove_composition(composition, by=user)
        composition.refresh_from_db()
        assert effective_role(other_user, composition) is None
        services.remove_composition(composition, by=user)

    @pytest.mark.parametrize("role", [Role.EDITOR, Role.ADMIN])
    def test_editor_cannot_take_over_through_an_own_project(self, composition, other_user, role):
        """Num projeto próprio, quem a adicionou viraria proprietário da composição."""
        join(composition, other_user, role)
        mine = ProjectFactory(by=other_user)

        with pytest.raises(PermissionDenied):
            services.add_composition(mine, composition, by=other_user)
        assert effective_role(other_user, composition) == role

    def test_needs_to_edit_the_project(self, composition, user, other_user):
        project = ProjectFactory(by=other_user)
        with pytest.raises(Http404):
            services.add_composition(project, composition, by=user)
        join(project, user, Role.VIEWER)
        with pytest.raises(PermissionDenied):
            services.add_composition(project, composition, by=user)

    def test_only_one_project(self, composition, user):
        services.add_composition(ProjectFactory(by=user), composition, by=user)
        with pytest.raises(CollaborationError, match="outro projeto"):
            services.add_composition(ProjectFactory(by=user), composition, by=user)

    def test_who_can_remove(self, composition, user, other_user):
        project = ProjectFactory(by=other_user)
        member = join(project, user, Role.EDITOR)
        services.add_composition(project, composition, by=user)
        outsider = UserFactory()
        join(composition, outsider, Role.EDITOR)
        with pytest.raises(PermissionDenied):
            services.remove_composition(composition, by=outsider)

        # O proprietário retira a música mesmo depois de sair do projeto.
        member.delete()
        services.remove_composition(composition, by=user)
        composition.refresh_from_db()
        assert composition.project is None

    def test_purging_a_project_keeps_the_compositions(self, composition, user):
        project = ProjectFactory(by=user)
        services.add_composition(project, composition, by=user)
        project.hard_delete()

        composition.refresh_from_db()
        assert composition.project is None
        assert effective_role(user, composition) == Role.OWNER


class TestInvitations:
    @pytest.fixture
    def invitation(self, target, user, other_user):
        return services.invite(target, email=other_user.email.upper(), role=Role.EDITOR, by=user)

    def test_accept(self, target, invitation, other_user):
        assert invitation.email == other_user.email
        assert timedelta(days=6) < invitation.expires_at - timezone.now() <= timedelta(days=7)

        services.accept_invitation(invitation, user=other_user)

        invitation.refresh_from_db()
        assert effective_role(other_user, target) == Role.EDITOR
        assert (invitation.status, invitation.accepted_by) == ("accepted", other_user)
        with pytest.raises(CollaborationError, match="não vale mais"):
            services.accept_invitation(invitation, user=other_user)

    def test_other_email(self, target, invitation):
        intruder = UserFactory()
        for respond in (services.accept_invitation, services.decline_invitation):
            with pytest.raises(CollaborationError, match="outro e-mail"):
                respond(invitation, user=intruder)
        assert effective_role(intruder, target) is None

    def test_decline(self, target, invitation, other_user):
        services.decline_invitation(invitation, user=other_user)
        with pytest.raises(CollaborationError, match="recusado"):
            services.accept_invitation(invitation, user=other_user)
        assert effective_role(other_user, target) is None

    def test_cancel(self, target, invitation, user, other_user):
        services.cancel_invitation(invitation, by=user)
        with pytest.raises(CollaborationError, match="cancelado"):
            services.accept_invitation(invitation, user=other_user)
        with pytest.raises(CollaborationError, match="cancelado"):
            services.resend_invitation(invitation, by=user)

    def test_expired_on_demand(self, target, invitation, user, other_user, time_machine):
        time_machine.move_to(timezone.now() + timedelta(days=7, minutes=1))

        with pytest.raises(CollaborationError, match="expirado"):
            services.accept_invitation(invitation, user=other_user)
        invitation.refresh_from_db()
        assert invitation.status == Invitation.Status.EXPIRED
        # Expirado não impede um convite novo.
        services.invite(target, email=other_user.email, role=Role.VIEWER, by=user)

    def test_resend_renews_the_deadline(self, invitation, user, other_user, target, time_machine):
        start = timezone.now()
        time_machine.move_to(start + timedelta(days=6))
        services.resend_invitation(invitation, by=user)
        time_machine.move_to(start + timedelta(days=10))

        services.accept_invitation(invitation, user=other_user)
        assert effective_role(other_user, target) == Role.EDITOR

    def test_command(self, invitation, time_machine, capsys):
        call_command("expire_invitations")
        assert "0 convite" in capsys.readouterr().out
        time_machine.move_to(timezone.now() + timedelta(days=8))
        call_command("expire_invitations")
        assert "1 convite" in capsys.readouterr().out

    def test_duplicate_and_member(self, target, invitation, user, other_user):
        with pytest.raises(CollaborationError, match="convite pendente"):
            services.invite(target, email=other_user.email, role=Role.VIEWER, by=user)
        with pytest.raises(CollaborationError, match="já é membro"):
            services.invite(target, email=user.email, role=Role.VIEWER, by=user)

    def test_admin_limits(self, target, admin, user):
        services.invite(target, email="a@exemplo.com", role=Role.EDITOR, by=admin)
        with pytest.raises(PermissionDenied):
            services.invite(target, email="b@exemplo.com", role=Role.ADMIN, by=admin)
        for_admin = services.invite(target, email="c@exemplo.com", role=Role.ADMIN, by=user)
        with pytest.raises(PermissionDenied):
            services.cancel_invitation(for_admin, by=admin)

    def test_nobody_invites_an_owner(self, target, user):
        with pytest.raises(CollaborationError):
            services.invite(target, email="a@exemplo.com", role=Role.OWNER, by=user)

    @pytest.mark.parametrize(
        ("current", "final"), [(Role.VIEWER, Role.EDITOR), (Role.ADMIN, Role.ADMIN)]
    )
    def test_accepting_never_lowers_a_role(self, target, invitation, other_user, current, final):
        join(target, other_user, current)
        services.accept_invitation(invitation, user=other_user)
        assert effective_role(other_user, target) == final

    def test_trashed_target(self, target, invitation, other_user):
        target.soft_delete()
        with pytest.raises(CollaborationError, match="não está mais disponível"):
            services.accept_invitation(invitation, user=other_user)


class TestDataMigration:
    def test_creates_the_missing_owners(self, user, other_user):
        old, trashed = CompositionFactory(by=user), CompositionFactory(by=other_user)
        trashed.soft_delete()
        Membership.objects.all().delete()
        migration = importlib.import_module("apps.projects.migrations.0002_owner_memberships")

        class HistoricalApps:
            """Nas migrations os modelos têm o manager simples, que inclui a lixeira."""

            @staticmethod
            def get_model(app, name):
                model = django_apps.get_model(app, name)
                if name != "Composition":
                    return model
                return type("Fake", (), {"objects": model._base_manager})

        migration.create_owners(HistoricalApps, None)
        migration.create_owners(HistoricalApps, None)  # não duplica

        found = Membership.objects.values_list("composition", "user", "role")
        assert set(found) == {(old.pk, user.pk, "owner"), (trashed.pk, other_user.pk, "owner")}


def test_project_and_composition_str(user, composition):
    project = Project.objects.create(name="Álbum")
    assert str(join(project, user, Role.VIEWER)).endswith("(Leitor(a))")
    invitation = Invitation(composition=composition, email="x@exemplo.com", role="viewer")
    assert re.match(r"x@exemplo.com → .* \(Pendente\)", str(invitation))
    assert Composition.objects.get(pk=composition.pk).project is None
