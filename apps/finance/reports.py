"""
Relatórios financeiros: somas em `Decimal` sobre consultas já filtradas por permissão.

As receitas em dólar entram convertidas pela cotação de cada lançamento; as despesas são
sempre em reais.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import QuerySet, Sum
from django.db.models.functions import TruncMonth
from django.utils.translation import gettext as _

from apps.core.charts import money_chart
from apps.streaming.periods import Granularity, iter_periods, short_label

from .models import ExpenseCategory
from .scopes import Scope

ZERO = Decimal("0.00")
# Tom fixo por categoria (`--cp-chart-*`): filtrar não troca a cor de ninguém.
CATEGORY_COLORS = dict(zip(ExpenseCategory.values, ("1", "2", "3", "4", "5", "other"), strict=True))


@dataclass(frozen=True)
class Period:
    start: date | None = None
    end: date | None = None

    def apply(self, queryset: QuerySet, field: str) -> QuerySet:
        limits = {f"{field}__gte": self.start, f"{field}__lte": self.end}
        return queryset.filter(**{name: value for name, value in limits.items() if value})


ALWAYS = Period()


def _percent(part: Decimal, whole: Decimal) -> Decimal | None:
    if not whole:
        return None
    return (part * 100 / whole).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _total(queryset: QuerySet, field: str) -> Decimal:
    return queryset.aggregate(total=Sum(field, default=ZERO))["total"]


# --- Saldo -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Balance:
    revenue: Decimal
    expenses: Decimal
    receivable: Decimal | None  # `None` fora do escopo pessoal

    @property
    def balance(self) -> Decimal:
        return self.revenue - self.expenses

    @property
    def roi(self) -> Decimal | None:
        """Retorno em %: (receita - despesas) ÷ despesas. Sem despesas, não existe."""
        return _percent(self.balance, self.expenses)


def balance(scope: Scope, period: Period = ALWAYS) -> Balance:
    receivable = None
    if scope.receivable is not None:
        pending = period.apply(scope.receivable, "entry__period_start")
        receivable = _total(pending, "amount_brl")
    return Balance(
        revenue=_total(period.apply(scope.income, scope.income_date), "amount_brl"),
        expenses=_total(period.apply(scope.expenses, "date"), "amount"),
        receivable=receivable,
    )


# --- Agrupamentos ----------------------------------------------------------------------


def expenses_by_category(expenses: QuerySet) -> list[tuple[str, Decimal]]:
    """Só as categorias com gasto, na ordem fixa das categorias."""
    totals = dict(
        expenses.order_by()
        .values("category")
        .annotate(t=Sum("amount"))
        .values_list("category", "t")
    )
    return [(value, totals[value]) for value in ExpenseCategory.values if value in totals]


def _by_month(queryset: QuerySet, day: str, amount: str) -> dict[date, Decimal]:
    months = queryset.order_by().annotate(month=TruncMonth(day)).values("month")
    return dict(months.annotate(total=Sum(amount)).values_list("month", "total"))


def expenses_by_month(expenses: QuerySet) -> dict[date, Decimal]:
    return _by_month(expenses, "date", "amount")


@dataclass(frozen=True)
class Month:
    start: date
    revenue: Decimal
    expenses: Decimal
    accumulated: Decimal

    @property
    def label(self) -> str:
        return short_label(self.start, Granularity.MONTH)

    @property
    def balance(self) -> Decimal:
        return self.revenue - self.expenses


def monthly(scope: Scope, period: Period = ALWAYS) -> list[Month]:
    """
    Do primeiro ao último mês com movimento, sem pular nenhum: mês parado vale zero.

    O acumulado começa em zero no início do período escolhido.
    """
    income = _by_month(
        period.apply(scope.income, scope.income_date), scope.income_date, "amount_brl"
    )
    spent = expenses_by_month(period.apply(scope.expenses, "date"))
    active = [*income, *spent]
    if not active:
        return []
    rows, accumulated = [], ZERO
    for start in iter_periods(min(active), max(active), Granularity.MONTH):
        revenue, expenses = income.get(start, ZERO), spent.get(start, ZERO)
        accumulated += revenue - expenses
        rows.append(Month(start, revenue, expenses, accumulated))
    return rows


# --- Orçamento do lançamento -----------------------------------------------------------


@dataclass(frozen=True)
class BudgetLine:
    category: str  # vazio na linha de total
    planned: Decimal | None
    actual: Decimal

    @property
    def label(self) -> str:
        return ExpenseCategory(self.category).label if self.category else _("Total")

    @property
    def variation(self) -> Decimal | None:
        return None if self.planned is None else self.actual - self.planned

    @property
    def variation_percent(self) -> Decimal | None:
        return None if self.planned is None else _percent(self.variation, self.planned)

    @property
    def over_budget(self) -> bool:
        return self.planned is not None and self.actual > self.planned

    @property
    def progress(self) -> int:
        """Largura da barra, de 0 a 100."""
        if not self.planned:
            return 100 if self.over_budget else 0
        return min(int(self.actual * 100 / self.planned), 100)


def budget_vs_actual(release) -> tuple[list[BudgetLine], BudgetLine]:
    """Uma linha por categoria, com ou sem previsão, e o total."""
    planned = dict(release.budgets.values_list("category", "planned_amount"))
    actual = dict(expenses_by_category(release.expenses.all()))
    lines = [
        BudgetLine(category, planned.get(category), actual.get(category, ZERO))
        for category in ExpenseCategory.values
    ]
    total = sum(planned.values(), ZERO) if planned else None
    return lines, BudgetLine("", total, sum(actual.values(), ZERO))


# --- Gráficos --------------------------------------------------------------------------


def _categories(scope, period):
    rows = expenses_by_category(period.apply(scope.expenses, "date"))
    return money_chart(
        "doughnut",
        _("Despesas por categoria"),
        _("Despesas"),
        [(str(ExpenseCategory(value).label), total) for value, total in rows],
        colors=[CATEGORY_COLORS[value] for value, _total in rows],
    )


def _months(scope, period):
    totals = expenses_by_month(period.apply(scope.expenses, "date"))
    months = iter_periods(min(totals), max(totals), Granularity.MONTH) if totals else ()
    points = [(short_label(m, Granularity.MONTH), totals.get(m, ZERO)) for m in months]
    return money_chart("column", _("Despesas por mês"), _("Despesas"), points)


def _accumulated(scope, period):
    points = [(month.label, month.accumulated) for month in monthly(scope, period)]
    return money_chart("line", _("Saldo acumulado"), _("Saldo"), points)


CHARTS = {"categorias": _categories, "meses": _months, "saldo": _accumulated}
