"""Fast Typer CLI for pedri (thin interface over pedri.core)."""

from pathlib import Path
from typing import Annotated, Literal, Optional

import typer
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from pedri.core import exporter, service
from pedri.core.models import format_vnd

app = typer.Typer(
    name="pedri",
    help="Fast, personal, local-first money manager in VND.",
    invoke_without_command=True,
    add_completion=False,
)
budget_app = typer.Typer(
    help="Manage weekly or monthly base budget.",
    no_args_is_help=True,
)
app.add_typer(budget_app, name="budget")

console = Console()


def _fail(message: str) -> None:
    console.print(f"[red]Error:[/red] {message}")
    raise typer.Exit(code=1)


def _progress_bar(spent: int, allocated: int, width: int = 16) -> Text:
    """Render a compact unicode bar colored emerald when on track and coral red when over."""
    if allocated <= 0:
        if spent > 0:
            return Text("█" * width, style="bold #dc2626")
        return Text("░" * width, style="dim")

    ratio = spent / allocated
    filled = min(width, max(0, round(ratio * width)))
    if spent > allocated:
        color = "#dc2626"  # Coral Red
    elif ratio >= 0.8:
        color = "#d97706"  # Amber warning near limit
    else:
        color = "#10b981"  # Emerald Green
    bar = Text()
    bar.append("█" * filled, style=color)
    bar.append("░" * (width - filled), style="dim")
    return bar


def _render_splits_table(show_all: bool = False) -> None:
    active_cats, saved_pct = service.get_splits()
    budget = service.get_budget()
    base_vnd = budget.base_budget_vnd if budget else 0

    table = Table(
        title="Category Budget Splits",
        box=box.SIMPLE_HEAVY,
        header_style="bold cyan",
    )
    table.add_column("Category", style="bold")
    table.add_column("Slug", style="dim")
    table.add_column("Status", justify="center")
    table.add_column("Split", justify="right")
    if budget:
        table.add_column("Allocated", justify="right")

    allocated_sum = 0
    for cat in active_cats:
        alloc = (base_vnd * cat.allocation_pct) // 100 if budget else 0
        allocated_sum += alloc
        row = [cat.name, cat.slug, "[#10b981]active[/#10b981]", f"{cat.allocation_pct}%"]
        if budget:
            row.append(format_vnd(alloc))
        table.add_row(*row)

    saved_row = [
        "[bold #10b981]Saved (Unallocated)[/bold #10b981]",
        "[dim]saved[/dim]",
        "[#10b981]system[/#10b981]",
        f"[bold #10b981]{saved_pct}%[/bold #10b981]",
    ]
    if budget:
        saved_row.append(f"[bold #10b981]{format_vnd(base_vnd - allocated_sum)}[/bold #10b981]")
    table.add_row(*saved_row)

    if show_all:
        all_cats = service.list_categories(active_only=False, include_system=False)
        for cat in all_cats:
            if cat.is_active:
                continue
            row = [f"[dim]{cat.name}[/dim]", f"[dim]{cat.slug}[/dim]", "[dim]inactive[/dim]", "[dim]—[/dim]"]
            if budget:
                row.append("[dim]—[/dim]")
            table.add_row(*row)

    console.print(table)


@budget_app.command("set")
def budget_set(
    amount: Annotated[str, typer.Argument(help="Budget amount in VND (e.g. 5m, 1.5m, 500k, 5,000,000; 0 to clear).")],
    period: Annotated[
        Optional[Literal["weekly", "monthly"]],
        typer.Option("--period", "-p", help="Budget cycle: weekly (Mon–Sun) or monthly."),
    ] = None,
) -> None:
    """Set, update, or clear (0) the base budget in VND."""
    try:
        cfg = service.set_budget(amount, period)
    except ValueError as exc:
        _fail(str(exc))
        return
    if cfg.base_budget_vnd == 0:
        console.print(
            f"[bold #10b981]Budget cleared:[/bold #10b981] {format_vnd(0)} / {cfg.period_type} "
            f"[dim](period starting {cfg.active_from})[/dim]"
        )
        return
    console.print(
        f"[bold #10b981]Budget set:[/bold #10b981] {format_vnd(cfg.base_budget_vnd)} / {cfg.period_type} "
        f"[dim](active from {cfg.active_from})[/dim]"
    )


@budget_app.command("show")
def budget_show() -> None:
    """Show the current budget configuration."""
    cfg = service.get_budget()
    if cfg is None:
        console.print("[yellow]No budget set yet.[/yellow] Run [bold]pedri budget set <amount> --period weekly|monthly[/bold].")
        return
    console.print(
        f"[bold]{format_vnd(cfg.base_budget_vnd)}[/bold] / {cfg.period_type} "
        f"[dim](active from {cfg.active_from})[/dim]"
    )


@app.command("split")
def split_cmd(
    assignments: Annotated[
        Optional[list[str]],
        typer.Argument(help="Percentage assignments like food=30 shopping=20."),
    ] = None,
    replace: Annotated[
        bool,
        typer.Option("--replace", help="Reset unspecified active categories to 0%."),
    ] = False,
    enable: Annotated[
        Optional[list[str]],
        typer.Option("--enable", help="Activate a preset category before updating splits."),
    ] = None,
    disable: Annotated[
        Optional[list[str]],
        typer.Option("--disable", help="Deactivate a category (resets its split to 0%)."),
    ] = None,
    show_all: Annotated[
        bool,
        typer.Option("--all", help="Include inactive preset categories in the table."),
    ] = False,
) -> None:
    """View or update category budget percentage splits."""
    try:
        for cat in enable or []:
            service.set_category_active(cat, True)
        for cat in disable or []:
            service.set_category_active(cat, False)

        if assignments:
            parsed: dict[str, int] = {}
            for item in assignments:
                if "=" not in item:
                    raise ValueError(f"Invalid assignment {item!r}; expected category=pct (e.g. food=30).")
                key, raw_pct = item.split("=", 1)
                raw_pct = raw_pct.strip().rstrip("%")
                if not raw_pct.isdigit():
                    raise ValueError(f"Split percentage for {key!r} must be a whole integer 0–100, got {raw_pct!r}.")
                parsed[key.strip()] = int(raw_pct)
            service.set_splits(parsed, replace=replace)
    except ValueError as exc:
        _fail(str(exc))
        return

    _render_splits_table(show_all=show_all)


@app.command("add")
def add_cmd(
    amount: Annotated[str, typer.Argument(help="Amount in VND (e.g. 45k, 1.5m, 250000).")],
    category: Annotated[str, typer.Argument(help="Category slug, name, or unique prefix (e.g. food).")],
    tx_date: Annotated[
        Optional[str],
        typer.Option("--date", "-d", help="Transaction date (YYYY-MM-DD). Defaults to today."),
    ] = None,
    note: Annotated[
        str,
        typer.Option("--note", "-n", help="Optional short note."),
    ] = "",
    income: Annotated[
        bool,
        typer.Option("--income", "-i", help="Record as extra income instead of expense."),
    ] = False,
) -> None:
    """Log an expense (default) or income transaction."""
    tx_type: Literal["expense", "income"] = "income" if income else "expense"
    try:
        tx = service.add_transaction(
            amount,
            category,
            tx_date=tx_date,
            note=note,
            tx_type=tx_type,
        )
    except ValueError as exc:
        _fail(str(exc))
        return

    color = "#10b981" if tx.tx_type == "income" else "#dc2626"
    sign = "+" if tx.tx_type == "income" else "-"
    note_suffix = f" [dim]· {tx.note}[/dim]" if tx.note else ""
    console.print(
        f"[bold {color}]{sign}{format_vnd(tx.amount_vnd)}[/bold {color}] "
        f"{tx.category_name} [dim]({tx.tx_date})[/dim]{note_suffix} "
        f"[dim]#{tx.id}[/dim]"
    )


@app.command("undo")
def undo_cmd() -> None:
    """Remove the most recently logged transaction."""
    tx = service.undo_last_transaction()
    if tx is None:
        console.print("[yellow]Nothing to undo.[/yellow]")
        return
    color = "#10b981" if tx.tx_type == "income" else "#dc2626"
    console.print(
        f"[bold]Undone:[/bold] [{color}]{format_vnd(tx.amount_vnd)}[/{color}] "
        f"({tx.tx_type}) · {tx.category_name} [dim]({tx.tx_date}) #{tx.id}[/dim]"
    )


def _format_cli_comparison(pct: float, delta_vnd: int, prev_label: str) -> str:
    abs_pct = abs(pct)
    pct_str = f"{int(abs_pct)}%" if abs_pct == int(abs_pct) else f"{abs_pct:.1f}%"
    if delta_vnd < 0:
        return f"[#10b981]↓ {pct_str} vs {prev_label}[/#10b981]"
    if delta_vnd > 0:
        return f"[#dc2626]↑ {pct_str} vs {prev_label}[/#dc2626]"
    return f"[dim]0% vs {prev_label}[/dim]"


@app.command("status")
def status_cmd(
    month: Annotated[
        Optional[str],
        typer.Option("--month", "-m", help="Inspect a specific month (YYYY-MM)."),
    ] = None,
    prev: Annotated[
        int,
        typer.Option("--prev", help="Inspect N periods ago (e.g. --prev 1)."),
    ] = 0,
) -> None:
    """Show period cashflow, spending comparison, category bars, and Saved balance."""
    if month is not None and prev != 0:
        _fail("Specify either --month or --prev, not both.")
        return
    if prev < 0:
        _fail("Future periods cannot be viewed (--prev must be >= 0).")
        return

    try:
        summary = service.get_period_summary(
            period_offset=-prev,
            month=month,
            strict_future=True,
        )
    except ValueError as exc:
        _fail(str(exc))
        return

    cadence_label = summary.period_type.capitalize() if summary.period_type else "No budget configured"
    past_tag = " · [yellow]Past[/yellow]" if not summary.is_current_period else ""
    header_text = (
        f"{summary.period_label} · {cadence_label} "
        f"({summary.period_start} → {summary.period_end}){past_tag}"
    )

    if summary.is_untracked:
        untracked_view = Table.grid(padding=(0, 3))
        untracked_view.add_column(style="bold")
        untracked_view.add_column(justify="right")
        untracked_view.add_row("Base Budget", "[dim]— (No data)[/dim]")
        untracked_view.add_row("Extra Income", "[dim]—[/dim]")
        untracked_view.add_row("Expenses", "[dim]—[/dim]")
        untracked_view.add_row("Period Balance", "[dim]— (No data)[/dim]")
        untracked_view.add_row(
            "Cumulative Saved",
            f"[bold #10b981]{format_vnd(summary.cumulative_saved_vnd)}[/bold #10b981]",
        )
        console.print(Panel(untracked_view, title=f"[bold]pedri[/bold] · {header_text}", border_style="cyan"))
        console.print("[dim]No budget or transactions recorded for this period.[/dim]")
        return

    cash_color = "#10b981" if summary.net_cashflow_vnd >= 0 else "#dc2626"
    overview = Table.grid(padding=(0, 3))
    overview.add_column(style="bold")
    overview.add_column(justify="right")
    overview.add_row("Base Budget", format_vnd(summary.base_budget_vnd))
    overview.add_row("Extra Income", f"[#10b981]+{format_vnd(summary.extra_income_vnd)}[/#10b981]")
    overview.add_row("Expenses", f"[#dc2626]-{format_vnd(summary.total_expense_vnd)}[/#dc2626]")
    if summary.comparison.expense_delta_pct is not None:
        overview.add_row(
            "Spending Trend",
            _format_cli_comparison(
                summary.comparison.expense_delta_pct,
                summary.comparison.expense_delta_vnd,
                summary.comparison.prev_period_label,
            ),
        )
    overview.add_row(
        "Net Cashflow",
        f"[bold {cash_color}]{format_vnd(summary.net_cashflow_vnd)}[/bold {cash_color}]",
    )
    saved_row_label = "Projected Saved" if summary.is_current_period else "Period Saved"
    overview.add_row(
        saved_row_label,
        f"[bold #10b981]{format_vnd(summary.projected_saved_vnd)}[/bold #10b981]",
    )
    overview.add_row(
        "Cumulative Saved",
        f"[bold #10b981]{format_vnd(summary.cumulative_saved_vnd)}[/bold #10b981]",
    )

    console.print(Panel(overview, title=f"[bold]pedri[/bold] · {header_text}", border_style="cyan"))

    if not summary.has_budget:
        console.print("[dim]Tip: run [bold]pedri budget set <amount> --period weekly|monthly[/bold] to start tracking.[/dim]")
        return

    table = Table(box=box.SIMPLE_HEAVY, header_style="bold cyan")
    table.add_column("Category", style="bold")
    table.add_column("Progress")
    table.add_column("Spent", justify="right")
    table.add_column("Allocated", justify="right")
    table.add_column("Remaining", justify="right")

    for cs in summary.categories:
        bar = _progress_bar(cs.spent_vnd, cs.allocated_vnd)
        rem_color = "#dc2626" if cs.remaining_vnd < 0 else "#10b981"
        spent_style = "#dc2626" if cs.spent_vnd > 0 else "dim"
        table.add_row(
            cs.category.name,
            bar,
            f"[{spent_style}]{format_vnd(cs.spent_vnd)}[/{spent_style}]",
            format_vnd(cs.allocated_vnd),
            f"[{rem_color}]{format_vnd(cs.remaining_vnd)}[/{rem_color}]",
        )

    table.add_row(
        "[bold #10b981]Saved (Unallocated)[/bold #10b981]",
        f"[dim]{summary.unallocated_pct}%[/dim]",
        "[dim]—[/dim]",
        f"[bold #10b981]{format_vnd(summary.saved_allocated_vnd)}[/bold #10b981]",
        f"[bold #10b981]{format_vnd(summary.saved_allocated_vnd)}[/bold #10b981]",
    )
    console.print(table)


def _launch_tui() -> None:
    from pedri.tui.app import run_tui

    run_tui()


def _run_web_server(host: str, port: int, open_browser: bool) -> None:
    import threading
    import webbrowser

    import uvicorn

    from pedri.api.app import create_app, get_web_dist_dir

    display_host = "127.0.0.1" if host == "0.0.0.0" else host
    url = f"http://{display_host}:{port}"
    console.print(f"[bold #10b981]pedri web[/bold #10b981] running at [bold cyan]{url}[/bold cyan]")

    if not (get_web_dist_dir() / "index.html").is_file():
        console.print("[dim]Note: web/dist not built yet. Run 'npm run build' inside web/.[/dim]")

    if open_browser:
        timer = threading.Timer(0.8, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()

    uvicorn.run(create_app(), host=host, port=port, log_level="warning")


@app.callback(invoke_without_command=True)
def main_callback(ctx: typer.Context) -> None:
    """Launch the interactive TUI when no subcommand is given."""
    if ctx.invoked_subcommand is None:
        _launch_tui()


@app.command("tui")
def tui_cmd() -> None:
    """Launch the translucent Textual terminal UI."""
    _launch_tui()


@app.command("web")
def web_cmd(
    host: Annotated[
        str,
        typer.Option("--host", help="Host interface to bind."),
    ] = "127.0.0.1",
    port: Annotated[
        int,
        typer.Option("--port", help="TCP port to listen on."),
    ] = 8000,
    no_open: Annotated[
        bool,
        typer.Option("--no-open", help="Do not automatically open the default browser."),
    ] = False,
) -> None:
    """Launch the local FastAPI + Frutiger Aero web UI."""
    _run_web_server(host, port, open_browser=not no_open)


@app.command("export")
def export_cmd(
    out: Annotated[
        Optional[Path],
        typer.Option("--out", "-o", help="Output .xlsx file path or directory."),
    ] = None,
) -> None:
    """Export Summary, Transactions, and Saved History to a styled .xlsx workbook."""
    try:
        path = exporter.export_to_excel(out)
    except ValueError as exc:
        _fail(str(exc))
        return
    console.print(f"[bold #10b981]Exported:[/bold #10b981] {path}")


@app.command("backup")
def backup_cmd(
    out: Annotated[
        Optional[Path],
        typer.Option("--out", "-o", help="Directory where the timestamped snapshot will be saved."),
    ] = None,
) -> None:
    """Create a WAL-safe timestamped snapshot of the SQLite database."""
    try:
        path = service.backup_database(out)
    except ValueError as exc:
        _fail(str(exc))
        return
    console.print(f"[bold #10b981]Backup created:[/bold #10b981] {path}")


if __name__ == "__main__":
    app()
