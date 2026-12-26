"""Regras de despesas e orçamento. As mensagens de erro são as da tela."""

from datetime import date
from decimal import Decimal
from typing import NamedTuple

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.compositions.models import Composition
from apps.compositions.uploads import validate_receipt
from apps.core.http import clean_file_name
from apps.profiles.models import Participant
from apps.projects.models import ActivityLog, Project
from apps.projects.permissions import Action, can, require
from apps.projects.services import log_activity
from apps.releases.models import Release
from apps.releases.permissions import ReleaseAction

from .models import Budget, Expense, ExpenseCategory
from .permissions import TARGET_ACTIONS, ExpenseAction

Verb = ActivityLog.Verb
MAX_AMOUNT = Decimal("999999999999.99")
FIRST_DATE = date(2000, 1, 1)


class FinanceError(Exception):
    """Operação recusada por uma regra de negócio; `str(exc)` é a mensagem para a tela."""


class ExpenseData(NamedTuple):
    scope: str
    category: str
    description: str
    amount: Decimal
    date: date
    release: Release | None = None
    project: Project | None = None
    composition: Composition | None = None
    paid_to: Participant | None = None


def _check_amount(value: Decimal, *, minimum: str) -> None:
    if not isinstance(value, Decimal):
        raise TypeError("Dinheiro precisa ser Decimal (AGENTS.md §4).")
    if not value.is_finite() or not Decimal(minimum) <= value <= MAX_AMOUNT:
        raise FinanceError(_("Informe um valor válido."))
    if value != value.quantize(Decimal("0.01")):
        raise FinanceError(_("Use no máximo duas casas decimais."))


def _check(expense: Expense, user, *, previous: ExpenseData | None = None) -> None:
    """Confere a despesa já preenchida, inclusive se `user` pode lançar no alvo escolhido."""
    _check_amount(expense.amount, minimum="0.01")
    if not FIRST_DATE <= expense.date <= timezone.localdate():
        raise FinanceError(_("A data precisa ficar entre 01/01/2000 e hoje."))
    try:
        # Escopo × alvo, categoria e tamanho dos textos.
        # Sem as restrições do banco: `clean` já cobre as duas, com mensagens melhores.
        expense.full_clean(exclude=["receipt", "receipt_name"], validate_constraints=False)
    except ValidationError as exc:
        raise FinanceError(" ".join(exc.messages)) from exc
    if expense.target:
        require(user, TARGET_ACTIONS[type(expense.target)][1], expense.target)
    song = expense.composition
    # O que já estava gravado vale mesmo que quem edita não o veja (outro administrador).
    kept_song = previous is not None and previous.composition == song
    if song and not kept_song and not can(user, Action.VIEW, song):
        raise FinanceError(_("Escolha uma música a que você tem acesso."))
    if song and expense.release and not expense.release.tracks.filter(composition=song).exists():
        raise FinanceError(_("Esta música não está no lançamento escolhido."))
    if song and expense.project and song.project_id != expense.project_id:
        raise FinanceError(_("Esta música não está no projeto escolhido."))
    person = expense.paid_to
    kept_person = previous is not None and previous.paid_to == person
    if person and not kept_person and person.created_by_id != user.pk:
        raise FinanceError(_("Escolha um participante que você cadastrou."))


def _attach(expense: Expense, receipt) -> None:
    try:
        validate_receipt(receipt)
    except ValidationError as exc:
        raise FinanceError(" ".join(exc.messages)) from exc
    expense.receipt = receipt
    expense.receipt_name = clean_file_name(receipt.name)


def _log(by, verb, template: str, expense: Expense) -> None:
    """
    Só despesas de projeto, e sem valores. As pessoais e as de lançamento apareceriam para
    quem vê a música, que não é quem vê essas despesas.
    """
    if expense.project_id:
        log_activity(by, verb, template % {"name": expense.description}, project=expense.project)


@transaction.atomic
def add_expense(data: ExpenseData, *, receipt=None, user) -> Expense:
    expense = Expense(owner=user, **data._asdict())
    _check(expense, user)
    if receipt:
        _attach(expense, receipt)
    expense.save()
    _log(user, Verb.EXPENSE_ADDED, _("registrou a despesa “%(name)s”"), expense)
    return expense


def _locked(expense: Expense, action: ExpenseAction, user) -> Expense:
    found = Expense.all_objects.select_for_update().filter(pk=expense.pk).first()
    if found is None:
        raise FinanceError(_("Esta despesa não existe mais."))
    require(user, action, found)
    return found


@transaction.atomic
def update_expense(
    expense: Expense, data: ExpenseData, *, receipt=None, remove_receipt=False, user
) -> Expense:
    """Um comprovante novo substitui o antigo, que sai do disco depois do commit."""
    expense = _locked(expense, ExpenseAction.EDIT, user)
    previous = ExpenseData(*(getattr(expense, field) for field in ExpenseData._fields))
    if data.scope == Expense.Scope.PERSONAL and expense.owner_id != user.pk:
        # Viraria uma despesa pessoal de outra pessoa.
        raise FinanceError(_("Só quem registrou a despesa pode torná-la pessoal."))
    for field, value in data._asdict().items():
        setattr(expense, field, value)
    _check(expense, user, previous=previous)
    old, storage = expense.receipt.name, expense.receipt.storage
    if receipt:
        _attach(expense, receipt)
    elif remove_receipt:
        expense.receipt, expense.receipt_name = "", ""
    expense.save()
    if old and old != expense.receipt.name:
        transaction.on_commit(lambda: storage.delete(old))
    _log(user, Verb.EXPENSE_UPDATED, _("alterou a despesa “%(name)s”"), expense)
    return expense


@transaction.atomic
def trash_expense(expense: Expense, *, user) -> None:
    expense = _locked(expense, ExpenseAction.EDIT, user)
    expense.soft_delete()
    _log(user, Verb.EXPENSE_TRASHED, _("excluiu a despesa “%(name)s”"), expense)


@transaction.atomic
def restore_expense(expense: Expense, *, user) -> None:
    expense = _locked(expense, ExpenseAction.DELETE, user)
    expense.restore()
    _log(user, Verb.EXPENSE_RESTORED, _("restaurou a despesa “%(name)s”"), expense)


@transaction.atomic
def set_budget(release: Release, category: str, planned_amount: Decimal | None, *, user) -> None:
    """Grava o previsto da categoria; `None` volta a "sem previsão", que é diferente de zero."""
    require(user, ReleaseAction.EDIT_FINANCE, release)
    if category not in ExpenseCategory.values:
        raise FinanceError(_("Categoria inválida."))
    if planned_amount is None:
        Budget.objects.filter(release=release, category=category).delete()
        return
    _check_amount(planned_amount, minimum="0")
    Budget.objects.update_or_create(
        release=release, category=category, defaults={"planned_amount": planned_amount}
    )
