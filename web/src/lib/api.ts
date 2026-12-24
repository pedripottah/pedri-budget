import type {
  BudgetResponse,
  CategoriesResponse,
  Category,
  DashboardData,
  PeriodType,
  SplitsResponse,
  Transaction,
  TransactionType,
} from "../types";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(path, {
    ...init,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const payload = (await res.json()) as { detail?: unknown };
      if (typeof payload.detail === "string") {
        detail = payload.detail;
      } else if (Array.isArray(payload.detail) && payload.detail.length > 0) {
        const first = payload.detail[0] as { msg?: string };
        if (first?.msg) detail = first.msg;
      }
    } catch {
      // keep fallback message
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export interface PeriodQueryParams {
  offset?: number;
  month?: string;
}

function withPeriodQuery(basePath: string, params?: PeriodQueryParams): string {
  const search = new URLSearchParams();
  if (params?.month) {
    search.set("month", params.month);
  } else if (typeof params?.offset === "number" && params.offset !== 0) {
    search.set("offset", String(params.offset));
  }
  const qs = search.toString();
  return qs ? `${basePath}?${qs}` : basePath;
}

export function fetchDashboard(params?: PeriodQueryParams): Promise<DashboardData> {
  return request<DashboardData>(withPeriodQuery("/api/dashboard", params));
}

export function createTransaction(input: {
  amount: string | number;
  category: string;
  tx_date?: string;
  note?: string;
  tx_type: TransactionType;
}): Promise<Transaction> {
  return request<Transaction>("/api/transactions", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function updateTransaction(
  id: number,
  input: {
    amount?: string | number;
    category?: string;
    tx_date?: string;
    note?: string;
    tx_type?: TransactionType;
  }
): Promise<Transaction> {
  return request<Transaction>(`/api/transactions/${id}`, {
    method: "PUT",
    body: JSON.stringify(input),
  });
}

export function deleteTransaction(id: number): Promise<{ deleted: Transaction }> {
  return request<{ deleted: Transaction }>(`/api/transactions/${id}`, {
    method: "DELETE",
  });
}

export function undoLastTransaction(): Promise<{ undone: Transaction | null }> {
  return request<{ undone: Transaction | null }>("/api/transactions/undo", {
    method: "POST",
  });
}

export function fetchBudget(params?: PeriodQueryParams): Promise<BudgetResponse> {
  return request<BudgetResponse>(withPeriodQuery("/api/budget", params));
}

export function saveBudget(input: {
  amount: string | number | null;
  period_type?: PeriodType;
  offset?: number;
  month?: string;
}): Promise<BudgetResponse> {
  const { offset, month, ...payload } = input;
  return request<BudgetResponse>(
    withPeriodQuery("/api/budget", { offset, month }),
    {
      method: "PUT",
      body: JSON.stringify({ ...payload, offset, month }),
    }
  );
}

export function fetchCategories(
  params?: PeriodQueryParams
): Promise<CategoriesResponse> {
  return request<CategoriesResponse>(withPeriodQuery("/api/categories", params));
}

export function toggleCategory(
  categoryId: number | string,
  isActive: boolean,
  params?: PeriodQueryParams
): Promise<{ category: Category; unallocated_pct: number }> {
  return request<{ category: Category; unallocated_pct: number }>(
    withPeriodQuery(
      `/api/categories/${encodeURIComponent(String(categoryId))}`,
      params
    ),
    {
      method: "PATCH",
      body: JSON.stringify({ is_active: isActive, ...params }),
    }
  );
}

export function saveSplits(
  splits: Record<string, number>,
  replace = true,
  params?: PeriodQueryParams
): Promise<SplitsResponse> {
  return request<SplitsResponse>(withPeriodQuery("/api/splits", params), {
    method: "PUT",
    body: JSON.stringify({ splits, replace, ...params }),
  });
}

export async function downloadExcelExport(): Promise<string> {
  const res = await fetch("/api/export/xlsx");
  if (!res.ok) {
    throw new ApiError(res.status, "Unable to generate Excel export.");
  }
  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] ?? "pedri-export.xlsx";

  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  return filename;
}
