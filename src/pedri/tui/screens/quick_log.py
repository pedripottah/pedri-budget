"""Quick Log modal: 3-step fast transaction entry (amount -> category -> Enter)."""

from __future__ import annotations

from datetime import date

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, Static
from textual.widgets.option_list import Option

from pedri.core import service
from pedri.core.models import Transaction, TransactionType, format_vnd, parse_vnd
from pedri.tui.icons import category_icon


class QuickLogModal(ModalScreen[Transaction | None]):
    """Minimal glass modal for fast expense/income logging."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("ctrl+t", "toggle_type", "Toggle Type", priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._tx_type: TransactionType = "expense"
        self._default_cat_slug: str | None = None

    def compose(self) -> ComposeResult:
        dialog = Vertical(id="quick-log-dialog")
        dialog.border_title = "Quick Log  (ctrl+t toggles expense/income)"
        with dialog:
            with Horizontal(id="log-type-row"):
                yield Button("Expense", id="btn-expense", classes="type-btn type-btn-expense-active")
                yield Button("Income", id="btn-income", classes="type-btn")

            yield Static("Amount (VND)", classes="field-label")
            yield Input(placeholder="45k, 1.5m, 250000", id="log-amount")
            yield Static("", id="log-amount-preview")

            yield Static("Category (Enter to log)", classes="field-label")
            cat_list = OptionList(id="log-category")
            yield cat_list

            with Horizontal(id="log-meta-row"):
                with Vertical(id="log-note-wrap"):
                    yield Static("Note (optional)", classes="field-label")
                    yield Input(placeholder="Coffee, lunch, grab…", id="log-note")
                with Vertical(id="log-date-wrap"):
                    yield Static("Date (YYYY-MM-DD)", classes="field-label")
                    yield Input(value=date.today().isoformat(), id="log-date")

            yield Static("", id="log-error")

            with Horizontal(id="log-actions"):
                yield Button("Log Expense", id="btn-log-submit", classes="submit-expense")
                yield Button("Cancel (Esc)", id="btn-log-cancel")

    def on_mount(self) -> None:
        cat_list = self.query_one("#log-category", OptionList)
        all_cats = service.list_categories(active_only=False, include_system=False)
        active = [c for c in all_cats if c.is_active]
        inactive = [c for c in all_cats if not c.is_active]

        for cat in active:
            cat_list.add_option(Option(f"{category_icon(cat.slug)}  {cat.name}", id=cat.slug))
        if active and inactive:
            cat_list.add_option(None)  # separator
        for cat in inactive:
            cat_list.add_option(Option(f"{category_icon(cat.slug)}  {cat.name}", id=cat.slug))

        if active:
            self._default_cat_slug = active[0].slug
            cat_list.highlighted = 0
        elif inactive:
            self._default_cat_slug = inactive[0].slug
            cat_list.highlighted = 0

        self.query_one("#log-amount", Input).focus()

    def _set_tx_type(self, tx_type: TransactionType) -> None:
        self._tx_type = tx_type
        btn_exp = self.query_one("#btn-expense", Button)
        btn_inc = self.query_one("#btn-income", Button)
        btn_submit = self.query_one("#btn-log-submit", Button)

        if tx_type == "expense":
            btn_exp.add_class("type-btn-expense-active")
            btn_inc.remove_class("type-btn-income-active")
            btn_submit.label = "Log Expense"
            btn_submit.add_class("submit-expense")
        else:
            btn_exp.remove_class("type-btn-expense-active")
            btn_inc.add_class("type-btn-income-active")
            btn_submit.label = "Log Income"
            btn_submit.remove_class("submit-expense")

    def action_toggle_type(self) -> None:
        self._set_tx_type("income" if self._tx_type == "expense" else "expense")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _selected_category_slug(self) -> str | None:
        cat_list = self.query_one("#log-category", OptionList)
        idx = cat_list.highlighted
        if idx is not None and 0 <= idx < cat_list.option_count:
            option = cat_list.get_option_at_index(idx)
            if option.id is not None:
                return str(option.id)
        return self._default_cat_slug

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "log-amount":
            return
        preview = self.query_one("#log-amount-preview", Static)
        raw = event.value.strip()
        if not raw:
            preview.update("")
            return
        try:
            amount = parse_vnd(raw)
        except ValueError:
            preview.update("[#FB7185]Invalid VND shorthand[/#FB7185]")
            return
        if amount <= 0:
            preview.update("[#FB7185]Amount must be > 0 ₫[/#FB7185]")
            return
        color = "#34D399" if self._tx_type == "income" else "#BAE6FD"
        preview.update(f"[{color}]→ {format_vnd(amount)}[/{color}]")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "log-amount":
            raw = event.value.strip()
            try:
                amount = parse_vnd(raw)
                if amount <= 0:
                    raise ValueError("Amount must be greater than 0 VND.")
            except ValueError as exc:
                self.query_one("#log-error", Static).update(str(exc))
                return
            self.query_one("#log-error", Static).update("")
            self.query_one("#log-category", OptionList).focus()
        elif event.input.id in ("log-note", "log-date"):
            self._submit()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id == "log-category" and event.option.id is not None:
            self._submit(category_override=str(event.option.id))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-expense":
            self._set_tx_type("expense")
        elif event.button.id == "btn-income":
            self._set_tx_type("income")
        elif event.button.id == "btn-log-submit":
            self._submit()
        elif event.button.id == "btn-log-cancel":
            self.dismiss(None)

    def _submit(self, *, category_override: str | None = None) -> None:
        error_label = self.query_one("#log-error", Static)
        raw_amount = self.query_one("#log-amount", Input).value.strip()
        note = self.query_one("#log-note", Input).value.strip()
        raw_date = self.query_one("#log-date", Input).value.strip() or None
        cat_slug = category_override or self._selected_category_slug()

        if not cat_slug:
            error_label.update("Select a category.")
            return

        try:
            tx = service.add_transaction(
                raw_amount,
                cat_slug,
                tx_date=raw_date,
                note=note,
                tx_type=self._tx_type,
            )
        except ValueError as exc:
            error_label.update(str(exc))
            if "amount" in str(exc).lower() or "vnd" in str(exc).lower():
                self.query_one("#log-amount", Input).focus()
            return

        self.dismiss(tx)
