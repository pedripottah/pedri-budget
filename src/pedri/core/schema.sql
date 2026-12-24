-- pedri SQLite schema
-- All currency amounts are strictly integer VND (no floats).

CREATE TABLE IF NOT EXISTS budget_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    period_type TEXT NOT NULL CHECK (period_type IN ('weekly', 'monthly')),
    base_budget_vnd INTEGER NOT NULL CHECK (base_budget_vnd > 0),
    active_from TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL UNIQUE,
    icon TEXT NOT NULL DEFAULT '',
    color TEXT NOT NULL DEFAULT '#0EA5E9',
    is_active INTEGER NOT NULL DEFAULT 0 CHECK (is_active IN (0, 1)),
    is_system INTEGER NOT NULL DEFAULT 0 CHECK (is_system IN (0, 1)),
    allocation_pct INTEGER NOT NULL DEFAULT 0 CHECK (allocation_pct >= 0 AND allocation_pct <= 100),
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    amount_vnd INTEGER NOT NULL CHECK (amount_vnd > 0),
    tx_type TEXT NOT NULL DEFAULT 'expense' CHECK (tx_type IN ('expense', 'income')),
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    tx_date TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(tx_date);
CREATE INDEX IF NOT EXISTS idx_transactions_category ON transactions(category_id);
CREATE INDEX IF NOT EXISTS idx_transactions_type_date ON transactions(tx_type, tx_date);

CREATE TABLE IF NOT EXISTS savings_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_type TEXT NOT NULL CHECK (period_type IN ('weekly', 'monthly')),
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    budget_vnd INTEGER NOT NULL CHECK (budget_vnd >= 0),
    extra_income_vnd INTEGER NOT NULL CHECK (extra_income_vnd >= 0),
    expense_vnd INTEGER NOT NULL CHECK (expense_vnd >= 0),
    saved_vnd INTEGER NOT NULL CHECK (saved_vnd >= 0),
    closed_at TEXT NOT NULL,
    UNIQUE(period_type, period_start, period_end)
);

CREATE INDEX IF NOT EXISTS idx_savings_period ON savings_entries(period_start, period_end);

CREATE TABLE IF NOT EXISTS period_snapshots (
    period_type TEXT NOT NULL CHECK (period_type IN ('weekly', 'monthly')),
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    budget_amount INTEGER NOT NULL CHECK (budget_amount >= 0),
    splits_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (period_type, period_start)
);
