"""End-to-end tests for the Typer CLI via CliRunner."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from typer.testing import CliRunner

from pedri.cli import app
from pedri.core import periods

runner = CliRunner()


def test_cli_full_flow(tmp_path: Path) -> None:
    res = runner.invoke(app, ["budget", "set", "5m", "--period", "monthly"])
    assert res.exit_code == 0
    assert "5,000,000 ₫" in res.output

    res = runner.invoke(app, ["budget", "show"])
    assert res.exit_code == 0
    assert "monthly" in res.output

    res = runner.invoke(app, ["split", "food=30", "shopping=20"])
    assert res.exit_code == 0
    assert "50%" in res.output

    res = runner.invoke(app, ["add", "45k", "food", "--note", "banh mi"])
    assert res.exit_code == 0
    assert "45,000 ₫" in res.output
    assert "Food & Drink" in res.output

    res = runner.invoke(app, ["add", "500k", "other", "--income", "--note", "refund"])
    assert res.exit_code == 0
    assert "+500,000 ₫" in res.output

    res = runner.invoke(app, ["status"])
    assert res.exit_code == 0
    assert "45,000 ₫" in res.output
    assert "500,000 ₫" in res.output

    res = runner.invoke(app, ["undo"])
    assert res.exit_code == 0
    assert "Undone:" in res.output

    export_file = tmp_path / "cli-export.xlsx"
    res = runner.invoke(app, ["export", "--out", str(export_file)])
    assert res.exit_code == 0
    assert export_file.exists()

    backup_dir = tmp_path / "cli-backups"
    res = runner.invoke(app, ["backup", "--out", str(backup_dir)])
    assert res.exit_code == 0
    assert list(backup_dir.glob("pedri-backup-*.db"))


def test_cli_errors_exit_nonzero() -> None:
    res = runner.invoke(app, ["split", "food=80", "shopping=30"])
    assert res.exit_code == 1
    assert "Error:" in res.output

    res = runner.invoke(app, ["add", "abc", "food"])
    assert res.exit_code == 1
    assert "Error:" in res.output


def test_cli_launches_tui_for_bare_command_and_tui_subcommand(monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr("pedri.cli._launch_tui", lambda: calls.append("launched"))

    res_bare = runner.invoke(app, [])
    assert res_bare.exit_code == 0

    res_sub = runner.invoke(app, ["tui"])
    assert res_sub.exit_code == 0

    assert calls == ["launched", "launched"]

    res_help = runner.invoke(app, ["--help"])
    assert res_help.exit_code == 0
    for cmd in ("tui", "web", "budget", "split", "add", "undo", "status", "export", "backup"):
        assert cmd in res_help.output


def test_cli_web_command_passes_options(monkeypatch) -> None:
    captured: list[tuple[str, int, bool]] = []
    monkeypatch.setattr(
        "pedri.cli._run_web_server",
        lambda host, port, open_browser: captured.append((host, port, open_browser)),
    )

    res = runner.invoke(app, ["web", "--host", "127.0.0.1", "--port", "9123", "--no-open"])
    assert res.exit_code == 0
    assert captured == [("127.0.0.1", 9123, False)]


def test_cli_status_past_periods_comparison_and_future_rejection() -> None:
    today = date.today()
    curr_bounds = periods.get_period_bounds("monthly", today)
    prev_bounds = periods.prev_period(curr_bounds)
    prev_ym = prev_bounds.start.strftime("%Y-%m")

    assert runner.invoke(app, ["budget", "set", "6m", "--period", "monthly"]).exit_code == 0
    assert (
        runner.invoke(
            app,
            ["add", "1m", "food", "--date", prev_bounds.start.isoformat(), "--note", "prev"],
        ).exit_code
        == 0
    )
    assert (
        runner.invoke(
            app,
            ["add", "800k", "food", "--date", today.isoformat(), "--note", "curr"],
        ).exit_code
        == 0
    )

    # Current status displays spending delta vs previous month (-20%)
    res_curr = runner.invoke(app, ["status"])
    assert res_curr.exit_code == 0
    assert periods.format_period_label(curr_bounds) in res_curr.output
    assert "↓ 20% vs" in res_curr.output

    # --prev 1 inspects previous period
    res_prev = runner.invoke(app, ["status", "--prev", "1"])
    assert res_prev.exit_code == 0
    assert periods.format_period_label(prev_bounds) in res_prev.output
    assert "Past" in res_prev.output
    assert "1,000,000 ₫" in res_prev.output

    # --month YYYY-MM inspects specific month
    res_month = runner.invoke(app, ["status", "--month", prev_ym])
    assert res_month.exit_code == 0
    assert periods.format_period_label(prev_bounds) in res_month.output
    assert "1,000,000 ₫" in res_month.output

    # Reject future --month, negative --prev, and mutually exclusive flags
    res_future_month = runner.invoke(app, ["status", "--month", "2099-12"])
    assert res_future_month.exit_code == 1
    assert "Error:" in res_future_month.output

    res_neg_prev = runner.invoke(app, ["status", "--prev", "-1"])
    assert res_neg_prev.exit_code == 1
    assert "Error:" in res_neg_prev.output

    res_both = runner.invoke(app, ["status", "--month", prev_ym, "--prev", "1"])
    assert res_both.exit_code == 1
    assert "Error:" in res_both.output


def test_cli_status_untracked_past_month_and_week_display_no_data() -> None:
    # Monthly untouched past period displays '— (No data)' instead of current 9M budget
    assert runner.invoke(app, ["budget", "set", "9m", "--period", "monthly"]).exit_code == 0
    res_untracked_month = runner.invoke(app, ["status", "--prev", "2"])
    assert res_untracked_month.exit_code == 0
    assert "No data" in res_untracked_month.output
    assert "9,000,000 ₫" not in res_untracked_month.output

    # Weekly untouched past period also displays '— (No data)' instead of current 2.5M budget
    assert runner.invoke(app, ["budget", "set", "2.5m", "--period", "weekly"]).exit_code == 0
    res_untracked_week = runner.invoke(app, ["status", "--prev", "2"])
    assert res_untracked_week.exit_code == 0
    assert "No data" in res_untracked_week.output
    assert "2,500,000 ₫" not in res_untracked_week.output


def test_cli_budget_set_zero_clears_current_period_monthly_and_weekly() -> None:
    for cadence in ("monthly", "weekly"):
        assert runner.invoke(app, ["budget", "set", "6m", "--period", cadence]).exit_code == 0

        res_clear = runner.invoke(app, ["budget", "set", "0"])
        assert res_clear.exit_code == 0
        assert "Budget cleared" in res_clear.output
        assert cadence in res_clear.output

        res_status = runner.invoke(app, ["status"])
        assert res_status.exit_code == 0
        assert "No data" in res_status.output
        assert "6,000,000 ₫" not in res_status.output
