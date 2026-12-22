# pedri-budget

A minimal, local-first personal money manager built for **Arch Linux / Kitty** and the **browser**. Both interfaces share a single SQLite database—zero cloud, zero accounts, zero bloat.

---

## Features

- **Weekly (Mon–Sun) or Monthly Budgets (VND):** Stored as whole integers (`INTEGER`) with shorthand parsing (`45k` → `45,000 ₫`, `1.5m` → `1,500,000 ₫`).
- **Custom Category Splits:** 19 preset categories (5 active by default: *Food & Drink*, *Shopping*, *Transport*, *Subscriptions*, *Entertainment*). Any unallocated percentage automatically flows to **Saved**.
- **Automatic Period Sweeps:** When a week or month closes, leftover budget is swept once into the `Saved` ledger and the new period resets cleanly to `0`.
- **Fast Logging & Undo:** Log transactions in seconds (`amount` → `category` → `Enter`). Date defaults to today, notes are optional, expense/income toggles cleanly, and the last entry can be undone instantly.
- **Simple Visual Graphs:** Clean **Emerald Green** (inflow/saved) vs. **Coral Red** (outflow) *Income vs. Expenses* and *Cashflow* charts.
- **Excel Export (`.xlsx`):** Generates a styled 3-tab workbook (`Summary` with live `SUMIFS` formulas, `Transactions`, and `Saved History`).
- **3-Theme Glass Web UI:** Switch with a single cycling button (with View Transitions morph) between:
  - **Daylight Aqua** (Frutiger Aero light glass)
  - **Midnight Aero** (dark oceanic glass)
  - **UCL Kick of Light** (deep stadium indigo crystal glass with custom Starball toggle)
- **Long-Term Local Storage:** SQLite in WAL mode (`~/.local/share/pedri/pedri.db`, overridable via `PEDRI_DB_PATH`) plus WAL-safe timestamped backups.

---

## Setup

### Requirements
- **Python 3.11+** (tested on Python 3.14)
- **Node.js 20+** and **npm** (for building the web UI)

### Install

```bash
git clone [https://github.com/pedripottah/pedri-budget.git](https://github.com/pedripottah/pedri-budget.git)
cd pedri-budget

# 1. Python environment & package
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 2. Build the web frontend
cd web
npm install
npm run build
cd ..
```

### Optional: Use `pedri` From Anywhere

```bash
mkdir -p ~/.local/bin
ln -sf "$(pwd)/.venv/bin/pedri" ~/.local/bin/pedri
```

*(Make sure `~/.local/bin` is in your `$PATH`.)*

---

## Usage

### CLI Commands

| Command | Description |
| :--- | :--- |
| `pedri` / `pedri tui` | Launch the translucent Kitty Textual TUI |
| `pedri web [--host 127.0.0.1] [--port 8000] [--no-open]` | Start the local FastAPI server and open the web UI |
| `pedri add <amount> <category> [--date YYYY-MM-DD] [--note "..."] [--income]` | Quick-log a transaction from the terminal |
| `pedri undo` | Remove the most recently logged transaction |
| `pedri status` | Print a compact summary of cashflow, categories, and `Saved` |
| `pedri budget set <amount> --period weekly\|monthly` | Set or update your base budget (`pedri budget show` to inspect) |
| `pedri split` | View or update category percentage splits |
| `pedri export [--out path.xlsx]` | Export the formatted 3-tab `.xlsx` workbook |
| `pedri backup [--out dir]` | Create a timestamped, WAL-safe SQLite backup |

*(Set `PEDRI_NERD_FONTS=1` when running `pedri` to enable Nerd Font category icons in the TUI.)*

### TUI Keyboard Shortcuts

| Key | Action |
| :--- | :--- |
| `a` | Open Quick Log modal (`Ctrl+T` toggles Expense / Income) |
| `u` | Undo last transaction |
| `b` | Open Budget & Splits screen |
| `e` | Export `.xlsx` workbook |
| `h` / `d` | Return to Home dashboard |
| `q` | Quit |

---

## Architecture

```text
src/pedri/
├── core/        # SQLite (WAL), VND parser, period sweeps, service layer, .xlsx export
├── tui/         # Translucent Textual TUI + plotext charts (Kitty-friendly)
├── api/         # Thin FastAPI layer + static bundle hosting
└── cli.py       # Typer CLI entrypoint
web/             # React 18, TypeScript, Vite 6, Tailwind CSS v4, Recharts, Motion
tests/           # pytest suite (core, CLI, TUI, FastAPI)
```

- All data is stored **outside the repo** at `~/.local/share/pedri/pedri.db`, so your transactions stay safe and untracked by Git.
- Run `pytest` inside `.venv` to verify changes:

```bash
.venv/bin/pytest -v
```

---

## License

Personal project — use, fork, or run an independent copy freely.
