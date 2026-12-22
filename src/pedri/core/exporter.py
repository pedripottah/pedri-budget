"""Styled Excel (.xlsx) exporter with live formulas for pedri."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Final

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from pedri.core import service

VND_NUMBER_FORMAT: Final[str] = '#,##0 "₫"'
PCT_NUMBER_FORMAT: Final[str] = "0%"
DATE_NUMBER_FORMAT: Final[str] = "YYYY-MM-DD"

# Aqua/Aero header + Emerald/Coral cashflow palette
_HEADER_FILL = PatternFill(fill_type="solid", fgColor="0F4C5C")
_SUBHEADER_FILL = PatternFill(fill_type="solid", fgColor="E0F2FE")
_ZEBRA_FILL = PatternFill(fill_type="solid", fgColor="F8FAFC")
_SAVED_FILL = PatternFill(fill_type="solid", fgColor="ECFDF5")
_EXPENSE_FILL = PatternFill(fill_type="solid", fgColor="FEF2F2")
_TOTAL_FILL = PatternFill(fill_type="solid", fgColor="F1F5F9")

_TITLE_FONT = Font(name="Calibri", size=15, bold=True, color="0F172A")
_SECTION_FONT = Font(name="Calibri", size=11, bold=True, color="0F4C5C")
_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_BODY_FONT = Font(name="Calibri", size=11, color="0F172A")
_BOLD_FONT = Font(name="Calibri", size=11, bold=True, color="0F172A")
_INCOME_FONT = Font(name="Calibri", size=11, color="059669", bold=False)
_EXPENSE_FONT = Font(name="Calibri", size=11, color="DC2626", bold=False)
_INCOME_BOLD_FONT = Font(name="Calibri", size=11, color="059669", bold=True)
_EXPENSE_BOLD_FONT = Font(name="Calibri", size=11, color="DC2626", bold=True)

_THIN_SIDE = Side(style="thin", color="CBD5E1")
_THIN_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)
_TOP_MEDIUM = Border(
    left=_THIN_SIDE,
    right=_THIN_SIDE,
    top=Side(style="medium", color="0F4C5C"),
    bottom=_THIN_SIDE,
)


def _resolve_out_path(out_path: Path | str | None, ref_date: date) -> Path:
    default_name = f"pedri-export-{ref_date.isoformat()}.xlsx"
    if out_path is None:
        target = Path.cwd() / default_name
    else:
        candidate = Path(out_path).expanduser()
        if candidate.exists() and candidate.is_dir():
            target = candidate / default_name
        else:
            target = candidate
            if target.suffix.lower() != ".xlsx":
                target = target.with_suffix(".xlsx")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _auto_fit_columns(ws: Worksheet, *, min_width: int = 12, max_width: int = 40) -> None:
    for col_idx in range(1, ws.max_column + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 0
        for row_idx in range(1, ws.max_row + 1):
            value = ws.cell(row=row_idx, column=col_idx).value
            if value is None:
                continue
            text = str(value)
            # Formulas display formatted numbers that are typically shorter than the formula text.
            if text.startswith("="):
                length = 16
            else:
                length = len(text)
            if length > max_len:
                max_len = length
        ws.column_dimensions[col_letter].width = max(min_width, min(max_width, max_len + 4))


def _style_header_row(ws: Worksheet, row: int, headers: list[str]) -> None:
    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=col_idx, value=text)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center" if col_idx > 1 else "left", vertical="center")
        cell.border = _THIN_BORDER
    ws.row_dimensions[row].height = 24


def export_to_excel(
    out_path: Path | str | None = None,
    *,
    as_of: date | None = None,
    db_path: Path | str | None = None,
) -> Path:
    """Export current period summary, all transactions, and saved history to a styled ``.xlsx``."""
    ref_date = as_of or date.today()
    summary = service.get_period_summary(as_of=ref_date, db_path=db_path)
    transactions = service.list_transactions(db_path=db_path)
    savings = service.get_savings_history(as_of=ref_date, db_path=db_path)

    target_path = _resolve_out_path(out_path, ref_date)

    wb = Workbook()
    ws_summary = wb.active
    assert ws_summary is not None
    ws_summary.title = "Summary"
    ws_tx = wb.create_sheet("Transactions")
    ws_saved = wb.create_sheet("Saved History")

    # Safe non-inverted row bounds even when sheets have zero data rows.
    tx_end = max(2, len(transactions) + 1)
    saved_end = max(2, len(savings) + 1)

    # ------------------------------------------------------------------
    # Sheet 2: Transactions (written first conceptually so Summary refs match)
    # ------------------------------------------------------------------
    tx_headers = ["Date", "Type", "Category", "Note", "Amount (VND)", "Signed Cashflow (VND)"]
    _style_header_row(ws_tx, 1, tx_headers)
    ws_tx.freeze_panes = "A2"
    ws_tx.auto_filter.ref = f"A1:F{tx_end}"

    for row_idx, tx in enumerate(transactions, start=2):
        c_date = ws_tx.cell(row=row_idx, column=1, value=date.fromisoformat(tx.tx_date))
        c_type = ws_tx.cell(row=row_idx, column=2, value=tx.tx_type)
        c_cat = ws_tx.cell(row=row_idx, column=3, value=tx.category_name)
        c_note = ws_tx.cell(row=row_idx, column=4, value=tx.note)
        c_amt = ws_tx.cell(row=row_idx, column=5, value=tx.amount_vnd)
        c_signed = ws_tx.cell(row=row_idx, column=6, value=f'=IF(B{row_idx}="income",E{row_idx},-E{row_idx})')

        c_date.number_format = DATE_NUMBER_FORMAT
        c_amt.number_format = VND_NUMBER_FORMAT
        c_signed.number_format = VND_NUMBER_FORMAT

        is_income = tx.tx_type == "income"
        row_fill = _SAVED_FILL if is_income else _EXPENSE_FILL
        val_font = _INCOME_FONT if is_income else _EXPENSE_FONT

        for col_cell in (c_date, c_type, c_cat, c_note, c_amt, c_signed):
            col_cell.fill = row_fill
            col_cell.border = _THIN_BORDER
            col_cell.font = _BODY_FONT
        c_type.font = val_font
        c_amt.font = val_font
        c_signed.font = _INCOME_BOLD_FONT if is_income else _EXPENSE_BOLD_FONT
        c_type.alignment = Alignment(horizontal="center")
        c_amt.alignment = Alignment(horizontal="right")
        c_signed.alignment = Alignment(horizontal="right")

    ws_tx.conditional_formatting.add(
        f"A2:F{tx_end}",
        FormulaRule(formula=['$B2="income"'], stopIfTrue=True, fill=_SAVED_FILL, font=_INCOME_FONT),
    )
    ws_tx.conditional_formatting.add(
        f"A2:F{tx_end}",
        FormulaRule(formula=['$B2="expense"'], stopIfTrue=True, fill=_EXPENSE_FILL, font=_EXPENSE_FONT),
    )
    _auto_fit_columns(ws_tx)
    ws_tx.column_dimensions["D"].width = max(ws_tx.column_dimensions["D"].width or 20, 24)

    # ------------------------------------------------------------------
    # Sheet 3: Saved History
    # ------------------------------------------------------------------
    saved_headers = [
        "Period Type",
        "Period Start",
        "Period End",
        "Base Budget",
        "Extra Income",
        "Expenses",
        "Saved",
        "Closed At",
    ]
    _style_header_row(ws_saved, 1, saved_headers)
    ws_saved.freeze_panes = "A2"
    ws_saved.auto_filter.ref = f"A1:H{saved_end}"

    for row_idx, entry in enumerate(savings, start=2):
        c_ptype = ws_saved.cell(row=row_idx, column=1, value=entry.period_type)
        c_start = ws_saved.cell(row=row_idx, column=2, value=date.fromisoformat(entry.period_start))
        c_end = ws_saved.cell(row=row_idx, column=3, value=date.fromisoformat(entry.period_end))
        c_budget = ws_saved.cell(row=row_idx, column=4, value=entry.budget_vnd)
        c_income = ws_saved.cell(row=row_idx, column=5, value=entry.extra_income_vnd)
        c_expense = ws_saved.cell(row=row_idx, column=6, value=entry.expense_vnd)
        c_saved = ws_saved.cell(row=row_idx, column=7, value=entry.saved_vnd)
        c_closed = ws_saved.cell(row=row_idx, column=8, value=entry.closed_at)

        c_start.number_format = DATE_NUMBER_FORMAT
        c_end.number_format = DATE_NUMBER_FORMAT
        for money_cell in (c_budget, c_income, c_expense, c_saved):
            money_cell.number_format = VND_NUMBER_FORMAT
            money_cell.alignment = Alignment(horizontal="right")

        fill = _ZEBRA_FILL if row_idx % 2 == 1 else PatternFill(fill_type=None)
        for col_cell in (c_ptype, c_start, c_end, c_budget, c_income, c_expense, c_saved, c_closed):
            col_cell.border = _THIN_BORDER
            col_cell.font = _BODY_FONT
            if fill.fill_type:
                col_cell.fill = fill
        c_income.font = _INCOME_FONT
        c_expense.font = _EXPENSE_FONT
        c_saved.font = _INCOME_BOLD_FONT
        c_saved.fill = _SAVED_FILL

    if savings:
        total_row = len(savings) + 2
        label_cell = ws_saved.cell(row=total_row, column=1, value="Total")
        label_cell.font = _BOLD_FONT
        label_cell.fill = _TOTAL_FILL
        label_cell.border = _TOP_MEDIUM
        for col_idx in range(2, 9):
            c = ws_saved.cell(row=total_row, column=col_idx)
            c.fill = _TOTAL_FILL
            c.border = _TOP_MEDIUM
            c.font = _BOLD_FONT
        ws_saved.cell(row=total_row, column=4, value=f"=SUM(D2:D{saved_end})").number_format = VND_NUMBER_FORMAT
        ws_saved.cell(row=total_row, column=5, value=f"=SUM(E2:E{saved_end})").number_format = VND_NUMBER_FORMAT
        ws_saved.cell(row=total_row, column=6, value=f"=SUM(F2:F{saved_end})").number_format = VND_NUMBER_FORMAT
        saved_total_cell = ws_saved.cell(row=total_row, column=7, value=f"=SUM(G2:G{saved_end})")
        saved_total_cell.number_format = VND_NUMBER_FORMAT
        saved_total_cell.font = _INCOME_BOLD_FONT
        for col_idx in (4, 5, 6, 7):
            ws_saved.cell(row=total_row, column=col_idx).alignment = Alignment(horizontal="right")

    _auto_fit_columns(ws_saved)

    # ------------------------------------------------------------------
    # Sheet 1: Summary
    # ------------------------------------------------------------------
    ws_summary["A1"] = "pedri — Budget & Cashflow Summary"
    ws_summary["A1"].font = _TITLE_FONT
    ws_summary.merge_cells("A1:F1")
    ws_summary.row_dimensions[1].height = 28

    # Period metadata (B3..B5)
    ws_summary["A2"] = "Active Period"
    ws_summary["A2"].font = _SECTION_FONT
    meta_rows = [
        (3, "Period Type", summary.period_type or "unset", None),
        (4, "Period Start", date.fromisoformat(summary.period_start), DATE_NUMBER_FORMAT),
        (5, "Period End", date.fromisoformat(summary.period_end), DATE_NUMBER_FORMAT),
    ]
    for r, label, val, num_fmt in meta_rows:
        lc = ws_summary.cell(row=r, column=1, value=label)
        vc = ws_summary.cell(row=r, column=2, value=val)
        lc.font = _BOLD_FONT
        lc.fill = _SUBHEADER_FILL
        lc.border = _THIN_BORDER
        vc.font = _BODY_FONT
        vc.border = _THIN_BORDER
        if num_fmt:
            vc.number_format = num_fmt

    # KPI Block (rows 7..13)
    ws_summary["A7"] = "Cashflow Overview"
    ws_summary["A7"].font = _SECTION_FONT

    kpi_specs = [
        (8, "Base Budget", summary.base_budget_vnd, _BOLD_FONT, None),
        (
            9,
            "Extra Income",
            f'=SUMIFS(Transactions!$E$2:$E${tx_end},Transactions!$B$2:$B${tx_end},"income",Transactions!$A$2:$A${tx_end},">="&$B$4,Transactions!$A$2:$A${tx_end},"<="&$B$5)',
            _INCOME_BOLD_FONT,
            _SAVED_FILL,
        ),
        (10, "Total Inflow", "=B8+B9", _INCOME_BOLD_FONT, _SAVED_FILL),
        (
            11,
            "Total Expenses",
            f'=SUMIFS(Transactions!$E$2:$E${tx_end},Transactions!$B$2:$B${tx_end},"expense",Transactions!$A$2:$A${tx_end},">="&$B$4,Transactions!$A$2:$A${tx_end},"<="&$B$5)',
            _EXPENSE_BOLD_FONT,
            _EXPENSE_FILL,
        ),
        (12, "Net Cashflow", "=B10-B11", _BOLD_FONT, _TOTAL_FILL),
        (13, "Total Saved (History)", f"=SUM('Saved History'!$G$2:$G${saved_end})", _INCOME_BOLD_FONT, _SAVED_FILL),
    ]
    for r, label, val, val_font, fill in kpi_specs:
        lc = ws_summary.cell(row=r, column=1, value=label)
        vc = ws_summary.cell(row=r, column=2, value=val)
        lc.font = _BOLD_FONT
        lc.border = _THIN_BORDER
        vc.font = val_font
        vc.number_format = VND_NUMBER_FORMAT
        vc.alignment = Alignment(horizontal="right")
        vc.border = _THIN_BORDER
        if fill is not None:
            lc.fill = fill
            vc.fill = fill

    # Category breakdown table (header at row 16)
    ws_summary["A15"] = "Category Breakdown"
    ws_summary["A15"].font = _SECTION_FONT

    cat_headers = ["Category", "Split %", "Allocated", "Spent", "Remaining", "Status"]
    _style_header_row(ws_summary, 16, cat_headers)
    ws_summary.freeze_panes = "A17"

    first_cat_row = 17
    row_cursor = first_cat_row
    for idx, cs in enumerate(summary.categories):
        c_name = ws_summary.cell(row=row_cursor, column=1, value=cs.category.name)
        c_pct = ws_summary.cell(row=row_cursor, column=2, value=cs.allocation_pct / 100.0)
        c_alloc = ws_summary.cell(row=row_cursor, column=3, value=f"=INT($B$8*B{row_cursor})")
        c_spent = ws_summary.cell(
            row=row_cursor,
            column=4,
            value=(
                f'=SUMIFS(Transactions!$E$2:$E${tx_end},'
                f'Transactions!$C$2:$C${tx_end},A{row_cursor},'
                f'Transactions!$B$2:$B${tx_end},"expense",'
                f'Transactions!$A$2:$A${tx_end},">="&$B$4,'
                f'Transactions!$A$2:$A${tx_end},"<="&$B$5)'
            ),
        )
        c_rem = ws_summary.cell(row=row_cursor, column=5, value=f"=C{row_cursor}-D{row_cursor}")
        c_status = ws_summary.cell(
            row=row_cursor,
            column=6,
            value=f'=IF(E{row_cursor}<0,"Over Budget","On Track")',
        )

        c_pct.number_format = PCT_NUMBER_FORMAT
        c_alloc.number_format = VND_NUMBER_FORMAT
        c_spent.number_format = VND_NUMBER_FORMAT
        c_rem.number_format = VND_NUMBER_FORMAT

        row_fill = _ZEBRA_FILL if idx % 2 == 1 else PatternFill(fill_type=None)
        for col_cell in (c_name, c_pct, c_alloc, c_spent, c_rem, c_status):
            col_cell.border = _THIN_BORDER
            col_cell.font = _BODY_FONT
            if row_fill.fill_type:
                col_cell.fill = row_fill
        c_pct.alignment = Alignment(horizontal="right")
        c_alloc.alignment = Alignment(horizontal="right")
        c_spent.alignment = Alignment(horizontal="right")
        c_spent.font = _EXPENSE_FONT
        c_rem.alignment = Alignment(horizontal="right")
        c_status.alignment = Alignment(horizontal="center")

        row_cursor += 1

    last_cat_row = row_cursor - 1

    # Saved (Unallocated) remainder row
    saved_row_idx = row_cursor
    c_sname = ws_summary.cell(row=saved_row_idx, column=1, value="Saved (Unallocated)")
    c_spct = ws_summary.cell(
        row=saved_row_idx,
        column=2,
        value=f"=MAX(0,1-SUM(B{first_cat_row}:B{last_cat_row}))" if last_cat_row >= first_cat_row else 1.0,
    )
    c_salloc = ws_summary.cell(
        row=saved_row_idx,
        column=3,
        value=f"=MAX(0,$B$8-SUM(C{first_cat_row}:C{last_cat_row}))" if last_cat_row >= first_cat_row else "=$B$8",
    )
    c_sspent = ws_summary.cell(row=saved_row_idx, column=4, value=0)
    c_srem = ws_summary.cell(row=saved_row_idx, column=5, value=f"=C{saved_row_idx}-D{saved_row_idx}")
    c_sstatus = ws_summary.cell(row=saved_row_idx, column=6, value="Saved")

    c_spct.number_format = PCT_NUMBER_FORMAT
    c_salloc.number_format = VND_NUMBER_FORMAT
    c_sspent.number_format = VND_NUMBER_FORMAT
    c_srem.number_format = VND_NUMBER_FORMAT
    for col_cell in (c_sname, c_spct, c_salloc, c_sspent, c_srem, c_sstatus):
        col_cell.border = _THIN_BORDER
        col_cell.fill = _SAVED_FILL
        col_cell.font = _INCOME_BOLD_FONT
    c_spct.alignment = Alignment(horizontal="right")
    c_salloc.alignment = Alignment(horizontal="right")
    c_sspent.alignment = Alignment(horizontal="right")
    c_srem.alignment = Alignment(horizontal="right")
    c_sstatus.alignment = Alignment(horizontal="center")

    # Total row
    total_row_idx = saved_row_idx + 1
    c_tname = ws_summary.cell(row=total_row_idx, column=1, value="Total")
    c_tpct = ws_summary.cell(row=total_row_idx, column=2, value=f"=SUM(B{first_cat_row}:B{saved_row_idx})")
    c_talloc = ws_summary.cell(row=total_row_idx, column=3, value=f"=SUM(C{first_cat_row}:C{saved_row_idx})")
    c_tspent = ws_summary.cell(row=total_row_idx, column=4, value=f"=SUM(D{first_cat_row}:D{saved_row_idx})")
    c_trem = ws_summary.cell(row=total_row_idx, column=5, value=f"=SUM(E{first_cat_row}:E{saved_row_idx})")
    c_tstatus = ws_summary.cell(row=total_row_idx, column=6, value="")

    c_tpct.number_format = PCT_NUMBER_FORMAT
    c_talloc.number_format = VND_NUMBER_FORMAT
    c_tspent.number_format = VND_NUMBER_FORMAT
    c_trem.number_format = VND_NUMBER_FORMAT
    for col_cell in (c_tname, c_tpct, c_talloc, c_tspent, c_trem, c_tstatus):
        col_cell.border = _TOP_MEDIUM
        col_cell.fill = _TOTAL_FILL
        col_cell.font = _BOLD_FONT
    c_tpct.alignment = Alignment(horizontal="right")
    c_talloc.alignment = Alignment(horizontal="right")
    c_tspent.alignment = Alignment(horizontal="right")
    c_trem.alignment = Alignment(horizontal="right")

    if last_cat_row >= first_cat_row:
        ws_summary.conditional_formatting.add(
            f"F{first_cat_row}:F{last_cat_row}",
            FormulaRule(formula=[f'F{first_cat_row}="Over Budget"'], stopIfTrue=True, fill=_EXPENSE_FILL, font=_EXPENSE_BOLD_FONT),
        )
        ws_summary.conditional_formatting.add(
            f"F{first_cat_row}:F{last_cat_row}",
            FormulaRule(formula=[f'F{first_cat_row}="On Track"'], stopIfTrue=True, fill=_SAVED_FILL, font=_INCOME_BOLD_FONT),
        )

    _auto_fit_columns(ws_summary)
    ws_summary.column_dimensions["A"].width = max(ws_summary.column_dimensions["A"].width or 22, 24)
    ws_summary.column_dimensions["B"].width = max(ws_summary.column_dimensions["B"].width or 18, 20)

    wb.save(str(target_path))
    return target_path
