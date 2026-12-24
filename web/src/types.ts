export type PeriodType = "weekly" | "monthly";
export type TransactionType = "expense" | "income";
export type ThemeMode = "light" | "dark" | "ucl";

export interface BudgetConfig {
  period_type: PeriodType;
  base_budget_vnd: number;
  active_from: string;
  updated_at: string;
}

export interface Category {
  id: number;
  slug: string;
  name: string;
  icon: string;
  color: string;
  is_active: boolean;
  is_system: boolean;
  allocation_pct: number;
  sort_order: number;
}

export interface Transaction {
  id: number;
  amount_vnd: number;
  tx_type: TransactionType;
  category_id: number;
  category_slug: string;
  category_name: string;
  tx_date: string;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface SavingsEntry {
  id: number;
  period_type: PeriodType;
  period_start: string;
  period_end: string;
  budget_vnd: number;
  extra_income_vnd: number;
  expense_vnd: number;
  saved_vnd: number;
  closed_at: string;
}

export interface CategorySummary {
  category: Category;
  allocation_pct: number;
  allocated_vnd: number;
  spent_vnd: number;
  remaining_vnd: number;
  utilization_pct: number;
}

export interface DailyCashflow {
  tx_date: string;
  label: string;
  income_vnd: number;
  expense_vnd: number;
  net_vnd: number;
}

export interface PeriodComparison {
  prev_period_label: string;
  prev_expenses: number;
  expense_delta_vnd: number;
  expense_delta_pct: number | null;
}

export interface DashboardData {
  has_budget: boolean;
  period_type: PeriodType | null;
  period_start: string;
  period_end: string;
  period_offset: number;
  period_label: string;
  is_current_period: boolean;
  is_untracked: boolean;
  can_go_next: boolean;
  base_budget_vnd: number;
  extra_income_vnd: number;
  total_inflow_vnd: number;
  total_expense_vnd: number;
  net_cashflow_vnd: number;
  remaining_budget_vnd: number;
  projected_saved_vnd: number;
  unallocated_pct: number;
  saved_allocated_vnd: number;
  cumulative_saved_vnd: number;
  transaction_count: number;
  comparison: PeriodComparison;
  categories: CategorySummary[];
  cashflow_series: DailyCashflow[];
  savings_history: SavingsEntry[];
  recent_transactions: Transaction[];
}

export interface CategoriesResponse {
  categories: Category[];
  unallocated_pct: number;
}

export interface SplitsResponse {
  categories: Category[];
  unallocated_pct: number;
}

export interface BudgetResponse {
  budget: BudgetConfig | null;
}
