"""
Regras da divisão de direitos, das receitas e dos pagamentos.

Estados da divisão: rascunho → aguardando aceite → ativa → substituída. Uma recusa (ou a retirada do
envio) volta ao rascunho; sem ninguém para aceitar, o rascunho vai direto a ativa.

Toda operação trava a **composição**: envios, respostas e ativações da mesma música
acontecem um de cada vez, e dois aceites simultâneos não ativam a divisão duas vezes. Vale
também para receitas: ninguém recalcula os valores enquanto outra pessoa marca um pagamento.
"""

from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.compositions.models import Composition
from apps.compositions.uploads import validate_receipt
from apps.core.http import clean_file_name
from apps.core.templatetags.core_tags import date_br
from apps.notifications import events
from apps.profiles.models import Participant
from apps.projects.models import ActivityLog
from apps.projects.permissions import Action, require
from apps.projects.services import log_activity

from .allocation import allocate
from .models import (
    FULL,
    MIN_PERCENTAGE,
    Currency,
    RevenueDistribution,
    RevenueEntry,
    RightsShare,
    RightsSplit,
)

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
        events.rights_requested(split, by=user)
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
    events.rights_answered(split, by=user, accepted=accept)
    if not accept:
        _log(user, Verb.RIGHTS_DECLINED, _("recusou a divisão de direitos (%(kind)s)"), split)
        _set_status(split, Status.DRAFT)
        return share
    _log(user, Verb.RIGHTS_ACCEPTED, _("aceitou a divisão de direitos (%(kind)s)"), split)
    if not split.shares.filter(acceptance=Acceptance.PENDING).exists():
        _activate(split, user)
    return share


@transaction.atomic
def return_pending_splits(user) -> None:
    """
    `user` vai excluir a conta: as divisões que esperam a resposta dele voltam a rascunho.

    Paradas, elas nunca seriam concluídas; ativá-las sem o aceite não seria correto. Quem
    administra a música reenvia, e o titular já conta como alguém sem conta.
    """
    waiting = RightsSplit.objects.filter(
        status=Status.PENDING,
        shares__participant__user=user,
        shares__acceptance=Acceptance.PENDING,
    )
    for split in waiting.distinct():
        # `all_objects`: a música pode estar na lixeira e ser restaurada depois.
        Composition.all_objects.select_for_update().get(pk=split.composition_id)
        _set_status(split, Status.DRAFT)


# --- Receitas --------------------------------------------------------------------------

CENT = Decimal("0.01")
# Teto de DecimalField(14, 2): acima dele, o banco recusaria com um erro interno.
MAX_AMOUNT = Decimal("999999999999.99")
SPLIT_KIND = {
    RevenueEntry.Type.MASTER: RightsSplit.Kind.MASTER,
    RevenueEntry.Type.PUBLISHING: RightsSplit.Kind.AUTHORSHIP,
}


class RevenueData(NamedTuple):
    """O que define os valores e a divisão de uma receita (tudo, menos as notas)."""

    revenue_type: str
    platform: object | None
    period_start: date
    period_end: date
    gross: Decimal
    distributor_fee: Decimal = Decimal("0.00")
    taxes: Decimal = Decimal("0.00")
    currency: str = Currency.BRL
    exchange_rate: Decimal | None = None

    @property
    def net(self) -> Decimal:
        return self.gross - self.distributor_fee - self.taxes


class Part(NamedTuple):
    participant: Participant
    percentage: Decimal
    amount: Decimal
    amount_brl: Decimal


def _check_revenue(data: RevenueData) -> None:
    if data.revenue_type not in RevenueEntry.Type.values or data.currency not in Currency.values:
        raise RightsError(_("Tipo de receita ou moeda inválidos."))
    if data.period_end < data.period_start:
        raise RightsError(_("O fim do período não pode vir antes do início."))
    for value in (data.gross, data.distributor_fee, data.taxes):
        if not isinstance(value, Decimal):
            raise TypeError("Dinheiro precisa ser Decimal (AGENTS.md §4).")
        if not value.is_finite() or not 0 <= value <= MAX_AMOUNT or value != value.quantize(CENT):
            raise RightsError(_("Informe valores positivos, com até duas casas decimais."))
    if data.net < 0:
        raise RightsError(_("Taxas e impostos não podem passar do valor bruto."))
    if data.currency == Currency.BRL:
        if data.exchange_rate is not None:
            raise RightsError(_("A cotação só se aplica a receitas em dólar."))
    elif data.exchange_rate is None or not data.exchange_rate > 0:
        raise RightsError(_("Informe a cotação do dólar."))
    elif data.net * data.exchange_rate > MAX_AMOUNT:
        raise RightsError(_("O valor em reais é grande demais."))


def calculate(composition, data: RevenueData) -> list[Part]:
    """
    Quanto cada titular recebe, pela divisão que vale no **início** do período.

    Não grava nada: é a mesma conta na prévia e no lançamento.
    """
    _check_revenue(data)
    kind = SPLIT_KIND[data.revenue_type]
    split = split_for(composition, kind, data.period_start)
    if split is None:
        raise RightsError(
            _(
                "Defina a divisão de direitos antes de lançar receita: "
                "não há divisão ativa (%(kind)s) em %(date)s."
            )
            % {"kind": RightsSplit.Kind(kind).label.lower(), "date": date_br(data.period_start)}
        )
    people, percentages = {}, {}
    for share in split.shares.select_related("participant"):
        # Quem tem dois papéis recebe um pagamento só.
        key = share.participant_id
        people[key] = share.participant
        percentages[key] = percentages.get(key, Decimal("0.00")) + share.percentage
    rate = data.exchange_rate or Decimal(1)
    return [
        Part(
            people[key],
            percentages[key],
            amount,
            (amount * rate).quantize(CENT, rounding=ROUND_HALF_UP),
        )
        for key, amount in allocate(data.net, percentages.items()).items()
    ]


def _save_parts(entry: RevenueEntry, parts: list[Part]) -> None:
    entry.distributions.all().delete()
    RevenueDistribution.objects.bulk_create(
        RevenueDistribution(entry=entry, **part._asdict()) for part in parts
    )


@transaction.atomic
def register_revenue(composition, data: RevenueData, *, notes: str = "", user) -> RevenueEntry:
    composition = _lock_composition(composition.pk)
    require(user, Action.EDIT_FINANCE, composition)
    parts = calculate(composition, data)
    entry = RevenueEntry.objects.create(
        composition=composition, **data._asdict(), net=data.net, notes=notes, created_by=user
    )
    _save_parts(entry, parts)
    return entry


def _lock_entry(entry_pk: int, composition_pk: int, user) -> RevenueEntry:
    composition = _lock_composition(composition_pk)
    require(user, Action.EDIT_FINANCE, composition)
    entry = RevenueEntry.objects.filter(pk=entry_pk).select_related("platform").first()
    if entry is None:
        raise RightsError(_("Esta receita não existe mais."))
    entry.composition = composition
    return entry


def has_payments(entry: RevenueEntry) -> bool:
    return entry.distributions.filter(status=RevenueDistribution.Status.PAID).exists()


@transaction.atomic
def update_revenue(entry: RevenueEntry, data: RevenueData, *, notes: str = "", user):
    """
    Corrige a receita e refaz a divisão. Depois de um pagamento, só as notas mudam.

    Se os valores não mudaram, a divisão gravada fica como está: refazê-la por causa de uma
    nota poderia trocar os valores por uma divisão mais nova sem ninguém pedir.
    """
    entry = _lock_entry(entry.pk, entry.composition_id, user)
    current = RevenueData(*(getattr(entry, field) for field in RevenueData._fields))
    if data != current:
        if has_payments(entry):
            raise RightsError(
                _("Esta receita já tem pagamento: só as notas podem mudar. Desfaça-o antes.")
            )
        parts = calculate(entry.composition, data)
        for field, value in data._asdict().items():
            setattr(entry, field, value)
        entry.net = data.net
        _save_parts(entry, parts)
    entry.notes = notes
    entry.save()
    return entry


@transaction.atomic
def delete_revenue(entry: RevenueEntry, user) -> None:
    entry = _lock_entry(entry.pk, entry.composition_id, user)
    if has_payments(entry):
        raise RightsError(_("Esta receita já tem pagamento. Desfaça-o antes de excluir."))
    entry.delete()


# --- Pagamentos ------------------------------------------------------------------------


def _lock_distribution(distribution: RevenueDistribution, user) -> RevenueDistribution:
    entry = _lock_entry(distribution.entry_id, distribution.entry.composition_id, user)
    found = entry.distributions.filter(pk=distribution.pk).first()
    if found is None:
        # Editar a receita recria as partes.
        raise RightsError(_("Os valores desta receita mudaram. Confira-os de novo."))
    return found


@transaction.atomic
def mark_paid(distribution: RevenueDistribution, paid_at: date, *, receipt=None, user):
    """Registra o pagamento feito por fora; o Compasso não movimenta dinheiro."""
    distribution = _lock_distribution(distribution, user)
    if distribution.is_paid:
        raise RightsError(_("Esta parte já está marcada como paga."))
    if paid_at > timezone.localdate():
        raise RightsError(_("A data do pagamento não pode estar no futuro."))
    if receipt is not None:
        try:
            validate_receipt(receipt)
        except ValidationError as exc:
            raise RightsError(" ".join(exc.messages)) from exc
        distribution.receipt = receipt
        distribution.receipt_name = clean_file_name(receipt.name)
    distribution.status = RevenueDistribution.Status.PAID
    distribution.paid_at = paid_at
    distribution.save()
    events.payment_made(distribution, by=user)
    return distribution


@transaction.atomic
def mark_unpaid(distribution: RevenueDistribution, *, user):
    """Desfaz o pagamento e apaga o comprovante, que deixa de comprovar algo."""
    distribution = _lock_distribution(distribution, user)
    if not distribution.is_paid:
        raise RightsError(_("Esta parte ainda não foi paga."))
    name, storage = distribution.receipt.name, distribution.receipt.storage
    distribution.status = RevenueDistribution.Status.PENDING
    distribution.paid_at = None
    distribution.receipt = ""
    distribution.receipt_name = ""
    distribution.save()
    if name:
        transaction.on_commit(lambda: storage.delete(name))
    return distribution
