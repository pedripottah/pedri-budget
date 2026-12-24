import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DashboardData } from "../types";
import {
  formatSignedVnd,
  formatVnd,
  formatVndCompact,
  shortenComparisonLabel,
} from "../lib/vnd";
import { AnimatedVnd } from "./AnimatedVnd";
import { GlassCard } from "./GlassCard";

interface IncomeExpenseChartProps {
  data: DashboardData;
}

interface BarDatum {
  name: string;
  amount: number;
  kind: "inflow" | "expense";
}

function CustomTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: BarDatum }>;
}) {
  if (!active || !payload?.length) return null;
  const item = payload[0].payload;
  const color = item.kind === "inflow" ? "var(--emerald)" : "var(--coral)";
  return (
    <div className="glass-tooltip px-3 py-2 text-xs">
      <div className="font-medium" style={{ color: "var(--text-secondary)" }}>
        {item.name}
      </div>
      <div className="money mt-0.5 text-sm font-bold" style={{ color }}>
        {formatVnd(item.amount)}
      </div>
    </div>
  );
}

export function IncomeExpenseChart({ data }: IncomeExpenseChartProps) {
  const chartData: BarDatum[] = [
    { name: "Inflow", amount: data.total_inflow_vnd, kind: "inflow" },
    { name: "Expenses", amount: data.total_expense_vnd, kind: "expense" },
  ];
  const netPositive = data.net_cashflow_vnd >= 0;

  const comp = data.comparison;
  const hasDelta = comp.prev_expenses > 0 && comp.expense_delta_pct !== null;
  const shortPrev = shortenComparisonLabel(
    comp.prev_period_label,
    data.period_start
  );
  let deltaLabel = "";
  let deltaTone: "emerald" | "coral" | "neutral" = "neutral";
  if (hasDelta && comp.expense_delta_pct !== null) {
    const absPct = Math.abs(comp.expense_delta_pct);
    const pctText = Number.isInteger(absPct) ? `${absPct}%` : `${absPct.toFixed(1)}%`;
    if (comp.expense_delta_vnd < 0) {
      deltaLabel = `↓ ${pctText} spent vs ${shortPrev}`;
      deltaTone = "emerald";
    } else if (comp.expense_delta_vnd > 0) {
      deltaLabel = `↑ ${pctText} spent vs ${shortPrev}`;
      deltaTone = "coral";
    } else {
      deltaLabel = `0% spent vs ${shortPrev}`;
      deltaTone = "neutral";
    }
  }

  return (
    <GlassCard className="flex flex-col p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-[1.02rem] font-bold tracking-[-0.015em]">
            Income vs. Expenses
          </h2>
          {hasDelta && (
            <span
              className="money inline-flex items-center rounded-full px-2.5 py-0.5 text-[0.7rem] font-semibold"
              style={
                deltaTone === "emerald"
                  ? {
                      background: "var(--emerald-soft)",
                      border: "1px solid var(--emerald-border)",
                      color: "var(--emerald)",
                    }
                  : deltaTone === "coral"
                    ? {
                        background: "var(--coral-soft)",
                        border: "1px solid var(--coral-border)",
                        color: "var(--coral)",
                      }
                    : {
                        background: "var(--control-bg)",
                        border: "1px solid var(--control-border)",
                        color: "var(--text-secondary)",
                      }
              }
            >
              {deltaLabel}
            </span>
          )}
        </div>
        <span
          className="money inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-bold"
          style={{
            background: netPositive ? "var(--emerald-soft)" : "var(--coral-soft)",
            border: `1px solid ${netPositive ? "var(--emerald-border)" : "var(--coral-border)"}`,
            color: netPositive ? "var(--emerald)" : "var(--coral)",
          }}
        >
          <span>Net</span>
          <AnimatedVnd
            value={data.net_cashflow_vnd}
            format={formatSignedVnd}
          />
        </span>
      </div>

      <div className="mt-4 h-[230px] w-full min-w-0">
        <ResponsiveContainer width="100%" height={230}>
          <BarChart
            data={chartData}
            margin={{ top: 10, right: 12, left: -4, bottom: 4 }}
            barCategoryGap="28%"
          >
            <defs>
              <linearGradient id="pedriEmeraldBar" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#6ee7b7" stopOpacity={0.98} />
                <stop offset="32%" stopColor="#10b981" stopOpacity={0.96} />
                <stop offset="100%" stopColor="#059669" stopOpacity={0.94} />
              </linearGradient>
              <linearGradient id="pedriCoralBar" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#fda4af" stopOpacity={0.98} />
                <stop offset="32%" stopColor="#f43f5e" stopOpacity={0.96} />
                <stop offset="100%" stopColor="#e11d48" stopOpacity={0.94} />
              </linearGradient>
            </defs>
            <CartesianGrid
              vertical={false}
              stroke="var(--chart-grid)"
              strokeDasharray="3 4"
            />
            <XAxis
              dataKey="name"
              axisLine={false}
              tickLine={false}
              tick={{ fill: "var(--chart-axis)", fontSize: 13, fontWeight: 600 }}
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
              cursor={{ fill: "var(--chart-cursor)", radius: 12 }}
              content={<CustomTooltip />}
            />
            <Bar
              dataKey="amount"
              radius={[14, 14, 6, 6]}
              maxBarSize={86}
              isAnimationActive={false}
            >
              {chartData.map((entry) => (
                <Cell
                  key={entry.name}
                  fill={
                    entry.kind === "inflow"
                      ? "url(#pedriEmeraldBar)"
                      : "url(#pedriCoralBar)"
                  }
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div
        className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t pt-3.5 text-xs"
        style={{ borderColor: "var(--divider)" }}
      >
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span className="inline-flex items-center gap-1.5">
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ background: "var(--emerald-fill)" }}
              aria-hidden="true"
            />
            <span style={{ color: "var(--text-secondary)" }}>Inflow</span>
            <AnimatedVnd
              value={data.total_inflow_vnd}
              className="font-bold"
              style={{ color: "var(--emerald)" }}
            />
          </span>
          {data.extra_income_vnd > 0 && (
            <span className="money" style={{ color: "var(--text-muted)" }}>
              ({formatVndCompact(data.base_budget_vnd)} +{" "}
              {formatVndCompact(data.extra_income_vnd)})
            </span>
          )}
        </div>
        <span className="inline-flex items-center gap-1.5">
          <span
            className="h-2.5 w-2.5 rounded-full"
            style={{ background: "var(--coral-fill)" }}
            aria-hidden="true"
          />
          <span style={{ color: "var(--text-secondary)" }}>Expenses</span>
          <AnimatedVnd
            value={data.total_expense_vnd}
            className="font-bold"
            style={{ color: "var(--coral)" }}
          />
        </span>
      </div>
    </GlassCard>
  );
}
