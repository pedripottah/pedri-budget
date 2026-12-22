import type { MouseEvent as ReactMouseEvent } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  Download,
  Moon,
  PiggyBank,
  Plus,
  SlidersHorizontal,
  Sun,
} from "lucide-react";
import type { DashboardData, ThemeMode } from "../types";
import { formatPeriodRange } from "../lib/vnd";
import { EASE_OUT, MORPH_TRANSITION } from "../lib/motion";
import { AnimatedVnd } from "./AnimatedVnd";
import { StarballLogo } from "./StarballLogo";
import uclStarballIcon from "../assets/ucl-starball.png";

interface TopDockProps {
  data: DashboardData | null;
  theme: ThemeMode;
  exporting: boolean;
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

function AquaDropletMark() {
  return (
    <span
      className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full"
      style={{
        background: "linear-gradient(180deg, #67e8f9 0%, #0ea5e9 56%, #0284c7 100%)",
        boxShadow:
          "inset 0 1px 1px rgba(255,255,255,0.82), 0 6px 14px -4px rgba(2,132,199,0.5)",
      }}
      aria-hidden="true"
    >
      <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none">
        <path
          d="M12 3.2C12 3.2 5.4 10.6 5.4 15.1C5.4 18.8 8.35 21.2 12 21.2C15.65 21.2 18.6 18.8 18.6 15.1C18.6 10.6 12 3.2 12 3.2Z"
          fill="rgba(255,255,255,0.92)"
        />
        <ellipse
          cx="9.6"
          cy="13.8"
          rx="1.6"
          ry="2.8"
          transform="rotate(-22 9.6 13.8)"
          fill="rgba(14,165,233,0.42)"
        />
      </svg>
    </span>
  );
}

export function TopDock({
  data,
  theme,
  exporting,
  onToggleTheme,
  onOpenLog,
  onOpenBudget,
  onOpenSaved,
  onExport,
}: TopDockProps) {
  const prefersReduced = useReducedMotion();
  const remaining = data ? data.remaining_budget_vnd : 0;
  const isPositive = remaining >= 0;
  const periodLabel = !data?.has_budget
    ? "No budget set"
    : data.period_type === "weekly"
      ? "Weekly · Mon–Sun"
      : "Monthly";
  const rangeLabel = data
    ? formatPeriodRange(data.period_start, data.period_end)
    : "";
  const themeMeta = THEME_LABELS[theme];
  const logoKey = theme === "ucl" ? "ucl" : "aero";

  return (
    <header className="glass-dock relative z-10 px-4 py-3.5 sm:px-6 sm:py-4">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        {/* Left: Brand + Period */}
        <div className="flex items-center gap-3">
          <div className="relative h-9 w-9 shrink-0">
            <AnimatePresence mode="popLayout" initial={false}>
              <motion.span
                key={logoKey}
                className="absolute inset-0 inline-flex items-center justify-center"
                initial={
                  prefersReduced
                    ? { opacity: 0 }
                    : { opacity: 0, scale: 0.9, filter: "blur(3px)" }
                }
                animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
                exit={
                  prefersReduced
                    ? { opacity: 0 }
                    : { opacity: 0, scale: 0.9, filter: "blur(3px)" }
                }
                transition={{ duration: 0.24, ease: EASE_OUT }}
              >
                {theme === "ucl" ? <StarballLogo /> : <AquaDropletMark />}
              </motion.span>
            </AnimatePresence>
          </div>
          <div>
            <div className="text-[1.05rem] font-extrabold leading-tight tracking-[-0.02em]">
              pedri
            </div>
            <div
              className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs font-medium"
              style={{ color: "var(--text-secondary)" }}
            >
              <span>{periodLabel}</span>
              {rangeLabel && (
                <>
                  <span style={{ color: "var(--text-muted)" }} aria-hidden="true">
                    /
                  </span>
                  <span style={{ color: "var(--text-muted)" }}>{rangeLabel}</span>
                </>
              )}
            </div>
          </div>
        </div>

        {/* Center: Hero Remaining Budget */}
        <div
          className="flex items-baseline justify-between gap-4 border-y py-2.5 lg:flex-col lg:items-center lg:justify-center lg:gap-0.5 lg:border-y-0 lg:py-0"
          style={{ borderColor: "var(--divider)" }}
        >
          <span
            className="text-xs font-medium"
            style={{ color: "var(--text-muted)" }}
          >
            {data?.has_budget ? "Remaining budget" : "Net cashflow"}
          </span>
          <div
            className="money text-2xl font-extrabold leading-none tracking-[-0.03em] sm:text-[1.9rem]"
            style={{
              color: isPositive ? "var(--emerald)" : "var(--coral)",
            }}
          >
            {data ? <AnimatedVnd value={data.remaining_budget_vnd} /> : "—"}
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
