"""Smoke and interaction tests for the pedri Textual TUI."""

from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path

import pytest
from textual.widgets import Input, Static, Switch

from pedri.core import service
from pedri.tui.app import PedriApp
from pedri.tui.screens.budget_splits import BudgetSplitsScreen
from pedri.tui.screens.home import HomeScreen
from pedri.tui.screens.quick_log import QuickLogModal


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
