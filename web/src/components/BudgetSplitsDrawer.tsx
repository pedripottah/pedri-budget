import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Check, PiggyBank, X } from "lucide-react";
import type { BudgetConfig, Category, PeriodType } from "../types";
import { CategoryIcon } from "../lib/icons";
import { formatVnd, previewParseVnd } from "../lib/vnd";
import { saveBudget, saveSplits, toggleCategory } from "../lib/api";

interface BudgetSplitsDrawerProps {
  open: boolean;
  budget: BudgetConfig | null;
  categories: Category[];
  onClose: () => void;
  onUpdated: (message?: string) => void;
}

export function BudgetSplitsDrawer({
  open,
  budget,
  categories,
  onClose,
  onUpdated,
}: BudgetSplitsDrawerProps) {
  const [amountInput, setAmountInput] = useState("");
  const [periodType, setPeriodType] = useState<PeriodType>("monthly");
  const [draftSplits, setDraftSplits] = useState<Record<string, number>>({});
  const [savingBudget, setSavingBudget] = useState(false);
  const [savingSplits, setSavingSplits] = useState(false);
  const [togglingSlug, setTogglingSlug] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{
    kind: "ok" | "error";
    text: string;
  } | null>(null);

  const activeCategories = useMemo(
    () => categories.filter((c) => c.is_active),
    [categories]
  );

  useEffect(() => {
    if (!open) return;
    setFeedback(null);
    setAmountInput(budget ? String(budget.base_budget_vnd) : "");
    setPeriodType(budget?.period_type ?? "monthly");
    const nextSplits: Record<string, number> = {};
    for (const c of categories) {
      if (c.is_active) {
        nextSplits[c.slug] = c.allocation_pct;
      }
    }
    setDraftSplits(nextSplits);
  }, [open, budget, categories]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  const previewAmount = previewParseVnd(amountInput);
  const baseForPreview = previewAmount ?? budget?.base_budget_vnd ?? 0;

  const totalAssigned = activeCategories.reduce(
    (sum, cat) => sum + (draftSplits[cat.slug] ?? 0),
    0
  );
  const savedPct = 100 - totalAssigned;
  const overAllocated = savedPct < 0;

  async function handleSaveBudget(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    const trimmed = amountInput.trim();
    if (!trimmed) {
      setFeedback({ kind: "error", text: "Enter a budget amount (e.g. 5m)." });
      return;
    }
    setSavingBudget(true);
    try {
      await saveBudget({ amount: trimmed, period_type: periodType });
      setFeedback({ kind: "ok", text: "Budget saved." });
      onUpdated("Budget updated");
    } catch (err) {
      setFeedback({
        kind: "error",
        text: err instanceof Error ? err.message : "Could not save budget.",
      });
    } finally {
      setSavingBudget(false);
    }
  }

  async function handleToggle(cat: Category) {
    setFeedback(null);
    setTogglingSlug(cat.slug);
    try {
      await toggleCategory(cat.id, !cat.is_active);
      onUpdated();
    } catch (err) {
      setFeedback({
        kind: "error",
        text: err instanceof Error ? err.message : "Could not toggle category.",
      });
    } finally {
      setTogglingSlug(null);
    }
  }

  function updatePct(slug: string, raw: string) {
    const num = Math.max(0, Math.min(100, Math.trunc(Number(raw) || 0)));
    setDraftSplits((prev) => ({ ...prev, [slug]: num }));
  }

  async function handleSaveSplits() {
    setFeedback(null);
    if (overAllocated) {
      setFeedback({
        kind: "error",
        text: `Total split is ${totalAssigned}%. Reduce by ${Math.abs(savedPct)}%.`,
      });
      return;
    }
    setSavingSplits(true);
    try {
      const payload: Record<string, number> = {};
      for (const cat of activeCategories) {
        payload[cat.slug] = draftSplits[cat.slug] ?? 0;
      }
      await saveSplits(payload, true);
      setFeedback({ kind: "ok", text: "Splits saved." });
      onUpdated("Splits updated");
    } catch (err) {
      setFeedback({
        kind: "error",
        text: err instanceof Error ? err.message : "Could not save splits.",
      });
    } finally {
      setSavingSplits(false);
    }
  }

  return (
    <div
      className="animate-scrim fixed inset-0 z-50 flex justify-end"
      style={{ background: "var(--backdrop-scrim)", backdropFilter: "blur(6px)" }}
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-labelledby="budget-drawer-title"
    >
      <aside
        className="glass-elevated animate-drawer flex h-full w-full max-w-lg flex-col border-l"
        style={{ borderColor: "var(--glass-border)" }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div
          className="flex items-center justify-between border-b px-5 py-4 sm:px-6"
          style={{ borderColor: "var(--divider)" }}
        >
          <h2
            id="budget-drawer-title"
            className="text-lg font-bold tracking-[-0.02em]"
          >
            Budget & Splits
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="aero-btn-ghost h-8 w-8 p-0"
            aria-label="Close drawer"
          >
            <X size={16} strokeWidth={2.2} aria-hidden="true" />
          </button>
        </div>

        {/* Scrollable body */}
        <div className="glass-scroll flex-1 space-y-6 overflow-y-auto px-5 py-5 sm:px-6">
          {feedback && (
            <div
              className="rounded-xl px-3.5 py-2 text-xs font-semibold"
              style={{
                background:
                  feedback.kind === "ok"
                    ? "var(--emerald-soft)"
                    : "var(--coral-soft)",
                border: `1px solid ${
                  feedback.kind === "ok"
                    ? "var(--emerald-border)"
                    : "var(--coral-border)"
                }`,
                color:
                  feedback.kind === "ok" ? "var(--emerald)" : "var(--coral)",
              }}
              role={feedback.kind === "error" ? "alert" : "status"}
            >
              {feedback.text}
            </div>
          )}

          {/* Base Budget */}
          <form onSubmit={handleSaveBudget} className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold">Base budget</h3>
              {previewAmount && (
                <span
                  className="money text-xs font-semibold"
                  style={{ color: "var(--aqua-text)" }}
                >
                  {formatVnd(previewAmount)}
                </span>
              )}
            </div>

            <div
              className="grid grid-cols-2 gap-1 rounded-full p-1"
              style={{
                background: "var(--track-bg)",
                boxShadow: "var(--track-shadow)",
              }}
            >
              {(["weekly", "monthly"] as const).map((mode) => {
                const selected = periodType === mode;
                return (
                  <button
                    key={mode}
                    type="button"
                    onClick={() => setPeriodType(mode)}
                    className="rounded-full py-2 text-xs font-bold transition-all duration-150"
                    style={{
                      background: selected
                        ? "var(--control-active-bg)"
                        : "transparent",
                      color: selected
                        ? "var(--text-primary)"
                        : "var(--text-secondary)",
                      boxShadow: selected
                        ? "0 2px 6px rgba(12,74,110,0.14)"
                        : "none",
                      cursor: "pointer",
                    }}
                  >
                    {mode === "weekly" ? "Weekly (Mon–Sun)" : "Monthly"}
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2">
              <input
                type="text"
                inputMode="text"
                value={amountInput}
                onChange={(e) => setAmountInput(e.target.value)}
                placeholder="5m"
                aria-label="Base budget amount in VND"
                className="aero-input money flex-1 px-4 py-2.5 text-base font-bold"
              />
              <button
                type="submit"
                disabled={savingBudget}
                className="aero-btn-primary px-5 py-2.5 text-sm"
              >
                {savingBudget ? "Saving…" : "Save budget"}
              </button>
            </div>
          </form>

          {/* Active Category Splits */}
          <div
            className="space-y-3 border-t pt-5"
            style={{ borderColor: "var(--divider)" }}
          >
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-bold">Percentage splits</h3>
              <span
                className="money inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-bold"
                style={{
                  background: overAllocated
                    ? "var(--coral-soft)"
                    : "var(--emerald-soft)",
                  border: `1px solid ${
                    overAllocated ? "var(--coral-border)" : "var(--emerald-border)"
                  }`,
                  color: overAllocated ? "var(--coral)" : "var(--emerald)",
                }}
              >
                <PiggyBank size={13} aria-hidden="true" />
                <span>
                  {overAllocated
                    ? `Over by ${Math.abs(savedPct)}%`
                    : `Saved ${savedPct}%`}
                </span>
              </span>
            </div>

            <div className="space-y-3">
              {activeCategories.map((cat) => {
                const pct = draftSplits[cat.slug] ?? 0;
                const allocatedVnd = Math.floor((baseForPreview * pct) / 100);
                return (
                  <div
                    key={cat.id}
                    className="rounded-2xl p-3"
                    style={{
                      background: "var(--control-bg)",
                      border: "1px solid var(--control-border)",
                    }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <span
                          className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full"
                          style={{
                            background: "var(--aqua-soft)",
                            color: "var(--aqua-text)",
                          }}
                        >
                          <CategoryIcon icon={cat.icon} slug={cat.slug} size={13} />
                        </span>
                        <span className="truncate text-xs font-bold">
                          {cat.name}
                        </span>
                      </div>

                      <div className="flex shrink-0 items-center gap-2">
                        {baseForPreview > 0 && (
                          <span
                            className="money text-xs font-medium"
                            style={{ color: "var(--text-muted)" }}
                          >
                            {formatVnd(allocatedVnd)}
                          </span>
                        )}
                        <div className="flex items-center gap-1">
                          <input
                            type="number"
                            min={0}
                            max={100}
                            step={1}
                            value={pct}
                            onChange={(e) => updatePct(cat.slug, e.target.value)}
                            aria-label={`${cat.name} percentage`}
                            className="aero-input money w-14 px-2 py-1 text-right text-xs font-bold"
                          />
                          <span
                            className="text-xs font-semibold"
                            style={{ color: "var(--text-muted)" }}
                          >
                            %
                          </span>
                        </div>
                      </div>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      step={1}
                      value={pct}
                      onChange={(e) => updatePct(cat.slug, e.target.value)}
                      aria-label={`${cat.name} split slider`}
                      className="aero-slider mt-2.5 w-full"
                    />
                  </div>
                );
              })}

              {/* Saved Remainder Preview */}
              <div
                className="flex items-center justify-between rounded-2xl px-3.5 py-2.5 text-xs font-bold"
                style={{
                  background: overAllocated
                    ? "var(--coral-soft)"
                    : "var(--emerald-soft)",
                  border: `1px solid ${
                    overAllocated ? "var(--coral-border)" : "var(--emerald-border)"
                  }`,
                  color: overAllocated ? "var(--coral)" : "var(--emerald)",
                }}
              >
                <span className="inline-flex items-center gap-1.5">
                  <PiggyBank size={14} aria-hidden="true" />
                  Saved (unallocated)
                </span>
                <span className="money">
                  {overAllocated
                    ? `${savedPct}%`
                    : `${savedPct}% · ${formatVnd(
                        Math.max(
                          0,
                          baseForPreview -
                            activeCategories.reduce(
                              (sum, c) =>
                                sum +
                                Math.floor(
                                  (baseForPreview * (draftSplits[c.slug] ?? 0)) / 100
                                ),
                              0
                            )
                        )
                      )}`}
                </span>
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="button"
                onClick={handleSaveSplits}
                disabled={savingSplits || overAllocated}
                className="aero-btn-primary px-5 py-2 text-sm"
              >
                {savingSplits ? "Saving…" : "Save splits"}
              </button>
            </div>
          </div>

          {/* All 19 Preset Categories Toggle Grid */}
          <div
            className="space-y-3 border-t pt-5"
            style={{ borderColor: "var(--divider)" }}
          >
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold">Active categories</h3>
              <span
                className="money text-xs font-medium"
                style={{ color: "var(--text-muted)" }}
              >
                {activeCategories.length} / {categories.length}
              </span>
            </div>

            <div className="flex flex-wrap gap-2">
              {categories.map((cat) => {
                const isBusy = togglingSlug === cat.slug;
                return (
                  <button
                    key={cat.id}
                    type="button"
                    disabled={isBusy}
                    onClick={() => handleToggle(cat)}
                    aria-pressed={cat.is_active}
                    className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold transition-all duration-150"
                    style={{
                      background: cat.is_active
                        ? "var(--aqua-soft)"
                        : "var(--control-bg)",
                      border: `1px solid ${
                        cat.is_active
                          ? "rgba(14, 165, 233, 0.45)"
                          : "var(--control-border)"
                      }`,
                      color: cat.is_active
                        ? "var(--aqua-text)"
                        : "var(--text-muted)",
                      opacity: isBusy ? 0.55 : 1,
                      cursor: "pointer",
                    }}
                  >
                    <CategoryIcon icon={cat.icon} slug={cat.slug} size={13} />
                    <span>{cat.name}</span>
                    {cat.is_active && (
                      <Check size={12} strokeWidth={2.8} aria-hidden="true" />
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </aside>
    </div>
  );
}
