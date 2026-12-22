"""Home Dashboard screen: Hero bar, Income vs. Expenses + Cashflow charts, category bars, and recent transactions."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Static
from textual_plotext import PlotextPlot

from pedri.core import service
from pedri.core.models import DailyCashflow, PeriodSummary, format_vnd, format_vnd_compact
from pedri.tui.icons import category_icon

_EMERALD_RGB = (52, 211, 153)
_EMERALD_DEEP_RGB = (16, 185, 129)
_CORAL_RGB = (251, 113, 133)


def _bucket_cashflow(series: list[DailyCashflow], is_weekly: bool) -> tuple[list[str], list[int], list[int]]:
    """Return plot-ready (labels, incomes, expenses) readable at terminal widths."""
    if is_weekly or len(series) <= 7:
        return (
            [d.label for d in series],
            [d.income_vnd for d in series],
            [d.expense_vnd for d in series],
        )

    # Monthly view: group into 5 balanced buckets (1-6, 7-12, 13-18, 19-24, 25-end)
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


class HomeScreen(Screen[None]):
    """Primary 3-zone translucent dashboard."""

    def compose(self) -> ComposeResult:
        with Vertical(id="home-root"):
            with Horizontal(id="hero-bar"):
                with Vertical(id="hero-left"):
                    yield Static("pedri", id="hero-title")
                    yield Static("", id="hero-period")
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
                yield cat_panel

                tx_panel = VerticalScroll(id="transactions-panel", classes="panel")
                tx_panel.border_title = "Recent Transactions"
                yield tx_panel
        yield Footer()

    def on_mount(self) -> None:
        self.refresh_data()

    def on_screen_resume(self) -> None:
        self.refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-hero-log":
            self.app.action_quick_log()  # type: ignore[attr-defined]
        elif event.button.id == "btn-hero-export":
            self.app.action_export_excel()  # type: ignore[attr-defined]

    def refresh_data(self) -> None:
        """Reload all dashboard zones from pedri.core.service."""
        summary = service.get_period_summary()
        series = service.get_cashflow_series()
        recent_txs = service.list_transactions(limit=25)

        self._update_hero(summary)
        self._update_in_out_chart(summary)
        self._update_cashflow_chart(summary, series)
        self._update_categories(summary)
        self._update_transactions(recent_txs)

    def _update_hero(self, summary: PeriodSummary) -> None:
        period_widget = self.query_one("#hero-period", Static)
        if summary.has_budget and summary.period_type:
            p_label = summary.period_type.capitalize()
            period_widget.update(f"{p_label}  {summary.period_start} – {summary.period_end}")
        else:
            period_widget.update("No budget set · press b")

        balance_widget = self.query_one("#hero-balance", Static)
        balance_color = "#34D399" if summary.net_cashflow_vnd >= 0 else "#FB7185"
        balance_text = Text(format_vnd(summary.net_cashflow_vnd), style=f"bold {balance_color}")
        balance_widget.update(balance_text)

        io_text = Text()
        io_text.append(f"+{format_vnd_compact(summary.total_inflow_vnd)}", style="#34D399")
        io_text.append("  /  ", style="#7DA4BD")
        io_text.append(f"-{format_vnd_compact(summary.total_expense_vnd)}", style="#FB7185")
        self.query_one("#hero-io", Static).update(io_text)

        saved_icon = category_icon("saved")
        self.query_one("#saved-badge", Static).update(
            f"{saved_icon} Saved  {format_vnd(summary.cumulative_saved_vnd)}"
        )

    def _update_in_out_chart(self, summary: PeriodSummary) -> None:
        plot = self.query_one("#chart-in-out", PlotextPlot)
        plt = plot.plt
        plt.clear_figure()
        plt.theme("textual-clear")

        inflow = summary.total_inflow_vnd
        expense = summary.total_expense_vnd
        saved = summary.projected_saved_vnd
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

    def _update_cashflow_chart(self, summary: PeriodSummary, series: list[DailyCashflow]) -> None:
        plot = self.query_one("#chart-cashflow", PlotextPlot)
        plt = plot.plt
        plt.clear_figure()
        plt.theme("textual-clear")

        is_weekly = summary.period_type == "weekly"
        labels, incomes, expenses = _bucket_cashflow(series, is_weekly=is_weekly)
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

    def _update_categories(self, summary: PeriodSummary) -> None:
        panel = self.query_one("#categories-panel", VerticalScroll)
        panel.remove_children()

        if not summary.has_budget:
            panel.mount(Static("No budget configured — press b to set one.", classes="empty-state"))
            return

        rows: list[Horizontal] = []
        for cs in summary.categories:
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
        saved_nums = Text(f"{summary.unallocated_pct}%  {format_vnd_compact(summary.saved_allocated_vnd)}", style="bold #34D399")
        rows.append(
            Horizontal(
                Static(f"{saved_icon} Saved", classes="cat-name emerald bold"),
                Static(Text("█" * 14, style="#10B981"), classes="cat-bar"),
                Static(saved_nums, classes="cat-numbers"),
                classes="cat-row cat-saved-row",
            )
        )
        panel.mount(*rows)

    def _update_transactions(self, transactions: list) -> None:
        panel = self.query_one("#transactions-panel", VerticalScroll)
        panel.remove_children()

        if not transactions:
            panel.mount(Static("No transactions yet — press a to log.", classes="empty-state"))
            return

        rows: list[Horizontal] = []
        for tx in transactions:
            icon = category_icon(tx.category_slug)
            cat_label = f"{icon} {tx.category_name}"
            if len(cat_label) > 18:
                cat_label = cat_label[:17] + "…"
            short_date = tx.tx_date[5:]  # MM-DD
            note = tx.note[:20] + "…" if len(tx.note) > 20 else tx.note
            is_income = tx.tx_type == "income"
            sign = "+" if is_income else "-"
            amt_class = "tx-amount emerald" if is_income else "tx-amount coral"
            rows.append(
                Horizontal(
                    Static(short_date, classes="tx-date"),
                    Static(cat_label, classes="tx-cat"),
                    Static(note, classes="tx-note"),
                    Static(f"{sign}{format_vnd(tx.amount_vnd)}", classes=amt_class),
                    classes="tx-row",
                )
            )
        panel.mount(*rows)
