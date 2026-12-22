"""End-to-end tests for the Typer CLI via CliRunner."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from pedri.cli import app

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
