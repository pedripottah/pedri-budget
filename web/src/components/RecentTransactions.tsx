import { Pencil, Plus, Trash2, Undo2 } from "lucide-react";
import type { Transaction } from "../types";
import { CategoryIcon } from "../lib/icons";
import { formatShortDate, formatSignedVnd } from "../lib/vnd";
import { GlassCard } from "./GlassCard";

interface RecentTransactionsProps {
  transactions: Transaction[];
  onAdd: () => void;
  onEdit: (tx: Transaction) => void;
  onDelete: (tx: Transaction) => void;
  onUndo: () => void;
  busyId: number | null;
}

export function RecentTransactions({
  transactions,
  onAdd,
  onEdit,
  onDelete,
  onUndo,
  busyId,
}: RecentTransactionsProps) {
  return (
    <GlassCard className="flex flex-col p-5 sm:p-6">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[1.02rem] font-bold tracking-[-0.015em]">
          Recent Transactions
        </h2>
        <button
          type="button"
          onClick={onUndo}
          disabled={transactions.length === 0}
          className="aero-btn-ghost px-3 py-1.5 text-xs"
          title="Undo most recent entry"
        >
          <Undo2 size={13} strokeWidth={2.1} aria-hidden="true" />
          <span>Undo</span>
        </button>
      </div>

      {transactions.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 py-10 text-center">
          <p className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>
            No entries yet.
          </p>
          <button
            type="button"
            onClick={onAdd}
            className="aero-btn-primary px-4 py-2 text-sm"
          >
            <Plus size={15} strokeWidth={2.5} aria-hidden="true" />
            <span>Log first entry</span>
          </button>
        </div>
      ) : (
        <div className="glass-scroll mt-3 max-h-[380px] overflow-y-auto pr-1">
          <ul className="divide-y" style={{ borderColor: "var(--divider)" }}>
            {transactions.map((tx) => {
              const isIncome = tx.tx_type === "income";
              const isBusy = busyId === tx.id;
              return (
                <li
                  key={tx.id}
                  className="group flex items-center justify-between gap-3 rounded-xl px-2 py-2.5 transition-colors duration-150"
                  style={{
                    opacity: isBusy ? 0.5 : 1,
                    borderColor: "var(--divider)",
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.background = "var(--row-hover)";
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.background = "transparent";
                  }}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span
                      className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full"
                      style={{
                        background: isIncome ? "var(--emerald-soft)" : "var(--coral-soft)",
                        color: isIncome ? "var(--emerald)" : "var(--coral)",
                      }}
                    >
                      <CategoryIcon slug={tx.category_slug} size={15} />
                    </span>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-sm font-semibold">
                          {tx.category_name}
                        </span>
                        <span
                          className="shrink-0 text-xs"
                          style={{ color: "var(--text-muted)" }}
                        >
                          {formatShortDate(tx.tx_date)}
                        </span>
                      </div>
                      {tx.note && (
                        <div
                          className="truncate text-xs"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          {tx.note}
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-1.5">
                    <span
                      className="money text-sm font-bold"
                      style={{
                        color: isIncome ? "var(--emerald)" : "var(--coral)",
                      }}
                    >
                      {formatSignedVnd(tx.amount_vnd, tx.tx_type)}
                    </span>

                    <div className="flex items-center gap-0.5 sm:opacity-0 sm:transition-opacity sm:group-focus-within:opacity-100 sm:group-hover:opacity-100">
                      <button
                        type="button"
                        onClick={() => onEdit(tx)}
                        disabled={isBusy}
                        className="press-pill rounded-full p-1.5"
                        style={{ color: "var(--text-secondary)", cursor: "pointer" }}
                        aria-label={`Edit ${tx.category_name} transaction`}
                        title="Edit"
                      >
                        <Pencil size={13} strokeWidth={2.1} aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onDelete(tx)}
                        disabled={isBusy}
                        className="press-pill rounded-full p-1.5"
                        style={{ color: "var(--coral)", cursor: "pointer" }}
                        aria-label={`Delete ${tx.category_name} transaction`}
                        title="Delete"
                      >
                        <Trash2 size={13} strokeWidth={2.1} aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </GlassCard>
  );
}
