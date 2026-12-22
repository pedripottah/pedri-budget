"""Tests for SQLite initialization, WAL mode, foreign keys, and category seeding."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from pedri.core.db import get_connection, get_db_path, init_db


def test_db_path_uses_env_var(isolated_db: Path) -> None:
    assert get_db_path() == isolated_db


def test_wal_and_foreign_keys_enabled(isolated_db: Path) -> None:
    conn = get_connection()
    try:
        journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        foreign_keys = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert str(journal_mode).lower() == "wal"
        assert int(foreign_keys) == 1
        assert isolated_db.exists()
    finally:
        conn.close()


def test_seed_categories_exact_counts_and_idempotency() -> None:
    conn = get_connection()
    try:
        # Call init_db a second time to verify idempotency.
        init_db(conn)
        rows = conn.execute("SELECT slug, name, is_active, is_system FROM categories").fetchall()
        assert len(rows) == 20

        active_non_system = {r["name"] for r in rows if r["is_active"] == 1 and r["is_system"] == 0}
        inactive_non_system = {r["name"] for r in rows if r["is_active"] == 0 and r["is_system"] == 0}
        system_cats = [(r["slug"], r["name"], r["is_active"]) for r in rows if r["is_system"] == 1]

        assert active_non_system == {
            "Food & Drink",
            "Shopping",
            "Transport",
            "Subscriptions",
            "Entertainment",
        }
        assert inactive_non_system == {
            "Home",
            "Bills & Fees",
            "Car",
            "Travel",
            "Family & Personal",
            "Healthcare",
            "Education",
            "Groceries",
            "Gifts",
            "Sport & Hobbies",
            "Beauty",
            "Work",
            "Donations",
            "Other",
        }
        assert system_cats == [("saved", "Saved", 1)]
    finally:
        conn.close()


def test_foreign_key_constraint_enforced() -> None:
    conn = get_connection()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO transactions (amount_vnd, tx_type, category_id, tx_date, note, created_at, updated_at)
                VALUES (10000, 'expense', 99999, '2026-01-01', '', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')
                """
            )
    finally:
        conn.close()
