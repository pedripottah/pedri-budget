import { useEffect, useMemo, useState, type FormEvent } from "react";
import { AnimatePresence, LayoutGroup, motion, useReducedMotion } from "motion/react";
import { CalendarRange, Check, PiggyBank, X } from "lucide-react";
import type { BudgetConfig, Category, PeriodType } from "../types";
import { CategoryIcon } from "../lib/icons";
import { formatPeriodRange, formatVnd, previewParseVnd } from "../lib/vnd";
import { saveBudget, saveSplits, toggleCategory } from "../lib/api";
import {
  EASE_DRAWER,
  EASE_OUT,
  SCRIM_IN,
  SCRIM_OUT,
  SPRING_DRAWER,
  SPRING_SEGMENT,
} from "../lib/motion";

interface BudgetSplitsDrawerProps {
  open: boolean;
  budget: BudgetConfig | null;
  categories: Category[];
  periodOffset: number;
  periodStart?: string;
  periodEnd?: string;
  activeCadence?: PeriodType | null;
  isCurrentPeriod: boolean;
  isUntracked: boolean;
  onClose: () => void;
  onUpdated: (message?: string) => void;
}

export function BudgetSplitsDrawer({
  open,
  budget,
  categories,
  periodOffset,
  periodStart,
  periodEnd,
  activeCadence,
  isCurrentPeriod,
  isUntracked,
  onClose,
  onUpdated,
}: BudgetSplitsDrawerProps) {
  const prefersReduced = useReducedMotion();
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
    if (isUntracked || !budget || budget.base_budget_vnd <= 0) {
      setAmountInput("");
    } else {
      setAmountInput(String(budget.base_budget_vnd));
    }
    setPeriodType(activeCadence ?? budget?.period_type ?? "monthly");
    const nextSplits: Record<string, number> = {};
    for (const c of categories) {
      if (c.is_active) {
        nextSplits[c.slug] = c.allocation_pct;
      }
    }
    setDraftSplits(nextSplits);
  }, [
    open,
    budget,
    categories,
    activeCadence,
    isCurrentPeriod,
    isUntracked,
    periodOffset,
  ]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  const trimmedAmount = amountInput.trim();
  const isClearingInput =
    trimmedAmount === "" ||
    /^0+(?:\.0+)?(?:\s*[kmb])?(?:\s*(?:₫|đ|vnd))?$/i.test(trimmedAmount);
  const previewAmount = isClearingInput ? 0 : previewParseVnd(amountInput);
  const baseForPreview =
    previewAmount !== null
      ? previewAmount
      : isUntracked
        ? 0
        : (budget?.base_budget_vnd ?? 0);
  const scopeRangeLabel =
    periodStart && periodEnd
      ? formatPeriodRange(periodStart, periodEnd)
      : "Current period";
  const scopeText = isCurrentPeriod
    ? `Editing ${scopeRangeLabel} · Current & future default`
    : `Editing ${scopeRangeLabel} · This period only`;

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
    const isClearing =
      trimmed === "" ||
      /^0+(?:\.0+)?(?:\s*[kmb])?(?:\s*(?:₫|đ|vnd))?$/i.test(trimmed);
    const amountToSend: number | string = isClearing ? 0 : trimmed;
    setSavingBudget(true);
    try {
      const res = await saveBudget({
        amount: amountToSend,
        period_type: isCurrentPeriod ? periodType : undefined,
        offset: periodOffset,
      });
      const cleared =
        isClearing || !res.budget || res.budget.base_budget_vnd <= 0;
      if (cleared) {
        setAmountInput("");
      }
      setFeedback({
        kind: "ok",
        text: cleared
          ? isCurrentPeriod
            ? "Budget cleared."
            : `Budget cleared for ${scopeRangeLabel}.`
          : isCurrentPeriod
            ? "Budget saved."
            : `Budget saved for ${scopeRangeLabel}.`,
      });
      onUpdated(cleared ? "Budget cleared" : "Budget updated");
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
      await toggleCategory(cat.id, !cat.is_active, { offset: periodOffset });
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
      await saveSplits(payload, true, { offset: periodOffset });
      setFeedback({
        kind: "ok",
        text: isCurrentPeriod
          ? "Splits saved."
          : `Splits saved for ${scopeRangeLabel}.`,
      });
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
    <AnimatePresence>
      {open && (
        <motion.div
          key="budget-drawer-scrim"
          className="fixed inset-0 z-50 flex justify-end"
          style={{ background: "var(--backdrop-scrim)", backdropFilter: "blur(6px)" }}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: SCRIM_OUT }}
          transition={SCRIM_IN}
          onClick={onClose}
          role="dialog"
          aria-modal="true"
          aria-labelledby="budget-drawer-title"
        >
          <motion.aside
            key="budget-drawer-panel"
            className="glass-elevated flex h-full w-full max-w-lg flex-col border-l"
            style={{ borderColor: "var(--glass-border)" }}
            initial={prefersReduced ? { opacity: 0 } : { x: "100%" }}
            animate={prefersReduced ? { opacity: 1 } : { x: "0%" }}
            exit={
              prefersReduced
                ? { opacity: 0, transition: { duration: 0.16, ease: EASE_OUT } }
                : { x: "100%", transition: { duration: 0.24, ease: EASE_DRAWER } }
            }
            transition={
              prefersReduced
                ? { duration: 0.18, ease: EASE_OUT }
                : SPRING_DRAWER
            }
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
              {/* Scoped Period Indicator */}
              <div
                className="flex items-center gap-2 rounded-2xl px-3.5 py-2.5 text-xs font-semibold"
                style={
                  isCurrentPeriod
                    ? {
                        background: "var(--aqua-soft)",
                        border: "1px solid var(--control-border)",
                        color: "var(--aqua-text)",
                      }
                    : {
                        background: "var(--control-bg)",
                        border: "1px solid var(--control-border)",
                        color: "var(--text-secondary)",
                      }
                }
              >
                <CalendarRange size={14} strokeWidth={2.2} aria-hidden="true" />
                <span className="money">{scopeText}</span>
              </div>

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
                  {previewAmount !== null && previewAmount > 0 && (
                    <span
                      className="money text-xs font-semibold"
                      style={{ color: "var(--aqua-text)" }}
                    >
                      {formatVnd(previewAmount)}
                    </span>
                  )}
                </div>

                <LayoutGroup id="budget-period">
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
                          disabled={!isCurrentPeriod}
                          onClick={() => {
                            if (isCurrentPeriod) setPeriodType(mode);
                          }}
                          className="press-pill relative isolate rounded-full py-2 text-xs font-bold disabled:cursor-not-allowed disabled:opacity-55"
                          style={{
                            color: selected
                              ? "var(--text-primary)"
                              : "var(--text-secondary)",
                            cursor: isCurrentPeriod ? "pointer" : "not-allowed",
                          }}
                        >
                          {selected && (
                            <motion.span
                              layoutId="budget-period-pill"
                              transition={SPRING_SEGMENT}
                              className="segmented-active-pill absolute inset-0 -z-10 rounded-full"
                            />
                          )}
                          {mode === "weekly" ? "Weekly (Mon–Sun)" : "Monthly"}
                        </button>
                      );
                    })}
                  </div>
                </LayoutGroup>
                {!isCurrentPeriod && (
                  <p
                    className="text-[0.72rem] font-medium"
                    style={{ color: "var(--text-muted)" }}
                  >
                    Switch cadence on current period
                  </p>
                )}

                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    inputMode="text"
                    value={amountInput}
                    onChange={(e) => setAmountInput(e.target.value)}
                    placeholder="0 or blank to clear"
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
                        className="press-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold"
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
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
