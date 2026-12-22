import { SlidersHorizontal } from "lucide-react";
import type { DashboardData } from "../types";
import { CategoryIcon } from "../lib/icons";
import { formatVndCompact } from "../lib/vnd";
import { AnimatedVnd } from "./AnimatedVnd";
import { GlassCard } from "./GlassCard";

interface CategoryBudgetsProps {
  data: DashboardData;
  onOpenSplits: () => void;
}

export function CategoryBudgets({ data, onOpenSplits }: CategoryBudgetsProps) {
  return (
    <GlassCard className="flex flex-col p-5 sm:p-6">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[1.02rem] font-bold tracking-[-0.015em]">
          Category Budgets
        </h2>
        <button
          type="button"
          onClick={onOpenSplits}
          className="aero-btn-ghost px-3 py-1.5 text-xs"
        >
          <SlidersHorizontal size={13} strokeWidth={2.1} aria-hidden="true" />
          <span>Edit splits</span>
        </button>
      </div>

      {!data.has_budget ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 py-10 text-center">
          <p className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>
            Set a weekly or monthly budget to allocate categories.
          </p>
          <button
            type="button"
            onClick={onOpenSplits}
            className="aero-btn-primary px-4 py-2 text-sm"
          >
            Set budget
          </button>
        </div>
      ) : (
        <div className="mt-4 space-y-3.5">
          {data.categories.map((item) => {
            const over = item.spent_vnd > item.allocated_vnd;
            const near =
              !over && item.allocated_vnd > 0 && item.utilization_pct >= 80;
            const widthPct =
              item.allocated_vnd > 0
                ? Math.min(100, Math.max(item.spent_vnd > 0 ? 4 : 0, item.utilization_pct))
                : item.spent_vnd > 0
                  ? 100
                  : 0;
            const fillClass = over
              ? "liquid-fill-coral"
              : near
                ? "liquid-fill-amber"
                : "liquid-fill-emerald";

            return (
              <div key={item.category.id} className="space-y-1.5">
                <div className="flex items-center justify-between gap-3 text-sm">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <span
                      className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full"
                      style={{
                        background: over ? "var(--coral-soft)" : "var(--aqua-soft)",
                        color: over ? "var(--coral)" : "var(--aqua-text)",
                      }}
                    >
                      <CategoryIcon
                        icon={item.category.icon}
                        slug={item.category.slug}
                        size={14}
                      />
                    </span>
                    <span className="truncate font-semibold">
                      {item.category.name}
                    </span>
                    <span
                      className="money shrink-0 text-xs font-medium"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {item.allocation_pct}%
                    </span>
                  </div>

                  <div className="money shrink-0 text-right text-xs sm:text-[0.82rem]">
                    <span
                      className="font-bold"
                      style={{ color: over ? "var(--coral)" : "var(--text-primary)" }}
                    >
                      {formatVndCompact(item.spent_vnd)}
                    </span>
                    <span style={{ color: "var(--text-muted)" }}>
                      {" "}
                      / {formatVndCompact(item.allocated_vnd)}
                    </span>
                  </div>
                </div>

                <div
                  className="liquid-track"
                  role="progressbar"
                  aria-label={`${item.category.name} budget used`}
                  aria-valuenow={Math.round(widthPct)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <div
                    className={`liquid-fill ${fillClass}`}
                    style={{
                      transform: `translateX(-${100 - widthPct}%)`,
                      opacity: widthPct <= 0 ? 0 : 1,
                    }}
                  />
                </div>
              </div>
            );
          })}

          {/* Saved unallocated remainder */}
          <div
            className="mt-2 rounded-2xl p-3.5"
            style={{
              background: "var(--emerald-soft)",
              border: "1px solid var(--emerald-border)",
            }}
          >
            <div className="flex items-center justify-between gap-3 text-sm">
              <div className="flex items-center gap-2.5">
                <span
                  className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full"
                  style={{
                    background: "var(--emerald-fill)",
                    color: "#ffffff",
                  }}
                >
                  <CategoryIcon icon="piggy-bank" slug="saved" size={14} />
                </span>
                <span className="font-bold" style={{ color: "var(--emerald)" }}>
                  Saved
                </span>
                <span
                  className="money text-xs font-semibold"
                  style={{ color: "var(--emerald)" }}
                >
                  {data.unallocated_pct}%
                </span>
              </div>
              <AnimatedVnd
                value={data.saved_allocated_vnd}
                className="text-sm font-bold"
                style={{ color: "var(--emerald)" }}
              />
            </div>
            <div className="liquid-track mt-2">
              <div
                className="liquid-fill liquid-fill-emerald"
                style={{
                  transform: `translateX(-${100 - Math.min(100, Math.max(0, data.unallocated_pct))}%)`,
                  opacity: data.unallocated_pct <= 0 ? 0 : 1,
                }}
              />
            </div>
          </div>
        </div>
      )}
    </GlassCard>
  );
}
