"""Main Textual application for pedri."""

from __future__ import annotations

from textual.app import App
from textual.binding import Binding

from pedri.core import exporter, service
from pedri.core.models import Transaction, format_vnd
from pedri.tui.screens.budget_splits import BudgetSplitsScreen
from pedri.tui.screens.home import HomeScreen
from pedri.tui.screens.quick_log import QuickLogModal


class PedriApp(App[None]):
    """Translucent Frutiger Aero money manager TUI for Kitty."""

    TITLE = "pedri"
    CSS_PATH = "styles.tcss"

    BINDINGS = [
        Binding("a", "quick_log", "Log"),
        Binding("u", "undo_last", "Undo"),
        Binding("b", "show_budget", "Budget & Splits"),
        Binding("e", "export_excel", "Export"),
        Binding("h", "show_home", "Home"),
        Binding("d", "show_home", "Home", show=False),
        Binding("q", "quit", "Quit"),
    ]

    def on_mount(self) -> None:
        self.push_screen(HomeScreen())

    def _get_home_screen(self) -> HomeScreen | None:
        for screen in reversed(self.screen_stack):
            if isinstance(screen, HomeScreen):
                return screen
        return None

    def _refresh_home_if_present(self) -> None:
        for screen in self.screen_stack:
            if isinstance(screen, HomeScreen):
                screen.refresh_data()

    def action_quick_log(self) -> None:
        if isinstance(self.screen, QuickLogModal):
            return
        home = self._get_home_screen()
        default_date = home.default_log_date if home is not None else None
        self.push_screen(
            QuickLogModal(default_date=default_date),
            callback=self._on_tx_logged,
        )

    def open_edit_transaction(self, tx: Transaction) -> None:
        if isinstance(self.screen, QuickLogModal):
            return
        self.push_screen(
            QuickLogModal(editing=tx),
            callback=self._on_tx_edited,
        )

    def _on_tx_logged(self, tx: Transaction | None) -> None:
        if tx is None:
            return
        self._refresh_home_if_present()
        sign = "+" if tx.tx_type == "income" else "-"
        self.notify(
            f"Logged {sign}{format_vnd(tx.amount_vnd)} · {tx.category_name}",
            severity="information",
            timeout=3,
        )

    def _on_tx_edited(self, tx: Transaction | None) -> None:
        if tx is None:
            return
        self._refresh_home_if_present()
        sign = "+" if tx.tx_type == "income" else "-"
        self.notify(
            f"Updated {sign}{format_vnd(tx.amount_vnd)} · {tx.category_name}",
            severity="information",
            timeout=3,
        )

    def action_undo_last(self) -> None:
        if isinstance(self.screen, QuickLogModal):
            return
        tx = service.undo_last_transaction()
        if tx is None:
            self.notify("Nothing to undo.", severity="warning", timeout=2)
            return
        self._refresh_home_if_present()
        self.notify(
            f"Undone: {format_vnd(tx.amount_vnd)} · {tx.category_name}",
            severity="information",
            timeout=3,
        )

    def action_show_budget(self) -> None:
        if isinstance(self.screen, QuickLogModal):
            return
        if isinstance(self.screen, BudgetSplitsScreen):
            return
        home = self._get_home_screen()
        offset = home.period_offset if home is not None else 0
        self.push_screen(BudgetSplitsScreen(period_offset=offset))

    def action_show_home(self) -> None:
        if isinstance(self.screen, QuickLogModal):
            return
        while len(self.screen_stack) > 2:
            self.pop_screen()
        if len(self.screen_stack) > 1 and not isinstance(self.screen, HomeScreen):
            self.pop_screen()
        self._refresh_home_if_present()

    def action_export_excel(self) -> None:
        if isinstance(self.screen, QuickLogModal):
            return
        try:
            path = exporter.export_to_excel()
        except ValueError as exc:
            self.notify(str(exc), severity="error", timeout=4)
            return
        self.notify(f"Exported to {path}", severity="information", timeout=4)


def run_tui() -> None:
    """Launch the pedri Textual TUI."""
    PedriApp().run()
