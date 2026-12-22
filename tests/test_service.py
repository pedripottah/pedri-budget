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
