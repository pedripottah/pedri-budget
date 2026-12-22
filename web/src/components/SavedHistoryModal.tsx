import { useEffect } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { PiggyBank, X } from "lucide-react";
import type { SavingsEntry } from "../types";
import { formatPeriodRange, formatVnd } from "../lib/vnd";
import { MODAL_IN, MODAL_OUT, SCRIM_IN, SCRIM_OUT } from "../lib/motion";
import { AnimatedVnd } from "./AnimatedVnd";

interface SavedHistoryModalProps {
  open: boolean;
  cumulativeSaved: number;
  projectedSaved: number;
  entries: SavingsEntry[];
  onClose: () => void;
}

export function SavedHistoryModal({
  open,
  cumulativeSaved,
  projectedSaved,
  entries,
  onClose,
}: SavedHistoryModalProps) {
  const prefersReduced = useReducedMotion();

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          key="saved-history-scrim"
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: "var(--backdrop-scrim)", backdropFilter: "blur(6px)" }}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: SCRIM_OUT }}
          transition={SCRIM_IN}
          onClick={onClose}
          role="dialog"
          aria-modal="true"
          aria-labelledby="saved-history-title"
        >
          <motion.div
            key="saved-history-card"
            className="glass-elevated w-full max-w-2xl rounded-[28px] p-5 sm:p-6"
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
              <div className="flex items-center gap-2.5">
                <span
                  className="inline-flex h-8 w-8 items-center justify-center rounded-full"
                  style={{ background: "var(--emerald-fill)", color: "#ffffff" }}
                >
                  <PiggyBank size={16} strokeWidth={2.2} aria-hidden="true" />
                </span>
                <h2 id="saved-history-title" className="text-lg font-bold tracking-[-0.02em]">
                  Saved History
                </h2>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="aero-btn-ghost h-8 w-8 p-0"
                aria-label="Close Saved history"
              >
                <X size={16} strokeWidth={2.2} aria-hidden="true" />
              </button>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div
                className="rounded-2xl p-4"
                style={{
                  background: "var(--emerald-soft)",
                  border: "1px solid var(--emerald-border)",
                }}
              >
                <div className="text-xs font-semibold" style={{ color: "var(--emerald)" }}>
                  Cumulative saved
                </div>
                <div
                  className="mt-1 text-2xl font-extrabold tracking-[-0.02em]"
                  style={{ color: "var(--emerald)" }}
                >
                  <AnimatedVnd value={cumulativeSaved} />
                </div>
              </div>
              <div
                className="rounded-2xl p-4"
                style={{
                  background: "var(--control-bg)",
                  border: "1px solid var(--control-border)",
                }}
              >
                <div className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                  Current period projected
                </div>
                <div
                  className="mt-1 text-2xl font-extrabold tracking-[-0.02em]"
                  style={{ color: "var(--text-primary)" }}
                >
                  <AnimatedVnd value={projectedSaved} />
                </div>
              </div>
            </div>

            {entries.length === 0 ? (
              <div className="py-10 text-center text-sm" style={{ color: "var(--text-secondary)" }}>
                Completed periods sweep into Saved automatically.
              </div>
            ) : (
              <div className="glass-scroll mt-4 max-h-[300px] overflow-x-auto overflow-y-auto">
                <table className="w-full min-w-[480px] text-left text-xs">
                  <thead>
                    <tr
                      className="border-b"
                      style={{
                        borderColor: "var(--divider)",
                        color: "var(--text-muted)",
                      }}
                    >
                      <th className="py-2 pr-3 font-semibold">Period</th>
                      <th className="px-3 py-2 text-right font-semibold">Budget</th>
                      <th className="px-3 py-2 text-right font-semibold">Income</th>
                      <th className="px-3 py-2 text-right font-semibold">Expenses</th>
                      <th className="py-2 pl-3 text-right font-semibold">Saved</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y" style={{ borderColor: "var(--divider)" }}>
                    {[...entries].reverse().map((entry) => (
                      <tr key={entry.id}>
                        <td className="py-2.5 pr-3 font-medium">
                          <div>{formatPeriodRange(entry.period_start, entry.period_end)}</div>
                          <div style={{ color: "var(--text-muted)" }}>
                            {entry.period_type === "weekly" ? "Weekly" : "Monthly"}
                          </div>
                        </td>
                        <td className="money px-3 py-2.5 text-right">
                          {formatVnd(entry.budget_vnd)}
                        </td>
                        <td
                          className="money px-3 py-2.5 text-right font-medium"
                          style={{ color: "var(--emerald)" }}
                        >
                          +{formatVnd(entry.extra_income_vnd)}
                        </td>
                        <td
                          className="money px-3 py-2.5 text-right font-medium"
                          style={{ color: "var(--coral)" }}
                        >
                          -{formatVnd(entry.expense_vnd)}
                        </td>
                        <td
                          className="money py-2.5 pl-3 text-right font-bold"
                          style={{ color: "var(--emerald)" }}
                        >
                          {formatVnd(entry.saved_vnd)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
