"""Tests for the core service layer (budget, splits, CRUD, undo, summary, backup)."""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import pytest

from pedri.core import service


def test_budget_set_and_update() -> None:
    assert service.get_budget() is None
    cfg = service.set_budget("2.5m", "weekly", as_of=date(2026, 12, 22))
    assert cfg.base_budget_vnd == 2_500_000
    assert cfg.period_type == "weekly"
    assert cfg.active_from == "2026-12-21"

    updated = service.set_budget("10m", "monthly", as_of=date(2026, 12, 22))
    assert updated.base_budget_vnd == 10_000_000
    assert updated.period_type == "monthly"
    assert updated.active_from == "2026-12-01"

    with pytest.raises(ValueError):
        service.set_budget(-100, "monthly")
    with pytest.raises(ValueError):
        service.set_budget("abc", "monthly")

    # Saving 0 clears the current period cleanly
    cleared = service.set_budget(0, "monthly", as_of=date(2026, 12, 22))
    assert cleared.base_budget_vnd == 0
    assert service.get_budget(as_of=date(2026, 12, 22)) is None


def test_splits_validation_and_saved_remainder() -> None:
    cats, saved_pct = service.set_splits({"food": 30, "shopping": 20, "transport": 10})
    assert saved_pct == 40
    pcts = {c.slug: c.allocation_pct for c in cats}
    assert pcts["food-drink"] == 30
    assert pcts["shopping"] == 20
    assert pcts["transport"] == 10

    # Exceeding 100% must fail without mutating DB
    with pytest.raises(ValueError, match="exceeds 100%"):
        service.set_splits({"entertainment": 50})
    _, saved_after_fail = service.get_splits()
    assert saved_after_fail == 40

    # Inactive category cannot take > 0%
    with pytest.raises(ValueError, match="inactive"):
        service.set_splits({"travel": 10})

    # Activating allows split; deactivating resets split to 0%
    service.set_category_active("travel", True)
    _, saved_pct = service.set_splits({"travel": 15})
    assert saved_pct == 25
    deactivated = service.set_category_active("travel", False)
    assert deactivated.is_active is False
    assert deactivated.allocation_pct == 0
    _, saved_pct = service.get_splits()
    assert saved_pct == 40

    # System category Saved cannot be edited or targeted
    with pytest.raises(ValueError, match="System category"):
        service.set_splits({"saved": 10})
    with pytest.raises(ValueError, match="System category"):
        service.set_category_active("saved", False)

    # Replace mode resets unspecified categories to 0
    cats, saved_pct = service.set_splits({"food": 25}, replace=True)
    assert saved_pct == 75
    assert sum(c.allocation_pct for c in cats) == 25

    # Reject booleans and out-of-range values
    with pytest.raises(ValueError):
        service.set_splits({"food": True})  # type: ignore[dict-item]
    with pytest.raises(ValueError):
        service.set_splits({"food": 101})


def test_transaction_crud_and_undo() -> None:
    tx1 = service.add_transaction("45k", "food", tx_date="2026-12-22", note="pho")
    assert tx1.amount_vnd == 45_000
    assert tx1.category_slug == "food-drink"
    assert tx1.tx_type == "expense"

    tx2 = service.add_transaction("1.5m", "work", tx_date="2026-12-22", note="freelance", tx_type="income")
    assert tx2.amount_vnd == 1_500_000
    assert tx2.tx_type == "income"

    edited = service.edit_transaction(tx1.id, amount="55k", note="pho dac biet", category="groceries")
    assert edited.amount_vnd == 55_000
    assert edited.note == "pho dac biet"
    assert edited.category_slug == "groceries"

    listed = service.list_transactions()
    assert [t.id for t in listed] == [tx2.id, tx1.id]

    undone = service.undo_last_transaction()
    assert undone is not None and undone.id == tx2.id

    deleted = service.delete_transaction(tx1.id)
    assert deleted.id == tx1.id
    assert service.undo_last_transaction() is None

    with pytest.raises(ValueError):
        service.add_transaction("10k", "saved")
    with pytest.raises(ValueError):
        service.add_transaction(0, "food")


def test_period_summary_math() -> None:
    service.set_budget("10m", "monthly", as_of=date(2026, 12, 22))
    service.set_splits({"food": 30, "shopping": 20})  # 50% Saved = 5,000,000
    service.add_transaction("500k", "food", tx_date="2026-12-22")
    service.add_transaction("200k", "groceries", tx_date="2026-12-22")  # inactive with spend
    service.add_transaction("1m", "other", tx_date="2026-12-22", tx_type="income")

    summary = service.get_period_summary(as_of=date(2026, 12, 22))
    assert summary.has_budget is True
    assert summary.base_budget_vnd == 10_000_000
    assert summary.extra_income_vnd == 1_000_000
    assert summary.total_inflow_vnd == 11_000_000
    assert summary.total_expense_vnd == 700_000
    assert summary.net_cashflow_vnd == 10_300_000
    assert summary.projected_saved_vnd == 10_300_000
    assert summary.unallocated_pct == 50
    assert summary.saved_allocated_vnd == 5_000_000

    by_slug = {c.category.slug: c for c in summary.categories}
    assert by_slug["food-drink"].allocated_vnd == 3_000_000
    assert by_slug["food-drink"].spent_vnd == 500_000
    assert by_slug["food-drink"].remaining_vnd == 2_500_000
    assert by_slug["groceries"].spent_vnd == 200_000
    assert by_slug["groceries"].allocated_vnd == 0


def test_backup_database_wal_safe(tmp_path: Path) -> None:
    service.set_budget("5m", "monthly", as_of=date(2026, 12, 22))
    service.add_transaction("120k", "food", tx_date="2026-12-22", note="lunch")

    backup_dir = tmp_path / "backups"
    backup_path = service.backup_database(backup_dir)
    assert backup_path.exists()
    assert backup_path.parent == backup_dir

    conn = sqlite3.connect(str(backup_path))
    try:
        count = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        assert count == 1
    finally:
        conn.close()


def test_get_cashflow_series_weekly_and_monthly() -> None:
    service.set_budget("2m", "weekly", as_of=date(2026, 12, 22))
    service.add_transaction("100k", "food", tx_date="2026-12-21")
    service.add_transaction("500k", "other", tx_date="2026-12-22", tx_type="income")

    weekly = service.get_cashflow_series(as_of=date(2026, 12, 22))
    assert len(weekly) == 7
    assert weekly[0].tx_date == "2026-12-21"
    assert weekly[0].label == "Mon"
    assert weekly[0].expense_vnd == 100_000
    assert weekly[0].net_vnd == -100_000
    assert weekly[1].tx_date == "2026-12-22"
    assert weekly[1].income_vnd == 500_000
    assert weekly[1].net_vnd == 500_000

    service.set_budget("5m", "monthly", as_of=date(2026, 12, 22))
    monthly = service.get_cashflow_series(as_of=date(2026, 12, 22))
    assert len(monthly) == 31
    assert monthly[0].label == "1"
    assert monthly[-1].label == "31"


def test_legacy_db_schema_upgrades_non_destructively(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    legacy_db = tmp_path / "legacy-v1.db"
    conn = sqlite3.connect(str(legacy_db))
    try:
        conn.executescript(
            """
            CREATE TABLE budget_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                period_type TEXT NOT NULL,
                base_budget_vnd INTEGER NOT NULL,
                active_from TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL UNIQUE,
                icon TEXT NOT NULL DEFAULT '',
                color TEXT NOT NULL DEFAULT '#0EA5E9',
                is_active INTEGER NOT NULL DEFAULT 0,
                is_system INTEGER NOT NULL DEFAULT 0,
                allocation_pct INTEGER NOT NULL DEFAULT 0,
                sort_order INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount_vnd INTEGER NOT NULL,
                tx_type TEXT NOT NULL DEFAULT 'expense',
                category_id INTEGER NOT NULL,
                tx_date TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE savings_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                period_type TEXT NOT NULL,
                period_start TEXT NOT NULL,
                period_end TEXT NOT NULL,
                budget_vnd INTEGER NOT NULL,
                extra_income_vnd INTEGER NOT NULL,
                expense_vnd INTEGER NOT NULL,
                saved_vnd INTEGER NOT NULL,
                closed_at TEXT NOT NULL,
                UNIQUE(period_type, period_start, period_end)
            );
            INSERT INTO budget_config VALUES (1, 'monthly', 6000000, '2026-12-01', '2026-12-01T00:00:00+00:00');
            INSERT INTO categories (id, slug, name, is_active, is_system, allocation_pct, sort_order)
            VALUES (1, 'food-drink', 'Food & Drink', 1, 0, 35, 1);
            INSERT INTO transactions VALUES
                (1, 200000, 'expense', 1, '2026-11-18', 'legacy meal', '2026-11-18T00:00:00+00:00', '2026-11-18T00:00:00+00:00'),
                (2, 150000, 'expense', 1, '2026-12-10', 'dec meal', '2026-12-10T00:00:00+00:00', '2026-12-10T00:00:00+00:00');
            """
        )
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setenv("PEDRI_DB_PATH", str(legacy_db))

    curr = service.get_dashboard(as_of=date(2026, 12, 24))
    assert curr.total_expense_vnd == 150_000
    assert curr.base_budget_vnd == 6_000_000

    # Past period without snapshot falls back gracefully to current budget/splits without losing tx
    prev = service.get_dashboard(period_offset=-1, as_of=date(2026, 12, 24))
    assert prev.period_label == "Nov 2026"
    assert prev.total_expense_vnd == 200_000
    assert prev.base_budget_vnd == 6_000_000
    food_prev = next(c for c in prev.categories if c.category.slug == "food-drink")
    assert food_prev.allocation_pct == 35


def test_period_snapshots_preserve_historical_budget_and_splits() -> None:
    # October 2026: 5M budget, food=40%, shopping=20%
    service.set_budget("5m", "monthly", as_of=date(2026, 10, 10))
    service.set_splits({"food": 40, "shopping": 20}, replace=True, as_of=date(2026, 10, 10))
    service.add_transaction("1.2m", "food", tx_date="2026-10-15", note="oct food")

    # November 2026: 8M budget, shopping disabled, travel enabled at 35%, food=25%
    service.set_budget("8m", "monthly", as_of=date(2026, 11, 10))
    service.set_category_active("shopping", False, as_of=date(2026, 11, 10))
    service.set_category_active("travel", True, as_of=date(2026, 11, 10))
    service.set_splits({"food": 25, "travel": 35}, replace=True, as_of=date(2026, 11, 10))
    service.add_transaction("900k", "travel", tx_date="2026-11-12", note="da lat")

    # December 2026: 12M budget, food=50%, travel=10%
    service.set_budget("12m", "monthly", as_of=date(2026, 12, 24))
    service.set_splits({"food": 50, "travel": 10}, replace=True, as_of=date(2026, 12, 24))
    service.add_transaction("600k", "food", tx_date="2026-12-20", note="dec dinner")

    # Inspect October via period_offset=-2 and month="2026-10"
    oct_dash = service.get_dashboard(period_offset=-2, as_of=date(2026, 12, 24))
    assert oct_dash.period_label == "Oct 2026"
    assert oct_dash.period_offset == -2
    assert oct_dash.is_current_period is False
    assert oct_dash.can_go_next is True
    assert oct_dash.base_budget_vnd == 5_000_000
    assert oct_dash.total_expense_vnd == 1_200_000
    oct_by_slug = {c.category.slug: c for c in oct_dash.categories}
    assert oct_by_slug["food-drink"].allocation_pct == 40
    assert oct_by_slug["food-drink"].allocated_vnd == 2_000_000
    assert oct_by_slug["shopping"].allocation_pct == 20
    assert "travel" not in oct_by_slug

    oct_by_month = service.get_dashboard(month="2026-10", as_of=date(2026, 12, 24))
    assert oct_by_month.period_start == "2026-10-01"
    assert oct_by_month.base_budget_vnd == 5_000_000

    # Inspect November via target_date
    nov_dash = service.get_dashboard(target_date=date(2026, 11, 20), as_of=date(2026, 12, 24))
    assert nov_dash.period_label == "Nov 2026"
    assert nov_dash.period_offset == -1
    assert nov_dash.base_budget_vnd == 8_000_000
    nov_by_slug = {c.category.slug: c for c in nov_dash.categories}
    assert nov_by_slug["food-drink"].allocation_pct == 25
    assert nov_by_slug["travel"].allocation_pct == 35
    assert "shopping" not in nov_by_slug

    # Inspect September (untouched past period: no snapshot, no tx, no sweep) -> zero leak
    sep_dash = service.get_dashboard(period_offset=-3, as_of=date(2026, 12, 24))
    assert sep_dash.period_label == "Sep 2026"
    assert sep_dash.is_untracked is True
    assert sep_dash.base_budget_vnd == 0
    assert sep_dash.total_inflow_vnd == 0
    assert sep_dash.remaining_budget_vnd == 0
    assert all(c.allocated_vnd == 0 for c in sep_dash.categories)


def test_past_period_mutations_reconcile_saved_sweeps_accurately() -> None:
    # Nov 2026: 5M budget, 1M expense -> sweeps 4M into Saved
    service.set_budget("5m", "monthly", as_of=date(2026, 11, 5))
    service.add_transaction("1m", "food", tx_date="2026-11-10", note="groceries")

    dec_dash = service.get_dashboard(as_of=date(2026, 12, 24))
    assert dec_dash.cumulative_saved_vnd == 4_000_000

    # Change Dec budget to 9M; Nov's swept Saved must still honor Nov's 5M snapshot
    service.set_budget("9m", "monthly", as_of=date(2026, 12, 24))

    # 1. Add backdated expense in Nov (+500k expense -> saved drops to 3.5M)
    late_exp = service.add_transaction("500k", "shopping", tx_date="2026-11-22", note="jacket")
    assert service.get_dashboard(as_of=date(2026, 12, 24)).cumulative_saved_vnd == 3_500_000

    # 2. Add backdated income in Nov (+300k income -> saved rises to 3.8M)
    late_inc = service.add_transaction("300k", "other", tx_date="2026-11-25", tx_type="income")
    assert service.get_dashboard(as_of=date(2026, 12, 24)).cumulative_saved_vnd == 3_800_000

    # 3. Edit backdated expense to overspend Nov (6M -> saved floors cleanly at 0)
    service.edit_transaction(late_exp.id, amount="6m")
    history = service.get_savings_history(as_of=date(2026, 12, 24))
    assert len(history) == 1
    assert history[0].budget_vnd == 5_000_000
    assert history[0].extra_income_vnd == 300_000
    assert history[0].expense_vnd == 7_000_000
    assert history[0].saved_vnd == 0

    # 4. Move that transaction out of Nov into Dec -> Nov reconciles to 5M + 300k - 1M = 4.3M
    service.edit_transaction(late_exp.id, amount="400k", tx_date="2026-12-03")
    assert service.get_dashboard(as_of=date(2026, 12, 24)).cumulative_saved_vnd == 4_300_000

    # 5. Delete backdated income in Nov -> Nov reconciles back to 4.0M
    service.delete_transaction(late_inc.id)
    assert service.get_dashboard(as_of=date(2026, 12, 24)).cumulative_saved_vnd == 4_000_000

    # 6. Add & undo a backdated Nov expense -> reconciles down then back up to 4.0M
    service.add_transaction("250k", "transport", tx_date="2026-11-28")
    assert service.get_dashboard(as_of=date(2026, 12, 24)).cumulative_saved_vnd == 3_750_000
    undone = service.undo_last_transaction()
    assert undone is not None and undone.tx_date == "2026-11-28"
    assert service.get_dashboard(as_of=date(2026, 12, 24)).cumulative_saved_vnd == 4_000_000


def test_future_clamping_and_comparison_edge_cases() -> None:
    service.set_budget("4m", "weekly", as_of=date(2026, 12, 24))
    # Prior week (Dec 14-20): 0 expenses initially -> expense_delta_pct must be None
    service.add_transaction("500k", "food", tx_date="2026-12-22")

    curr = service.get_dashboard(as_of=date(2026, 12, 24))
    assert curr.period_label == "Dec 21–27, 2026"
    assert curr.is_current_period is True
    assert curr.can_go_next is False
    assert curr.comparison.prev_period_label == "Dec 14–20, 2026"
    assert curr.comparison.prev_expenses == 0
    assert curr.comparison.expense_delta_vnd == 500_000
    assert curr.comparison.expense_delta_pct is None

    # Future offsets and dates clamp cleanly to current period
    clamped_offset = service.get_dashboard(period_offset=4, as_of=date(2026, 12, 24))
    assert clamped_offset.period_offset == 0
    assert clamped_offset.period_start == "2026-12-21"
    assert clamped_offset.is_current_period is True
    assert clamped_offset.can_go_next is False

    clamped_date = service.get_dashboard(target_date=date(2027, 5, 1), as_of=date(2026, 12, 24))
    assert clamped_date.period_offset == 0
    assert clamped_date.period_start == "2026-12-21"

    clamped_series = service.get_cashflow_series(period_offset=2, as_of=date(2026, 12, 24))
    assert clamped_series[0].tx_date == "2026-12-21"

    # Populate prior week with 1,000,000 -> current 500,000 is -50.0% (-500,000 VND)
    service.add_transaction("1m", "shopping", tx_date="2026-12-16")
    curr_down = service.get_dashboard(as_of=date(2026, 12, 24))
    assert curr_down.comparison.prev_expenses == 1_000_000
    assert curr_down.comparison.expense_delta_vnd == -500_000
    assert curr_down.comparison.expense_delta_pct == -50.0

    # Add 750,000 more in current week -> 1,250,000 vs 1,000,000 is +25.0% (+250,000 VND)
    service.add_transaction("750k", "transport", tx_date="2026-12-23")
    curr_up = service.get_dashboard(as_of=date(2026, 12, 24))
    assert curr_up.comparison.expense_delta_vnd == 250_000
    assert curr_up.comparison.expense_delta_pct == 25.0


def test_untouched_past_periods_and_scoped_edits_monthly(isolated_db: Path) -> None:
    # Configure current month (Dec 2026): 10M, food=40%, shopping=20%
    service.set_budget("10m", "monthly", as_of=date(2026, 12, 24))
    service.set_splits({"food": 40, "shopping": 20}, replace=True, as_of=date(2026, 12, 24))

    # Untouched Nov (-1) and Oct (-2) must NOT leak current global budget
    nov_untracked = service.get_dashboard(period_offset=-1, as_of=date(2026, 12, 24))
    oct_untracked = service.get_dashboard(period_offset=-2, as_of=date(2026, 12, 24))
    for untracked in (nov_untracked, oct_untracked):
        assert untracked.is_untracked is True
        assert untracked.base_budget_vnd == 0
        assert untracked.total_inflow_vnd == 0
        assert untracked.total_expense_vnd == 0
        assert untracked.remaining_budget_vnd == 0
        assert untracked.unallocated_pct == 0
        assert untracked.saved_allocated_vnd == 0
        assert all(c.allocated_vnd == 0 for c in untracked.categories)

    # Merely browsing untouched past periods must NOT insert fake snapshots or sweeps
    conn = sqlite3.connect(str(isolated_db))
    try:
        snaps = conn.execute("SELECT period_start FROM period_snapshots").fetchall()
        sweeps = conn.execute("SELECT COUNT(*) FROM savings_entries").fetchone()[0]
        assert [r[0] for r in snaps] == ["2026-12-01"]
        assert sweeps == 0
    finally:
        conn.close()

    # Editing current period's budget to 15M must leave untouched Nov & Oct at 0
    service.set_budget("15m", "monthly", as_of=date(2026, 12, 24))
    assert service.get_dashboard(period_offset=-1, as_of=date(2026, 12, 24)).base_budget_vnd == 0
    assert service.get_dashboard(period_offset=-1, as_of=date(2026, 12, 24)).is_untracked is True

    # Switching cadence on a past period is rejected
    with pytest.raises(ValueError, match="current period"):
        service.set_budget("6m", "weekly", period_offset=-1, as_of=date(2026, 12, 24))

    # Scoped edit on Nov (-1): 6M budget, disable shopping, enable travel=35%, food=25%
    service.set_budget("6m", period_offset=-1, as_of=date(2026, 12, 24))
    service.set_category_active("shopping", False, period_offset=-1, as_of=date(2026, 12, 24))
    service.set_category_active("travel", True, period_offset=-1, as_of=date(2026, 12, 24))
    service.set_splits({"food": 25, "travel": 35}, replace=True, period_offset=-1, as_of=date(2026, 12, 24))

    nov_edited = service.get_dashboard(period_offset=-1, as_of=date(2026, 12, 24))
    assert nov_edited.is_untracked is False
    assert nov_edited.base_budget_vnd == 6_000_000
    nov_cats = {c.category.slug: c for c in nov_edited.categories}
    assert nov_cats["food-drink"].allocation_pct == 25
    assert nov_cats["food-drink"].allocated_vnd == 1_500_000
    assert nov_cats["travel"].allocation_pct == 35
    assert "shopping" not in nov_cats

    # Current Dec (0) and untouched Oct (-2) remain completely unchanged
    dec_curr = service.get_dashboard(period_offset=0, as_of=date(2026, 12, 24))
    assert dec_curr.base_budget_vnd == 15_000_000
    dec_cats = {c.category.slug: c for c in dec_curr.categories}
    assert dec_cats["food-drink"].allocation_pct == 40
    assert dec_cats["shopping"].allocation_pct == 20
    assert "travel" not in dec_cats

    oct_still_untracked = service.get_dashboard(period_offset=-2, as_of=date(2026, 12, 24))
    assert oct_still_untracked.is_untracked is True
    assert oct_still_untracked.base_budget_vnd == 0


def test_untouched_past_periods_and_scoped_edits_weekly() -> None:
    # Configure current week (Dec 21–27, 2026): 2M weekly, food=50%, transport=15%
    service.set_budget("2m", "weekly", as_of=date(2026, 12, 24))
    service.set_splits({"food": 50, "transport": 15}, replace=True, as_of=date(2026, 12, 24))

    w_prev1 = service.get_dashboard(period_offset=-1, as_of=date(2026, 12, 24))
    w_prev2 = service.get_dashboard(period_offset=-2, as_of=date(2026, 12, 24))
    assert w_prev1.period_label == "Dec 14–20, 2026"
    assert w_prev1.is_untracked is True
    assert w_prev1.base_budget_vnd == 0
    assert w_prev1.remaining_budget_vnd == 0
    assert all(c.allocated_vnd == 0 for c in w_prev1.categories)
    assert w_prev2.is_untracked is True
    assert w_prev2.base_budget_vnd == 0

    # Updating current week's budget to 3M must NOT affect untouched past weeks
    service.set_budget("3m", "weekly", as_of=date(2026, 12, 24))
    assert service.get_dashboard(period_offset=-1, as_of=date(2026, 12, 24)).base_budget_vnd == 0
    assert service.get_dashboard(period_offset=-1, as_of=date(2026, 12, 24)).is_untracked is True

    # Scoped edit on week -1 (Dec 14–20): 1.8M budget, food=30%, entertainment=20%
    service.set_budget("1.8m", period_offset=-1, as_of=date(2026, 12, 24))
    service.set_splits(
        {"food": 30, "entertainment": 20},
        replace=True,
        period_offset=-1,
        as_of=date(2026, 12, 24),
    )

    w_prev1_after = service.get_dashboard(period_offset=-1, as_of=date(2026, 12, 24))
    assert w_prev1_after.is_untracked is False
    assert w_prev1_after.base_budget_vnd == 1_800_000
    w1_cats = {c.category.slug: c for c in w_prev1_after.categories}
    assert w1_cats["food-drink"].allocation_pct == 30
    assert w1_cats["entertainment"].allocation_pct == 20
    assert w1_cats["transport"].allocation_pct == 0

    # Current week (0) and untouched week (-2) remain unchanged
    w_curr = service.get_dashboard(period_offset=0, as_of=date(2026, 12, 24))
    assert w_curr.base_budget_vnd == 3_000_000
    curr_cats = {c.category.slug: c for c in w_curr.categories}
    assert curr_cats["food-drink"].allocation_pct == 50
    assert curr_cats["transport"].allocation_pct == 15

    w_prev2_after = service.get_dashboard(period_offset=-2, as_of=date(2026, 12, 24))
    assert w_prev2_after.is_untracked is True
    assert w_prev2_after.base_budget_vnd == 0


def test_editing_swept_past_period_budget_reconciles_saved_entry() -> None:
    # Start in Nov 2026 with 5M budget and 1M expense -> sweeps 4M into Saved in Dec
    service.set_budget("5m", "monthly", as_of=date(2026, 11, 10))
    service.add_transaction("1m", "food", tx_date="2026-11-15")
    assert service.get_dashboard(as_of=date(2026, 12, 24)).cumulative_saved_vnd == 4_000_000

    # Edit Nov (-1) budget from 5M to 6.5M -> Nov's swept Saved reconciles to 5.5M, Dec stays 5M
    service.set_budget("6.5m", period_offset=-1, as_of=date(2026, 12, 24))
    dec = service.get_dashboard(period_offset=0, as_of=date(2026, 12, 24))
    assert dec.base_budget_vnd == 5_000_000
    assert dec.cumulative_saved_vnd == 5_500_000


@pytest.mark.parametrize("cadence", ["monthly", "weekly"])
@pytest.mark.parametrize("clear_input", [0, "0", "", "   ", None])
def test_clear_past_period_empty_returns_to_untracked(
    isolated_db: Path,
    cadence: str,
    clear_input: int | str | None,
) -> None:
    ref = date(2026, 12, 24)
    service.set_budget("10m", cadence, as_of=ref)  # type: ignore[arg-type]
    service.set_budget("4m", period_offset=-1, as_of=ref)

    populated = service.get_dashboard(period_offset=-1, as_of=ref)
    assert populated.is_untracked is False
    assert populated.base_budget_vnd == 4_000_000

    # Clear past period -1 -> snapshot removed, returns to is_untracked=True
    cleared_cfg = service.set_budget(clear_input, period_offset=-1, as_of=ref)
    assert cleared_cfg.base_budget_vnd == 0

    after = service.get_dashboard(period_offset=-1, as_of=ref)
    assert after.is_untracked is True
    assert after.base_budget_vnd == 0
    assert after.remaining_budget_vnd == 0
    assert service.get_budget(period_offset=-1, as_of=ref) is None

    # Current period remains completely intact
    curr = service.get_dashboard(period_offset=0, as_of=ref)
    assert curr.is_untracked is False
    assert curr.base_budget_vnd == 10_000_000

    # No lingering snapshot row for past period -1
    conn = sqlite3.connect(str(isolated_db))
    try:
        rows = conn.execute(
            "SELECT period_start FROM period_snapshots WHERE period_type = ?",
            (cadence,),
        ).fetchall()
        assert [r[0] for r in rows] == [curr.period_start]
    finally:
        conn.close()


@pytest.mark.parametrize("cadence", ["monthly", "weekly"])
def test_clear_past_period_with_stale_zero_activity_sweep_removes_sweep(cadence: str) -> None:
    start_ref = date(2026, 11, 5) if cadence == "monthly" else date(2026, 12, 8)
    curr_ref = date(2026, 12, 24) if cadence == "monthly" else date(2026, 12, 16)

    # Set budget in prior period with zero transactions; rollover creates a sweep
    service.set_budget("5m", cadence, as_of=start_ref)  # type: ignore[arg-type]
    before_curr = service.get_dashboard(period_offset=0, as_of=curr_ref)
    assert before_curr.cumulative_saved_vnd == 5_000_000

    # Clearing that zero-activity past period removes snapshot & stale sweep
    service.set_budget(0, period_offset=-1, as_of=curr_ref)
    past = service.get_dashboard(period_offset=-1, as_of=curr_ref)
    assert past.is_untracked is True
    assert past.base_budget_vnd == 0

    # Cumulative saved drops stale sweep, and current period keeps its global 5M budget
    after_curr = service.get_dashboard(period_offset=0, as_of=curr_ref)
    assert after_curr.cumulative_saved_vnd == 0
    assert after_curr.base_budget_vnd == 5_000_000
    assert after_curr.is_untracked is False


@pytest.mark.parametrize("cadence", ["monthly", "weekly"])
def test_clear_current_period_does_not_mutate_other_periods_or_global_default(
    cadence: str,
) -> None:
    ref = date(2026, 12, 24)
    service.set_budget("10m", cadence, as_of=ref)  # type: ignore[arg-type]
    service.set_splits({"food": 40, "shopping": 20}, replace=True, as_of=ref)
    service.set_budget("6m", period_offset=-1, as_of=ref)

    # Clear current period with blank string
    cleared = service.set_budget("", period_offset=0, as_of=ref)
    assert cleared.base_budget_vnd == 0
    assert service.get_budget(period_offset=0, as_of=ref) is None

    # Current period with 0 transactions becomes is_untracked=True, budget=0
    curr_empty = service.get_dashboard(period_offset=0, as_of=ref)
    assert curr_empty.is_current_period is True
    assert curr_empty.is_untracked is True
    assert curr_empty.base_budget_vnd == 0
    assert curr_empty.remaining_budget_vnd == 0

    # Past period (-1) and untouched (-2) remain untouched
    past_1 = service.get_dashboard(period_offset=-1, as_of=ref)
    assert past_1.is_untracked is False
    assert past_1.base_budget_vnd == 6_000_000

    past_2 = service.get_dashboard(period_offset=-2, as_of=ref)
    assert past_2.is_untracked is True
    assert past_2.base_budget_vnd == 0

    # Adding a transaction in cleared current period shows real cashflow against 0 VND budget
    tx = service.add_transaction("250k", "food", tx_date=ref.isoformat(), note="dinner")
    curr_with_tx = service.get_dashboard(period_offset=0, as_of=ref)
    assert curr_with_tx.is_untracked is False
    assert curr_with_tx.base_budget_vnd == 0
    assert curr_with_tx.total_expense_vnd == 250_000
    assert curr_with_tx.net_cashflow_vnd == -250_000
    assert curr_with_tx.remaining_budget_vnd == -250_000

    # Deleting the transaction returns current period back to is_untracked=True
    service.delete_transaction(tx.id)
    assert service.get_dashboard(period_offset=0, as_of=ref).is_untracked is True

    # Global default budget (10M) was NOT wiped: advancing to next period inherits 10M
    next_ref = date(2027, 1, 10) if cadence == "monthly" else date(2026, 12, 29)
    next_curr = service.get_dashboard(period_offset=0, as_of=next_ref)
    assert next_curr.base_budget_vnd == 10_000_000
    assert next_curr.is_untracked is False


@pytest.mark.parametrize("cadence", ["monthly", "weekly"])
def test_clear_past_period_with_transactions_keeps_zero_budget_and_reconciles_saved(
    cadence: str,
) -> None:
    start_ref = date(2026, 11, 5) if cadence == "monthly" else date(2026, 12, 8)
    tx_date = "2026-11-12" if cadence == "monthly" else "2026-12-09"
    curr_ref = date(2026, 12, 24) if cadence == "monthly" else date(2026, 12, 16)

    # Prior period has 5M budget, 800k extra income, 300k expense -> sweeps 5.5M into Saved
    service.set_budget("5m", cadence, as_of=start_ref)  # type: ignore[arg-type]
    service.add_transaction("800k", "other", tx_date=tx_date, tx_type="income")
    service.add_transaction("300k", "food", tx_date=tx_date, tx_type="expense")

    assert service.get_dashboard(period_offset=0, as_of=curr_ref).cumulative_saved_vnd == 5_500_000

    # Clear prior period budget -> budget_amount=0 (no fallback to 5M), Saved reconciles to 500k
    service.set_budget(0, period_offset=-1, as_of=curr_ref)
    # Idempotent second clear
    service.set_budget("", period_offset=-1, as_of=curr_ref)

    past = service.get_dashboard(period_offset=-1, as_of=curr_ref)
    assert past.is_untracked is False
    assert past.base_budget_vnd == 0
    assert past.extra_income_vnd == 800_000
    assert past.total_expense_vnd == 300_000
    assert past.net_cashflow_vnd == 500_000
    assert past.remaining_budget_vnd == 500_000

    curr = service.get_dashboard(period_offset=0, as_of=curr_ref)
    assert curr.base_budget_vnd == 5_000_000
    assert curr.cumulative_saved_vnd == 500_000
