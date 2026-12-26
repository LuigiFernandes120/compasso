"""
Regras da divisão de direitos.

Estados: rascunho → aguardando aceite → ativa → substituída. Uma recusa (ou a retirada do
envio) volta ao rascunho; sem ninguém para aceitar, o rascunho vai direto a ativa.

Toda operação trava a **composição**: envios, respostas e ativações da mesma música
acontecem um de cada vez, e dois aceites simultâneos não ativam a divisão duas vezes.
"""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.compositions.models import Composition
from apps.profiles.models import Participant
from apps.projects.models import ActivityLog
from apps.projects.permissions import Action, require
from apps.projects.services import log_activity

from .models import FULL, MIN_PERCENTAGE, RightsShare, RightsSplit

Status = RightsSplit.Status
Acceptance = RightsShare.Acceptance
Verb = ActivityLog.Verb


class RightsError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


class ShareData(NamedTuple):
    participant: Participant
    role: str
    percentage: Decimal


# --- Consulta de vigência --------------------------------------------------------------


def split_for(composition, kind: str, on_date: date) -> RightsSplit | None:
    """Divisão que vale na data: a ativa mais recente que já começou, ou `None`."""
    return (
        RightsSplit.objects.filter(
            composition=composition, kind=kind, status=Status.ACTIVE, effective_from__lte=on_date
        )
        .order_by("-effective_from")
        .first()
    )


# --- Apoio -----------------------------------------------------------------------------


def _lock_composition(pk) -> Composition:
    # `objects`: com a composição na lixeira, as divisões não mudam.
    composition = Composition.objects.select_for_update().filter(pk=pk).first()
    if composition is None:
        raise RightsError(_("Esta composição não está mais disponível."))
    return composition


def _lock(split: RightsSplit, *statuses) -> RightsSplit:
    """Trava a composição e relê a divisão, que precisa estar num dos `statuses`."""
    composition = _lock_composition(split.composition_id)
    split = RightsSplit.objects.filter(pk=split.pk).first()
    if split is None:
        raise RightsError(_("Esta divisão não existe mais."))
    split.composition = composition
    if split.status not in statuses:
        raise RightsError(
            _("Uma divisão na situação “%(status)s” não permite esta ação.")
            % {"status": split.get_status_display()}
        )
    return split


def _log(by, verb, template: str, split: RightsSplit) -> None:
    """
    Sem percentuais nem nomes além do de quem agiu; `data` liga o evento à divisão, para a linha do
    tempo. Só quem pode ver direitos lê estes eventos (`ActivityLogQuerySet.visible_to`).
    """
    kind = split.get_kind_display().lower()
    log_activity(
        by, verb, template % {"kind": kind}, composition=split.composition, data={"split": split.pk}
    )


def allowed_participants(user, composition):
    """
    Quem `user` pode pôr na divisão: os participantes que cadastrou e os que já estão nos
    créditos ou em outra divisão desta composição, cadastrados por colegas.
    """
    mine = Participant.objects.filter(created_by=user)
    credited = Participant.objects.filter(credits__composition=composition)
    sharing = Participant.objects.filter(rights_shares__split__composition=composition)
    return Participant.objects.filter(
        pk__in=mine.values("pk").union(credited.values("pk"), sharing.values("pk"))
    )


def _clean_shares(shares: Iterable[ShareData], composition, by) -> list[ShareData]:
    """Regras que valem já no rascunho; a soma só é cobrada no envio."""
    shares = [ShareData(*share) for share in shares]
    seen = set()
    for participant, role, percentage in shares:
        if not isinstance(percentage, Decimal):
            raise TypeError("Percentual precisa ser Decimal (AGENTS.md §4).")
        if role not in RightsShare.Role.values:
            raise RightsError(_("Papel inválido."))
        # `is_finite` antes: comparar com NaN levanta exceção.
        if not percentage.is_finite() or not MIN_PERCENTAGE <= percentage <= FULL:
            raise RightsError(_("Cada percentual precisa ficar entre 0,01 e 100,00."))
        if percentage != percentage.quantize(MIN_PERCENTAGE):
            raise RightsError(_("Use no máximo duas casas decimais."))
        if (participant.pk, role) in seen:
            raise RightsError(
                _("%(name)s aparece duas vezes com o mesmo papel.") % {"name": participant.name}
            )
        seen.add((participant.pk, role))
    wanted = {share.participant.pk for share in shares}
    if allowed_participants(by, composition).filter(pk__in=wanted).count() != len(wanted):
        raise RightsError(_("Escolha só participantes que você cadastrou ou já citados na música."))
    return shares


def _save_shares(split: RightsSplit, shares: list[ShareData]) -> None:
    split.shares.all().delete()
    RightsShare.objects.bulk_create(RightsShare(split=split, **share._asdict()) for share in shares)


# --- Rascunho --------------------------------------------------------------------------


@transaction.atomic
def create_draft(composition, kind: str, effective_from: date, shares, user) -> RightsSplit:
    composition = _lock_composition(composition.pk)
    require(user, Action.EDIT_RIGHTS, composition)
    if kind not in RightsSplit.Kind.values:
        raise RightsError(_("Tipo de divisão inválido."))
    shares = _clean_shares(shares, composition, user)
    split = RightsSplit.objects.create(
        composition=composition, kind=kind, effective_from=effective_from, created_by=user
    )
    _save_shares(split, shares)
    _log(user, Verb.RIGHTS_CREATED, _("criou um rascunho da divisão de direitos (%(kind)s)"), split)
    return split


@transaction.atomic
def update_draft(split: RightsSplit, effective_from: date, shares, user) -> RightsSplit:
    """Troca data e participações. As respostas do envio anterior ficam só nos eventos."""
    split = _lock(split, Status.DRAFT)
    require(user, Action.EDIT_RIGHTS, split.composition)
    shares = _clean_shares(shares, split.composition, user)
    split.effective_from = effective_from
    split.save(update_fields=["effective_from", "updated_at"])
    _save_shares(split, shares)
    _log(
        user, Verb.RIGHTS_UPDATED, _("alterou o rascunho da divisão de direitos (%(kind)s)"), split
    )
    return split


@transaction.atomic
def delete_draft(split: RightsSplit, user) -> None:
    split = _lock(split, Status.DRAFT)
    require(user, Action.EDIT_RIGHTS, split.composition)
    _log(
        user, Verb.RIGHTS_DELETED, _("excluiu um rascunho da divisão de direitos (%(kind)s)"), split
    )
    split.delete()


# --- Envio e respostas -----------------------------------------------------------------


@transaction.atomic
def submit_split(split: RightsSplit, user) -> RightsSplit:
    """Envia para aceite; sem nenhum titular com conta, a divisão já fica ativa."""
    split = _lock(split, Status.DRAFT)
    require(user, Action.EDIT_RIGHTS, split.composition)
    shares = list(split.shares.select_related("participant__user"))
    if not shares:
        raise RightsError(_("Inclua ao menos um participante."))
    if split.total != FULL:
        # Decimal com duas casas, sem tolerância: 99,99 não é 100.
        difference = FULL - split.total
        template = _("faltam %(value)s%%") if difference > 0 else _("sobram %(value)s%%")
        raise RightsError(
            _("Os percentuais precisam somar 100%%: %(difference)s.")
            % {"difference": template % {"value": f"{abs(difference):.2f}".replace(".", ",")}}
        )
    waiting = RightsSplit.objects.filter(
        composition=split.composition,
        kind=split.kind,
        effective_from=split.effective_from,
        status=Status.PENDING,
    )
    if waiting.exists():
        raise RightsError(
            _("Já há uma divisão deste tipo, com a mesma data, aguardando aceite. Retire-a antes.")
        )
    for share in shares:
        account = share.participant.user
        # Uma conta desativada não teria como responder.
        can_respond = account is not None and account.is_active
        share.acceptance = Acceptance.PENDING if can_respond else Acceptance.NOT_APPLICABLE
        share.responded_at = None
    RightsShare.objects.bulk_update(shares, ["acceptance", "responded_at"])
    _log(user, Verb.RIGHTS_SUBMITTED, _("enviou a divisão de direitos (%(kind)s)"), split)
    if any(share.acceptance == Acceptance.PENDING for share in shares):
        _set_status(split, Status.PENDING)
    else:
        _activate(split, user)
    return split


def _set_status(split: RightsSplit, status: str) -> None:
    split.status = status
    split.save(update_fields=["status", "updated_at"])


def _activate(split: RightsSplit, by) -> None:
    # Só a de mesma data é substituída: as outras valem em períodos diferentes.
    RightsSplit.objects.filter(
        composition=split.composition,
        kind=split.kind,
        effective_from=split.effective_from,
        status=Status.ACTIVE,
    ).update(status=Status.SUPERSEDED, updated_at=timezone.now())
    _set_status(split, Status.ACTIVE)
    _log(
        by,
        Verb.RIGHTS_ACTIVATED,
        _("concluiu a divisão de direitos (%(kind)s), agora ativa"),
        split,
    )


@transaction.atomic
def withdraw_split(split: RightsSplit, user) -> RightsSplit:
    """Desiste do envio e volta ao rascunho; sem isso, quem não responde travaria a divisão."""
    split = _lock(split, Status.PENDING)
    require(user, Action.EDIT_RIGHTS, split.composition)
    _set_status(split, Status.DRAFT)
    _log(user, Verb.RIGHTS_WITHDRAWN, _("retirou o envio da divisão de direitos (%(kind)s)"), split)
    return split


@transaction.atomic
def respond_share(share: RightsShare, user, accept: bool) -> RightsShare:
    """
    Resposta do titular, que não precisa ter papel na composição. Uma recusa devolve a
    divisão inteira ao rascunho; o último aceite a ativa.
    """
    split = _lock(share.split, Status.PENDING)
    share = split.shares.select_related("participant").filter(pk=share.pk).first()
    if share is None:
        raise RightsError(_("Esta divisão não existe mais."))
    if share.participant.user_id != user.pk:
        raise PermissionDenied
    if share.acceptance != Acceptance.PENDING:
        raise RightsError(_("Você já respondeu a esta participação."))
    share.split = split
    share.acceptance = Acceptance.ACCEPTED if accept else Acceptance.DECLINED
    share.responded_at = timezone.now()
    share.save(update_fields=["acceptance", "responded_at", "updated_at"])
    if not accept:
        _log(user, Verb.RIGHTS_DECLINED, _("recusou a divisão de direitos (%(kind)s)"), split)
        _set_status(split, Status.DRAFT)
        return share
    _log(user, Verb.RIGHTS_ACCEPTED, _("aceitou a divisão de direitos (%(kind)s)"), split)
    if not split.shares.filter(acceptance=Acceptance.PENDING).exists():
        _activate(split, user)
    return share
