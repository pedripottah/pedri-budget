"""Tests for weekly/monthly period math and idempotent Saved sweeps."""

from __future__ import annotations

from datetime import date

import pytest

from pedri.core import periods, service


def test_weekly_bounds_monday_to_sunday() -> None:
    # 2026-12-22 is a Tuesday
    b = periods.get_period_bounds("weekly", date(2026, 12, 22))
    assert b.start == date(2026, 12, 21)
    assert b.end == date(2026, 12, 27)
    assert b.start.weekday() == 0
    assert b.end.weekday() == 6

    # Sunday belongs to the same Mon–Sun week
    b_sun = periods.get_period_bounds("weekly", date(2026, 12, 27))
    assert b_sun == b

    # Monday starts the next week
    b_mon = periods.get_period_bounds("weekly", date(2026, 12, 28))
    assert b_mon == periods.next_period(b)
    assert b == periods.prev_period(b_mon)


def test_monthly_bounds_leap_year_and_rollover() -> None:
    feb_leap = periods.get_period_bounds("monthly", date(2024, 2, 15))
    assert feb_leap.start == date(2024, 2, 1)
    assert feb_leap.end == date(2024, 2, 29)

    feb_normal = periods.get_period_bounds("monthly", date(2026, 2, 10))
    assert feb_normal.start == date(2026, 2, 1)
    assert feb_normal.end == date(2026, 2, 28)

    dec = periods.get_period_bounds("monthly", date(2026, 12, 22))
    assert dec.start == date(2026, 12, 1)
    assert dec.end == date(2026, 12, 31)
    jan = periods.next_period(dec)
    assert jan.start == date(2027, 1, 1)
    assert jan.end == date(2027, 1, 31)


def test_invalid_period_type() -> None:
    with pytest.raises(ValueError):
        periods.get_period_bounds("yearly", date(2026, 1, 1))  # type: ignore[arg-type]


def test_close_completed_periods_weekly_idempotent_and_reset() -> None:
    # Start budget on week 2026-12-07..2026-12-13
    service.set_budget("1m", "weekly", as_of=date(2026, 12, 8))
    service.add_transaction("300k", "food", tx_date="2026-12-09")
    service.add_transaction("200k", "work", tx_date="2026-12-10", tx_type="income")

    # Week 2: 2026-12-14..2026-12-20 (overspent -> saved floors at 0)
    service.add_transaction("1.2m", "shopping", tx_date="2026-12-15")

    # Active Week 3: 2026-12-21..2026-12-27
    service.add_transaction("50k", "transport", tx_date="2026-12-22")

    closed = service.close_completed_periods(as_of=date(2026, 12, 22))
    assert len(closed) == 2

    # Week 1: 1,000,000 + 200,000 - 300,000 = 900,000
    assert closed[0].period_start == "2026-12-07"
    assert closed[0].period_end == "2026-12-13"
    assert closed[0].saved_vnd == 900_000

    # Week 2: max(0, 1,000,000 + 0 - 1,200,000) = 0
    assert closed[1].period_start == "2026-12-14"
    assert closed[1].period_end == "2026-12-20"
    assert closed[1].saved_vnd == 0

    # Calling again must be idempotent
    assert service.close_completed_periods(as_of=date(2026, 12, 22)) == []

    # Active period resets cleanly to only Week 3 transactions
    summary = service.get_period_summary(as_of=date(2026, 12, 22))
    assert summary.period_start == "2026-12-21"
    assert summary.period_end == "2026-12-27"
    assert summary.total_expense_vnd == 50_000
    assert summary.extra_income_vnd == 0
    assert summary.cumulative_saved_vnd == 900_000


def test_close_completed_periods_monthly_catchup() -> None:
    service.set_budget("5m", "monthly", as_of=date(2026, 10, 5))
    service.add_transaction("2m", "food", tx_date="2026-10-12")
    service.add_transaction("1m", "shopping", tx_date="2026-11-05")
    service.add_transaction("500k", "other", tx_date="2026-11-20", tx_type="income")

    closed = service.close_completed_periods(as_of=date(2026, 12, 22))
    assert [(e.period_start, e.period_end, e.saved_vnd) for e in closed] == [
        ("2026-10-01", "2026-10-31", 3_000_000),
        ("2026-11-01", "2026-11-30", 4_500_000),
    ]
    assert service.get_period_summary(as_of=date(2026, 12, 22)).cumulative_saved_vnd == 7_500_000
