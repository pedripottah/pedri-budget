"""Period boundary math (weekly Mon–Sun, monthly 1st–last) and idempotent Saved sweeps."""

from __future__ import annotations

import calendar
import sqlite3
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel, ConfigDict

from pedri.core.models import PeriodType, SavingsEntry


class PeriodBounds(BaseModel):
    model_config = ConfigDict(frozen=True)

    period_type: PeriodType
    start: date
    end: date


def _validate_period_type(period_type: str) -> PeriodType:
    if period_type not in ("weekly", "monthly"):
        raise ValueError(f"Invalid period type {period_type!r}; expected 'weekly' or 'monthly'.")
    return period_type  # type: ignore[return-value]


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def get_period_bounds(period_type: PeriodType, ref_date: date | None = None) -> PeriodBounds:
    """Return inclusive ``PeriodBounds`` containing ``ref_date`` (defaults to today)."""
    valid_type = _validate_period_type(period_type)
    target = ref_date or date.today()
    if valid_type == "weekly":
        start = target - timedelta(days=target.weekday())  # Monday = 0
        end = start + timedelta(days=6)  # Sunday = 6
    else:
        last_day = calendar.monthrange(target.year, target.month)[1]
        start = target.replace(day=1)
        end = target.replace(day=last_day)
    return PeriodBounds(period_type=valid_type, start=start, end=end)


def next_period(bounds: PeriodBounds) -> PeriodBounds:
    """Return the immediately following period."""
    return get_period_bounds(bounds.period_type, bounds.end + timedelta(days=1))


def prev_period(bounds: PeriodBounds) -> PeriodBounds:
    """Return the immediately preceding period."""
    return get_period_bounds(bounds.period_type, bounds.start - timedelta(days=1))


def iter_completed_periods(
    period_type: PeriodType,
    active_from: date,
    as_of: date | None = None,
) -> list[PeriodBounds]:
    """Return all completed periods chronologically between ``active_from`` and ``as_of``."""
    valid_type = _validate_period_type(period_type)
    current = get_period_bounds(valid_type, as_of or date.today())
    cursor = get_period_bounds(valid_type, active_from)
    completed: list[PeriodBounds] = []
    while cursor.end < current.start:
        completed.append(cursor)
        cursor = next_period(cursor)
    return completed


def _row_to_savings_entry(row: sqlite3.Row) -> SavingsEntry:
    return SavingsEntry(
        id=int(row["id"]),
        period_type=row["period_type"],
        period_start=str(row["period_start"]),
        period_end=str(row["period_end"]),
        budget_vnd=int(row["budget_vnd"]),
        extra_income_vnd=int(row["extra_income_vnd"]),
        expense_vnd=int(row["expense_vnd"]),
        saved_vnd=int(row["saved_vnd"]),
        closed_at=str(row["closed_at"]),
    )


def close_completed_periods(
    conn: sqlite3.Connection,
    as_of: date | None = None,
) -> list[SavingsEntry]:
    """Idempotently sweep completed periods into ``savings_entries``.

    For each completed period not yet recorded:
        saved_vnd = max(0, budget_vnd + extra_income_vnd - expense_vnd)
    Returns only the newly created ``SavingsEntry`` rows.
    """
    config_row = conn.execute(
        "SELECT period_type, base_budget_vnd, active_from FROM budget_config WHERE id = 1"
    ).fetchone()
    if config_row is None:
        return []

    period_type: PeriodType = config_row["period_type"]
    budget_vnd = int(config_row["base_budget_vnd"])
    active_from = date.fromisoformat(str(config_row["active_from"]))

    completed = iter_completed_periods(period_type, active_from, as_of=as_of)
    if not completed:
        return []

    newly_closed: list[SavingsEntry] = []
    for bounds in completed:
        start_str = bounds.start.isoformat()
        end_str = bounds.end.isoformat()

        exists = conn.execute(
            """
            SELECT 1 FROM savings_entries
            WHERE period_type = ? AND period_start = ? AND period_end = ?
            """,
            (period_type, start_str, end_str),
        ).fetchone()
        if exists is not None:
            continue

        totals = conn.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN tx_type = 'income' THEN amount_vnd ELSE 0 END), 0) AS extra_income_vnd,
                COALESCE(SUM(CASE WHEN tx_type = 'expense' THEN amount_vnd ELSE 0 END), 0) AS expense_vnd
            FROM transactions
            WHERE tx_date BETWEEN ? AND ?
            """,
            (start_str, end_str),
        ).fetchone()
        extra_income_vnd = int(totals["extra_income_vnd"]) if totals else 0
        expense_vnd = int(totals["expense_vnd"]) if totals else 0
        saved_vnd = max(0, budget_vnd + extra_income_vnd - expense_vnd)
        closed_at = _utc_now_iso()

        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO savings_entries
                (period_type, period_start, period_end, budget_vnd, extra_income_vnd, expense_vnd, saved_vnd, closed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                period_type,
                start_str,
                end_str,
                budget_vnd,
                extra_income_vnd,
                expense_vnd,
                saved_vnd,
                closed_at,
            ),
        )
        if cursor.rowcount == 1:
            inserted = conn.execute(
                "SELECT * FROM savings_entries WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            if inserted is not None:
                newly_closed.append(_row_to_savings_entry(inserted))

    return newly_closed
