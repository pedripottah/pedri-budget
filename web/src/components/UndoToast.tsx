import { Undo2, X } from "lucide-react";

interface UndoToastProps {
  message: string;
  canUndo: boolean;
  onUndo: () => void;
  onDismiss: () => void;
}

export function UndoToast({
  message,
  canUndo,
  onUndo,
  onDismiss,
}: UndoToastProps) {
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-5 z-50 flex justify-center px-4">
      <div
        className="glass-elevated animate-modal pointer-events-auto inline-flex items-center gap-3 rounded-full px-4 py-2.5 text-xs font-semibold"
        role="status"
        aria-live="polite"
      >
        <span>{message}</span>
        {canUndo && (
          <button
            type="button"
            onClick={onUndo}
            className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold transition-colors"
            style={{
              background: "var(--aqua-soft)",
              color: "var(--aqua-text)",
              cursor: "pointer",
            }}
          >
            <Undo2 size={12} strokeWidth={2.5} aria-hidden="true" />
            <span>Undo</span>
          </button>
        )}
        <button
          type="button"
          onClick={onDismiss}
          className="rounded-full p-0.5"
          style={{ color: "var(--text-muted)", cursor: "pointer" }}
          aria-label="Dismiss notification"
        >
          <X size={13} strokeWidth={2.3} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
