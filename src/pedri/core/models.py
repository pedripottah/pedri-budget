"""Domain models and strict integer VND parsing/formatting utilities."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

PeriodType = Literal["weekly", "monthly"]
TransactionType = Literal["expense", "income"]

_MULTIPLIERS: Final[dict[str, Decimal]] = {
    "": Decimal(1),
    "k": Decimal(1_000),
    "m": Decimal(1_000_000),
    "b": Decimal(1_000_000_000),
}

_CURRENCY_SUFFIX_RE: Final[re.Pattern[str]] = re.compile(r"\s*(?:₫|đ|vnd)$", re.IGNORECASE)
_SHORTHAND_RE: Final[re.Pattern[str]] = re.compile(r"^(.+?)\s*([kmb])?$", re.IGNORECASE)
_COMMA_NUM_RE: Final[re.Pattern[str]] = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
_PLAIN_NUM_RE: Final[re.Pattern[str]] = re.compile(r"^\d+(?:_\d+)*(?:\.\d+)?$")


def parse_vnd(raw: str | int) -> int:
    """Parse a VND amount strictly into a non-negative Python ``int``.

    Supported examples:
        - ``45000`` -> ``45000``
        - ``"45k"`` -> ``45000``
        - ``"1.5m"`` -> ``1500000``
        - ``"45,000"`` -> ``45000``
        - ``"45,000 ₫"`` -> ``45000``
        - ``"2B"`` -> ``2000000000``

    Rejects booleans, floats, negative values, malformed grouping, and fractional dong.
    """
    if isinstance(raw, bool):
        raise ValueError("Amount cannot be a boolean.")
    if isinstance(raw, float):
        raise ValueError("Amount cannot be a float; pass an integer or string.")
    if isinstance(raw, int):
        if raw < 0:
            raise ValueError(f"Amount must be non-negative, got {raw}.")
        return raw
    if not isinstance(raw, str):
        raise ValueError(f"Unsupported amount type: {type(raw).__name__}.")

    cleaned = raw.strip()
    if not cleaned:
        raise ValueError("Amount cannot be empty.")

    cleaned = _CURRENCY_SUFFIX_RE.sub("", cleaned).strip()
    if not cleaned:
        raise ValueError("Amount cannot be empty.")
    if cleaned.startswith("-"):
        raise ValueError(f"Amount must be non-negative, got {raw!r}.")
    if cleaned.startswith("+"):
        raise ValueError(f"Invalid amount format: {raw!r}.")

    match = _SHORTHAND_RE.match(cleaned)
    if not match:
        raise ValueError(f"Invalid VND amount: {raw!r}.")

    body, suffix = match.group(1).strip(), (match.group(2) or "").lower()
    if "," in body:
        if not _COMMA_NUM_RE.match(body):
            raise ValueError(f"Invalid thousands grouping in VND amount: {raw!r}.")
        num_str = body.replace(",", "")
    else:
        if not _PLAIN_NUM_RE.match(body):
            raise ValueError(f"Invalid VND amount: {raw!r}.")
        num_str = body.replace("_", "")

    try:
        value = Decimal(num_str) * _MULTIPLIERS[suffix]
    except InvalidOperation as exc:
        raise ValueError(f"Invalid VND amount: {raw!r}.") from exc

    if value != value.to_integral_value():
        raise ValueError(f"VND amount must resolve to a whole integer dong, got {raw!r}.")

    result = int(value)
    if result < 0:
        raise ValueError(f"Amount must be non-negative, got {raw!r}.")
    return result


def format_vnd(amount: int) -> str:
    """Format an integer VND amount for display (e.g. ``45000`` -> ``'45,000 ₫'``)."""
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise TypeError("format_vnd expects an int.")
    return f"{amount:,} ₫"


def _format_scaled_decimal(value: Decimal, suffix: str) -> str:
    quantized = value.quantize(Decimal("0.1"))
    text = format(quantized, "f")
    if text.endswith(".0"):
        text = text[:-2]
    return f"{text}{suffix}"


def format_vnd_compact(amount: int) -> str:
    """Format an integer VND amount compactly for tight chart axes (e.g. ``45k``, ``1.5M``)."""
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise TypeError("format_vnd_compact expects an int.")
    sign = "-" if amount < 0 else ""
    abs_val = Decimal(abs(amount))
    if abs_val >= Decimal(1_000_000_000):
        return f"{sign}{_format_scaled_decimal(abs_val / Decimal(1_000_000_000), 'B')}"
    if abs_val >= Decimal(1_000_000):
        return f"{sign}{_format_scaled_decimal(abs_val / Decimal(1_000_000), 'M')}"
    if abs_val >= Decimal(1_000):
        return f"{sign}{_format_scaled_decimal(abs_val / Decimal(1_000), 'k')}"
    return f"{sign}{abs(amount)}"


class BudgetConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    period_type: PeriodType
    base_budget_vnd: int
    active_from: str
    updated_at: str


class Category(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    slug: str
    name: str
    icon: str
    color: str
    is_active: bool
    is_system: bool
    allocation_pct: int
    sort_order: int


class Transaction(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    amount_vnd: int
    tx_type: TransactionType
    category_id: int
    category_slug: str
    category_name: str
    tx_date: str
    note: str
    created_at: str
    updated_at: str


class SavingsEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    period_type: PeriodType
    period_start: str
    period_end: str
    budget_vnd: int
    extra_income_vnd: int
    expense_vnd: int
    saved_vnd: int
    closed_at: str


class PeriodSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    period_type: PeriodType
    period_start: str
    period_end: str
    budget_amount: int
    splits: dict[str, int]
    updated_at: str


class PeriodComparison(BaseModel):
    model_config = ConfigDict(frozen=True)

    prev_period_label: str
    prev_expenses: int
    expense_delta_vnd: int
    expense_delta_pct: float | None


class CategorySummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    category: Category
    allocation_pct: int
    allocated_vnd: int
    spent_vnd: int
    remaining_vnd: int
    utilization_pct: float


class PeriodSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    has_budget: bool
    period_type: PeriodType | None
    period_start: str
    period_end: str
    period_offset: int
    period_label: str
    is_current_period: bool
    is_untracked: bool
    can_go_next: bool
    base_budget_vnd: int
    extra_income_vnd: int
    total_inflow_vnd: int
    total_expense_vnd: int
    net_cashflow_vnd: int
    projected_saved_vnd: int
    unallocated_pct: int
    saved_allocated_vnd: int
    cumulative_saved_vnd: int
    transaction_count: int
    comparison: PeriodComparison
    categories: list[CategorySummary]


class DailyCashflow(BaseModel):
    model_config = ConfigDict(frozen=True)

    tx_date: str
    label: str
    income_vnd: int
    expense_vnd: int
    net_vnd: int


class DashboardData(BaseModel):
    model_config = ConfigDict(frozen=True)

    has_budget: bool
    period_type: PeriodType | None
    period_start: str
    period_end: str
    period_offset: int
    period_label: str
    is_current_period: bool
    is_untracked: bool
    can_go_next: bool
    base_budget_vnd: int
    extra_income_vnd: int
    total_inflow_vnd: int
    total_expense_vnd: int
    net_cashflow_vnd: int
    remaining_budget_vnd: int
    projected_saved_vnd: int
    unallocated_pct: int
    saved_allocated_vnd: int
    cumulative_saved_vnd: int
    transaction_count: int
    comparison: PeriodComparison
    categories: list[CategorySummary]
    cashflow_series: list[DailyCashflow]
    savings_history: list[SavingsEntry]
    recent_transactions: list[Transaction]
