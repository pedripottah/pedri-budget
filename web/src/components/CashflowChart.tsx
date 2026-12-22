import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DailyCashflow, PeriodType } from "../types";
import { formatShortDate, formatVnd, formatVndCompact } from "../lib/vnd";
import { GlassCard } from "./GlassCard";

interface CashflowChartProps {
  series: DailyCashflow[];
  periodType: PeriodType | null;
}

function CashflowTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: DailyCashflow }>;
}) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="glass-tooltip px-3.5 py-2.5 text-xs">
      <div className="font-semibold" style={{ color: "var(--text-primary)" }}>
        {formatShortDate(point.tx_date)}
      </div>
      <div className="mt-1.5 space-y-1">
        <div className="flex items-center justify-between gap-4">
          <span style={{ color: "var(--text-secondary)" }}>Inflow</span>
          <span className="money font-semibold" style={{ color: "var(--emerald)" }}>
            +{formatVnd(point.income_vnd)}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span style={{ color: "var(--text-secondary)" }}>Expense</span>
          <span className="money font-semibold" style={{ color: "var(--coral)" }}>
            -{formatVnd(point.expense_vnd)}
          </span>
        </div>
      </div>
    </div>
  );
}

export function CashflowChart({ series, periodType }: CashflowChartProps) {
  const isMonthly = periodType !== "weekly" && series.length > 10;
  const tickInterval = isMonthly ? 4 : 0;

  return (
    <GlassCard className="flex flex-col p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[1.02rem] font-bold tracking-[-0.015em]">
          Cashflow
        </h2>
        <div className="flex items-center gap-3 text-xs font-medium">
          <span className="inline-flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ background: "var(--emerald-fill)" }}
              aria-hidden="true"
            />
            In
          </span>
          <span className="inline-flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ background: "var(--coral-fill)" }}
              aria-hidden="true"
            />
            Out
          </span>
        </div>
      </div>

      <div className="mt-4 h-[230px] w-full min-w-0">
        <ResponsiveContainer width="100%" height={230}>
          <BarChart
            data={series}
            margin={{ top: 10, right: 8, left: -4, bottom: 4 }}
            barGap={2}
          >
            <defs>
              <linearGradient id="pedriFlowEmerald" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#6ee7b7" stopOpacity={0.96} />
                <stop offset="100%" stopColor="#10b981" stopOpacity={0.92} />
              </linearGradient>
              <linearGradient id="pedriFlowCoral" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#fda4af" stopOpacity={0.96} />
                <stop offset="100%" stopColor="#f43f5e" stopOpacity={0.92} />
              </linearGradient>
            </defs>
            <CartesianGrid
              vertical={false}
              stroke="var(--chart-grid)"
              strokeDasharray="3 4"
            />
            <XAxis
              dataKey="label"
              axisLine={false}
              tickLine={false}
              interval={tickInterval}
              tick={{ fill: "var(--chart-axis)", fontSize: 11.5 }}
              dy={8}
            />
            <YAxis
              axisLine={false}
              tickLine={false}
              width={52}
              tickFormatter={(value: number) => formatVndCompact(value)}
              tick={{ fill: "var(--chart-axis)", fontSize: 11.5 }}
            />
            <Tooltip
              cursor={{ fill: "var(--chart-cursor)", radius: 8 }}
              content={<CashflowTooltip />}
            />
            <Bar
              dataKey="income_vnd"
              name="Inflow"
              fill="url(#pedriFlowEmerald)"
              radius={[6, 6, 2, 2]}
              maxBarSize={isMonthly ? 10 : 22}
              isAnimationActive={false}
            />
            <Bar
              dataKey="expense_vnd"
              name="Expense"
              fill="url(#pedriFlowCoral)"
              radius={[6, 6, 2, 2]}
              maxBarSize={isMonthly ? 10 : 22}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div
        className="mt-4 flex items-center justify-between border-t pt-3.5 text-xs"
        style={{ borderColor: "var(--divider)", color: "var(--text-muted)" }}
      >
        <span>{periodType === "weekly" ? "Mon–Sun daily flow" : "Daily period flow"}</span>
        <span className="money">
          {series.filter((d) => d.income_vnd > 0 || d.expense_vnd > 0).length} active days
        </span>
      </div>
    </GlassCard>
  );
}
