"""FastAPI endpoint tests for the thin pedri web backend."""

from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from pedri.api.app import create_app
from pedri.core import periods


def _make_client(web_dist_dir: Path | None = None) -> TestClient:
    return TestClient(create_app(web_dist_dir=web_dist_dir))


def test_dashboard_empty_state() -> None:
    client = _make_client()
    res = client.get("/api/dashboard")
    assert res.status_code == 200
    body = res.json()
    assert body["has_budget"] is False
    assert body["base_budget_vnd"] == 0
    assert body["extra_income_vnd"] == 0
    assert body["total_expense_vnd"] == 0
    assert body["net_cashflow_vnd"] == 0
    assert body["remaining_budget_vnd"] == 0
    assert body["cumulative_saved_vnd"] == 0
    assert body["recent_transactions"] == []
    assert body["savings_history"] == []
    assert len(body["cashflow_series"]) >= 28


def test_budget_crud_and_validation() -> None:
    client = _make_client()

    res_empty = client.get("/api/budget")
    assert res_empty.status_code == 200
    assert res_empty.json() == {"budget": None}

    res_set = client.put("/api/budget", json={"amount": "5m", "period_type": "monthly"})
    assert res_set.status_code == 200
    assert res_set.json()["budget"]["base_budget_vnd"] == 5_000_000
    assert res_set.json()["budget"]["period_type"] == "monthly"

    res_get = client.get("/api/budget")
    assert res_get.status_code == 200
    assert res_get.json()["budget"]["base_budget_vnd"] == 5_000_000

    res_weekly = client.put("/api/budget", json={"amount": "1.5m", "period_type": "weekly"})
    assert res_weekly.status_code == 200
    assert res_weekly.json()["budget"]["base_budget_vnd"] == 1_500_000
    assert res_weekly.json()["budget"]["period_type"] == "weekly"

    res_bad = client.put("/api/budget", json={"amount": "abc", "period_type": "monthly"})
    assert res_bad.status_code == 400

    res_float = client.put("/api/budget", json={"amount": 1500000.5, "period_type": "monthly"})
    assert res_float.status_code == 422


def test_categories_toggle_and_splits() -> None:
    client = _make_client()
    client.put("/api/budget", json={"amount": "10m", "period_type": "monthly"})

    res = client.get("/api/categories")
    assert res.status_code == 200
    data = res.json()
    assert len(data["categories"]) == 19
    active = [c for c in data["categories"] if c["is_active"]]
    assert len(active) == 5
    assert data["unallocated_pct"] == 100

    # Set valid splits across active defaults
    res_splits = client.put(
        "/api/splits",
        json={"splits": {"food-drink": 30, "shopping": 20, "transport": 10}, "replace": True},
    )
    assert res_splits.status_code == 200
    assert res_splits.json()["unallocated_pct"] == 40

    # Reject > 100%
    res_over = client.put(
        "/api/splits",
        json={"splits": {"food-drink": 70, "shopping": 40}, "replace": True},
    )
    assert res_over.status_code == 400

    # Reject assigning >0% to inactive category
    res_inactive = client.put("/api/splits", json={"splits": {"groceries": 10}})
    assert res_inactive.status_code == 400

    # Activate groceries by numeric ID
    groceries = next(c for c in data["categories"] if c["slug"] == "groceries")
    res_on = client.patch(f"/api/categories/{groceries['id']}", json={"is_active": True})
    assert res_on.status_code == 200
    assert res_on.json()["category"]["is_active"] is True

    res_split_g = client.put("/api/splits", json={"splits": {str(groceries["id"]): 15}})
    assert res_split_g.status_code == 200
    assert res_split_g.json()["unallocated_pct"] == 25

    # Deactivating clears allocation back to 0%
    res_off = client.patch(f"/api/categories/{groceries['id']}", json={"is_active": False})
    assert res_off.status_code == 200
    assert res_off.json()["category"]["is_active"] is False
    assert res_off.json()["category"]["allocation_pct"] == 0
    assert res_off.json()["unallocated_pct"] == 40

    # Unknown numeric ID -> 404
    res_missing = client.patch("/api/categories/99999", json={"is_active": True})
    assert res_missing.status_code == 404

    # System category 'saved' cannot be toggled -> 400
    res_saved = client.patch("/api/categories/saved", json={"is_active": False})
    assert res_saved.status_code == 400


def test_transactions_crud_undo_and_dashboard_rollup() -> None:
    client = _make_client()
    client.put("/api/budget", json={"amount": "2m", "period_type": "weekly"})
    client.put(
        "/api/splits",
        json={"splits": {"food-drink": 40, "transport": 10}, "replace": True},
    )

    # Empty undo returns None cleanly
    res_empty_undo = client.post("/api/transactions/undo")
    assert res_empty_undo.status_code == 200
    assert res_empty_undo.json() == {"undone": None}

    # Float amount rejected strictly
    res_float = client.post(
        "/api/transactions",
        json={"amount": 45000.5, "category": "food-drink"},
    )
    assert res_float.status_code == 422

    # Shorthand "45k"
    res1 = client.post(
        "/api/transactions",
        json={"amount": "45k", "category": "food", "note": "banh mi"},
    )
    assert res1.status_code == 201
    tx1 = res1.json()
    assert tx1["amount_vnd"] == 45_000
    assert tx1["category_slug"] == "food-drink"
    assert tx1["tx_type"] == "expense"

    # Integer amount 250000
    res2 = client.post(
        "/api/transactions",
        json={"amount": 250_000, "category": "transport", "note": "metro pass"},
    )
    assert res2.status_code == 201
    tx2 = res2.json()
    assert tx2["amount_vnd"] == 250_000

    # Income with shorthand "1.5m"
    res3 = client.post(
        "/api/transactions",
        json={"amount": "1.5m", "category": "other", "tx_type": "income", "note": "freelance"},
    )
    assert res3.status_code == 201
    tx3 = res3.json()
    assert tx3["amount_vnd"] == 1_500_000
    assert tx3["tx_type"] == "income"

    # Dashboard reflects exact integer math
    dash = client.get("/api/dashboard").json()
    assert dash["has_budget"] is True
    assert dash["period_type"] == "weekly"
    assert dash["base_budget_vnd"] == 2_000_000
    assert dash["extra_income_vnd"] == 1_500_000
    assert dash["total_inflow_vnd"] == 3_500_000
    assert dash["total_expense_vnd"] == 295_000
    assert dash["net_cashflow_vnd"] == 3_205_000
    assert dash["remaining_budget_vnd"] == 3_205_000
    assert dash["unallocated_pct"] == 50
    assert len(dash["cashflow_series"]) == 7
    assert len(dash["recent_transactions"]) == 3

    food_summary = next(c for c in dash["categories"] if c["category"]["slug"] == "food-drink")
    assert food_summary["allocated_vnd"] == 800_000
    assert food_summary["spent_vnd"] == 45_000

    # Edit transaction
    res_edit = client.put(
        f"/api/transactions/{tx1['id']}",
        json={"amount": "55k", "note": "pho + tea"},
    )
    assert res_edit.status_code == 200
    assert res_edit.json()["amount_vnd"] == 55_000
    assert res_edit.json()["note"] == "pho + tea"

    # Edit missing -> 404
    assert client.put("/api/transactions/99999", json={"amount": "10k"}).status_code == 404

    # Undo removes tx3 (latest logged)
    res_undo = client.post("/api/transactions/undo")
    assert res_undo.status_code == 200
    assert res_undo.json()["undone"]["id"] == tx3["id"]

    # Delete tx2
    res_del = client.delete(f"/api/transactions/{tx2['id']}")
    assert res_del.status_code == 200
    assert res_del.json()["deleted"]["id"] == tx2["id"]
    assert client.delete(f"/api/transactions/{tx2['id']}").status_code == 404

    # Final dashboard state matches remaining tx1 (55k)
    dash_after = client.get("/api/dashboard").json()
    assert dash_after["extra_income_vnd"] == 0
    assert dash_after["total_expense_vnd"] == 55_000
    assert dash_after["remaining_budget_vnd"] == 1_945_000


def test_export_xlsx_download() -> None:
    client = _make_client()
    client.put("/api/budget", json={"amount": "5m", "period_type": "monthly"})
    client.post("/api/transactions", json={"amount": "120k", "category": "food-drink", "note": "lunch"})

    res = client.get("/api/export/xlsx")
    assert res.status_code == 200
    assert (
        res.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment; filename=" in res.headers["content-disposition"]
    assert res.headers["content-disposition"].endswith('.xlsx"')

    wb = load_workbook(BytesIO(res.content))
    assert wb.sheetnames == ["Summary", "Transactions", "Saved History"]
    assert wb["Transactions"]["C2"].value == "Food & Drink"
    assert wb["Transactions"]["E2"].value == 120_000


def test_spa_fallback_and_unknown_api_404(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><html><body>pedri-spa</body></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    client = _make_client(web_dist_dir=dist)

    res_root = client.get("/")
    assert res_root.status_code == 200
    assert "text/html" in res_root.headers["content-type"]
    assert "pedri-spa" in res_root.text

    res_spa = client.get("/some/client/route")
    assert res_spa.status_code == 200
    assert "pedri-spa" in res_spa.text

    res_asset = client.get("/assets/app.js")
    assert res_asset.status_code == 200
    assert "console.log" in res_asset.text

    res_api_404 = client.get("/api/does-not-exist")
    assert res_api_404.status_code == 404
    assert res_api_404.json() == {"detail": "Not found"}


def test_dashboard_period_navigation_month_clamping_and_comparison() -> None:
    client = _make_client()
    today = date.today()
    curr_bounds = periods.get_period_bounds("monthly", today)
    prev_bounds = periods.prev_period(curr_bounds)
    prev2_bounds = periods.prev_period(prev_bounds)
    prev_ym = prev_bounds.start.strftime("%Y-%m")

    client.put("/api/budget", json={"amount": "10m", "period_type": "monthly"})

    # Previous month: 1,000,000 expense (while 2 months ago has 0 expenses)
    res_prev_tx = client.post(
        "/api/transactions",
        json={
            "amount": "1m",
            "category": "food-drink",
            "tx_date": prev_bounds.start.isoformat(),
            "note": "prev month rent share",
        },
    )
    assert res_prev_tx.status_code == 201

    # Current month: 800,000 expense (-20% vs previous month)
    res_curr_tx = client.post(
        "/api/transactions",
        json={
            "amount": "800k",
            "category": "food-drink",
            "tx_date": today.isoformat(),
            "note": "current month groceries",
        },
    )
    assert res_curr_tx.status_code == 201

    # 1. Current period metadata & comparison
    curr = client.get("/api/dashboard").json()
    assert curr["period_offset"] == 0
    assert curr["is_current_period"] is True
    assert curr["can_go_next"] is False
    assert curr["period_label"] == periods.format_period_label(curr_bounds)
    assert curr["total_expense_vnd"] == 800_000
    assert len(curr["recent_transactions"]) == 1
    assert curr["comparison"]["prev_period_label"] == periods.format_period_label(prev_bounds)
    assert curr["comparison"]["prev_expenses"] == 1_000_000
    assert curr["comparison"]["expense_delta_vnd"] == -200_000
    assert curr["comparison"]["expense_delta_pct"] == -20.0

    # 2. Past period via ?offset=-1 (comparison against 2 months ago with 0 expenses -> pct None)
    past = client.get("/api/dashboard?offset=-1").json()
    assert past["period_offset"] == -1
    assert past["is_current_period"] is False
    assert past["can_go_next"] is True
    assert past["period_start"] == prev_bounds.start.isoformat()
    assert past["total_expense_vnd"] == 1_000_000
    assert len(past["recent_transactions"]) == 1
    assert past["comparison"]["prev_period_label"] == periods.format_period_label(prev2_bounds)
    assert past["comparison"]["prev_expenses"] == 0
    assert past["comparison"]["expense_delta_pct"] is None

    # 3. Past period via ?month=YYYY-MM
    by_month = client.get(f"/api/dashboard?month={prev_ym}").json()
    assert by_month["period_offset"] == -1
    assert by_month["period_start"] == prev_bounds.start.isoformat()

    # 4. Future clamping for positive offset and future month
    clamped_off = client.get("/api/dashboard?offset=5").json()
    assert clamped_off["period_offset"] == 0
    assert clamped_off["is_current_period"] is True
    assert clamped_off["can_go_next"] is False

    clamped_mon = client.get("/api/dashboard?month=2099-12").json()
    assert clamped_mon["period_offset"] == 0
    assert clamped_mon["is_current_period"] is True

    # 5. Malformed month returns 400
    bad_mon = client.get("/api/dashboard?month=not-a-month")
    assert bad_mon.status_code == 400


def test_api_untouched_periods_and_scoped_updates_monthly_and_weekly() -> None:
    for cadence in ("monthly", "weekly"):
        client = _make_client()
        # Reset/set current cadence budget & splits
        assert client.put("/api/budget", json={"amount": "8m", "period_type": cadence}).status_code == 200
        assert (
            client.put(
                "/api/splits",
                json={"splits": {"food-drink": 45, "shopping": 15}, "replace": True},
            ).status_code
            == 200
        )

        # Untouched past period (-3) returns is_untracked=True and 0 budget
        untracked = client.get("/api/dashboard?offset=-3").json()
        assert untracked["is_untracked"] is True
        assert untracked["base_budget_vnd"] == 0
        assert untracked["remaining_budget_vnd"] == 0

        # Updating current period budget to 10M must not leak into untouched -3 or -4
        assert client.put("/api/budget", json={"amount": "10m", "period_type": cadence}).status_code == 200
        assert client.get("/api/dashboard?offset=-3").json()["base_budget_vnd"] == 0
        assert client.get("/api/dashboard?offset=-3").json()["is_untracked"] is True

        # Reject cadence switch on past period
        other_cadence = "weekly" if cadence == "monthly" else "monthly"
        assert (
            client.put(
                "/api/budget?offset=-3",
                json={"amount": "4m", "period_type": other_cadence},
            ).status_code
            == 400
        )

        # Scoped budget, category toggle, and splits on offset=-3
        assert client.put("/api/budget?offset=-3", json={"amount": "4m"}).status_code == 200
        assert (
            client.patch("/api/categories/travel?offset=-3", json={"is_active": True}).status_code
            == 200
        )
        assert (
            client.put(
                "/api/splits?offset=-3",
                json={"splits": {"food-drink": 20, "travel": 30}, "replace": True},
            ).status_code
            == 200
        )

        edited_past = client.get("/api/dashboard?offset=-3").json()
        assert edited_past["is_untracked"] is False
        assert edited_past["base_budget_vnd"] == 4_000_000
        past_cats = {c["category"]["slug"]: c for c in edited_past["categories"]}
        assert past_cats["food-drink"]["allocation_pct"] == 20
        assert past_cats["travel"]["allocation_pct"] == 30

        # Current period (0) and adjacent untouched period (-4) remain unchanged
        curr = client.get("/api/dashboard").json()
        assert curr["base_budget_vnd"] == 10_000_000
        curr_cats = {c["category"]["slug"]: c for c in curr["categories"]}
        assert curr_cats["food-drink"]["allocation_pct"] == 45
        assert "travel" not in curr_cats

        still_untracked = client.get("/api/dashboard?offset=-4").json()
        assert still_untracked["is_untracked"] is True
        assert still_untracked["base_budget_vnd"] == 0


def test_api_clear_budget_past_and_current_monthly_and_weekly() -> None:
    today = date.today()
    for cadence in ("monthly", "weekly"):
        client = _make_client()
        assert client.put("/api/budget", json={"amount": "9m", "period_type": cadence}).status_code == 200
        assert client.put("/api/budget?offset=-2", json={"amount": "4m"}).status_code == 200

        # 1. Clear past period (-2, no tx) using 0 / "" / None -> returns to is_untracked=True
        for payload in ({"amount": 0}, {"amount": ""}, {"amount": None}):
            assert client.put("/api/budget?offset=-2", json={"amount": "4m"}).status_code == 200
            res_clear = client.put("/api/budget?offset=-2", json=payload)
            assert res_clear.status_code == 200
            assert res_clear.json()["budget"]["base_budget_vnd"] == 0
            past_dash = client.get("/api/dashboard?offset=-2").json()
            assert past_dash["is_untracked"] is True
            assert past_dash["base_budget_vnd"] == 0
            assert client.get("/api/budget?offset=-2").json() == {"budget": None}

        # 2. Clear past period (-1) WITH transactions -> budget=0, no fallback to 9M
        curr_bounds = periods.get_period_bounds(cadence, today)  # type: ignore[arg-type]
        prev_bounds = periods.prev_period(curr_bounds)
        assert (
            client.post(
                "/api/transactions",
                json={
                    "amount": "350k",
                    "category": "food-drink",
                    "tx_date": prev_bounds.start.isoformat(),
                },
            ).status_code
            == 201
        )
        assert client.put("/api/budget?offset=-1", json={"amount": "5m"}).status_code == 200
        assert client.put("/api/budget?offset=-1", json={"amount": "0"}).status_code == 200
        prev_dash = client.get("/api/dashboard?offset=-1").json()
        assert prev_dash["is_untracked"] is False
        assert prev_dash["base_budget_vnd"] == 0
        assert prev_dash["total_expense_vnd"] == 350_000
        assert prev_dash["remaining_budget_vnd"] == -350_000

        # 3. Clear current period (0, no tx) -> is_untracked=True without touching past periods
        assert client.put("/api/budget?offset=-2", json={"amount": "3m"}).status_code == 200
        res_clear_curr = client.put("/api/budget", json={"amount": ""})
        assert res_clear_curr.status_code == 200
        assert res_clear_curr.json()["budget"]["base_budget_vnd"] == 0

        curr_dash = client.get("/api/dashboard").json()
        assert curr_dash["is_current_period"] is True
        assert curr_dash["is_untracked"] is True
        assert curr_dash["base_budget_vnd"] == 0
        assert client.get("/api/budget").json() == {"budget": None}

        # Past -2 (3m) and past -1 (0 with 350k spend) remain intact
        assert client.get("/api/dashboard?offset=-2").json()["base_budget_vnd"] == 3_000_000
        assert client.get("/api/dashboard?offset=-1").json()["total_expense_vnd"] == 350_000
