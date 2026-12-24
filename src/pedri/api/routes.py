"""FastAPI API routes calling pedri.core.service and pedri.core.exporter exclusively."""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path
from typing import NoReturn

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr

from pedri.core import exporter, service
from pedri.core.models import (
    BudgetConfig,
    Category,
    DashboardData,
    PeriodType,
    Transaction,
    TransactionType,
)

VndInput = StrictInt | StrictStr

router = APIRouter()


DashboardResponse = DashboardData


class TransactionCreateRequest(BaseModel):
    amount: VndInput
    category: str
    tx_date: str | None = None
    note: str = ""
    tx_type: TransactionType = "expense"


class TransactionUpdateRequest(BaseModel):
    amount: VndInput | None = None
    category: str | None = None
    tx_date: str | None = None
    note: str | None = None
    tx_type: TransactionType | None = None


class UndoResponse(BaseModel):
    undone: Transaction | None


class DeleteTransactionResponse(BaseModel):
    deleted: Transaction


class BudgetResponse(BaseModel):
    budget: BudgetConfig | None


class BudgetUpdateRequest(BaseModel):
    amount: VndInput
    period_type: PeriodType


class CategoriesResponse(BaseModel):
    categories: list[Category]
    unallocated_pct: int


class CategoryToggleRequest(BaseModel):
    is_active: bool


class CategoryToggleResponse(BaseModel):
    category: Category
    unallocated_pct: int


class SplitsUpdateRequest(BaseModel):
    splits: dict[str, int]
    replace: bool = False


class SplitsResponse(BaseModel):
    categories: list[Category]
    unallocated_pct: int


def _raise_http_error(exc: ValueError) -> NoReturn:
    detail = str(exc)
    code = status.HTTP_404_NOT_FOUND if "not found" in detail.lower() else status.HTTP_400_BAD_REQUEST
    raise HTTPException(status_code=code, detail=detail) from exc


def _resolve_category_ref_to_slug(ref: str) -> str:
    cleaned = ref.strip()
    if cleaned.isdigit():
        target_id = int(cleaned)
        for cat in service.list_categories(active_only=False, include_system=True):
            if cat.id == target_id:
                return cat.slug
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Category #{target_id} not found.",
        )
    return cleaned


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(offset: int = 0, month: str | None = None) -> DashboardResponse:
    try:
        return service.get_dashboard(period_offset=offset, month=month, tx_limit=50)
    except ValueError as exc:
        _raise_http_error(exc)


@router.post("/transactions", response_model=Transaction, status_code=status.HTTP_201_CREATED)
def create_transaction(body: TransactionCreateRequest) -> Transaction:
    try:
        return service.add_transaction(
            body.amount,
            body.category,
            tx_date=body.tx_date,
            note=body.note,
            tx_type=body.tx_type,
        )
    except ValueError as exc:
        _raise_http_error(exc)


@router.post("/transactions/undo", response_model=UndoResponse)
def undo_transaction() -> UndoResponse:
    return UndoResponse(undone=service.undo_last_transaction())


@router.put("/transactions/{tx_id}", response_model=Transaction)
def update_transaction(tx_id: int, body: TransactionUpdateRequest) -> Transaction:
    try:
        return service.edit_transaction(
            tx_id,
            amount=body.amount,
            category=body.category,
            tx_date=body.tx_date,
            note=body.note,
            tx_type=body.tx_type,
        )
    except ValueError as exc:
        _raise_http_error(exc)


@router.delete("/transactions/{tx_id}", response_model=DeleteTransactionResponse)
def remove_transaction(tx_id: int) -> DeleteTransactionResponse:
    try:
        return DeleteTransactionResponse(deleted=service.delete_transaction(tx_id))
    except ValueError as exc:
        _raise_http_error(exc)


@router.get("/budget", response_model=BudgetResponse)
def read_budget() -> BudgetResponse:
    return BudgetResponse(budget=service.get_budget())


@router.put("/budget", response_model=BudgetResponse)
def update_budget(body: BudgetUpdateRequest) -> BudgetResponse:
    try:
        budget = service.set_budget(body.amount, body.period_type)
    except ValueError as exc:
        _raise_http_error(exc)
    return BudgetResponse(budget=budget)


@router.get("/categories", response_model=CategoriesResponse)
def list_all_categories() -> CategoriesResponse:
    categories = service.list_categories(active_only=False, include_system=False)
    _, unallocated_pct = service.get_splits()
    return CategoriesResponse(categories=categories, unallocated_pct=unallocated_pct)


@router.patch("/categories/{category_id}", response_model=CategoryToggleResponse)
def toggle_category(category_id: str, body: CategoryToggleRequest) -> CategoryToggleResponse:
    slug = _resolve_category_ref_to_slug(category_id)
    try:
        category = service.set_category_active(slug, body.is_active)
    except ValueError as exc:
        _raise_http_error(exc)
    _, unallocated_pct = service.get_splits()
    return CategoryToggleResponse(category=category, unallocated_pct=unallocated_pct)


@router.put("/splits", response_model=SplitsResponse)
def update_splits(body: SplitsUpdateRequest) -> SplitsResponse:
    resolved = {
        _resolve_category_ref_to_slug(key): pct for key, pct in body.splits.items()
    }
    try:
        active_cats, unallocated_pct = service.set_splits(resolved, replace=body.replace)
    except ValueError as exc:
        _raise_http_error(exc)
    return SplitsResponse(categories=active_cats, unallocated_pct=unallocated_pct)


@router.get("/export/xlsx")
def export_xlsx() -> Response:
    filename = f"pedri-export-{date.today().isoformat()}.xlsx"
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = Path(tmpdir) / filename
        exported_path = exporter.export_to_excel(out_path=out_path)
        data = exported_path.read_bytes()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
