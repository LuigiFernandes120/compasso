"""
O que gera aviso, e para quem.

Os serviços dos outros apps chamam estas funções dentro da transação deles. Cada uma só
roda depois do commit: se a ação for desfeita, ninguém é avisado. E nenhuma falha volta para
quem chamou, nem as da busca de destinatários.

Os textos nunca citam e-mails nem o conteúdo de comentários (que pode ser editado ou
apagado). Quem recebe um aviso sobre uma composição ainda precisa ter acesso a ela.
"""

import logging
from functools import wraps

from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from django.utils.translation import gettext as _

from apps.core.templatetags.core_tags import money
from apps.projects.permissions import Action, can, members_who_can

from .models import Notification
from .services import notify, notify_many

logger = logging.getLogger(__name__)
Kind = Notification.Kind


def after_commit(event):
    @wraps(event)
    def schedule(*args, **kwargs):
        def run():
            try:
                event(*args, **kwargs)
            except Exception:
                logger.exception("Falha no aviso %s.", event.__name__)

        transaction.on_commit(run)

    return schedule


def _name(user) -> str:
    # Import local: `projects.services` importa este módulo.
    from apps.projects.services import person_name

    return person_name(user)


def _tab(composition, slug: str) -> str:
    return reverse("compositions:tab", args=[composition.pk, slug])


# --- Tarefas e etapas ------------------------------------------------------------------


@after_commit
def task_assigned(task, *, by):
    notify(
        task.assignee,
        Kind.TASK_ASSIGNED,
        _("%(name)s atribuiu a você a tarefa “%(task)s”") % {"name": _name(by), "task": task.title},
        task.composition.title,
        task.get_absolute_url(),
        actor=by,
    )


@after_commit
def task_completed(task, *, by):
    people = list(members_who_can(Action.MANAGE_MEMBERS, task.composition))
    # Quem criou a tarefa pode ter perdido o acesso desde então.
    if can(task.created_by, Action.VIEW, task.composition):
        people.append(task.created_by)
    notify_many(
        people,
        Kind.TASK_DONE,
        _("%(name)s concluiu a tarefa “%(task)s”") % {"name": _name(by), "task": task.title},
        task.composition.title,
        task.get_absolute_url(),
        actor=by,
    )


@after_commit
def stage_changed(change, *, by):
    composition = change.composition
    notify_many(
        members_who_can(Action.EDIT, composition),
        Kind.STAGE_CHANGED,
        _("%(name)s mudou a etapa de “%(title)s”")
        % {"name": _name(by), "title": composition.title},
        f"{change.get_from_stage_display()} → {change.get_to_stage_display()}",
        _tab(composition, "fluxo"),
        actor=by,
    )


# --- Colaboração -----------------------------------------------------------------------


@after_commit
def invited(invitation, *, by):
    """
    Sem o link nem o nome do conteúdo: eles só chegam por e-mail (DA-051). O cadastro não
    confirma o endereço, e a conta com o e-mail convidado pode ser de outra pessoa.
    """
    user = get_user_model().objects.filter(email__iexact=invitation.email).first()
    if user is None:
        return
    title = (
        _("%(name)s convidou você para um projeto")
        if invitation.project_id
        else _("%(name)s convidou você para uma composição")
    )
    notify(
        user,
        Kind.INVITATION,
        title % {"name": _name(by)},
        _("Para responder, abra o link que enviamos para o seu e-mail."),
        actor=by,
    )


@after_commit
def commented(comment, target, composition, *, by):
    if target == composition:
        body, url = "", _tab(composition, "comentarios")
    elif comment.target_type == comment.TargetType.TASK:
        body, url = _("Na tarefa “%(title)s”"), target.get_absolute_url()
    else:
        body, url = _("No arquivo “%(title)s”"), _tab(composition, "arquivos")
    notify_many(
        members_who_can(Action.COMMENT, composition),
        Kind.COMMENT,
        _("%(name)s comentou em “%(title)s”") % {"name": _name(by), "title": composition.title},
        body and body % {"title": target.title},
        url,
        actor=by,
    )


# --- Empresários -----------------------------------------------------------------------


@after_commit
def manager_invited(link, *, by):
    notify(
        link.manager,
        Kind.MANAGER_INVITED,
        _("%(name)s quer você como empresário(a) de “%(artist)s”")
        % {"name": _name(by), "artist": link.artist_profile},
        _("Aceite ou recuse o vínculo."),
        reverse("profiles:manager_links"),
        actor=by,
    )


def _owners(artist):
    return get_user_model().objects.filter(
        artist_memberships__artist_profile=artist, artist_memberships__role="owner"
    )


@after_commit
def manager_answered(link, *, by):
    artist = link.artist_profile
    title = (
        _("%(name)s aceitou o vínculo com “%(artist)s”")
        if link.status == link.Status.ACTIVE
        else _("%(name)s recusou o vínculo com “%(artist)s”")
    )
    notify_many(
        _owners(artist),
        Kind.MANAGER_ANSWERED,
        title % {"name": _name(by), "artist": artist},
        url=reverse("profiles:artist_links", args=[artist.pk]),
        actor=by,
    )


# --- Moderação da página pública -------------------------------------------------------


def _moderated(artist, title: str, body: str) -> None:
    # Sem `actor`: quem modera pode ser o próprio responsável, e o aviso vale do mesmo jeito.
    # O nome de quem moderou também não aparece.
    url = "" if artist.is_deleted else reverse("profiles:artist_public", args=[artist.pk])
    notify_many(_owners(artist), Kind.MODERATION, title % {"artist": artist}, body, url)


@after_commit
def artist_hidden(artist, *, by):
    _moderated(
        artist,
        _("O perfil público de “%(artist)s” foi ocultado pela moderação"),
        artist.moderation_note,
    )


@after_commit
def artist_unhidden(artist, *, by):
    _moderated(
        artist,
        _("O perfil de “%(artist)s” foi liberado pela moderação"),
        _("Você já pode publicá-lo de novo."),
    )


# --- Direitos e pagamentos -------------------------------------------------------------


@after_commit
def rights_requested(split, *, by):
    """Titulares com conta, que não precisam ter papel na composição."""
    people = get_user_model().objects.filter(
        participants__rights_shares__split=split,
        participants__rights_shares__acceptance="pending",
    )
    notify_many(
        people,
        Kind.RIGHTS_REQUESTED,
        _("%(name)s pede seu aceite na divisão de direitos de “%(title)s”")
        % {"name": _name(by), "title": split.composition.title},
        split.get_kind_display(),
        reverse("rights:overview"),
        actor=by,
    )


@after_commit
def rights_answered(split, *, by, accepted: bool):
    if not can(split.created_by, Action.VIEW_RIGHTS, split.composition):
        return
    title = (
        _("%(name)s aceitou a divisão de direitos de “%(title)s”")
        if accepted
        else _("%(name)s recusou a divisão de direitos de “%(title)s”")
    )
    notify(
        split.created_by,
        Kind.RIGHTS_ANSWERED,
        title % {"name": _name(by), "title": split.composition.title},
        split.get_kind_display(),
        _tab(split.composition, "direitos"),
        actor=by,
    )


@after_commit
def payment_made(distribution, *, by):
    user = distribution.participant.user
    if user is None:
        return
    entry = distribution.entry
    notify(
        user,
        Kind.PAYMENT,
        _("Pagamento de “%(title)s” registrado") % {"title": entry.composition.title},
        money(distribution.amount, entry.currency),
        reverse("rights:earnings"),
        actor=by,
    )
