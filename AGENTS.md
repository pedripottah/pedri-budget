# pedri — Engineering & Design Charter

## 1. Product Identity
`pedri` is a fast, personal, local-first money management app built for one user per independent copy. It runs identically in two interfaces backed by a single local SQLite database:
1. **Terminal (CLI + Textual TUI)** — tailored for Arch Linux / Kitty.
2. **Web Browser (Local FastAPI + React)** — refined Frutiger Aero + Glassmorphism UI with Daylight Aqua (light) and Midnight Aero (dark) themes.

## 2. Hard Scope Boundaries (Do NOT Add Unrequested Features)
Only build these core capabilities:
- Set a **weekly (Mon–Sun)** or **monthly** base budget in **VND**.
- Choose active categories from the 19 presets (5 active by default: Food & Drink, Shopping, Transport, Subscriptions, Entertainment) and split budget percentages across them. Any unallocated percentage automatically displays as **Saved**.
- Log transactions cleanly (`amount`, `date` defaulting to today, `category`, optional short `note`, `type` defaulting to `expense` with an `income` toggle).
- Period close behavior: when a completed week (Mon–Sun) or month finishes, automatically sweep `max(0, base_budget + extra_income - total_expenses)` into the special `Saved` ledger (`savings_entries`) once, and start the new period cleanly at `0`.
- Visual home dashboard: **Income vs. Expenses** and **Cashflow** in clean, unmistakable **Emerald Green** (inflow/saved) vs. **Coral Red** (outflow).
- **Excel (`.xlsx`) export** with formatted sheets and live formulas.
- **Long-term data durability:** SQLite in WAL mode stored at `~/.local/share/pedri/pedri.db` (overridable via `PEDRI_DB_PATH`) plus `pedri backup` snapshot support.

**Strictly forbidden:** user accounts, login walls, bank syncing, AI chat assistants, stock/crypto widgets, subscription upsells, marketing copy, or bloated multi-tab forms.

## 3. Architecture Rules
- **Single Source of Truth:** All database queries, VND parsing, period math, `Saved` sweeps, and `.xlsx` export MUST live in `src/pedri/core/`.
- **Thin Interfaces:** Neither `tui/` nor `api/` nor `web/` may contain raw SQL or duplicate budget calculations. Both call `src/pedri/core/service.py`.
- **Money Precision:** Always store and calculate VND as Python `int` / SQLite `INTEGER`. Never use `float` for currency totals.
- **VND Shorthand Parser:** Accept `45k` -> `45000`, `1.5m` -> `1500000`, `250000` -> `250000`, `45,000` -> `45000`. Format display as `45,000 ₫` (or compact `45k` / `1.5M` on tight chart axes).
- **Fast Logging Rule:** Logging an expense must take <= 3 inputs (`amount`, `category`, `confirm`). Date defaults to today; note is optional; support instant undo/delete of the last entry.

## 4. Visual Craft & Anti-Slop Mandate
- Before designing or editing ANY file under `web/` or `src/pedri/tui/`, ALWAYS load and follow the `frontend-design`, `glassmorphism`, and `frutiger-aero` skills in `.agents/skills/`.
- Every number representing money MUST use `font-variant-numeric: tabular-nums`.
- Prioritize visual restraint, crisp hierarchy, minimal text, and tactile glass polish. If an element does not directly help the user log money, inspect cashflow, adjust splits, or export data, delete it.

## 5. Development Workflow
- Use `pytest` for all `src/pedri/core/` logic before moving to the next phase.
- Keep commits atomic and verify the app runs cleanly inside `.venv` on Python 3.14+.
