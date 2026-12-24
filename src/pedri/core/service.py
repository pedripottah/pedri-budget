"""Single-source-of-truth service layer for pedri.

All budget math, category splits, period-scoped snapshots, untracked past-period
detection, transaction CRUD, Saved sweeps, comparisons, and backups live here.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Final

from pedri.core import periods
from pedri.core.db import db_session, get_db_path
from pedri.core.models import (
    BudgetConfig,
    Category,
    CategorySummary,
    DailyCashflow,
    DashboardData,
    PeriodComparison,
    PeriodSummary,
    PeriodType,
    SavingsEntry,
    Transaction,
    TransactionType,
    parse_vnd,
)

_MONTH_RE: Final[re.Pattern[str]] = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _parse_iso_date(value: date | str | None, *, default_today: bool = False) -> date | None:
    if value is None:
        return date.today() if default_today else None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError as exc:
            raise ValueError(f"Invalid date {value!r}; expected YYYY-MM-DD.") from exc
    raise ValueError(f"Unsupported date type: {type(value).__name__}.")


def _parse_month_ym(raw: str) -> tuple[int, int]:
    cleaned = raw.strip()
    match = _MONTH_RE.match(cleaned)
    if not match:
        raise ValueError(f"Invalid month {raw!r}; expected YYYY-MM.")
    year = int(match.group(1))
    month = int(match.group(2))
    if year < 1:
        raise ValueError(f"Invalid month {raw!r}; expected YYYY-MM.")
    return year, month


def _validate_period_type(period_type: str) -> PeriodType:
    if period_type not in ("weekly", "monthly"):
        raise ValueError(f"Invalid period type {period_type!r}; expected 'weekly' or 'monthly'.")
    return period_type  # type: ignore[return-value]


def _validate_tx_type(tx_type: str) -> TransactionType:
    if tx_type not in ("expense", "income"):
        raise ValueError(f"Invalid transaction type {tx_type!r}; expected 'expense' or 'income'.")
    return tx_type  # type: ignore[return-value]


def _row_to_budget(row: sqlite3.Row) -> BudgetConfig:
    return BudgetConfig(
        period_type=row["period_type"],
        base_budget_vnd=int(row["base_budget_vnd"]),
        active_from=str(row["active_from"]),
        updated_at=str(row["updated_at"]),
    )


def _row_to_category(row: sqlite3.Row) -> Category:
    return Category(
        id=int(row["id"]),
        slug=str(row["slug"]),
        name=str(row["name"]),
        icon=str(row["icon"]),
        color=str(row["color"]),
        is_active=bool(row["is_active"]),
        is_system=bool(row["is_system"]),
        allocation_pct=int(row["allocation_pct"]),
        sort_order=int(row["sort_order"]),
    )


def _row_to_transaction(row: sqlite3.Row) -> Transaction:
    return Transaction(
        id=int(row["id"]),
        amount_vnd=int(row["amount_vnd"]),
        tx_type=row["tx_type"],
        category_id=int(row["category_id"]),
        category_slug=str(row["category_slug"]),
        category_name=str(row["category_name"]),
        tx_date=str(row["tx_date"]),
        note=str(row["note"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _row_to_savings(row: sqlite3.Row) -> SavingsEntry:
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


def _fetch_transaction_by_id(conn: sqlite3.Connection, tx_id: int) -> Transaction | None:
    row = conn.execute(
        """
        SELECT
            t.id, t.amount_vnd, t.tx_type, t.category_id,
            c.slug AS category_slug, c.name AS category_name,
            t.tx_date, t.note, t.created_at, t.updated_at
        FROM transactions t
        JOIN categories c ON c.id = t.category_id
        WHERE t.id = ?
        """,
        (tx_id,),
    ).fetchone()
    return _row_to_transaction(row) if row is not None else None


def _parse_budget_amount(raw: int | str | None) -> int:
    """Parse a budget input where ``None``, ``""``, or ``0`` resolves to ``0`` (clear)."""
    if raw is None:
        return 0
    if isinstance(raw, str) and not raw.strip():
        return 0
    return parse_vnd(raw)


def _sync_current_snapshot_if_budget_set(
    conn: sqlite3.Connection,
    *,
    as_of: date | None = None,
) -> None:
    """Upsert ``period_snapshots`` for the active period whenever current budget/splits change."""
    budget_row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
    if budget_row is None:
        return
    period_type: PeriodType = budget_row["period_type"]
    base_budget_vnd = int(budget_row["base_budget_vnd"])
    active_from = date.fromisoformat(str(budget_row["active_from"]))
    ref_date = as_of if as_of is not None else max(date.today(), active_from)
    bounds = periods.get_period_bounds(period_type, ref_date)
    existing_snap = periods.get_period_snapshot(conn, period_type, bounds.start.isoformat())
    effective_budget = existing_snap.budget_amount if existing_snap is not None else base_budget_vnd
    periods.upsert_period_snapshot(conn, bounds, effective_budget)


def _is_period_untracked_in_conn(
    conn: sqlite3.Connection,
    period_type: PeriodType,
    bounds: periods.PeriodBounds,
    *,
    is_current: bool,
    has_snapshot: bool,
    tx_count: int | None = None,
) -> bool:
    """Return True iff a past period has no snapshot, no transactions, and no Saved sweep."""
    if is_current or has_snapshot:
        return False
    start_str = bounds.start.isoformat()
    end_str = bounds.end.isoformat()
    if tx_count is None:
        tx_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM transactions WHERE tx_date BETWEEN ? AND ?",
            (start_str, end_str),
        ).fetchone()
        tx_count = int(tx_row["cnt"]) if tx_row else 0
    if tx_count > 0:
        return False
    sweep_row = conn.execute(
        """
        SELECT 1 FROM savings_entries
        WHERE period_type = ? AND period_start = ? AND period_end = ?
        """,
        (period_type, start_str, end_str),
    ).fetchone()
    return sweep_row is None


def _has_period_selector(
    period_offset: int,
    target_date: date | str | None,
    month: str | None,
) -> bool:
    return period_offset != 0 or target_date is not None or month is not None


# ---------------------------------------------------------------------------
# Budget configuration (Current & Period-Scoped)
# ---------------------------------------------------------------------------


def get_budget(
    *,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> BudgetConfig | None:
    """Return the budget configuration for the current or selected past period."""
    with db_session(db_path) as conn:
        budget_row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
        effective_period_type: PeriodType = (
            budget_row["period_type"] if budget_row is not None else "monthly"
        )
        if as_of is not None:
            ref_today = as_of
        elif budget_row is not None:
            active_from = date.fromisoformat(str(budget_row["active_from"]))
            ref_today = max(date.today(), active_from)
        else:
            ref_today = date.today()

        if _has_period_selector(period_offset, target_date, month):
            periods.close_completed_periods(conn, as_of=ref_today)
            bounds, _, is_current, _ = _resolve_target_period(
                effective_period_type,
                ref_today,
                period_offset=period_offset,
                target_date=target_date,
                month=month,
            )
        else:
            bounds = periods.get_period_bounds(effective_period_type, ref_today)
            is_current = True

        start_str = bounds.start.isoformat()
        snap = periods.get_period_snapshot(conn, effective_period_type, start_str)
        if is_current:
            if snap is not None:
                if snap.budget_amount <= 0:
                    return None
                if budget_row is not None:
                    return BudgetConfig(
                        period_type=effective_period_type,
                        base_budget_vnd=snap.budget_amount,
                        active_from=str(budget_row["active_from"]),
                        updated_at=snap.updated_at,
                    )
                return BudgetConfig(
                    period_type=effective_period_type,
                    base_budget_vnd=snap.budget_amount,
                    active_from=start_str,
                    updated_at=snap.updated_at,
                )
            return _row_to_budget(budget_row) if budget_row is not None else None

        if snap is not None:
            if snap.budget_amount <= 0:
                return None
            return BudgetConfig(
                period_type=effective_period_type,
                base_budget_vnd=snap.budget_amount,
                active_from=start_str,
                updated_at=snap.updated_at,
            )

        if _is_period_untracked_in_conn(
            conn,
            effective_period_type,
            bounds,
            is_current=False,
            has_snapshot=False,
        ):
            return None

        return _row_to_budget(budget_row) if budget_row is not None else None


def set_budget(
    amount: int | str | None,
    period_type: PeriodType | None = None,
    *,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> BudgetConfig:
    """Set, update, or clear (``0`` / blank / ``None``) the base budget (in VND).

    - Current period (`offset == 0`):
      - Positive amount: updates global ``budget_config`` AND upserts the current
        period's snapshot in ``period_snapshots``.
      - Zero / blank / ``None``: saves ``budget_amount = 0`` in ``period_snapshots``
        for ONLY the current period without wiping global ``budget_config`` or
        touching other periods.
    - Past period (`offset < 0`):
      - Positive amount: ONLY upserts that past period's snapshot in ``period_snapshots``
        and reconciles its ``savings_entries`` sweep if already swept.
      - Zero / blank / ``None``: if the period has no transactions, deletes its
        ``period_snapshots`` row (and any stale zero-activity ``savings_entries`` row)
        so it returns to ``is_untracked = True``; if it has transactions, upserts
        ``period_snapshots`` with ``budget_amount = 0`` and reconciles ``savings_entries``.
      - Cadence switching is rejected on past periods.
    """
    amount_vnd = _parse_budget_amount(amount)

    with db_session(db_path) as conn:
        budget_row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
        live_period_type: PeriodType = (
            budget_row["period_type"]
            if budget_row is not None
            else _validate_period_type(period_type or "monthly")
        )

        if as_of is not None:
            ref_date = as_of
        elif budget_row is not None and (
            amount_vnd == 0 or _has_period_selector(period_offset, target_date, month)
        ):
            active_from = date.fromisoformat(str(budget_row["active_from"]))
            ref_date = max(date.today(), active_from)
        else:
            ref_date = date.today()

        periods.close_completed_periods(conn, as_of=ref_date)

        target_bounds, _, is_current, _ = _resolve_target_period(
            live_period_type,
            ref_date,
            period_offset=period_offset,
            target_date=target_date,
            month=month,
        )
        now_iso = _utc_now_iso()

        if is_current:
            desired_period = (
                _validate_period_type(period_type)
                if period_type is not None
                else live_period_type
            )
            bounds = periods.get_period_bounds(desired_period, ref_date)
            start_str = bounds.start.isoformat()

            if amount_vnd == 0:
                if (
                    budget_row is not None
                    and period_type is not None
                    and desired_period != live_period_type
                ):
                    conn.execute(
                        "UPDATE budget_config SET period_type = ?, updated_at = ? WHERE id = 1",
                        (desired_period, now_iso),
                    )
                existing_snap = periods.get_period_snapshot(conn, desired_period, start_str)
                splits_to_save = (
                    existing_snap.splits
                    if existing_snap is not None
                    else periods.current_splits_map(conn)
                )
                periods.upsert_period_snapshot(conn, bounds, 0, splits_to_save)
                return BudgetConfig(
                    period_type=desired_period,
                    base_budget_vnd=0,
                    active_from=start_str,
                    updated_at=now_iso,
                )

            conn.execute(
                """
                INSERT INTO budget_config (id, period_type, base_budget_vnd, active_from, updated_at)
                VALUES (1, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    period_type = excluded.period_type,
                    base_budget_vnd = excluded.base_budget_vnd,
                    active_from = excluded.active_from,
                    updated_at = excluded.updated_at
                """,
                (desired_period, amount_vnd, start_str, now_iso),
            )
            periods.upsert_period_snapshot(conn, bounds, amount_vnd)
            row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
            assert row is not None
            return _row_to_budget(row)

        # Past period edit: forbid cadence switching and leave global budget_config intact.
        if period_type is not None:
            requested_period = _validate_period_type(period_type)
            if budget_row is not None and requested_period != live_period_type:
                raise ValueError(
                    "Cadence (weekly/monthly) can only be changed on the current period."
                )

        start_str = target_bounds.start.isoformat()
        end_str = target_bounds.end.isoformat()

        if amount_vnd == 0:
            tx_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM transactions WHERE tx_date BETWEEN ? AND ?",
                (start_str, end_str),
            ).fetchone()
            tx_count = int(tx_row["cnt"]) if tx_row else 0

            if tx_count == 0:
                periods.delete_period_snapshot(conn, live_period_type, start_str)
                conn.execute(
                    """
                    DELETE FROM savings_entries
                    WHERE period_type = ? AND period_start = ? AND period_end = ?
                    """,
                    (live_period_type, start_str, end_str),
                )
                if budget_row is not None:
                    active_from_d = date.fromisoformat(str(budget_row["active_from"]))
                    if active_from_d <= target_bounds.start:
                        curr_bounds = periods.get_period_bounds(live_period_type, ref_date)
                        conn.execute(
                            "UPDATE budget_config SET active_from = ?, updated_at = ? WHERE id = 1",
                            (curr_bounds.start.isoformat(), now_iso),
                        )
            else:
                existing_snap = periods.get_period_snapshot(conn, live_period_type, start_str)
                splits_to_save = (
                    existing_snap.splits
                    if existing_snap is not None
                    else periods.current_splits_map(conn)
                )
                periods.upsert_period_snapshot(conn, target_bounds, 0, splits_to_save)
                periods.reconcile_savings_for_dates(conn, [start_str])

            return BudgetConfig(
                period_type=live_period_type,
                base_budget_vnd=0,
                active_from=start_str,
                updated_at=now_iso,
            )

        existing_snap = periods.get_period_snapshot(conn, live_period_type, start_str)
        if existing_snap is not None:
            splits_to_save = existing_snap.splits
        else:
            was_untracked = _is_period_untracked_in_conn(
                conn,
                live_period_type,
                target_bounds,
                is_current=False,
                has_snapshot=False,
            )
            live_splits = periods.current_splits_map(conn)
            if was_untracked:
                splits_to_save = {slug: 0 for slug in live_splits}
            else:
                splits_to_save = live_splits

        periods.upsert_period_snapshot(conn, target_bounds, amount_vnd, splits_to_save)
        periods.reconcile_savings_for_dates(conn, [start_str])
        return BudgetConfig(
            period_type=live_period_type,
            base_budget_vnd=amount_vnd,
            active_from=start_str,
            updated_at=now_iso,
        )


# ---------------------------------------------------------------------------
# Categories & percentage splits (Current & Period-Scoped)
# ---------------------------------------------------------------------------


def _list_categories_for_period_in_conn(
    conn: sqlite3.Connection,
    *,
    active_only: bool,
    include_system: bool,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
) -> list[Category]:
    clauses: list[str] = []
    if not include_system:
        clauses.append("is_system = 0")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(f"SELECT * FROM categories {where} ORDER BY sort_order, id").fetchall()
    all_cats = [_row_to_category(r) for r in rows]

    if not _has_period_selector(period_offset, target_date, month):
        return [c for c in all_cats if not active_only or c.is_active]

    budget_row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
    effective_period_type: PeriodType = (
        budget_row["period_type"] if budget_row is not None else "monthly"
    )
    if as_of is not None:
        ref_today = as_of
    elif budget_row is not None:
        active_from = date.fromisoformat(str(budget_row["active_from"]))
        ref_today = max(date.today(), active_from)
    else:
        ref_today = date.today()

    periods.close_completed_periods(conn, as_of=ref_today)
    bounds, _, is_current, _ = _resolve_target_period(
        effective_period_type,
        ref_today,
        period_offset=period_offset,
        target_date=target_date,
        month=month,
    )
    if is_current:
        return [c for c in all_cats if not active_only or c.is_active]

    start_str = bounds.start.isoformat()
    snap = periods.get_period_snapshot(conn, effective_period_type, start_str)
    if snap is not None:
        resolved: list[Category] = []
        for cat in all_cats:
            if cat.is_system:
                resolved.append(cat)
                continue
            is_act = cat.slug in snap.splits
            pct = int(snap.splits[cat.slug]) if is_act else 0
            updated = cat.model_copy(update={"is_active": is_act, "allocation_pct": pct})
            if not active_only or updated.is_active:
                resolved.append(updated)
        return resolved

    is_untracked = _is_period_untracked_in_conn(
        conn,
        effective_period_type,
        bounds,
        is_current=False,
        has_snapshot=False,
    )
    if is_untracked:
        resolved_untracked: list[Category] = []
        for cat in all_cats:
            updated = (
                cat
                if cat.is_system
                else cat.model_copy(update={"allocation_pct": 0})
            )
            if not active_only or updated.is_active:
                resolved_untracked.append(updated)
        return resolved_untracked

    return [c for c in all_cats if not active_only or c.is_active]


def list_categories(
    *,
    active_only: bool = False,
    include_system: bool = False,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> list[Category]:
    """List preset categories ordered by ``sort_order`` (period-aware when selector provided)."""
    with db_session(db_path) as conn:
        return _list_categories_for_period_in_conn(
            conn,
            active_only=active_only,
            include_system=include_system,
            period_offset=period_offset,
            target_date=target_date,
            month=month,
            as_of=as_of,
        )


def resolve_category(
    conn: sqlite3.Connection,
    identifier: str,
    *,
    include_system: bool = False,
    active_slugs_override: set[str] | None = None,
) -> Category:
    """Resolve a category by slug, name, or unique prefix (case-insensitive)."""
    needle = identifier.strip().lower()
    if not needle:
        raise ValueError("Category cannot be empty.")

    rows = conn.execute("SELECT * FROM categories ORDER BY sort_order, id").fetchall()
    all_cats = [_row_to_category(r) for r in rows]

    if not include_system:
        for cat in all_cats:
            if cat.is_system and (cat.slug.lower() == needle or cat.name.lower() == needle):
                raise ValueError(f"System category '{cat.name}' cannot be used here.")

    allowed = [c for c in all_cats if include_system or not c.is_system]

    # 1. Exact slug match
    for cat in allowed:
        if cat.slug.lower() == needle:
            return cat
    # 2. Exact name match
    for cat in allowed:
        if cat.name.lower() == needle:
            return cat

    def _is_cat_active(c: Category) -> bool:
        if active_slugs_override is not None:
            return c.slug in active_slugs_override
        return c.is_active

    # Normalized slug prefix match
    active_matches = [
        c
        for c in allowed
        if _is_cat_active(c) and (c.slug.lower().startswith(needle) or c.name.lower().startswith(needle))
    ]
    if len(active_matches) == 1:
        return active_matches[0]
    if len(active_matches) > 1:
        options = ", ".join(c.name for c in active_matches)
        raise ValueError(f"Ambiguous category {identifier!r}; matches: {options}.")

    all_matches = [
        c for c in allowed if c.slug.lower().startswith(needle) or c.name.lower().startswith(needle)
    ]
    if len(all_matches) == 1:
        return all_matches[0]
    if len(all_matches) > 1:
        options = ", ".join(c.name for c in all_matches)
        raise ValueError(f"Ambiguous category {identifier!r}; matches: {options}.")

    raise ValueError(f"Unknown category {identifier!r}.")


def _prepare_past_period_snapshot_edit(
    conn: sqlite3.Connection,
    bounds: periods.PeriodBounds,
    effective_period_type: PeriodType,
    live_base_budget_vnd: int,
) -> tuple[int, dict[str, int]]:
    """Return ``(base_budget_vnd_for_snapshot, mutable_splits_dict)`` for a past period."""
    start_str = bounds.start.isoformat()
    existing_snap = periods.get_period_snapshot(conn, effective_period_type, start_str)
    if existing_snap is not None:
        return existing_snap.budget_amount, dict(existing_snap.splits)

    was_untracked = _is_period_untracked_in_conn(
        conn,
        effective_period_type,
        bounds,
        is_current=False,
        has_snapshot=False,
    )
    live_splits = periods.current_splits_map(conn)
    if was_untracked:
        return 0, {slug: 0 for slug in live_splits}
    return live_base_budget_vnd, dict(live_splits)


def set_category_active(
    category: str,
    active: bool,
    *,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> Category:
    """Activate or deactivate a non-system preset category (globally on current period, or snapshot-only on past period)."""
    with db_session(db_path) as conn:
        budget_row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
        effective_period_type: PeriodType = (
            budget_row["period_type"] if budget_row is not None else "monthly"
        )
        live_base_budget_vnd = int(budget_row["base_budget_vnd"]) if budget_row is not None else 0

        if as_of is not None:
            ref_date = as_of
        elif budget_row is not None:
            active_from = date.fromisoformat(str(budget_row["active_from"]))
            ref_date = max(date.today(), active_from)
        else:
            ref_date = date.today()

        if budget_row is not None:
            periods.close_completed_periods(conn, as_of=ref_date)

        bounds, _, is_current, _ = _resolve_target_period(
            effective_period_type,
            ref_date,
            period_offset=period_offset,
            target_date=target_date,
            month=month,
        )

        cat = resolve_category(conn, category, include_system=False)

        if is_current:
            if active:
                conn.execute("UPDATE categories SET is_active = 1 WHERE id = ?", (cat.id,))
            else:
                conn.execute(
                    "UPDATE categories SET is_active = 0, allocation_pct = 0 WHERE id = ?",
                    (cat.id,),
                )
            _sync_current_snapshot_if_budget_set(conn, as_of=ref_date)
            row = conn.execute("SELECT * FROM categories WHERE id = ?", (cat.id,)).fetchone()
            assert row is not None
            return _row_to_category(row)

        # Past period: mutate ONLY this period's snapshot splits
        snap_budget, snap_splits = _prepare_past_period_snapshot_edit(
            conn,
            bounds,
            effective_period_type,
            live_base_budget_vnd,
        )
        if active:
            snap_splits.setdefault(cat.slug, 0)
        else:
            snap_splits.pop(cat.slug, None)
        periods.upsert_period_snapshot(conn, bounds, snap_budget, snap_splits)
        pct = snap_splits.get(cat.slug, 0) if active else 0
        return cat.model_copy(update={"is_active": active, "allocation_pct": pct})


def _get_splits_in_conn(conn: sqlite3.Connection) -> tuple[list[Category], int]:
    rows = conn.execute(
        "SELECT * FROM categories WHERE is_active = 1 AND is_system = 0 ORDER BY sort_order, id"
    ).fetchall()
    cats = [_row_to_category(r) for r in rows]
    total_pct = sum(c.allocation_pct for c in cats)
    return cats, 100 - total_pct


def get_splits(
    *,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> tuple[list[Category], int]:
    """Return ``(active_categories, unallocated_saved_pct)`` for current or selected period."""
    with db_session(db_path) as conn:
        if not _has_period_selector(period_offset, target_date, month):
            return _get_splits_in_conn(conn)
        cats = _list_categories_for_period_in_conn(
            conn,
            active_only=True,
            include_system=False,
            period_offset=period_offset,
            target_date=target_date,
            month=month,
            as_of=as_of,
        )
        total_pct = sum(c.allocation_pct for c in cats)
        return cats, 100 - total_pct


def set_splits(
    splits: dict[str, int],
    *,
    replace: bool = False,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> tuple[list[Category], int]:
    """Set category budget percentage splits.

    - Current period (`offset == 0`): updates global ``categories`` AND upserts
      the current period's snapshot in ``period_snapshots``.
    - Past period (`offset < 0`): ONLY upserts that past period's snapshot in
      ``period_snapshots`` without altering global ``categories`` or any other period.
    """
    with db_session(db_path) as conn:
        budget_row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
        effective_period_type: PeriodType = (
            budget_row["period_type"] if budget_row is not None else "monthly"
        )
        live_base_budget_vnd = int(budget_row["base_budget_vnd"]) if budget_row is not None else 0

        if as_of is not None:
            ref_date = as_of
        elif budget_row is not None:
            active_from = date.fromisoformat(str(budget_row["active_from"]))
            ref_date = max(date.today(), active_from)
        else:
            ref_date = date.today()

        if budget_row is not None:
            periods.close_completed_periods(conn, as_of=ref_date)

        bounds, _, is_current, _ = _resolve_target_period(
            effective_period_type,
            ref_date,
            period_offset=period_offset,
            target_date=target_date,
            month=month,
        )

        if is_current:
            active_rows = conn.execute(
                "SELECT * FROM categories WHERE is_active = 1 AND is_system = 0 ORDER BY sort_order, id"
            ).fetchall()
            active_by_id = {int(r["id"]): _row_to_category(r) for r in active_rows}

            if replace:
                target_pcts: dict[int, int] = {cid: 0 for cid in active_by_id}
            else:
                target_pcts = {cid: cat.allocation_pct for cid, cat in active_by_id.items()}

            for key, pct in splits.items():
                if isinstance(pct, bool) or not isinstance(pct, int):
                    raise ValueError(f"Split percentage for {key!r} must be an integer, got {pct!r}.")
                if pct < 0 or pct > 100:
                    raise ValueError(f"Split percentage for {key!r} must be between 0 and 100, got {pct}.")

                cat = resolve_category(conn, key, include_system=False)
                if not cat.is_active:
                    if pct > 0:
                        raise ValueError(
                            f"Category '{cat.name}' is inactive. Activate it first before setting a split."
                        )
                    continue
                target_pcts[cat.id] = pct

            total_pct = sum(target_pcts.values())
            if total_pct > 100:
                raise ValueError(
                    f"Total category split is {total_pct}%, which exceeds 100%. Reduce allocations by {total_pct - 100}%."
                )

            conn.executemany(
                "UPDATE categories SET allocation_pct = ? WHERE id = ?",
                [(pct, cid) for cid, pct in target_pcts.items()],
            )
            _sync_current_snapshot_if_budget_set(conn, as_of=ref_date)
            return _get_splits_in_conn(conn)

        # Past period: validate and update ONLY this period's snapshot splits
        snap_budget, snap_splits = _prepare_past_period_snapshot_edit(
            conn,
            bounds,
            effective_period_type,
            live_base_budget_vnd,
        )
        active_slugs = set(snap_splits.keys())
        target_slug_pcts: dict[str, int] = (
            {slug: 0 for slug in snap_splits} if replace else dict(snap_splits)
        )

        for key, pct in splits.items():
            if isinstance(pct, bool) or not isinstance(pct, int):
                raise ValueError(f"Split percentage for {key!r} must be an integer, got {pct!r}.")
            if pct < 0 or pct > 100:
                raise ValueError(f"Split percentage for {key!r} must be between 0 and 100, got {pct}.")

            cat = resolve_category(
                conn,
                key,
                include_system=False,
                active_slugs_override=active_slugs,
            )
            if cat.slug not in active_slugs:
                if pct > 0:
                    raise ValueError(
                        f"Category '{cat.name}' is inactive in this period. Activate it first before setting a split."
                    )
                continue
            target_slug_pcts[cat.slug] = pct

        total_pct = sum(target_slug_pcts.values())
        if total_pct > 100:
            raise ValueError(
                f"Total category split is {total_pct}%, which exceeds 100%. Reduce allocations by {total_pct - 100}%."
            )

        periods.upsert_period_snapshot(conn, bounds, snap_budget, target_slug_pcts)
        all_rows = conn.execute(
            "SELECT * FROM categories WHERE is_system = 0 ORDER BY sort_order, id"
        ).fetchall()
        period_active_cats = [
            _row_to_category(r).model_copy(
                update={"is_active": True, "allocation_pct": target_slug_pcts[str(r["slug"])]}
            )
            for r in all_rows
            if str(r["slug"]) in target_slug_pcts
        ]
        return period_active_cats, 100 - total_pct


# ---------------------------------------------------------------------------
# Transactions CRUD & Undo (with past-period Saved reconciliation)
# ---------------------------------------------------------------------------


def add_transaction(
    amount: int | str,
    category: str,
    *,
    tx_date: date | str | None = None,
    note: str = "",
    tx_type: TransactionType = "expense",
    db_path: Path | str | None = None,
) -> Transaction:
    """Log an expense (default) or income transaction and reconcile closed period savings."""
    amount_vnd = parse_vnd(amount)
    if amount_vnd <= 0:
        raise ValueError("Transaction amount must be greater than 0 VND.")
    valid_type = _validate_tx_type(tx_type)
    parsed_date = _parse_iso_date(tx_date, default_today=True)
    assert parsed_date is not None
    clean_note = note.strip()
    now_iso = _utc_now_iso()
    date_iso = parsed_date.isoformat()

    with db_session(db_path) as conn:
        cat = resolve_category(conn, category, include_system=False)
        cursor = conn.execute(
            """
            INSERT INTO transactions (amount_vnd, tx_type, category_id, tx_date, note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (amount_vnd, valid_type, cat.id, date_iso, clean_note, now_iso, now_iso),
        )
        periods.reconcile_savings_for_dates(conn, [date_iso])
        tx = _fetch_transaction_by_id(conn, int(cursor.lastrowid))
        assert tx is not None
        return tx


def edit_transaction(
    tx_id: int,
    *,
    amount: int | str | None = None,
    category: str | None = None,
    tx_date: date | str | None = None,
    note: str | None = None,
    tx_type: TransactionType | None = None,
    db_path: Path | str | None = None,
) -> Transaction:
    """Update fields on an existing transaction and reconcile affected closed periods."""
    with db_session(db_path) as conn:
        existing = _fetch_transaction_by_id(conn, tx_id)
        if existing is None:
            raise ValueError(f"Transaction #{tx_id} not found.")

        new_amount = existing.amount_vnd
        if amount is not None:
            new_amount = parse_vnd(amount)
            if new_amount <= 0:
                raise ValueError("Transaction amount must be greater than 0 VND.")

        new_cat_id = existing.category_id
        if category is not None:
            new_cat_id = resolve_category(conn, category, include_system=False).id

        new_date = existing.tx_date
        if tx_date is not None:
            parsed = _parse_iso_date(tx_date, default_today=False)
            assert parsed is not None
            new_date = parsed.isoformat()

        new_note = existing.note if note is None else note.strip()
        new_type = existing.tx_type if tx_type is None else _validate_tx_type(tx_type)
        now_iso = _utc_now_iso()

        conn.execute(
            """
            UPDATE transactions
            SET amount_vnd = ?, tx_type = ?, category_id = ?, tx_date = ?, note = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_amount, new_type, new_cat_id, new_date, new_note, now_iso, tx_id),
        )
        periods.reconcile_savings_for_dates(conn, [existing.tx_date, new_date])
        updated = _fetch_transaction_by_id(conn, tx_id)
        assert updated is not None
        return updated


def delete_transaction(tx_id: int, *, db_path: Path | str | None = None) -> Transaction:
    """Delete a transaction by ID, reconcile closed period savings, and return the deleted record."""
    with db_session(db_path) as conn:
        existing = _fetch_transaction_by_id(conn, tx_id)
        if existing is None:
            raise ValueError(f"Transaction #{tx_id} not found.")
        conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
        periods.reconcile_savings_for_dates(conn, [existing.tx_date])
        return existing


def undo_last_transaction(*, db_path: Path | str | None = None) -> Transaction | None:
    """Delete and return the most recently logged transaction, reconciling closed periods."""
    with db_session(db_path) as conn:
        row = conn.execute("SELECT id FROM transactions ORDER BY id DESC LIMIT 1").fetchone()
        if row is None:
            return None
        tx_id = int(row["id"])
        tx = _fetch_transaction_by_id(conn, tx_id)
        assert tx is not None
        conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
        periods.reconcile_savings_for_dates(conn, [tx.tx_date])
        return tx


def list_transactions(
    *,
    start_date: date | str | None = None,
    end_date: date | str | None = None,
    category: str | None = None,
    tx_type: TransactionType | None = None,
    limit: int | None = None,
    db_path: Path | str | None = None,
) -> list[Transaction]:
    """Query transactions with optional filters."""
    clauses: list[str] = []
    params: list[object] = []

    start_d = _parse_iso_date(start_date, default_today=False)
    if start_d is not None:
        clauses.append("t.tx_date >= ?")
        params.append(start_d.isoformat())

    end_d = _parse_iso_date(end_date, default_today=False)
    if end_d is not None:
        clauses.append("t.tx_date <= ?")
        params.append(end_d.isoformat())

    if tx_type is not None:
        clauses.append("t.tx_type = ?")
        params.append(_validate_tx_type(tx_type))

    with db_session(db_path) as conn:
        if category is not None:
            cat = resolve_category(conn, category, include_system=True)
            clauses.append("t.category_id = ?")
            params.append(cat.id)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit_sql = ""
        if limit is not None:
            if limit < 0:
                raise ValueError("limit must be non-negative.")
            limit_sql = "LIMIT ?"
            params.append(limit)

        rows = conn.execute(
            f"""
            SELECT
                t.id, t.amount_vnd, t.tx_type, t.category_id,
                c.slug AS category_slug, c.name AS category_name,
                t.tx_date, t.note, t.created_at, t.updated_at
            FROM transactions t
            JOIN categories c ON c.id = t.category_id
            {where}
            ORDER BY t.tx_date DESC, t.id DESC
            {limit_sql}
            """,
            params,
        ).fetchall()
        return [_row_to_transaction(r) for r in rows]


# ---------------------------------------------------------------------------
# Period closure, period resolution, comparison & dashboard queries
# ---------------------------------------------------------------------------


def close_completed_periods(
    *,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> list[SavingsEntry]:
    """Sweep any completed periods into ``savings_entries`` and return new entries."""
    with db_session(db_path) as conn:
        return periods.close_completed_periods(conn, as_of=as_of)


def get_savings_history(
    *,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> list[SavingsEntry]:
    """Close completed periods and return all ``savings_entries`` chronologically."""
    with db_session(db_path) as conn:
        periods.close_completed_periods(conn, as_of=as_of)
        rows = conn.execute(
            "SELECT * FROM savings_entries ORDER BY period_start ASC, id ASC"
        ).fetchall()
        return [_row_to_savings(r) for r in rows]


def _resolve_target_period(
    effective_period_type: PeriodType,
    ref_today: date,
    *,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    strict_future: bool = False,
) -> tuple[periods.PeriodBounds, int, bool, bool]:
    """Resolve ``(viewed_bounds, resolved_offset, is_current_period, can_go_next)``."""
    current_bounds = periods.get_period_bounds(effective_period_type, ref_today)

    if month is not None:
        year, mon = _parse_month_ym(month)
        first_of_month = date(year, mon, 1)
        if effective_period_type == "monthly":
            candidate = periods.get_period_bounds("monthly", first_of_month)
        else:
            if year == ref_today.year and mon == ref_today.month:
                candidate = current_bounds
            else:
                candidate = periods.get_period_bounds("weekly", first_of_month)
                if candidate.start.month != mon:
                    candidate = periods.next_period(candidate)
    elif target_date is not None:
        parsed_target = _parse_iso_date(target_date, default_today=False)
        assert parsed_target is not None
        candidate = periods.get_period_bounds(effective_period_type, parsed_target)
    else:
        if isinstance(period_offset, bool) or not isinstance(period_offset, int):
            raise ValueError("period_offset must be an integer.")
        if period_offset > 0:
            if strict_future:
                raise ValueError("Cannot view future periods.")
            clamped_offset = 0
        else:
            clamped_offset = period_offset
        candidate = periods.shift_period(current_bounds, clamped_offset)

    raw_offset = periods.period_offset_between(current_bounds, candidate)
    if raw_offset > 0:
        if strict_future:
            raise ValueError(
                f"Cannot view future period ({periods.format_period_label(candidate)})."
            )
        candidate = current_bounds
        raw_offset = 0

    is_current = raw_offset == 0
    can_go_next = raw_offset < 0
    return candidate, raw_offset, is_current, can_go_next


def _compute_comparison(
    conn: sqlite3.Connection,
    viewed_bounds: periods.PeriodBounds,
    viewed_expenses: int,
) -> PeriodComparison:
    prev_bounds = periods.prev_period(viewed_bounds)
    row = conn.execute(
        """
        SELECT COALESCE(SUM(amount_vnd), 0) AS prev_expense_vnd
        FROM transactions
        WHERE tx_type = 'expense' AND tx_date BETWEEN ? AND ?
        """,
        (prev_bounds.start.isoformat(), prev_bounds.end.isoformat()),
    ).fetchone()
    prev_expenses = int(row["prev_expense_vnd"]) if row else 0
    delta_vnd = viewed_expenses - prev_expenses
    if prev_expenses == 0:
        delta_pct: float | None = None
    else:
        delta_pct = round((delta_vnd / prev_expenses) * 100.0, 1)
    return PeriodComparison(
        prev_period_label=periods.format_period_label(prev_bounds),
        prev_expenses=prev_expenses,
        expense_delta_vnd=delta_vnd,
        expense_delta_pct=delta_pct,
    )


def _compute_period_summary_in_conn(
    conn: sqlite3.Connection,
    *,
    ref_today: date,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    strict_future: bool = False,
) -> tuple[PeriodSummary, periods.PeriodBounds, PeriodType]:
    budget_row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
    has_live_budget = budget_row is not None
    effective_period_type: PeriodType = (
        budget_row["period_type"] if has_live_budget else "monthly"
    )
    live_base_budget_vnd = int(budget_row["base_budget_vnd"]) if has_live_budget else 0

    bounds, resolved_offset, is_current, can_go_next = _resolve_target_period(
        effective_period_type,
        ref_today,
        period_offset=period_offset,
        target_date=target_date,
        month=month,
        strict_future=strict_future,
    )

    start_str = bounds.start.isoformat()
    end_str = bounds.end.isoformat()

    totals = conn.execute(
        """
        SELECT
            COUNT(*) AS tx_count,
            COALESCE(SUM(CASE WHEN tx_type = 'income' THEN amount_vnd ELSE 0 END), 0) AS extra_income_vnd,
            COALESCE(SUM(CASE WHEN tx_type = 'expense' THEN amount_vnd ELSE 0 END), 0) AS total_expense_vnd
        FROM transactions
        WHERE tx_date BETWEEN ? AND ?
        """,
        (start_str, end_str),
    ).fetchone()
    tx_count = int(totals["tx_count"]) if totals else 0
    extra_income_vnd = int(totals["extra_income_vnd"]) if totals else 0
    total_expense_vnd = int(totals["total_expense_vnd"]) if totals else 0

    snap = periods.get_period_snapshot(conn, effective_period_type, start_str)
    if is_current:
        is_untracked = snap is not None and snap.budget_amount == 0 and tx_count == 0
    elif snap is not None:
        is_untracked = snap.budget_amount == 0 and tx_count == 0
    else:
        is_untracked = _is_period_untracked_in_conn(
            conn,
            effective_period_type,
            bounds,
            is_current=False,
            has_snapshot=False,
            tx_count=tx_count,
        )

    if is_untracked:
        has_budget = has_live_budget
        summary_period_type: PeriodType | None = (
            effective_period_type if has_live_budget else None
        )
        base_budget_vnd = 0
        snapshot_splits: dict[str, int] | None = None
    elif snap is not None:
        has_budget = snap.budget_amount > 0 or has_live_budget
        summary_period_type = effective_period_type if has_budget else None
        base_budget_vnd = snap.budget_amount
        snapshot_splits = None if is_current else snap.splits
    else:
        has_budget = has_live_budget
        summary_period_type = effective_period_type if has_live_budget else None
        base_budget_vnd = live_base_budget_vnd
        snapshot_splits = None

    total_inflow_vnd = base_budget_vnd + extra_income_vnd
    net_cashflow_vnd = total_inflow_vnd - total_expense_vnd
    projected_saved_vnd = max(0, net_cashflow_vnd)

    saved_row = conn.execute(
        "SELECT COALESCE(SUM(saved_vnd), 0) AS total_saved FROM savings_entries"
    ).fetchone()
    cumulative_saved_vnd = int(saved_row["total_saved"]) if saved_row else 0

    spent_rows = conn.execute(
        """
        SELECT category_id, COALESCE(SUM(amount_vnd), 0) AS spent_vnd
        FROM transactions
        WHERE tx_type = 'expense' AND tx_date BETWEEN ? AND ?
        GROUP BY category_id
        """,
        (start_str, end_str),
    ).fetchall()
    spent_by_cat = {int(r["category_id"]): int(r["spent_vnd"]) for r in spent_rows}

    cat_rows = conn.execute(
        "SELECT * FROM categories WHERE is_system = 0 ORDER BY sort_order, id"
    ).fetchall()

    cat_summaries: list[CategorySummary] = []
    allocated_sum = 0
    pct_sum = 0
    for r in cat_rows:
        live_cat = _row_to_category(r)
        if is_untracked:
            is_active = live_cat.is_active
            alloc_pct = 0
            cat = live_cat.model_copy(update={"allocation_pct": 0})
        elif snapshot_splits is not None:
            is_active = live_cat.slug in snapshot_splits
            alloc_pct = int(snapshot_splits[live_cat.slug]) if is_active else 0
            cat = live_cat.model_copy(
                update={"is_active": is_active, "allocation_pct": alloc_pct}
            )
        else:
            cat = live_cat
            is_active = cat.is_active
            alloc_pct = cat.allocation_pct if is_active else 0

        spent_vnd = spent_by_cat.get(cat.id, 0)
        if not is_active and spent_vnd == 0:
            continue
        allocated_vnd = (base_budget_vnd * alloc_pct) // 100 if is_active else 0
        if is_active:
            allocated_sum += allocated_vnd
            pct_sum += alloc_pct
        remaining_vnd = allocated_vnd - spent_vnd
        if allocated_vnd > 0:
            utilization_pct = round((spent_vnd / allocated_vnd) * 100.0, 1)
        else:
            utilization_pct = 0.0
        cat_summaries.append(
            CategorySummary(
                category=cat,
                allocation_pct=alloc_pct,
                allocated_vnd=allocated_vnd,
                spent_vnd=spent_vnd,
                remaining_vnd=remaining_vnd,
                utilization_pct=utilization_pct,
            )
        )

    if is_untracked:
        unallocated_pct = 0
        saved_allocated_vnd = 0
    else:
        unallocated_pct = max(0, 100 - pct_sum)
        saved_allocated_vnd = base_budget_vnd - allocated_sum if has_budget else 0

    comparison = _compute_comparison(conn, bounds, total_expense_vnd)

    summary = PeriodSummary(
        has_budget=has_budget,
        period_type=summary_period_type,
        period_start=start_str,
        period_end=end_str,
        period_offset=resolved_offset,
        period_label=periods.format_period_label(bounds),
        is_current_period=is_current,
        is_untracked=is_untracked,
        can_go_next=can_go_next,
        base_budget_vnd=base_budget_vnd,
        extra_income_vnd=extra_income_vnd,
        total_inflow_vnd=total_inflow_vnd,
        total_expense_vnd=total_expense_vnd,
        net_cashflow_vnd=net_cashflow_vnd,
        projected_saved_vnd=projected_saved_vnd,
        unallocated_pct=unallocated_pct,
        saved_allocated_vnd=saved_allocated_vnd,
        cumulative_saved_vnd=cumulative_saved_vnd,
        transaction_count=tx_count,
        comparison=comparison,
        categories=cat_summaries,
    )
    return summary, bounds, effective_period_type


def _compute_cashflow_series_in_conn(
    conn: sqlite3.Connection,
    bounds: periods.PeriodBounds,
    period_type: PeriodType,
) -> list[DailyCashflow]:
    rows = conn.execute(
        """
        SELECT
            tx_date,
            COALESCE(SUM(CASE WHEN tx_type = 'income' THEN amount_vnd ELSE 0 END), 0) AS income_vnd,
            COALESCE(SUM(CASE WHEN tx_type = 'expense' THEN amount_vnd ELSE 0 END), 0) AS expense_vnd
        FROM transactions
        WHERE tx_date BETWEEN ? AND ?
        GROUP BY tx_date
        """,
        (bounds.start.isoformat(), bounds.end.isoformat()),
    ).fetchall()
    totals_by_date = {
        str(r["tx_date"]): (int(r["income_vnd"]), int(r["expense_vnd"])) for r in rows
    }

    series: list[DailyCashflow] = []
    cursor = bounds.start
    while cursor <= bounds.end:
        iso = cursor.isoformat()
        income_vnd, expense_vnd = totals_by_date.get(iso, (0, 0))
        label = cursor.strftime("%a") if period_type == "weekly" else str(cursor.day)
        series.append(
            DailyCashflow(
                tx_date=iso,
                label=label,
                income_vnd=income_vnd,
                expense_vnd=expense_vnd,
                net_vnd=income_vnd - expense_vnd,
            )
        )
        cursor += timedelta(days=1)
    return series


def get_period_summary(
    *,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
    strict_future: bool = False,
    db_path: Path | str | None = None,
) -> PeriodSummary:
    """Compute the full summary for the selected period, sweeping completed periods first."""
    ref_today = as_of or date.today()
    with db_session(db_path) as conn:
        periods.close_completed_periods(conn, as_of=ref_today)
        summary, _, _ = _compute_period_summary_in_conn(
            conn,
            ref_today=ref_today,
            period_offset=period_offset,
            target_date=target_date,
            month=month,
            strict_future=strict_future,
        )
        return summary


def get_cashflow_series(
    *,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
    strict_future: bool = False,
    db_path: Path | str | None = None,
) -> list[DailyCashflow]:
    """Return one ``DailyCashflow`` entry per day of the selected period."""
    ref_today = as_of or date.today()
    with db_session(db_path) as conn:
        periods.close_completed_periods(conn, as_of=ref_today)

        budget_row = conn.execute("SELECT period_type FROM budget_config WHERE id = 1").fetchone()
        effective_period_type: PeriodType = (
            budget_row["period_type"] if budget_row is not None else "monthly"
        )
        bounds, _, _, _ = _resolve_target_period(
            effective_period_type,
            ref_today,
            period_offset=period_offset,
            target_date=target_date,
            month=month,
            strict_future=strict_future,
        )
        return _compute_cashflow_series_in_conn(conn, bounds, effective_period_type)


def get_dashboard(
    *,
    period_offset: int = 0,
    target_date: date | str | None = None,
    month: str | None = None,
    as_of: date | None = None,
    strict_future: bool = False,
    tx_limit: int = 50,
    db_path: Path | str | None = None,
) -> DashboardData:
    """Assemble full period-aware dashboard payload (summary, comparison, series, savings, transactions)."""
    ref_today = as_of or date.today()
    with db_session(db_path) as conn:
        periods.close_completed_periods(conn, as_of=ref_today)
        summary, bounds, effective_period_type = _compute_period_summary_in_conn(
            conn,
            ref_today=ref_today,
            period_offset=period_offset,
            target_date=target_date,
            month=month,
            strict_future=strict_future,
        )
        cashflow_series = _compute_cashflow_series_in_conn(conn, bounds, effective_period_type)
        savings_rows = conn.execute(
            "SELECT * FROM savings_entries ORDER BY period_start ASC, id ASC"
        ).fetchall()
        savings_history = [_row_to_savings(r) for r in savings_rows]

        tx_rows = conn.execute(
            """
            SELECT
                t.id, t.amount_vnd, t.tx_type, t.category_id,
                c.slug AS category_slug, c.name AS category_name,
                t.tx_date, t.note, t.created_at, t.updated_at
            FROM transactions t
            JOIN categories c ON c.id = t.category_id
            WHERE t.tx_date BETWEEN ? AND ?
            ORDER BY t.tx_date DESC, t.id DESC
            LIMIT ?
            """,
            (bounds.start.isoformat(), bounds.end.isoformat(), tx_limit),
        ).fetchall()
        recent_transactions = [_row_to_transaction(r) for r in tx_rows]

        return DashboardData(
            has_budget=summary.has_budget,
            period_type=summary.period_type,
            period_start=summary.period_start,
            period_end=summary.period_end,
            period_offset=summary.period_offset,
            period_label=summary.period_label,
            is_current_period=summary.is_current_period,
            is_untracked=summary.is_untracked,
            can_go_next=summary.can_go_next,
            base_budget_vnd=summary.base_budget_vnd,
            extra_income_vnd=summary.extra_income_vnd,
            total_inflow_vnd=summary.total_inflow_vnd,
            total_expense_vnd=summary.total_expense_vnd,
            net_cashflow_vnd=summary.net_cashflow_vnd,
            remaining_budget_vnd=summary.net_cashflow_vnd,
            projected_saved_vnd=summary.projected_saved_vnd,
            unallocated_pct=summary.unallocated_pct,
            saved_allocated_vnd=summary.saved_allocated_vnd,
            cumulative_saved_vnd=summary.cumulative_saved_vnd,
            transaction_count=summary.transaction_count,
            comparison=summary.comparison,
            categories=summary.categories,
            cashflow_series=cashflow_series,
            savings_history=savings_history,
            recent_transactions=recent_transactions,
        )


# ---------------------------------------------------------------------------
# Backup
# ---------------------------------------------------------------------------


def backup_database(
    out_dir: Path | str | None = None,
    *,
    db_path: Path | str | None = None,
) -> Path:
    """Create a WAL-safe timestamped SQLite snapshot using ``Connection.backup()``."""
    src_path = get_db_path(db_path)
    target_dir = Path(out_dir).expanduser() if out_dir is not None else src_path.parent / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = target_dir / f"pedri-backup-{timestamp}.db"
    counter = 1
    while backup_path.exists():
        backup_path = target_dir / f"pedri-backup-{timestamp}-{counter}.db"
        counter += 1

    with db_session(src_path) as src_conn:
        dst_conn = sqlite3.connect(str(backup_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()

    return backup_path
