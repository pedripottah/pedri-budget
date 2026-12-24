"""Single-source-of-truth service layer for pedri.

All budget math, category splits, period snapshots, transaction CRUD, Saved sweeps,
period-over-period comparisons, and backups live here.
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


def _sync_current_snapshot_if_budget_set(
    conn: sqlite3.Connection,
    *,
    as_of: date | None = None,
    close_before_sync: bool = False,
) -> None:
    """Upsert ``period_snapshots`` for the active period whenever budget/splits change."""
    budget_row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
    if budget_row is None:
        return
    period_type: PeriodType = budget_row["period_type"]
    base_budget_vnd = int(budget_row["base_budget_vnd"])
    active_from = date.fromisoformat(str(budget_row["active_from"]))
    ref_date = as_of if as_of is not None else max(date.today(), active_from)
    if close_before_sync:
        periods.close_completed_periods(conn, as_of=ref_date)
    bounds = periods.get_period_bounds(period_type, ref_date)
    periods.upsert_period_snapshot(conn, bounds, base_budget_vnd)


# ---------------------------------------------------------------------------
# Budget configuration
# ---------------------------------------------------------------------------


def get_budget(*, db_path: Path | str | None = None) -> BudgetConfig | None:
    """Return the current budget configuration, or ``None`` if not set yet."""
    with db_session(db_path) as conn:
        row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
        return _row_to_budget(row) if row is not None else None


def set_budget(
    amount: int | str,
    period_type: PeriodType,
    *,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> BudgetConfig:
    """Set or update the weekly/monthly base budget (in VND).

    Sweeps any completed periods under the previous budget config first and
    records a snapshot for the active period.
    """
    amount_vnd = parse_vnd(amount)
    if amount_vnd <= 0:
        raise ValueError("Budget amount must be greater than 0 VND.")
    valid_period = _validate_period_type(period_type)
    ref_date = as_of or date.today()
    bounds = periods.get_period_bounds(valid_period, ref_date)
    now_iso = _utc_now_iso()

    with db_session(db_path) as conn:
        periods.close_completed_periods(conn, as_of=ref_date)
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
            (valid_period, amount_vnd, bounds.start.isoformat(), now_iso),
        )
        periods.upsert_period_snapshot(conn, bounds, amount_vnd)
        row = conn.execute("SELECT * FROM budget_config WHERE id = 1").fetchone()
        assert row is not None
        return _row_to_budget(row)


# ---------------------------------------------------------------------------
# Categories & percentage splits
# ---------------------------------------------------------------------------


def list_categories(
    *,
    active_only: bool = False,
    include_system: bool = False,
    db_path: Path | str | None = None,
) -> list[Category]:
    """List preset categories ordered by ``sort_order``."""
    clauses: list[str] = []
    if active_only:
        clauses.append("is_active = 1")
    if not include_system:
        clauses.append("is_system = 0")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with db_session(db_path) as conn:
        rows = conn.execute(f"SELECT * FROM categories {where} ORDER BY sort_order, id").fetchall()
        return [_row_to_category(r) for r in rows]


def resolve_category(
    conn: sqlite3.Connection,
    identifier: str,
    *,
    include_system: bool = False,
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

    # Normalized slug prefix match (treat spaces / '&' loosely so "food" matches "food-drink")
    active_matches = [
        c for c in allowed if c.is_active and (c.slug.lower().startswith(needle) or c.name.lower().startswith(needle))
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


def set_category_active(
    category: str,
    active: bool,
    *,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> Category:
    """Activate or deactivate a non-system preset category.

    Deactivating a category automatically clears its ``allocation_pct`` to 0.
    Updates the current period snapshot when a budget is configured.
    """
    with db_session(db_path) as conn:
        budget_row = conn.execute("SELECT active_from FROM budget_config WHERE id = 1").fetchone()
        if budget_row is not None:
            active_from = date.fromisoformat(str(budget_row["active_from"]))
            ref_date = as_of if as_of is not None else max(date.today(), active_from)
            periods.close_completed_periods(conn, as_of=ref_date)

        cat = resolve_category(conn, category, include_system=False)
        if active:
            conn.execute("UPDATE categories SET is_active = 1 WHERE id = ?", (cat.id,))
        else:
            conn.execute(
                "UPDATE categories SET is_active = 0, allocation_pct = 0 WHERE id = ?",
                (cat.id,),
            )
        _sync_current_snapshot_if_budget_set(conn, as_of=as_of)
        row = conn.execute("SELECT * FROM categories WHERE id = ?", (cat.id,)).fetchone()
        assert row is not None
        return _row_to_category(row)


def _get_splits_in_conn(conn: sqlite3.Connection) -> tuple[list[Category], int]:
    rows = conn.execute(
        "SELECT * FROM categories WHERE is_active = 1 AND is_system = 0 ORDER BY sort_order, id"
    ).fetchall()
    cats = [_row_to_category(r) for r in rows]
    total_pct = sum(c.allocation_pct for c in cats)
    return cats, 100 - total_pct


def get_splits(*, db_path: Path | str | None = None) -> tuple[list[Category], int]:
    """Return ``(active_categories, unallocated_saved_pct)``."""
    with db_session(db_path) as conn:
        return _get_splits_in_conn(conn)


def set_splits(
    splits: dict[str, int],
    *,
    replace: bool = False,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> tuple[list[Category], int]:
    """Set category budget percentage splits and persist the current period snapshot.

    Validates that each percentage is an integer in ``[0, 100]``, rejects assigning
    ``> 0%`` to inactive categories, rejects the system ``Saved`` category, and
    ensures the resulting sum is ``<= 100%``. Unallocated percentage becomes ``Saved``.
    """
    with db_session(db_path) as conn:
        budget_row = conn.execute("SELECT active_from FROM budget_config WHERE id = 1").fetchone()
        if budget_row is not None:
            active_from = date.fromisoformat(str(budget_row["active_from"]))
            ref_date = as_of if as_of is not None else max(date.today(), active_from)
            periods.close_completed_periods(conn, as_of=ref_date)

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
        _sync_current_snapshot_if_budget_set(conn, as_of=as_of)
        return _get_splits_in_conn(conn)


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

    snap = (
        None
        if is_current
        else periods.get_period_snapshot(conn, effective_period_type, start_str)
    )
    if snap is not None:
        has_budget = snap.budget_amount > 0 or has_live_budget
        summary_period_type: PeriodType | None = effective_period_type if has_budget else None
        base_budget_vnd = snap.budget_amount
        snapshot_splits: dict[str, int] | None = snap.splits
    else:
        has_budget = has_live_budget
        summary_period_type = effective_period_type if has_live_budget else None
        base_budget_vnd = live_base_budget_vnd
        snapshot_splits = None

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
        if snapshot_splits is not None:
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
