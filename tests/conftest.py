"""Shared pytest fixtures isolating PEDRI_DB_PATH per test."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "pedri-test.db"
    monkeypatch.setenv("PEDRI_DB_PATH", str(db_file))
    return db_file
