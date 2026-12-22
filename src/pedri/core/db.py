"""SQLite connection management, schema initialization, and preset seeding."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

DEFAULT_DB_PATH: Final[Path] = Path.home() / ".local" / "share" / "pedri" / "pedri.db"
SCHEMA_PATH: Final[Path] = Path(__file__).with_name("schema.sql")

# (slug, name, icon, color, is_active, is_system, allocation_pct, sort_order)
PRESET_CATEGORIES: Final[tuple[tuple[str, str, str, str, int, int, int, int], ...]] = (
    # 5 active defaults
    ("food-drink", "Food & Drink", "utensils", "#F97316", 1, 0, 0, 1),
    ("shopping", "Shopping", "bag", "#EC4899", 1, 0, 0, 2),
    ("transport", "Transport", "bus", "#0EA5E9", 1, 0, 0, 3),
    ("subscriptions", "Subscriptions", "repeat", "#8B5CF6", 1, 0, 0, 4),
    ("entertainment", "Entertainment", "film", "#F59E0B", 1, 0, 0, 5),
    # 14 inactive presets
    ("home", "Home", "home", "#14B8A6", 0, 0, 0, 6),
    ("bills-fees", "Bills & Fees", "receipt", "#64748B", 0, 0, 0, 7),
    ("car", "Car", "car", "#0284C7", 0, 0, 0, 8),
    ("travel", "Travel", "plane", "#06B6D4", 0, 0, 0, 9),
    ("family-personal", "Family & Personal", "users", "#E11D48", 0, 0, 0, 10),
    ("healthcare", "Healthcare", "heart-pulse", "#EF4444", 0, 0, 0, 11),
    ("education", "Education", "graduation-cap", "#6366F1", 0, 0, 0, 12),
    ("groceries", "Groceries", "shopping-cart", "#22C55E", 0, 0, 0, 13),
    ("gifts", "Gifts", "gift", "#D946EF", 0, 0, 0, 14),
    ("sport-hobbies", "Sport & Hobbies", "dumbbell", "#10B981", 0, 0, 0, 15),
    ("beauty", "Beauty", "sparkles", "#F43F5E", 0, 0, 0, 16),
    ("work", "Work", "briefcase", "#475569", 0, 0, 0, 17),
    ("donations", "Donations", "hand-heart", "#84CC16", 0, 0, 0, 18),
    ("other", "Other", "tag", "#94A3B8", 0, 0, 0, 19),
    # System Saved ledger category
    ("saved", "Saved", "piggy-bank", "#10B981", 1, 1, 0, 100),
)


def get_db_path(db_path: Path | str | None = None) -> Path:
    """Resolve the active SQLite database path.

    Priority: explicit ``db_path`` -> ``PEDRI_DB_PATH`` env var -> default XDG path.
    """
    if db_path is not None:
        return Path(db_path).expanduser()
    env_path = os.environ.get("PEDRI_DB_PATH", "").strip()
    if env_path:
        return Path(env_path).expanduser()
    return DEFAULT_DB_PATH.expanduser()


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables/indexes if missing and idempotently seed preset categories."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    # executescript may implicitly reset connection state; enforce foreign keys explicitly.
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executemany(
        """
        INSERT OR IGNORE INTO categories
            (slug, name, icon, color, is_active, is_system, allocation_pct, sort_order)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        PRESET_CATEGORIES,
    )
    conn.commit()


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a configured SQLite connection (WAL mode, foreign keys ON) and ensure init."""
    path = get_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    init_db(conn)
    return conn


@contextmanager
def db_session(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager yielding a WAL-enabled connection with commit/rollback handling."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
