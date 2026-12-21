"""
Regras que gravam projetos, membros e convites.

Em todas, a permissão é conferida aqui, e não só na view. As que mexem em membros travam
antes a linha do **alvo** (composição ou projeto): assim duas mudanças simultâneas no
mesmo alvo acontecem uma depois da outra, e nunca sobram dois proprietários ou nenhum.
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.images import delete_replaced_file

from .models import Invitation, Membership, Project, invitation_deadline
from .permissions import Action, Role, can, manageable_roles, require

User = get_user_model()


class CollaborationError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


def _link(target) -> dict:
    """`{"project": x}` ou `{"composition": x}`, para criar ou filtrar membros e convites."""
    return {"project" if isinstance(target, Project) else "composition": target}


def _lock(target):
    return type(target).all_objects.select_for_update().get(pk=target.pk)


# --- Projetos --------------------------------------------------------------------------


@transaction.atomic
def create_project(*, by, name: str, description: str = "", cover=None) -> Project:
    project = Project.objects.create(name=name, description=description, cover=cover or "")
    Membership.objects.create(project=project, user=by, role=Role.OWNER)
    return project


def update_project(project: Project, *, by, name: str, description: str, cover=None) -> Project:
    """`cover`: arquivo novo troca a capa, `False` a remove e `None` mantém a atual."""
    require(by, Action.EDIT, project)
    # Relido do banco: o formulário já pôs a capa nova na instância recebida.
    project = Project.objects.get(pk=project.pk)
    old_cover = project.cover.name
    project.name, project.description = name, description
    if cover is not None:
        project.cover = cover or ""
    project.save()
    delete_replaced_file(old_cover, project.cover)
    return project


def trash_project(project: Project, *, by) -> None:
    require(by, Action.TRASH, project)
    # As composições continuam vivas e ligadas ao projeto; só o acesso herdado para de
    # valer, e volta se o projeto for restaurado.
    project.soft_delete()


@transaction.atomic
def add_composition(project: Project, composition, *, by) -> None:
    """
    Coloca a composição no projeto.

    Exige ser **proprietário** da composição, e não só editor: entrar num projeto dá aos
    membros dele o mesmo papel na composição. Se bastasse `EDIT`, um editor poderia
    colocá-la num projeto próprio e se tornar proprietário dela (DA-049).
    """
    require(by, Action.EDIT, project)
    composition = _lock(composition)
    require(by, Action.TRANSFER, composition)
    if composition.project_id == project.pk:
        return
    if composition.project_id:
        raise CollaborationError(
            _("“%(title)s” já está em outro projeto. Tire-a de lá antes.")
            % {"title": composition.title}
        )
    composition.project = project
    composition.save(update_fields=["project", "updated_at"])


@transaction.atomic
def remove_composition(composition, *, by) -> None:
    """
    Tira a composição do projeto. Os papéis diretos na composição não mudam.

    Podem fazer isso quem edita os dois lados e, sempre, quem é proprietário da
    composição, mesmo que já não participe do projeto.
    """
    composition = _lock(composition)
    require(by, Action.EDIT, composition)
    if composition.project_id is None:
        return
    if not can(by, Action.TRANSFER, composition) and not can(by, Action.EDIT, composition.project):
        raise PermissionDenied
    composition.project = None
    composition.save(update_fields=["project", "updated_at"])


# --- Membros ---------------------------------------------------------------------------


def _require_manage(by, target, *roles: str) -> None:
    """`by` precisa poder lidar com todos os `roles` (o atual e o novo, por exemplo)."""
    require(by, Action.MANAGE_MEMBERS, target)
    if Role.OWNER in roles:
        raise CollaborationError(
            _("O papel de proprietário só muda pela transferência de propriedade.")
        )
    if not set(roles) <= set(manageable_roles(by, target)):
        raise PermissionDenied


def _locked_membership(membership: Membership) -> tuple[object, Membership]:
    """Trava o alvo e relê o membro: o papel em memória pode estar velho."""
    target = _lock(membership.target)
    fresh = Membership.objects.filter(pk=membership.pk).first()
    if fresh is None:
        raise CollaborationError(_("Esta pessoa não é mais membro."))
    return target, fresh


@transaction.atomic
def add_member(target, *, user, role: str, by) -> Membership:
    target = _lock(target)
    _require_manage(by, target, role)
    if Membership.objects.filter(**_link(target), user=user).exists():
        raise CollaborationError(_("%(name)s já é membro.") % {"name": user.get_full_name()})
    return Membership.objects.create(**_link(target), user=user, role=role)


@transaction.atomic
def change_role(membership: Membership, *, role: str, by) -> Membership:
    target, membership = _locked_membership(membership)
    _require_manage(by, target, membership.role, role)
    membership.role = role
    membership.save(update_fields=["role", "updated_at"])
    return membership


@transaction.atomic
def remove_member(membership: Membership, *, by) -> None:
    target, membership = _locked_membership(membership)
    _require_manage(by, target, membership.role)
    membership.delete()


@transaction.atomic
def leave(target, *, user) -> None:
    target = _lock(target)
    membership = Membership.objects.filter(**_link(target), user=user).first()
    if membership is None:
        raise CollaborationError(_("Você não é membro direto."))
    if membership.is_owner:
        raise CollaborationError(_("O proprietário não pode sair. Transfira a propriedade antes."))
    membership.delete()


@transaction.atomic
def transfer_ownership(target, *, to, by) -> None:
    """
    Passa a propriedade a outro membro direto; quem era proprietário vira administrador.

    O antigo é rebaixado **antes** de promover o novo: a restrição do banco não aceita
    dois proprietários nem por um instante.
    """
    target = _lock(target)
    require(by, Action.TRANSFER, target)
    current = Membership.objects.get(**_link(target), role=Role.OWNER)
    new = Membership.objects.filter(**_link(target), user=to).first()
    if new is None:
        raise CollaborationError(_("A nova pessoa proprietária precisa ser membro direto."))
    if new.pk == current.pk:
        raise CollaborationError(_("Esta pessoa já é a proprietária."))
    for membership, role in ((current, Role.ADMIN), (new, Role.OWNER)):
        membership.role = role
        membership.save(update_fields=["role", "updated_at"])


# --- Convites --------------------------------------------------------------------------


def expire_invitations() -> int:
    """
    Marca como expirados os convites pendentes que passaram do prazo.

    Chamada pelo comando `expire_invitations` e, sob demanda, antes de ler ou gravar um
    convite: o prazo vale mesmo que o comando nunca seja agendado.
    """
    now = timezone.now()
    return Invitation.objects.filter(status=Invitation.Status.PENDING, expires_at__lte=now).update(
        status=Invitation.Status.EXPIRED, updated_at=now
    )


def invite(target, *, email: str, role: str, by) -> Invitation:
    """Cria o convite. O e-mail é enviado depois, por `send_invitation_email`."""
    expire_invitations()
    email = User.objects.normalize_email(email)
    with transaction.atomic():
        target = _lock(target)
        _require_manage(by, target, role)
        if Membership.objects.filter(**_link(target), user__email__iexact=email).exists():
            raise CollaborationError(_("%(email)s já é membro.") % {"email": email})
        if Invitation.objects.filter(
            **_link(target), email__iexact=email, status=Invitation.Status.PENDING
        ).exists():
            raise CollaborationError(
                _("Já existe um convite pendente para %(email)s.") % {"email": email}
            )
        return Invitation.objects.create(**_link(target), email=email, role=role, invited_by=by)


def send_invitation_email(request, invitation: Invitation) -> None:
    context = {
        "invitation": invitation,
        "target": invitation.target,
        "inviter": invitation.invited_by.get_full_name(),
        "url": request.build_absolute_uri(invitation.get_absolute_url()),
    }
    # O assunto não aceita quebra de linha, e o título vem das pessoas.
    title = " ".join(str(invitation.target).split())
    message = EmailMultiAlternatives(
        subject=_("Compasso: convite para colaborar em “%(title)s”") % {"title": title},
        body=render_to_string("projects/email/invitation.txt", context),
        to=[invitation.email],
    )
    message.attach_alternative(
        render_to_string("projects/email/invitation.html", context), "text/html"
    )
    message.send()


def _open_invitation(invitation: Invitation) -> Invitation:
    """
    Relê o convite com trava e exige que ainda possa ser respondido.

    Sem a trava, um cancelamento e um aceite simultâneos poderiam valer os dois.
    """
    fresh = Invitation.objects.select_for_update().get(pk=invitation.pk)
    if not fresh.is_open:
        raise CollaborationError(
            _("Este convite não vale mais (%(status)s).")
            % {"status": fresh.get_status_display().lower()}
        )
    return fresh


def _require_invited(invitation: Invitation, user) -> None:
    if not invitation.is_for(user):
        raise CollaborationError(
            _("Este convite foi enviado para outro e-mail. Entre com a conta de %(email)s.")
            % {"email": invitation.email}
        )


def _close(invitation: Invitation, status: str, **fields) -> Invitation:
    for name, value in {"status": status, **fields}.items():
        setattr(invitation, name, value)
    invitation.save()
    return invitation


def accept_invitation(invitation: Invitation, *, user) -> Membership:
    """Transforma o convite em papel. Exige a conta com o mesmo e-mail (D-013)."""
    expire_invitations()
    with transaction.atomic():
        # A mesma ordem de travas do restante: primeiro o alvo, depois o convite.
        target = _lock(invitation.target)
        invitation = _open_invitation(invitation)
        _require_invited(invitation, user)
        if target.is_deleted:
            raise CollaborationError(_("O conteúdo deste convite não está mais disponível."))
        membership, created = Membership.objects.get_or_create(
            **_link(target), user=user, defaults={"role": invitation.role}
        )
        # Já era membro (adicionado enquanto o convite esperava): nunca perde papel.
        if not created and Role(invitation.role).rank > Role(membership.role).rank:
            membership.role = invitation.role
            membership.save(update_fields=["role", "updated_at"])
        _close(invitation, Invitation.Status.ACCEPTED, accepted_by=user)
        return membership


def decline_invitation(invitation: Invitation, *, user) -> Invitation:
    expire_invitations()
    with transaction.atomic():
        invitation = _open_invitation(invitation)
        _require_invited(invitation, user)
        return _close(invitation, Invitation.Status.DECLINED)


def cancel_invitation(invitation: Invitation, *, by) -> Invitation:
    expire_invitations()
    with transaction.atomic():
        _require_manage(by, invitation.target, invitation.role)
        return _close(_open_invitation(invitation), Invitation.Status.CANCELLED)


def resend_invitation(invitation: Invitation, *, by) -> Invitation:
    """Renova o prazo por mais 7 dias, com o mesmo link. O e-mail é enviado pela view."""
    expire_invitations()
    with transaction.atomic():
        _require_manage(by, invitation.target, invitation.role)
        invitation = _open_invitation(invitation)
        invitation.expires_at = invitation_deadline()
        invitation.save(update_fields=["expires_at", "updated_at"])
        return invitation
