import { useCallback, useEffect, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";
import { flushSync } from "react-dom";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import type {
  BudgetConfig,
  Category,
  DashboardData,
  ThemeMode,
  Transaction,
} from "./types";
import { EASE_OUT } from "./lib/motion";
import {
  deleteTransaction,
  downloadExcelExport,
  fetchBudget,
  fetchCategories,
  fetchDashboard,
  undoLastTransaction,
} from "./lib/api";
import { formatSignedVnd, formatVnd } from "./lib/vnd";
import { TopDock } from "./components/TopDock";
import { IncomeExpenseChart } from "./components/IncomeExpenseChart";
import { CashflowChart } from "./components/CashflowChart";
import { CategoryBudgets } from "./components/CategoryBudgets";
import { RecentTransactions } from "./components/RecentTransactions";
import { QuickLogModal } from "./components/QuickLogModal";
import { BudgetSplitsDrawer } from "./components/BudgetSplitsDrawer";
import { SavedHistoryModal } from "./components/SavedHistoryModal";
import { UndoToast } from "./components/UndoToast";

interface ToastState {
  message: string;
  canUndo: boolean;
}

const THEME_CYCLE: Record<ThemeMode, ThemeMode> = {
  light: "dark",
  dark: "ucl",
  ucl: "light",
};

function getInitialTheme(): ThemeMode {
  const attr = document.documentElement.dataset.theme;
  if (attr === "light" || attr === "dark" || attr === "ucl") return attr;
  try {
    const saved = localStorage.getItem("pedri-theme");
    if (saved === "light" || saved === "dark" || saved === "ucl") return saved;
  } catch {
    // ignore storage errors
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

export default function App() {
  const prefersReducedMotion = useReducedMotion();
  const [theme, setTheme] = useState<ThemeMode>(getInitialTheme);
  const [periodOffset, setPeriodOffset] = useState(0);
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [budget, setBudget] = useState<BudgetConfig | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [logOpen, setLogOpen] = useState(false);
  const [editingTx, setEditingTx] = useState<Transaction | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [savedOpen, setSavedOpen] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [busyTxId, setBusyTxId] = useState<number | null>(null);
  const [toast, setToast] = useState<ToastState | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const reqSeqRef = useRef(0);

  const showToast = useCallback((message: string, canUndo = false) => {
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
    }
    setToast({ message, canUndo });
    toastTimerRef.current = window.setTimeout(() => {
      setToast(null);
      toastTimerRef.current = null;
    }, 4500);
  }, []);

  const refreshAll = useCallback(async (offsetOverride?: number) => {
    const targetOffset = Math.min(0, offsetOverride ?? periodOffset);
    const seq = ++reqSeqRef.current;
    try {
      const [dashData, budgetRes, catsRes] = await Promise.all([
        fetchDashboard({ offset: targetOffset }),
        fetchBudget({ offset: targetOffset }),
        fetchCategories({ offset: targetOffset }),
      ]);
      if (seq !== reqSeqRef.current) return;
      setDashboard(dashData);
      setBudget(budgetRes.budget);
      setCategories(catsRes.categories);
      setLoadError(null);
    } catch (err) {
      if (seq !== reqSeqRef.current) return;
      setLoadError(
        err instanceof Error ? err.message : "Could not reach local pedri server."
      );
    } finally {
      if (seq === reqSeqRef.current) {
        setLoading(false);
      }
    }
  }, [periodOffset]);

  useEffect(() => {
    void refreshAll(periodOffset);
  }, [periodOffset, refreshAll]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("pedri-theme", theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const handlePrevPeriod = useCallback(() => {
    setPeriodOffset((prev) => prev - 1);
  }, []);

  const handleNextPeriod = useCallback(() => {
    setPeriodOffset((prev) => (prev < 0 ? Math.min(0, prev + 1) : 0));
  }, []);

  const handleJumpCurrent = useCallback(() => {
    setPeriodOffset(0);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isTyping =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable ||
          Boolean(
            target.closest?.("input, textarea, select, [contenteditable='true']")
          ));
      if (isTyping || e.metaKey || e.ctrlKey || e.altKey) return;
      if (logOpen || drawerOpen || savedOpen) return;

      if (e.key === "a" || e.key === "n") {
        e.preventDefault();
        setEditingTx(null);
        setLogOpen(true);
      } else if (e.key === "b") {
        e.preventDefault();
        setDrawerOpen(true);
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        setPeriodOffset((prev) => prev - 1);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        setPeriodOffset((prev) => (prev < 0 ? Math.min(0, prev + 1) : 0));
      } else if (e.key === "0") {
        e.preventDefault();
        setPeriodOffset(0);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [logOpen, drawerOpen, savedOpen]);

  const handleToggleTheme = (event?: ReactMouseEvent<HTMLButtonElement>) => {
    const next = THEME_CYCLE[theme];
    const reduced =
      Boolean(prefersReducedMotion) ||
      Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
    if (reduced || typeof document.startViewTransition !== "function") {
      setTheme(next);
      return;
    }

    let x = window.innerWidth / 2;
    let y = window.innerHeight / 2;
    if (event) {
      if (event.clientX !== 0 || event.clientY !== 0) {
        x = event.clientX;
        y = event.clientY;
      } else {
        const rect = event.currentTarget.getBoundingClientRect();
        x = rect.left + rect.width / 2;
        y = rect.top + rect.height / 2;
      }
    }

    const endRadius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y)
    );

    const root = document.documentElement;
    root.classList.add("theme-transitioning");

    const vt = document.startViewTransition(() => {
      flushSync(() => {
        root.dataset.theme = next;
        setTheme(next);
      });
    });

    vt.ready
      .then(() => {
        root.animate(
          {
            clipPath: [
              `circle(0px at ${x}px ${y}px)`,
              `circle(${endRadius}px at ${x}px ${y}px)`,
            ],
          },
          {
            duration: 520,
            easing: "cubic-bezier(0.22, 1, 0.36, 1)",
            pseudoElement: "::view-transition-new(root)",
          }
        );
      })
      .catch(() => {
        // Ignore aborted transitions during rapid consecutive clicks
      });

    vt.finished
      .finally(() => {
        root.classList.remove("theme-transitioning");
      })
      .catch(() => {
        // Ignore aborted transition rejection
      });
  };

  const handleOpenCreate = () => {
    setEditingTx(null);
    setLogOpen(true);
  };

  const handleOpenEdit = (tx: Transaction) => {
    setEditingTx(tx);
    setLogOpen(true);
  };

  const handleTxSaved = (tx: Transaction, mode: "create" | "edit") => {
    void refreshAll();
    const label = mode === "create" ? "Logged" : "Updated";
    showToast(
      `${label} ${formatSignedVnd(tx.amount_vnd, tx.tx_type)} · ${tx.category_name}`,
      mode === "create"
    );
  };

  const handleDeleteTx = async (tx: Transaction) => {
    setBusyTxId(tx.id);
    try {
      await deleteTransaction(tx.id);
      await refreshAll();
      showToast(`Deleted ${formatVnd(tx.amount_vnd)} · ${tx.category_name}`, false);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Delete failed.", false);
    } finally {
      setBusyTxId(null);
    }
  };

  const handleUndo = async () => {
    try {
      const res = await undoLastTransaction();
      if (!res.undone) {
        showToast("Nothing to undo.", false);
        return;
      }
      await refreshAll();
      showToast(
        `Undone ${formatVnd(res.undone.amount_vnd)} · ${res.undone.category_name}`,
        false
      );
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Undo failed.", false);
    }
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      const filename = await downloadExcelExport();
      showToast(`Exported ${filename}`, false);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Export failed.", false);
    } finally {
      setExporting(false);
    }
  };

  const defaultLogDate =
    dashboard && !dashboard.is_current_period ? dashboard.period_end : undefined;

  return (
    <div className="aero-backdrop">
      <div className="aero-orb aero-orb-1" aria-hidden="true" />
      <div className="aero-orb aero-orb-2" aria-hidden="true" />
      <div className="aero-orb aero-orb-3" aria-hidden="true" />
      <div className="ucl-floodlights" aria-hidden="true" />

      <div className="relative z-10 mx-auto flex min-h-screen max-w-[1220px] flex-col gap-5 px-4 py-4 sm:px-6 sm:py-6">
        {/* Zone 1: Floating Glass Top Dock */}
        <motion.div
          initial={prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{
            duration: prefersReducedMotion ? 0.16 : 0.26,
            delay: 0,
            ease: EASE_OUT,
          }}
        >
          <TopDock
            data={dashboard}
            theme={theme}
            exporting={exporting}
            onPrevPeriod={handlePrevPeriod}
            onNextPeriod={handleNextPeriod}
            onJumpCurrent={handleJumpCurrent}
            onToggleTheme={handleToggleTheme}
            onOpenLog={handleOpenCreate}
            onOpenBudget={() => setDrawerOpen(true)}
            onOpenSaved={() => setSavedOpen(true)}
            onExport={handleExport}
          />
        </motion.div>

        {loading && !dashboard ? (
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <div className="glass-panel h-[320px] animate-pulse" />
            <div className="glass-panel h-[320px] animate-pulse" />
          </div>
        ) : loadError && !dashboard ? (
          <div className="glass-panel flex flex-col items-center gap-3 p-10 text-center">
            <p className="text-sm font-semibold" style={{ color: "var(--coral)" }}>
              {loadError}
            </p>
            <button
              type="button"
              onClick={() => void refreshAll()}
              className="aero-btn-primary px-5 py-2 text-sm"
            >
              Retry
            </button>
          </div>
        ) : (
          dashboard && (
            <main className="flex flex-1 flex-col gap-5">
              {/* Zone 2: Primary Visual Stage (Emerald vs Coral) */}
              <motion.div
                className="grid grid-cols-1 gap-5 lg:grid-cols-12"
                initial={
                  prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: 8 }
                }
                animate={{ opacity: 1, y: 0 }}
                transition={{
                  duration: prefersReducedMotion ? 0.16 : 0.26,
                  delay: prefersReducedMotion ? 0 : 0.045,
                  ease: EASE_OUT,
                }}
              >
                <div className="min-w-0 lg:col-span-5">
                  <IncomeExpenseChart data={dashboard} />
                </div>
                <div className="min-w-0 lg:col-span-7">
                  <CashflowChart
                    series={dashboard.cashflow_series}
                    periodType={dashboard.period_type}
                  />
                </div>
              </motion.div>

              {/* Zone 3: Lower Split */}
              <motion.div
                className="grid grid-cols-1 gap-5 lg:grid-cols-12"
                initial={
                  prefersReducedMotion ? { opacity: 0 } : { opacity: 0, y: 8 }
                }
                animate={{ opacity: 1, y: 0 }}
                transition={{
                  duration: prefersReducedMotion ? 0.16 : 0.26,
                  delay: prefersReducedMotion ? 0 : 0.085,
                  ease: EASE_OUT,
                }}
              >
                <div className="min-w-0 lg:col-span-6">
                  <CategoryBudgets
                    data={dashboard}
                    onOpenSplits={() => setDrawerOpen(true)}
                  />
                </div>
                <div className="min-w-0 lg:col-span-6">
                  <RecentTransactions
                    transactions={dashboard.recent_transactions}
                    onAdd={handleOpenCreate}
                    onEdit={handleOpenEdit}
                    onDelete={handleDeleteTx}
                    onUndo={() => void handleUndo()}
                    busyId={busyTxId}
                  />
                </div>
              </motion.div>
            </main>
          )
        )}
      </div>

      <QuickLogModal
        open={logOpen}
        categories={categories}
        editing={editingTx}
        defaultDate={defaultLogDate}
        onClose={() => {
          setLogOpen(false);
          setEditingTx(null);
        }}
        onSaved={handleTxSaved}
      />

      <BudgetSplitsDrawer
        open={drawerOpen}
        budget={budget}
        categories={categories}
        periodOffset={dashboard?.period_offset ?? periodOffset}
        periodStart={dashboard?.period_start}
        periodEnd={dashboard?.period_end}
        activeCadence={dashboard?.period_type ?? budget?.period_type ?? null}
        isCurrentPeriod={dashboard?.is_current_period ?? periodOffset === 0}
        isUntracked={dashboard?.is_untracked ?? false}
        onClose={() => setDrawerOpen(false)}
        onUpdated={(msg) => {
          void refreshAll();
          if (msg) showToast(msg, false);
        }}
      />

      <SavedHistoryModal
        open={savedOpen}
        cumulativeSaved={dashboard?.cumulative_saved_vnd ?? 0}
        projectedSaved={dashboard?.projected_saved_vnd ?? 0}
        entries={dashboard?.savings_history ?? []}
        onClose={() => setSavedOpen(false)}
      />

      <AnimatePresence>
        {toast && (
          <UndoToast
            key="undo-toast"
            message={toast.message}
            canUndo={toast.canUndo}
            onUndo={() => void handleUndo()}
            onDismiss={() => setToast(null)}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
