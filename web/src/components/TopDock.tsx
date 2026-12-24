import type { MouseEvent as ReactMouseEvent } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Moon,
  PiggyBank,
  Plus,
  RotateCcw,
  SlidersHorizontal,
  Sun,
} from "lucide-react";
import type { DashboardData, ThemeMode } from "../types";
import { formatPeriodRange } from "../lib/vnd";
import { EASE_OUT, MORPH_TRANSITION } from "../lib/motion";
import { AnimatedVnd } from "./AnimatedVnd";
import uclStarballIcon from "../assets/ucl-starball.png";

interface TopDockProps {
  data: DashboardData | null;
  theme: ThemeMode;
  exporting: boolean;
  onPrevPeriod: () => void;
  onNextPeriod: () => void;
  onJumpCurrent: () => void;
  onToggleTheme: (event: ReactMouseEvent<HTMLButtonElement>) => void;
  onOpenLog: () => void;
  onOpenBudget: () => void;
  onOpenSaved: () => void;
  onExport: () => void;
}

const THEME_LABELS: Record<ThemeMode, { current: string; next: string }> = {
  light: { current: "Daylight Aqua", next: "Midnight Aero" },
  dark: { current: "Midnight Aero", next: "UCL Kick of Light" },
  ucl: { current: "UCL Kick of Light", next: "Daylight Aqua" },
};

const BRAND_MARK_RING: Record<ThemeMode, { boxShadow: string; border: string }> = {
  light: {
    border: "1px solid rgba(255, 255, 255, 0.85)",
    boxShadow:
      "0 6px 14px -4px rgba(12, 74, 110, 0.22), 0 0 0 1px rgba(14, 116, 144, 0.12)",
  },
  dark: {
    border: "1px solid rgba(186, 230, 253, 0.26)",
    boxShadow:
      "0 6px 16px -4px rgba(0, 8, 18, 0.6), 0 0 12px -2px rgba(56, 189, 248, 0.18)",
  },
  ucl: {
    border: "1px solid rgba(165, 243, 252, 0.42)",
    boxShadow:
      "0 6px 18px -4px rgba(2, 6, 23, 0.72), 0 0 14px -2px rgba(56, 189, 248, 0.34)",
  },
};

export function TopDock({
  data,
  theme,
  exporting,
  onPrevPeriod,
  onNextPeriod,
  onJumpCurrent,
  onToggleTheme,
  onOpenLog,
  onOpenBudget,
  onOpenSaved,
  onExport,
}: TopDockProps) {
  const prefersReduced = useReducedMotion();
  const remaining = data ? data.remaining_budget_vnd : 0;
  const isPositive = remaining >= 0;
  const isPast = Boolean(data && !data.is_current_period);
  const isUntracked = Boolean(data?.is_untracked);
  const canGoNext = Boolean(data?.can_go_next);
  const periodLabel = !data?.has_budget
    ? "No budget set"
    : data.period_type === "weekly"
      ? "Weekly · Mon–Sun"
      : "Monthly";
  const rangeLabel = data
    ? formatPeriodRange(data.period_start, data.period_end)
    : "";
  const heroCaption = isUntracked
    ? "Period balance · No data"
    : isPast
      ? data?.has_budget
        ? "Period balance · Closed"
        : "Closed · Net"
      : data?.has_budget
        ? "Remaining budget"
        : "Net cashflow";
  const themeMeta = THEME_LABELS[theme];
  const brandRing = BRAND_MARK_RING[theme];

  return (
    <header className="glass-dock relative z-10 px-4 py-3.5 sm:px-6 sm:py-4">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        {/* Left: Brand + Tactile Period Stepper */}
        <div className="flex items-center gap-3">
          <img
            src="/pedri.png"
            alt="pedri"
            width={36}
            height={36}
            draggable={false}
            className="h-9 w-9 shrink-0 select-none rounded-full object-cover"
            style={brandRing}
          />
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-[1.05rem] font-extrabold leading-tight tracking-[-0.02em]">
                pedri
              </span>
              <span
                className="text-xs font-medium"
                style={{ color: "var(--text-muted)" }}
              >
                {periodLabel}
              </span>
            </div>

            <div className="mt-1 flex flex-wrap items-center gap-1.5">
              <div
                className="inline-flex items-center gap-1 rounded-full px-1 py-0.5"
                style={{
                  background: "var(--control-bg)",
                  border: "1px solid var(--control-border)",
                }}
              >
                <button
                  type="button"
                  onClick={onPrevPeriod}
                  disabled={!data}
                  className="press-pill inline-flex h-5 w-5 items-center justify-center rounded-full disabled:cursor-not-allowed disabled:opacity-40"
                  style={{
                    color: "var(--text-secondary)",
                    cursor: data ? "pointer" : "not-allowed",
                  }}
                  aria-label="Previous period (Left arrow)"
                  title="Previous period (←)"
                >
                  <ChevronLeft size={13} strokeWidth={2.4} aria-hidden="true" />
                </button>

                <span
                  className="money select-none px-1 text-xs font-semibold"
                  style={{ color: "var(--text-primary)" }}
                >
                  {rangeLabel || "—"}
                </span>

                <button
                  type="button"
                  onClick={onNextPeriod}
                  disabled={!canGoNext}
                  className="press-pill inline-flex h-5 w-5 items-center justify-center rounded-full disabled:cursor-not-allowed disabled:opacity-35"
                  style={{
                    color: canGoNext ? "var(--text-secondary)" : "var(--text-muted)",
                    cursor: canGoNext ? "pointer" : "not-allowed",
                  }}
                  aria-label="Next period (Right arrow)"
                  title={canGoNext ? "Next period (→)" : "Already on current period"}
                >
                  <ChevronRight size={13} strokeWidth={2.4} aria-hidden="true" />
                </button>
              </div>

              <AnimatePresence initial={false}>
                {isPast && (
                  <motion.button
                    key="jump-current-pill"
                    type="button"
                    onClick={onJumpCurrent}
                    initial={
                      prefersReduced
                        ? { opacity: 0 }
                        : { opacity: 0, scale: 0.95 }
                    }
                    animate={{ opacity: 1, scale: 1 }}
                    exit={
                      prefersReduced
                        ? { opacity: 0 }
                        : { opacity: 0, scale: 0.95 }
                    }
                    transition={{ duration: 0.16, ease: EASE_OUT }}
                    className="press-pill inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[0.7rem] font-bold"
                    style={{
                      background: "var(--aqua-soft)",
                      border: "1px solid var(--control-border)",
                      color: "var(--aqua-text)",
                      cursor: "pointer",
                    }}
                    title="Jump to current period (0)"
                  >
                    <RotateCcw size={10} strokeWidth={2.5} aria-hidden="true" />
                    <span>Current</span>
                  </motion.button>
                )}
              </AnimatePresence>
            </div>
          </div>
        </div>

        {/* Center: Hero Period Balance */}
        <div
          className="flex items-baseline justify-between gap-4 border-y py-2.5 lg:flex-col lg:items-center lg:justify-center lg:gap-0.5 lg:border-y-0 lg:py-0"
          style={{ borderColor: "var(--divider)" }}
        >
          <span
            className="text-xs font-medium"
            style={{ color: "var(--text-muted)" }}
          >
            {heroCaption}
          </span>
          <div
            className="money text-2xl font-extrabold leading-none tracking-[-0.03em] sm:text-[1.9rem]"
            style={{
              color:
                !data || isUntracked
                  ? "var(--text-muted)"
                  : isPositive
                    ? "var(--emerald)"
                    : "var(--coral)",
            }}
          >
            {!data || isUntracked ? (
              "—"
            ) : (
              <AnimatedVnd value={data.remaining_budget_vnd} />
            )}
          </div>
        </div>

        {/* Right: Saved Badge + Controls + Single Glossy + Log */}
        <div className="flex flex-wrap items-center gap-2 lg:justify-end">
          <button
            type="button"
            onClick={onOpenSaved}
            className="press-pill inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-semibold"
            style={{
              background: "var(--emerald-soft)",
              border: "1px solid var(--emerald-border)",
              color: "var(--emerald)",
              cursor: "pointer",
            }}
            title="View Saved history"
          >
            <PiggyBank size={15} strokeWidth={2.2} aria-hidden="true" />
            <span>Saved</span>
            {data ? (
              <AnimatedVnd
                value={data.cumulative_saved_vnd}
                className="font-bold"
              />
            ) : (
              <span className="money font-bold">—</span>
            )}
          </button>

          <button
            type="button"
            onClick={onOpenBudget}
            className="aero-btn-ghost px-3.5 py-2 text-xs"
            title="Budget & category splits (B)"
          >
            <SlidersHorizontal size={14} strokeWidth={2} aria-hidden="true" />
            <span>Splits</span>
          </button>

          <button
            type="button"
            onClick={onExport}
            disabled={exporting}
            className="aero-btn-ghost px-3.5 py-2 text-xs"
            title="Export Excel (.xlsx)"
          >
            <Download size={14} strokeWidth={2} aria-hidden="true" />
            <span>{exporting ? "Exporting…" : ".xlsx"}</span>
          </button>

          <button
            type="button"
            onClick={onToggleTheme}
            className="aero-btn-ghost relative h-9 w-9 overflow-hidden p-0"
            aria-label={`Theme: ${themeMeta.current}. Switch to ${themeMeta.next}`}
            title={`${themeMeta.current} → ${themeMeta.next}`}
          >
            <AnimatePresence mode="popLayout" initial={false}>
              <motion.span
                key={theme}
                className="inline-flex items-center justify-center"
                initial={
                  prefersReduced
                    ? { opacity: 0 }
                    : { opacity: 0, scale: 0.9, filter: "blur(2.5px)" }
                }
                animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
                exit={
                  prefersReduced
                    ? { opacity: 0 }
                    : { opacity: 0, scale: 0.9, filter: "blur(2.5px)" }
                }
                transition={MORPH_TRANSITION}
              >
                {theme === "light" ? (
                  <Sun size={15} strokeWidth={2.1} aria-hidden="true" />
                ) : theme === "dark" ? (
                  <Moon size={15} strokeWidth={2.1} aria-hidden="true" />
                ) : (
                  <img
                    src={uclStarballIcon}
                    alt=""
                    width={18}
                    height={18}
                    aria-hidden="true"
                    draggable={false}
                    className="pointer-events-none block h-[18px] w-[18px] select-none object-contain"
                  />
                )}
              </motion.span>
            </AnimatePresence>
          </button>

          <button
            type="button"
            onClick={onOpenLog}
            className="aero-btn-primary inline-flex px-4.5 py-2 text-sm"
            title="Quick log transaction (A)"
          >
            <Plus size={16} strokeWidth={2.5} aria-hidden="true" />
            <span>Log</span>
          </button>
        </div>
      </div>
    </header>
  );
}
