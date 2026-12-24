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
        service.set_budget(0, "monthly")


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

    # Inspect September (no snapshot existed yet) -> falls back gracefully to current budget & splits
    sep_dash = service.get_dashboard(period_offset=-3, as_of=date(2026, 12, 24))
    assert sep_dash.period_label == "Sep 2026"
    assert sep_dash.base_budget_vnd == 12_000_000
    sep_by_slug = {c.category.slug: c for c in sep_dash.categories}
    assert sep_by_slug["food-drink"].allocation_pct == 50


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
