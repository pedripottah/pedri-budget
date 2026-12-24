"""Home Dashboard screen: Hero period selector, charts, category bars, and arrow-navigable recent transactions."""

from __future__ import annotations

from datetime import date

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Button, Footer, Static
from textual_plotext import PlotextPlot

from pedri.core import periods, service
from pedri.core.models import (
    DailyCashflow,
    DashboardData,
    Transaction,
    format_vnd,
    format_vnd_compact,
)
from pedri.tui.icons import category_icon, period_chevrons

_EMERALD_RGB = (52, 211, 153)
_EMERALD_DEEP_RGB = (16, 185, 129)
_CORAL_RGB = (251, 113, 133)


class PeriodActionPill(Static):
    """Compact 1-line clickable control for hero period navigation."""

    class Clicked(Message):
        def __init__(self, control_id: str | None) -> None:
            super().__init__()
            self.control_id = control_id

    def on_click(self, event: events.Click) -> None:
        if self.has_class("nav-disabled"):
            return
        event.stop()
        self.post_message(self.Clicked(self.id))


class TransactionRow(Horizontal):
    """Selectable transaction row inside Recent Transactions."""

    class Clicked(Message):
        def __init__(self, index: int) -> None:
            super().__init__()
            self.index = index

    def __init__(self, *children: Static, index: int, tx_id: int, **kwargs: object) -> None:
        super().__init__(*children, **kwargs)  # type: ignore[arg-type]
        self.row_index = index
        self.tx_id = tx_id

    def on_click(self, event: events.Click) -> None:
        event.stop()
        self.post_message(self.Clicked(self.row_index))


def _bucket_cashflow(series: list[DailyCashflow], is_weekly: bool) -> tuple[list[str], list[int], list[int]]:
    """Return plot-ready (labels, incomes, expenses) readable at terminal widths."""
    if is_weekly or len(series) <= 7:
        return (
            [d.label for d in series],
            [d.income_vnd for d in series],
            [d.expense_vnd for d in series],
        )

    ranges = [(0, 6), (6, 12), (12, 18), (18, 24), (24, len(series))]
    labels: list[str] = []
    incomes: list[int] = []
    expenses: list[int] = []
    for start_idx, end_idx in ranges:
        chunk = series[start_idx:end_idx]
        if not chunk:
            continue
        labels.append(f"{chunk[0].label}-{chunk[-1].label}")
        incomes.append(sum(d.income_vnd for d in chunk))
        expenses.append(sum(d.expense_vnd for d in chunk))
    return labels, incomes, expenses


def _nice_yticks(max_val: int) -> tuple[list[float], list[str]]:
    if max_val <= 0:
        return [0.0, 0.5, 1.0], ["0", "500k", "1M"]
    ticks = [0.0, max_val * 0.5, float(max_val)]
    labels = [format_vnd_compact(int(round(t))) for t in ticks]
    return ticks, labels


def _capsule_bar(spent: int, allocated: int, width: int = 14) -> Text:
    if allocated <= 0:
        if spent > 0:
            return Text("█" * width, style="bold #FB7185")
        return Text("░" * width, style="#33536B")
    ratio = spent / allocated
    filled = min(width, max(0, round(ratio * width)))
    if spent > allocated:
        color = "#FB7185"
    elif ratio >= 0.8:
        color = "#FBBF24"
    else:
        color = "#34D399"
    bar = Text()
    bar.append("█" * filled, style=color)
    bar.append("░" * (width - filled), style="#33536B")
    return bar


def _format_comparison_badge(dash: DashboardData) -> str:
    comp = dash.comparison
    if comp.expense_delta_pct is None:
        return ""
    viewed_year = date.fromisoformat(dash.period_start).year
    short_prev = periods.format_short_comparison_target(comp.prev_period_label, viewed_year)
    abs_pct = abs(comp.expense_delta_pct)
    pct_str = f"{int(abs_pct)}%" if abs_pct == int(abs_pct) else f"{abs_pct:.1f}%"
    if comp.expense_delta_vnd < 0:
        return f"  [#34D399]↓ {pct_str} vs {short_prev}[/]"
    if comp.expense_delta_vnd > 0:
        return f"  [#FB7185]↑ {pct_str} vs {short_prev}[/]"
    return f"  [#7DA4BD]0% vs {short_prev}[/]"


class HomeScreen(Screen[None]):
    """Primary 3-zone translucent dashboard with period browsing & transaction navigation."""

    BINDINGS = [
        Binding("left", "prev_period", "Prev Period", show=False),
        Binding("right", "next_period", "Next Period", show=False),
        Binding("0", "current_period", "Current Period", show=False),
        Binding("up", "prev_tx", "Prev Entry", show=False),
        Binding("down", "next_tx", "Next Entry", show=False),
        Binding("enter", "edit_selected_tx", "Edit Entry", show=False),
        Binding("x", "delete_selected_tx", "Delete Entry", show=False),
        Binding("delete", "delete_selected_tx", "Delete Entry", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._period_offset: int = 0
        self._dashboard: DashboardData | None = None
        self._transactions: list[Transaction] = []
        self._selected_tx_idx: int = 0
        self._resumed_once: bool = False

    @property
    def period_offset(self) -> int:
        return self._period_offset

    @property
    def default_log_date(self) -> str:
        if self._dashboard is not None and not self._dashboard.is_current_period:
            return self._dashboard.period_end
        return date.today().isoformat()

    def compose(self) -> ComposeResult:
        prev_chev, next_chev = period_chevrons()
        with Vertical(id="home-root"):
            with Horizontal(id="hero-bar"):
                with Vertical(id="hero-left"):
                    with Horizontal(id="hero-title-row"):
                        yield Static("pedri", id="hero-title")
                        past_tag = Static("Past", id="hero-past-tag")
                        past_tag.display = False
                        yield past_tag
                    with Horizontal(id="hero-period-row"):
                        yield PeriodActionPill(prev_chev, id="btn-period-prev", classes="period-arrow")
                        yield Static("", id="hero-period")
                        yield PeriodActionPill(
                            next_chev,
                            id="btn-period-next",
                            classes="period-arrow nav-disabled",
                        )
                        jump_btn = PeriodActionPill("[0: Current]", id="btn-period-current")
                        jump_btn.display = False
                        yield jump_btn
                with Vertical(id="hero-center"):
                    yield Static("", id="hero-balance")
                    yield Static("", id="hero-io")
                with Horizontal(id="hero-right"):
                    yield Static("", id="saved-badge")
                    yield Button("+ Log", id="btn-hero-log", classes="hero-btn hero-btn-primary")
                    yield Button("Export", id="btn-hero-export", classes="hero-btn")

            with Horizontal(id="charts-row"):
                in_out = PlotextPlot(id="chart-in-out", classes="chart-panel")
                in_out.border_title = "Income vs. Expenses"
                yield in_out

                cashflow = PlotextPlot(id="chart-cashflow", classes="chart-panel")
                cashflow.border_title = "Cashflow"
                yield cashflow

            with Horizontal(id="lower-row"):
                cat_panel = VerticalScroll(id="categories-panel", classes="panel")
                cat_panel.border_title = "Category Budgets"
                cat_panel.can_focus = False
                yield cat_panel

                tx_panel = VerticalScroll(id="transactions-panel", classes="panel")
                tx_panel.border_title = "Recent Transactions"
                tx_panel.can_focus = True
                yield tx_panel
        yield Footer()

    def on_mount(self) -> None:
        self.refresh_data()
        self.query_one("#transactions-panel", VerticalScroll).focus()

    def on_screen_resume(self) -> None:
        if not self._resumed_once:
            self._resumed_once = True
            return
        self.refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-hero-log":
            self.app.action_quick_log()  # type: ignore[attr-defined]
        elif event.button.id == "btn-hero-export":
            self.app.action_export_excel()  # type: ignore[attr-defined]

    def on_period_action_pill_clicked(self, event: PeriodActionPill.Clicked) -> None:
        if event.control_id == "btn-period-prev":
            self.action_prev_period()
        elif event.control_id == "btn-period-next":
            self.action_next_period()
        elif event.control_id == "btn-period-current":
            self.action_current_period()

    def on_transaction_row_clicked(self, event: TransactionRow.Clicked) -> None:
        if 0 <= event.index < len(self._transactions):
            self._selected_tx_idx = event.index
            self._apply_tx_selection(scroll=False)
            self.query_one("#transactions-panel", VerticalScroll).focus()

    def action_prev_period(self) -> None:
        if not isinstance(self.app.screen, HomeScreen):
            return
        self._period_offset -= 1
        self._selected_tx_idx = 0
        self.refresh_data()

    def action_next_period(self) -> None:
        if not isinstance(self.app.screen, HomeScreen):
            return
        if self._period_offset >= 0:
            return
        self._period_offset = min(0, self._period_offset + 1)
        self._selected_tx_idx = 0
        self.refresh_data()

    def action_current_period(self) -> None:
        if not isinstance(self.app.screen, HomeScreen):
            return
        if self._period_offset == 0:
            return
        self._period_offset = 0
        self._selected_tx_idx = 0
        self.refresh_data()

    def action_prev_tx(self) -> None:
        if not isinstance(self.app.screen, HomeScreen) or not self._transactions:
            return
        self.query_one("#transactions-panel", VerticalScroll).focus()
        if self._selected_tx_idx > 0:
            self._selected_tx_idx -= 1
        self._apply_tx_selection(scroll=True)

    def action_next_tx(self) -> None:
        if not isinstance(self.app.screen, HomeScreen) or not self._transactions:
            return
        self.query_one("#transactions-panel", VerticalScroll).focus()
        if self._selected_tx_idx < len(self._transactions) - 1:
            self._selected_tx_idx += 1
        self._apply_tx_selection(scroll=True)

    def action_edit_selected_tx(self) -> None:
        if not isinstance(self.app.screen, HomeScreen):
            return
        if isinstance(self.focused, Button):
            return
        if not self._transactions or not (0 <= self._selected_tx_idx < len(self._transactions)):
            return
        tx = self._transactions[self._selected_tx_idx]
        self.app.open_edit_transaction(tx)  # type: ignore[attr-defined]

    def action_delete_selected_tx(self) -> None:
        if not isinstance(self.app.screen, HomeScreen):
            return
        if not self._transactions or not (0 <= self._selected_tx_idx < len(self._transactions)):
            return
        tx = self._transactions[self._selected_tx_idx]
        try:
            deleted = service.delete_transaction(tx.id)
        except ValueError as exc:
            self.notify(str(exc), severity="error", timeout=3)
            return
        self.refresh_data()
        self.notify(
            f"Deleted {format_vnd(deleted.amount_vnd)} · {deleted.category_name}",
            severity="information",
            timeout=3,
        )

    def refresh_data(self) -> None:
        """Reload all dashboard zones from pedri.core.service."""
        dash = service.get_dashboard(period_offset=self._period_offset, tx_limit=50)
        self._dashboard = dash
        self._period_offset = dash.period_offset
        self._transactions = list(dash.recent_transactions)
        if not self._transactions:
            self._selected_tx_idx = 0
        else:
            self._selected_tx_idx = max(0, min(self._selected_tx_idx, len(self._transactions) - 1))

        self._update_hero(dash)
        self._update_in_out_chart(dash)
        self._update_cashflow_chart(dash)
        self._update_categories(dash)
        self._update_transactions(self._transactions)

    def _update_hero(self, dash: DashboardData) -> None:
        prev_chev, next_chev = period_chevrons()
        self.query_one("#btn-period-prev", PeriodActionPill).update(prev_chev)
        next_btn = self.query_one("#btn-period-next", PeriodActionPill)
        next_btn.update(next_chev)
        if dash.can_go_next:
            next_btn.remove_class("nav-disabled")
        else:
            next_btn.add_class("nav-disabled")

        title_widget = self.query_one("#hero-title", Static)
        if dash.has_budget and dash.period_type:
            title_widget.update(f"pedri · {dash.period_type.capitalize()}")
        else:
            title_widget.update("pedri")

        past_tag = self.query_one("#hero-past-tag", Static)
        jump_btn = self.query_one("#btn-period-current", PeriodActionPill)
        is_past = not dash.is_current_period
        past_tag.display = is_past
        jump_btn.display = is_past

        range_text = periods.format_period_range(dash.period_start, dash.period_end)
        period_widget = self.query_one("#hero-period", Static)
        if dash.has_budget:
            period_widget.update(range_text)
        else:
            period_widget.update(f"{range_text} · press b")

        balance_widget = self.query_one("#hero-balance", Static)
        if dash.is_untracked:
            balance_widget.update(Text("—  No data", style="#7DA4BD"))
            self.query_one("#hero-io", Static).update(Text("0  /  0", style="#7DA4BD"))
        else:
            balance_color = "#34D399" if dash.net_cashflow_vnd >= 0 else "#FB7185"
            balance_label = Text()
            if is_past:
                balance_label.append("Closed · ", style="#7DA4BD")
            balance_label.append(format_vnd(dash.net_cashflow_vnd), style=f"bold {balance_color}")
            balance_widget.update(balance_label)

            io_text = Text()
            io_text.append(f"+{format_vnd_compact(dash.total_inflow_vnd)}", style="#34D399")
            io_text.append("  /  ", style="#7DA4BD")
            io_text.append(f"-{format_vnd_compact(dash.total_expense_vnd)}", style="#FB7185")
            self.query_one("#hero-io", Static).update(io_text)

        saved_icon = category_icon("saved")
        self.query_one("#saved-badge", Static).update(
            f"{saved_icon} Saved  {format_vnd(dash.cumulative_saved_vnd)}"
        )

    def _update_in_out_chart(self, dash: DashboardData) -> None:
        plot = self.query_one("#chart-in-out", PlotextPlot)
        plot.border_title = f"Income vs. Expenses{_format_comparison_badge(dash)}"
        plt = plot.plt
        plt.clear_figure()
        plt.theme("textual-clear")

        inflow = dash.total_inflow_vnd
        expense = dash.total_expense_vnd
        saved = dash.projected_saved_vnd
        max_val = max(inflow, expense, saved)

        plt.bar([1], [inflow], color=_EMERALD_RGB, width=0.55)
        plt.bar([2], [expense], color=_CORAL_RGB, width=0.55)
        plt.bar([3], [saved], color=_EMERALD_DEEP_RGB, width=0.55)
        plt.xticks([1, 2, 3], ["Inflow", "Expenses", "Saved"])
        plt.xlim(0.3, 3.7)

        if max_val <= 0:
            plt.ylim(0, 1)
            plt.yticks([0, 1], ["0", "0"])
        else:
            plt.ylim(0, max_val * 1.15)
            ticks, labels = _nice_yticks(max_val)
            plt.yticks(ticks, labels)

        plot.refresh()

    def _update_cashflow_chart(self, dash: DashboardData) -> None:
        plot = self.query_one("#chart-cashflow", PlotextPlot)
        plt = plot.plt
        plt.clear_figure()
        plt.theme("textual-clear")

        is_weekly = dash.period_type == "weekly"
        labels, incomes, expenses = _bucket_cashflow(dash.cashflow_series, is_weekly=is_weekly)
        max_val = max([0, *incomes, *expenses])

        if labels:
            plt.multiple_bar(
                labels,
                [incomes, expenses],
                color=[_EMERALD_RGB, _CORAL_RGB],
                labels=["Inflow", "Expense"],
                width=0.65,
            )

        if max_val <= 0:
            plt.ylim(0, 1)
            plt.yticks([0, 1], ["0", "0"])
        else:
            plt.ylim(0, max_val * 1.15)
            ticks, ylabels = _nice_yticks(max_val)
            plt.yticks(ticks, ylabels)

        plot.refresh()

    def _update_categories(self, dash: DashboardData) -> None:
        panel = self.query_one("#categories-panel", VerticalScroll)
        panel.remove_children()

        if not dash.has_budget:
            panel.mount(Static("No budget configured — press b to set one.", classes="empty-state"))
            return

        rows: list[Horizontal] = []
        for cs in dash.categories:
            icon = category_icon(cs.category.slug)
            name = f"{icon} {cs.category.name}"
            if len(name) > 19:
                name = name[:18] + "…"
            bar = _capsule_bar(cs.spent_vnd, cs.allocated_vnd)
            nums_text = Text()
            spent_style = "#FB7185" if cs.spent_vnd > cs.allocated_vnd else "#F0F9FF"
            nums_text.append(format_vnd_compact(cs.spent_vnd), style=spent_style)
            nums_text.append(" / ", style="#7DA4BD")
            nums_text.append(format_vnd_compact(cs.allocated_vnd), style="#BAE6FD")
            rows.append(
                Horizontal(
                    Static(name, classes="cat-name"),
                    Static(bar, classes="cat-bar"),
                    Static(nums_text, classes="cat-numbers"),
                    classes="cat-row",
                )
            )

        saved_icon = category_icon("saved")
        saved_nums = Text(
            f"{dash.unallocated_pct}%  {format_vnd_compact(dash.saved_allocated_vnd)}",
            style="bold #34D399",
        )
        rows.append(
            Horizontal(
                Static(f"{saved_icon} Saved", classes="cat-name emerald bold"),
                Static(Text("█" * 14, style="#10B981"), classes="cat-bar"),
                Static(saved_nums, classes="cat-numbers"),
                classes="cat-row cat-saved-row",
            )
        )
        panel.mount(*rows)

    def _update_transactions(self, transactions: list[Transaction]) -> None:
        panel = self.query_one("#transactions-panel", VerticalScroll)
        for child in list(panel.children):
            child.add_class("removing")
        panel.remove_children()

        if not transactions:
            panel.border_title = "Recent Transactions"
            panel.mount(Static("No transactions in this period — press a to log.", classes="empty-state"))
            return

        panel.border_title = "Recent Transactions  [#7DA4BD]↑↓ select · Enter edit · x del[/]"
        rows: list[TransactionRow] = []
        for idx, tx in enumerate(transactions):
            selected = idx == self._selected_tx_idx
            icon = category_icon(tx.category_slug)
            cat_label = f"{icon} {tx.category_name}"
            if len(cat_label) > 18:
                cat_label = cat_label[:17] + "…"
            short_date = tx.tx_date[5:]  # MM-DD
            note = tx.note[:18] + "…" if len(tx.note) > 18 else tx.note
            is_income = tx.tx_type == "income"
            sign = "+" if is_income else "-"
            amt_class = "tx-amount emerald" if is_income else "tx-amount coral"
            row_cls = "tx-row tx-row-selected" if selected else "tx-row"
            cursor_glyph = "▸ " if selected else "  "
            rows.append(
                TransactionRow(
                    Static(cursor_glyph, classes="tx-cursor"),
                    Static(short_date, classes="tx-date"),
                    Static(cat_label, classes="tx-cat"),
                    Static(note, classes="tx-note"),
                    Static(f"{sign}{format_vnd(tx.amount_vnd)}", classes=amt_class),
                    index=idx,
                    tx_id=tx.id,
                    classes=row_cls,
                )
            )
        panel.mount(*rows)

    def _apply_tx_selection(self, *, scroll: bool = True) -> None:
        panel = self.query_one("#transactions-panel", VerticalScroll)
        for row in panel.query(TransactionRow):
            if row.has_class("removing"):
                continue
            is_sel = row.row_index == self._selected_tx_idx
            cursor = row.query_one(".tx-cursor", Static)
            if is_sel:
                row.add_class("tx-row-selected")
                cursor.update("▸ ")
                if scroll:
                    row.scroll_visible(animate=False)
            else:
                row.remove_class("tx-row-selected")
                cursor.update("  ")
