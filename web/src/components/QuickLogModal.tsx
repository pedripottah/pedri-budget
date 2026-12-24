import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { AnimatePresence, LayoutGroup, motion, useReducedMotion } from "motion/react";
import { ChevronDown, ChevronUp, X } from "lucide-react";
import type { Category, Transaction, TransactionType } from "../types";
import { CategoryIcon } from "../lib/icons";
import { formatVnd, previewParseVnd, todayIso } from "../lib/vnd";
import { createTransaction, updateTransaction } from "../lib/api";
import {
  MODAL_IN,
  MODAL_OUT,
  SCRIM_IN,
  SCRIM_OUT,
  SPRING_SEGMENT,
} from "../lib/motion";

interface QuickLogModalProps {
  open: boolean;
  categories: Category[];
  editing: Transaction | null;
  defaultDate?: string;
  onClose: () => void;
  onSaved: (tx: Transaction, mode: "create" | "edit") => void;
}

export function QuickLogModal({
  open,
  categories,
  editing,
  defaultDate,
  onClose,
  onSaved,
}: QuickLogModalProps) {
  const prefersReduced = useReducedMotion();
  const amountRef = useRef<HTMLInputElement>(null);

  const [txType, setTxType] = useState<TransactionType>("expense");
  const [amountInput, setAmountInput] = useState("");
  const [selectedSlug, setSelectedSlug] = useState("");
  const [txDate, setTxDate] = useState(todayIso());
  const [note, setNote] = useState("");
  const [showAllCats, setShowAllCats] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const activeCategories = useMemo(
    () => categories.filter((c) => c.is_active),
    [categories]
  );

  const visibleCategories = useMemo(() => {
    if (showAllCats) return categories;
    if (editing && !activeCategories.some((c) => c.slug === editing.category_slug)) {
      const match = categories.find((c) => c.slug === editing.category_slug);
      return match ? [match, ...activeCategories] : activeCategories;
    }
    return activeCategories.length > 0 ? activeCategories : categories;
  }, [activeCategories, categories, editing, showAllCats]);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setShowAllCats(false);
    if (editing) {
      setTxType(editing.tx_type);
      setAmountInput(String(editing.amount_vnd));
      setSelectedSlug(editing.category_slug);
      setTxDate(editing.tx_date);
      setNote(editing.note);
    } else {
      setTxType("expense");
      setAmountInput("");
      const firstActive = activeCategories[0] ?? categories[0];
      setSelectedSlug(firstActive?.slug ?? "food-drink");
      setTxDate(defaultDate ?? todayIso());
      setNote("");
    }
    const timer = window.setTimeout(() => {
      amountRef.current?.focus();
      amountRef.current?.select();
    }, 30);
    return () => window.clearTimeout(timer);
  }, [open, editing, defaultDate, activeCategories, categories]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  const parsedPreview = previewParseVnd(amountInput);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const trimmed = amountInput.trim();
    if (!trimmed) {
      setError("Enter an amount (e.g. 45k or 1.5m).");
      amountRef.current?.focus();
      return;
    }
    if (!selectedSlug) {
      setError("Choose a category.");
      return;
    }
    setSubmitting(true);
    try {
      if (editing) {
        const updated = await updateTransaction(editing.id, {
          amount: trimmed,
          category: selectedSlug,
          tx_date: txDate || defaultDate || todayIso(),
          note: note.trim(),
          tx_type: txType,
        });
        onSaved(updated, "edit");
      } else {
        const created = await createTransaction({
          amount: trimmed,
          category: selectedSlug,
          tx_date: txDate || defaultDate || todayIso(),
          note: note.trim(),
          tx_type: txType,
        });
        onSaved(created, "create");
      }
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save transaction.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          key="quick-log-scrim"
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: "var(--backdrop-scrim)", backdropFilter: "blur(6px)" }}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: SCRIM_OUT }}
          transition={SCRIM_IN}
          onClick={onClose}
          role="dialog"
          aria-modal="true"
          aria-labelledby="quick-log-title"
        >
          <motion.div
            key="quick-log-card"
            className="glass-elevated w-full max-w-md rounded-[28px] p-5 sm:p-6"
            initial={
              prefersReduced
                ? { opacity: 0 }
                : { opacity: 0, scale: 0.97, filter: "blur(4px)" }
            }
            animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
            exit={
              prefersReduced
                ? { opacity: 0, transition: MODAL_OUT }
                : { opacity: 0, scale: 0.97, filter: "blur(4px)", transition: MODAL_OUT }
            }
            transition={MODAL_IN}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-2">
              <h2 id="quick-log-title" className="text-lg font-bold tracking-[-0.02em]">
                {editing ? "Edit entry" : "Quick log"}
              </h2>
              <button
                type="button"
                onClick={onClose}
                className="aero-btn-ghost h-8 w-8 p-0"
                aria-label="Close"
              >
                <X size={16} strokeWidth={2.2} aria-hidden="true" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="mt-4 space-y-4">
              {/* Expense | Income segmented toggle */}
              <LayoutGroup id="quicklog-type">
                <div
                  className="grid grid-cols-2 gap-1 rounded-full p-1"
                  style={{
                    background: "var(--track-bg)",
                    boxShadow: "var(--track-shadow)",
                  }}
                  role="radiogroup"
                  aria-label="Transaction type"
                >
                  {(["expense", "income"] as const).map((kind) => {
                    const selected = txType === kind;
                    const isExpense = kind === "expense";
                    return (
                      <button
                        key={kind}
                        type="button"
                        role="radio"
                        aria-checked={selected}
                        onClick={() => setTxType(kind)}
                        className="press-pill relative isolate rounded-full py-2 text-xs font-bold"
                        style={{
                          color: selected ? "#ffffff" : "var(--text-secondary)",
                          cursor: "pointer",
                        }}
                      >
                        {selected && (
                          <motion.span
                            layoutId="quicklog-type-pill"
                            transition={SPRING_SEGMENT}
                            className="absolute inset-0 -z-10 rounded-full"
                            style={{
                              background: isExpense
                                ? "linear-gradient(180deg, #fb7185 0%, #e11d48 100%)"
                                : "linear-gradient(180deg, #34d399 0%, #059669 100%)",
                              boxShadow: isExpense
                                ? "inset 0 1px 1px rgba(255,255,255,0.45), 0 4px 10px -2px rgba(225,29,72,0.4)"
                                : "inset 0 1px 1px rgba(255,255,255,0.45), 0 4px 10px -2px rgba(5,150,105,0.4)",
                            }}
                          />
                        )}
                        {isExpense ? "Expense" : "Income"}
                      </button>
                    );
                  })}
                </div>
              </LayoutGroup>

              {/* Step 1: Amount */}
              <div>
                <div className="flex items-center justify-between text-xs font-medium">
                  <label htmlFor="tx-amount" style={{ color: "var(--text-secondary)" }}>
                    Amount (VND)
                  </label>
                  <span
                    className="money font-semibold"
                    style={{
                      color: parsedPreview
                        ? txType === "income"
                          ? "var(--emerald)"
                          : "var(--coral)"
                        : "var(--text-muted)",
                    }}
                  >
                    {parsedPreview ? formatVnd(parsedPreview) : "45k · 1.5m · 250000"}
                  </span>
                </div>
                <input
                  ref={amountRef}
                  id="tx-amount"
                  type="text"
                  inputMode="text"
                  autoComplete="off"
                  value={amountInput}
                  onChange={(e) => setAmountInput(e.target.value)}
                  placeholder="45k"
                  className="aero-input money mt-1.5 w-full px-4 py-3 text-xl font-bold tracking-[-0.02em]"
                />
              </div>

              {/* Step 2: Category Pills */}
              <div>
                <div className="flex items-center justify-between text-xs font-medium">
                  <span style={{ color: "var(--text-secondary)" }}>Category</span>
                  {categories.length > activeCategories.length && (
                    <button
                      type="button"
                      onClick={() => setShowAllCats((prev) => !prev)}
                      className="press-pill inline-flex items-center gap-1 text-xs font-semibold"
                      style={{ color: "var(--aqua-text)", cursor: "pointer" }}
                    >
                      <span>{showAllCats ? "Active only" : "All 19"}</span>
                      {showAllCats ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                    </button>
                  )}
                </div>
                <div className="glass-scroll mt-2 flex max-h-[144px] flex-wrap gap-2 overflow-y-auto pr-1">
                  {visibleCategories.map((cat) => {
                    const selected = cat.slug === selectedSlug;
                    return (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => setSelectedSlug(cat.slug)}
                        className="press-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold"
                        style={{
                          background: selected
                            ? txType === "income"
                              ? "var(--emerald-soft)"
                              : "var(--aqua-soft)"
                            : "var(--control-bg)",
                          border: `1px solid ${
                            selected
                              ? txType === "income"
                                ? "var(--emerald-border)"
                                : "rgba(14, 165, 233, 0.5)"
                              : "var(--control-border)"
                          }`,
                          color: selected
                            ? txType === "income"
                              ? "var(--emerald)"
                              : "var(--aqua-text)"
                            : "var(--text-primary)",
                          cursor: "pointer",
                        }}
                      >
                        <CategoryIcon icon={cat.icon} slug={cat.slug} size={13} />
                        <span>{cat.name}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Optional Date & Note */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
                <div className="sm:col-span-2">
                  <label
                    htmlFor="tx-date"
                    className="block text-xs font-medium"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    Date
                  </label>
                  <input
                    id="tx-date"
                    type="date"
                    value={txDate}
                    onChange={(e) => setTxDate(e.target.value)}
                    className="aero-input money mt-1.5 w-full px-3 py-2 text-xs font-medium"
                  />
                </div>
                <div className="sm:col-span-3">
                  <label
                    htmlFor="tx-note"
                    className="block text-xs font-medium"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    Note (optional)
                  </label>
                  <input
                    id="tx-note"
                    type="text"
                    maxLength={120}
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Banh mi, coffee…"
                    className="aero-input mt-1.5 w-full px-3 py-2 text-xs"
                  />
                </div>
              </div>

              {error && (
                <div
                  className="rounded-xl px-3.5 py-2 text-xs font-semibold"
                  style={{
                    background: "var(--coral-soft)",
                    border: "1px solid var(--coral-border)",
                    color: "var(--coral)",
                  }}
                  role="alert"
                >
                  {error}
                </div>
              )}

              {/* Step 3: Save */}
              <div className="flex items-center justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={onClose}
                  className="aero-btn-ghost px-4 py-2.5 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="aero-btn-primary px-6 py-2.5 text-sm"
                >
                  {submitting ? "Saving…" : editing ? "Save changes" : "Save"}
                </button>
              </div>
            </form>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
