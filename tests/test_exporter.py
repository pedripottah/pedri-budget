"""Tests for Excel (.xlsx) export structure, styling, and live formulas."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from pedri.core import exporter, service


def test_export_with_data_has_sheets_formulas_and_formats(tmp_path: Path) -> None:
    service.set_budget("5m", "monthly", as_of=date(2026, 11, 5))
    service.set_splits({"food": 40, "transport": 10})
    service.add_transaction("300k", "food", tx_date="2026-11-10", note="dinner")
    service.add_transaction("500k", "other", tx_date="2026-11-15", tx_type="income", note="bonus")
    service.add_transaction("100k", "food", tx_date="2026-12-22", note="coffee")
    service.add_transaction("250k", "transport", tx_date="2026-12-22", note="grab")

    out_file = tmp_path / "report.xlsx"
    result = exporter.export_to_excel(out_file, as_of=date(2026, 12, 22))
    assert result == out_file
    assert out_file.exists()

    wb = load_workbook(str(out_file), data_only=False)
    assert wb.sheetnames == ["Summary", "Transactions", "Saved History"]

    ws_sum = wb["Summary"]
    assert ws_sum["B8"].value == 5_000_000
    assert ws_sum["B8"].number_format == '#,##0 "₫"'
    assert str(ws_sum["B9"].value).startswith("=SUMIFS(")
    assert str(ws_sum["B11"].value).startswith("=SUMIFS(")
    assert ws_sum["B10"].value == "=B8+B9"
    assert ws_sum["B12"].value == "=B10-B11"
    assert str(ws_sum["B13"].value).startswith("=SUM('Saved History'!")
    # Category Spent column (D17) uses live SUMIFS
    assert str(ws_sum["D17"].value).startswith("=SUMIFS(")
    assert ws_sum["D17"].number_format == '#,##0 "₫"'

    ws_tx = wb["Transactions"]
    assert ws_tx.max_row == 5  # header + 4 rows
    assert ws_tx["E2"].number_format == '#,##0 "₫"'
    assert str(ws_tx["F2"].value).startswith('=IF(B2="income"')
    assert len(ws_tx.conditional_formatting) >= 1

    ws_saved = wb["Saved History"]
    assert ws_saved.max_row == 3  # header + 1 closed month (Nov) + Total row
    assert ws_saved["G2"].value == 5_200_000  # 5m + 500k - 300k
    assert ws_saved["G2"].number_format == '#,##0 "₫"'
    assert ws_saved["G3"].value == "=SUM(G2:G2)"


def test_export_empty_database(tmp_path: Path) -> None:
    out_file = tmp_path / "empty.xlsx"
    result = exporter.export_to_excel(out_file, as_of=date(2026, 12, 22))
    assert result == out_file

    wb = load_workbook(str(out_file), data_only=False)
    assert wb.sheetnames == ["Summary", "Transactions", "Saved History"]
    ws_sum = wb["Summary"]
    # Formulas must still reference safe non-inverted ranges ($E$2:$E$2)
    assert "$E$2:$E$2" in str(ws_sum["B9"].value)
    assert "$G$2:$G$2" in str(ws_sum["B13"].value)
