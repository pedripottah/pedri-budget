"""Period boundary math (weekly Mon–Sun, monthly 1st–last), snapshots, and idempotent Saved sweeps."""

from __future__ import annotations

import calendar
import json
import sqlite3
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from typing import Final

from pydantic import BaseModel, ConfigDict

from pedri.core.models import PeriodSnapshot, PeriodType, SavingsEntry

SHORT_MONTHS: Final[tuple[str, ...]] = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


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


def shift_period(bounds: PeriodBounds, offset: int) -> PeriodBounds:
    """Shift ``bounds`` by ``offset`` periods (negative for past, positive for future)."""
    if offset == 0:
        return bounds
    if bounds.period_type == "weekly":
        return get_period_bounds("weekly", bounds.start + timedelta(days=offset * 7))
    total_months = (bounds.start.year * 12 + (bounds.start.month - 1)) + offset
    if total_months < 12:  # year < 1 guard
        raise ValueError("Period offset is outside supported calendar bounds.")
    year, month0 = divmod(total_months, 12)
    return get_period_bounds("monthly", date(year, month0 + 1, 1))


def period_offset_between(current: PeriodBounds, target: PeriodBounds) -> int:
    """Return signed period offset from ``current`` to ``target`` (negative when ``target`` is in the past)."""
    if current.period_type != target.period_type:
        raise ValueError("Cannot compute period offset across different period types.")
    if current.period_type == "weekly":
        return (target.start - current.start).days // 7
    return (target.start.year - current.start.year) * 12 + (target.start.month - current.start.month)


def format_period_label(bounds: PeriodBounds) -> str:
    """Format canonical period label (e.g. ``'Dec 2026'`` or ``'Dec 21–27, 2026'``)."""
    sm = SHORT_MONTHS[bounds.start.month - 1]
    em = SHORT_MONTHS[bounds.end.month - 1]
    if bounds.period_type == "monthly":
        return f"{sm} {bounds.start.year}"
    if bounds.start.year == bounds.end.year:
        if bounds.start.month == bounds.end.month:
            return f"{sm} {bounds.start.day}–{bounds.end.day}, {bounds.start.year}"
        return f"{sm} {bounds.start.day} – {em} {bounds.end.day}, {bounds.start.year}"
    return f"{sm} {bounds.start.day}, {bounds.start.year} – {em} {bounds.end.day}, {bounds.end.year}"


def format_period_range(start_iso: str, end_iso: str) -> str:
    """Format explicit date range (e.g. ``'Dec 1–31, 2026'`` or ``'Nov 30 – Dec 6, 2026'``)."""
    start_d = date.fromisoformat(start_iso)
    end_d = date.fromisoformat(end_iso)
    sm = SHORT_MONTHS[start_d.month - 1]
    em = SHORT_MONTHS[end_d.month - 1]
    if start_d.year == end_d.year:
        if start_d.month == end_d.month:
            return f"{sm} {start_d.day}–{end_d.day}, {start_d.year}"
        return f"{sm} {start_d.day} – {em} {end_d.day}, {start_d.year}"
    return f"{sm} {start_d.day}, {start_d.year} – {em} {end_d.day}, {end_d.year}"


def format_short_comparison_target(prev_label: str, current_year: int) -> str:
    """Shorten ``'Nov 2026'`` -> ``'Nov'`` or ``'Dec 14–20, 2026'`` -> ``'Dec 14–20'`` when same year."""
    comma_suffix = f", {current_year}"
    if prev_label.endswith(comma_suffix):
        return prev_label[: -len(comma_suffix)]
    space_suffix = f" {current_year}"
    if prev_label.endswith(space_suffix):
        return prev_label[: -len(space_suffix)]
    return prev_label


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


def current_splits_map(conn: sqlite3.Connection) -> dict[str, int]:
    """Return ``{slug: allocation_pct}`` for all currently active non-system categories."""
    rows = conn.execute(
        "SELECT slug, allocation_pct FROM categories WHERE is_active = 1 AND is_system = 0 ORDER BY sort_order, id"
    ).fetchall()
    return {str(r["slug"]): int(r["allocation_pct"]) for r in rows}


def upsert_period_snapshot(
    conn: sqlite3.Connection,
    bounds: PeriodBounds,
    budget_amount: int,
    splits: dict[str, int] | None = None,
    *,
    preserve_existing: bool = False,
) -> None:
    """Save or update a ``period_snapshots`` entry for ``bounds``."""
    effective_splits = current_splits_map(conn) if splits is None else splits
    splits_json = json.dumps(effective_splits, sort_keys=True, separators=(",", ":"))
    now_iso = _utc_now_iso()
    start_str = bounds.start.isoformat()
    end_str = bounds.end.isoformat()

    if preserve_existing:
        conn.execute(
            """
            INSERT OR IGNORE INTO period_snapshots
                (period_type, period_start, period_end, budget_amount, splits_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (bounds.period_type, start_str, end_str, budget_amount, splits_json, now_iso),
        )
    else:
        conn.execute(
            """
            INSERT INTO period_snapshots
                (period_type, period_start, period_end, budget_amount, splits_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(period_type, period_start) DO UPDATE SET
                period_end = excluded.period_end,
                budget_amount = excluded.budget_amount,
                splits_json = excluded.splits_json,
                updated_at = excluded.updated_at
            """,
            (bounds.period_type, start_str, end_str, budget_amount, splits_json, now_iso),
        )


def delete_period_snapshot(
    conn: sqlite3.Connection,
    period_type: PeriodType,
    period_start: str,
) -> None:
    """Delete a ``period_snapshots`` entry for ``(period_type, period_start)`` if present."""
    conn.execute(
        """
        DELETE FROM period_snapshots
        WHERE period_type = ? AND period_start = ?
        """,
        (period_type, period_start),
    )


def get_period_snapshot(
    conn: sqlite3.Connection,
    period_type: PeriodType,
    period_start: str,
) -> PeriodSnapshot | None:
    """Load a saved snapshot for ``(period_type, period_start)``, or ``None`` if absent."""
    row = conn.execute(
        """
        SELECT period_type, period_start, period_end, budget_amount, splits_json, updated_at
        FROM period_snapshots
        WHERE period_type = ? AND period_start = ?
        """,
        (period_type, period_start),
    ).fetchone()
    if row is None:
        return None
    try:
        raw_splits = json.loads(str(row["splits_json"]))
        splits = {str(k): int(v) for k, v in raw_splits.items()} if isinstance(raw_splits, dict) else {}
    except (ValueError, TypeError):
        splits = {}
    return PeriodSnapshot(
        period_type=row["period_type"],
        period_start=str(row["period_start"]),
        period_end=str(row["period_end"]),
        budget_amount=int(row["budget_amount"]),
        splits=splits,
        updated_at=str(row["updated_at"]),
    )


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
    """Idempotently sweep completed periods into ``savings_entries`` and freeze snapshots.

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
    fallback_budget_vnd = int(config_row["base_budget_vnd"])
    active_from = date.fromisoformat(str(config_row["active_from"]))

    completed = iter_completed_periods(period_type, active_from, as_of=as_of)
    if not completed:
        return []

    live_splits = current_splits_map(conn)
    newly_closed: list[SavingsEntry] = []
    for bounds in completed:
        start_str = bounds.start.isoformat()
        end_str = bounds.end.isoformat()

        snap = get_period_snapshot(conn, period_type, start_str)
        if snap is not None:
            period_budget_vnd = snap.budget_amount
        else:
            period_budget_vnd = fallback_budget_vnd
            upsert_period_snapshot(
                conn,
                bounds,
                period_budget_vnd,
                live_splits,
                preserve_existing=True,
            )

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
                COUNT(*) AS tx_count,
                COALESCE(SUM(CASE WHEN tx_type = 'income' THEN amount_vnd ELSE 0 END), 0) AS extra_income_vnd,
                COALESCE(SUM(CASE WHEN tx_type = 'expense' THEN amount_vnd ELSE 0 END), 0) AS expense_vnd
            FROM transactions
            WHERE tx_date BETWEEN ? AND ?
            """,
            (start_str, end_str),
        ).fetchone()
        tx_count = int(totals["tx_count"]) if totals else 0
        extra_income_vnd = int(totals["extra_income_vnd"]) if totals else 0
        expense_vnd = int(totals["expense_vnd"]) if totals else 0
        if period_budget_vnd == 0 and tx_count == 0:
            continue
        saved_vnd = max(0, period_budget_vnd + extra_income_vnd - expense_vnd)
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
                period_budget_vnd,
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


def reconcile_savings_for_dates(
    conn: sqlite3.Connection,
    tx_dates: Iterable[str],
) -> None:
    """Recalculate already-swept ``savings_entries`` rows covering any of ``tx_dates``."""
    unique_dates = {d for d in tx_dates if d}
    if not unique_dates:
        return

    seen_ids: set[int] = set()
    for d_iso in unique_dates:
        rows = conn.execute(
            """
            SELECT id, period_type, period_start, period_end, budget_vnd
            FROM savings_entries
            WHERE period_start <= ? AND period_end >= ?
            """,
            (d_iso, d_iso),
        ).fetchall()
        for row in rows:
            entry_id = int(row["id"])
            if entry_id in seen_ids:
                continue
            seen_ids.add(entry_id)

            ptype: PeriodType = row["period_type"]
            start_str = str(row["period_start"])
            end_str = str(row["period_end"])
            snap = get_period_snapshot(conn, ptype, start_str)
            budget_vnd = snap.budget_amount if snap is not None else int(row["budget_vnd"])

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

            conn.execute(
                """
                UPDATE savings_entries
                SET budget_vnd = ?, extra_income_vnd = ?, expense_vnd = ?, saved_vnd = ?
                WHERE id = ?
                """,
                (budget_vnd, extra_income_vnd, expense_vnd, saved_vnd, entry_id),
            )
