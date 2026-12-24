"""Smoke and interaction tests for the pedri Textual TUI."""

from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path

import pytest
from textual.widgets import Input, Static, Switch

from pedri.core import periods, service
from pedri.tui.app import PedriApp
from pedri.tui.screens.budget_splits import BudgetSplitsScreen, SplitCategoryRow
from pedri.tui.screens.home import HomeScreen, TransactionRow
from pedri.tui.screens.quick_log import CategoryOptionList, QuickLogModal


def test_tui_startup_empty_and_populated() -> None:
    async def run_empty() -> None:
        app = PedriApp()
        async with app.run_test(size=(120, 38)) as pilot:
            await pilot.pause()
            assert isinstance(app.screen, HomeScreen)
            assert app.screen.query_one("#hero-bar") is not None
            assert app.screen.query_one("#chart-in-out") is not None
            assert app.screen.query_one("#chart-cashflow") is not None
            assert app.screen.query_one("#categories-panel") is not None
            assert app.screen.query_one("#transactions-panel") is not None

    asyncio.run(run_empty())

    service.set_budget("2m", "weekly")
    service.set_splits({"food": 40, "transport": 20})
    service.add_transaction("45k", "food", note="coffee")
    service.add_transaction("300k", "other", tx_type="income", note="bonus")

    async def run_populated() -> None:
        app = PedriApp()
        async with app.run_test(size=(120, 38)) as pilot:
            await pilot.pause()
            assert isinstance(app.screen, HomeScreen)
            balance_text = str(app.screen.query_one("#hero-balance", Static).content)
            assert "2,255,000 ₫" in balance_text

    asyncio.run(run_populated())


def test_tui_quick_log_and_undo() -> None:
    service.set_budget("5m", "monthly")

    async def scenario() -> None:
        app = PedriApp()
        async with app.run_test(size=(120, 38)) as pilot:
            await pilot.pause()
            # Open Quick Log modal with 'a'
            await pilot.press("a")
            await pilot.pause()
            assert isinstance(app.screen, QuickLogModal)

            # Step 1: Enter shorthand amount -> Enter focuses category list
            amount_input = app.screen.query_one("#log-amount", Input)
            amount_input.value = "45k"
            await pilot.pause()
            preview = str(app.screen.query_one("#log-amount-preview", Static).content)
            assert "45,000 ₫" in preview
            await pilot.press("enter")
            await pilot.pause()

            # Step 2/3: Press Enter on highlighted active category (Food & Drink) to submit
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, HomeScreen)

            txs = service.list_transactions()
            assert len(txs) == 1
            assert txs[0].amount_vnd == 45_000
            assert txs[0].category_slug == "food-drink"
            assert txs[0].tx_date == date.today().isoformat()

            # Undo via 'u'
            await pilot.press("u")
            await pilot.pause()
            assert service.list_transactions() == []

    asyncio.run(scenario())


def test_tui_quick_log_income_toggle() -> None:
    async def scenario() -> None:
        app = PedriApp()
        async with app.run_test(size=(120, 38)) as pilot:
            await pilot.pause()
            await pilot.press("a")
            await pilot.pause()
            assert isinstance(app.screen, QuickLogModal)

            await pilot.press("ctrl+t")
            await pilot.pause()
            app.screen.query_one("#log-amount", Input).value = "1.5m"
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()

            txs = service.list_transactions()
            assert len(txs) == 1
            assert txs[0].tx_type == "income"
            assert txs[0].amount_vnd == 1_500_000

    asyncio.run(scenario())


def test_tui_budget_and_splits_screen_and_home_bindings() -> None:
    async def scenario() -> None:
        app = PedriApp()
        async with app.run_test(size=(120, 38)) as pilot:
            await pilot.pause()
            await pilot.press("b")
            await pilot.pause()
            assert isinstance(app.screen, BudgetSplitsScreen)

            # Switch to weekly, set 1m budget, save
            await pilot.click("#btn-period-weekly")
            app.screen.query_one("#budget-amount", Input).value = "1m"
            await pilot.click("#btn-save-budget")
            await pilot.pause()

            cfg = service.get_budget()
            assert cfg is not None
            assert cfg.period_type == "weekly"
            assert cfg.base_budget_vnd == 1_000_000

            # Enable inactive category 'travel', set food=30 and travel=20
            travel_toggle = app.screen.query_one("#toggle-travel", Switch)
            travel_toggle.value = True
            await pilot.pause()
            app.screen.query_one("#pct-food-drink", Input).value = "30"
            app.screen.query_one("#pct-travel", Input).value = "20"
            await pilot.pause()

            summary_text = str(app.screen.query_one("#split-summary", Static).content)
            assert "50%" in summary_text

            await pilot.click("#btn-save-splits")
            await pilot.pause()

            active_cats, saved_pct = service.get_splits()
            assert saved_pct == 50
            pct_map = {c.slug: c.allocation_pct for c in active_cats}
            assert pct_map["food-drink"] == 30
            assert pct_map["travel"] == 20

            # Return home via 'h'
            await pilot.press("h")
            await pilot.pause()
            assert isinstance(app.screen, HomeScreen)

            # Re-open budget and return home via 'd'
            await pilot.press("b")
            await pilot.pause()
            assert isinstance(app.screen, BudgetSplitsScreen)
            await pilot.press("d")
            await pilot.pause()
            assert isinstance(app.screen, HomeScreen)

    asyncio.run(scenario())


def test_tui_export_excel_keybinding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    service.set_budget("3m", "monthly")
    service.add_transaction("75k", "food", note="lunch")

    async def scenario() -> None:
        app = PedriApp()
        async with app.run_test(size=(120, 38)) as pilot:
            await pilot.pause()
            await pilot.press("e")
            await pilot.pause()

    asyncio.run(scenario())

    exported = list(tmp_path.glob("pedri-export-*.xlsx"))
    assert len(exported) == 1
    assert exported[0].stat().st_size > 0


def test_tui_period_stepping_and_past_period_quick_log_default_date() -> None:
    today = date.today()
    curr_bounds = periods.get_period_bounds("monthly", today)
    prev_bounds = periods.prev_period(curr_bounds)

    service.set_budget("6m", "monthly")
    service.add_transaction("1m", "food", tx_date=prev_bounds.start.isoformat(), note="prev meal")
    service.add_transaction("500k", "food", tx_date=today.isoformat(), note="curr meal")

    async def scenario() -> None:
        app = PedriApp()
        async with app.run_test(size=(120, 38)) as pilot:
            await pilot.pause()
            assert isinstance(app.screen, HomeScreen)
            assert app.screen.period_offset == 0

            # Right arrow on current period stays clamped at 0
            await pilot.press("right")
            await pilot.pause()
            assert app.screen.period_offset == 0

            # Comparison badge appears on Income vs. Expenses header (-50%)
            in_out_title = str(app.screen.query_one("#chart-in-out").border_title)
            assert "50%" in in_out_title

            # Step backward 2 periods with Left arrow
            await pilot.press("left")
            await pilot.pause()
            assert app.screen.period_offset == -1
            assert app.screen.query_one("#hero-past-tag").display is True
            assert app.screen.query_one("#btn-period-current").display is True

            # Opening Quick Log on a past period defaults Date to the end of that viewed period
            await pilot.press("a")
            await pilot.pause()
            assert isinstance(app.screen, QuickLogModal)
            assert app.screen.query_one("#log-date", Input).value == prev_bounds.end.isoformat()

            # Left arrow inside QuickLogModal must NOT step HomeScreen's period!
            await pilot.press("left")
            await pilot.pause()
            app.screen.query_one("#log-amount", Input).value = "200k"
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()

            assert isinstance(app.screen, HomeScreen)
            assert app.screen.period_offset == -1
            prev_txs = service.list_transactions(
                start_date=prev_bounds.start,
                end_date=prev_bounds.end,
            )
            assert len(prev_txs) == 2

            # Step back one more period (-2), then press '0' to snap back to current (0)
            await pilot.press("left")
            await pilot.pause()
            assert app.screen.period_offset == -2

            await pilot.press("0")
            await pilot.pause()
            assert app.screen.period_offset == 0
            assert app.screen.query_one("#hero-past-tag").display is False

    asyncio.run(scenario())


def test_tui_transaction_arrow_selection_edit_modal_nav_and_delete() -> None:
    service.set_budget("5m", "monthly")
    tx1 = service.add_transaction("40k", "food", note="first")
    tx2 = service.add_transaction("80k", "shopping", note="second")
    tx3 = service.add_transaction("120k", "transport", note="third")

    async def scenario() -> None:
        app = PedriApp()
        async with app.run_test(size=(120, 38)) as pilot:
            await pilot.pause()
            assert isinstance(app.screen, HomeScreen)

            # Most recent (tx3) is highlighted at row 0 initially; press Down to highlight tx2 (row 1)
            await pilot.press("down")
            await pilot.pause()
            rows = [r for r in app.screen.query(TransactionRow) if not r.has_class("removing")]
            assert rows[1].has_class("tx-row-selected")
            assert rows[1].tx_id == tx2.id

            # Press Enter on highlighted row to open QuickLogModal in Edit mode
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, QuickLogModal)
            assert app.screen.query_one("#log-amount", Input).value == "80000"
            assert app.screen.query_one("#log-note", Input).value == "second"

            # Test ↑/↓/←/→ navigation across QuickLogModal controls:
            # From Amount -> Up focuses Expense toggle -> Right switches to Income
            await pilot.press("up")
            await pilot.pause()
            await pilot.press("right")
            await pilot.pause()
            assert app.screen.focused is not None and app.screen.focused.id == "btn-income"

            # Down -> Amount -> Down -> Category selector -> Right steps category
            await pilot.press("down")
            await pilot.pause()
            assert app.screen.focused is not None and app.screen.focused.id == "log-amount"
            app.screen.query_one("#log-amount", Input).value = "95k"

            await pilot.press("down")
            await pilot.pause()
            cat_list = app.screen.query_one("#log-category", CategoryOptionList)
            assert app.screen.focused is cat_list
            before_idx = cat_list.highlighted
            await pilot.press("right")
            await pilot.pause()
            assert cat_list.highlighted != before_idx

            # Down -> Date -> Down -> Note -> Down -> Submit button -> Enter saves edit
            await pilot.press("down")
            await pilot.pause()
            assert app.screen.focused is not None and app.screen.focused.id == "log-date"
            await pilot.press("down")
            await pilot.pause()
            assert app.screen.focused is not None and app.screen.focused.id == "log-note"
            await pilot.press("down")
            await pilot.pause()
            assert app.screen.focused is not None and app.screen.focused.id == "btn-log-submit"
            await pilot.press("enter")
            await pilot.pause()

            assert isinstance(app.screen, HomeScreen)
            updated_tx2 = next(t for t in service.list_transactions() if t.id == tx2.id)
            assert updated_tx2.amount_vnd == 95_000
            assert updated_tx2.tx_type == "income"

            # Delete highlighted row via 'x'
            await pilot.press("x")
            await pilot.pause()
            remaining_ids = [t.id for t in service.list_transactions()]
            assert tx2.id not in remaining_ids
            assert set(remaining_ids) == {tx1.id, tx3.id}

    asyncio.run(scenario())


def test_tui_budget_splits_arrow_navigation_and_nudges() -> None:
    service.set_budget("5m", "monthly")

    async def scenario() -> None:
        app = PedriApp()
        async with app.run_test(size=(120, 38)) as pilot:
            await pilot.pause()
            await pilot.press("b")
            await pilot.pause()
            assert isinstance(app.screen, BudgetSplitsScreen)

            # Initial focus on cadence button -> Left switches to Weekly, Right back to Monthly
            await pilot.press("left")
            await pilot.pause()
            assert app.screen._period_type == "weekly"
            await pilot.press("right")
            await pilot.pause()
            assert app.screen._period_type == "monthly"

            # Down -> budget amount input -> Down -> first split row (food-drink)
            await pilot.press("down")
            await pilot.pause()
            assert app.screen.focused is not None and app.screen.focused.id == "budget-amount"

            await pilot.press("down")
            await pilot.pause()
            assert isinstance(app.screen.focused, SplitCategoryRow)
            assert app.screen.focused.slug == "food-drink"

            # Shift+Right (+5%), Right (+1%), Right (+1%), Left (-1%) -> 6%
            await pilot.press("shift+right")
            await pilot.press("right")
            await pilot.press("right")
            await pilot.press("left")
            await pilot.pause()
            assert app.screen.query_one("#pct-food-drink", Input).value == "6"

            # Navigate down to 6th row ('home', inactive by default), Space toggles active, Shift+Right sets 5%
            for _ in range(5):
                await pilot.press("down")
            await pilot.pause()
            assert isinstance(app.screen.focused, SplitCategoryRow)
            assert app.screen.focused.slug == "home"
            await pilot.press("space")
            await pilot.pause()
            assert app.screen.query_one("#toggle-home", Switch).value is True
            await pilot.press("shift+right")
            await pilot.pause()
            assert app.screen.query_one("#pct-home", Input).value == "5"

            await pilot.click("#btn-save-splits")
            await pilot.pause()

    asyncio.run(scenario())

    active_cats, saved_pct = service.get_splits()
    pct_map = {c.slug: c.allocation_pct for c in active_cats}
    assert pct_map["food-drink"] == 6
    assert pct_map["home"] == 5
    assert saved_pct == 89
