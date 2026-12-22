import { motion, useReducedMotion } from "motion/react";
import { Undo2, X } from "lucide-react";
import { EASE_OUT, MODAL_OUT } from "../lib/motion";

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
  const prefersReduced = useReducedMotion();

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-5 z-50 flex justify-center px-4">
      <motion.div
        className="glass-elevated pointer-events-auto inline-flex items-center gap-3 rounded-full px-4 py-2.5 text-xs font-semibold"
        role="status"
        aria-live="polite"
        initial={
          prefersReduced ? { opacity: 0 } : { opacity: 0, y: 12, scale: 0.97 }
        }
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={
          prefersReduced
            ? { opacity: 0, transition: MODAL_OUT }
            : { opacity: 0, y: 10, scale: 0.97, transition: MODAL_OUT }
        }
        transition={{ duration: 0.24, ease: EASE_OUT }}
      >
        <span>{message}</span>
        {canUndo && (
          <button
            type="button"
            onClick={onUndo}
            className="press-pill inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold"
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
          className="press-pill rounded-full p-0.5"
          style={{ color: "var(--text-muted)", cursor: "pointer" }}
          aria-label="Dismiss notification"
        >
          <X size={13} strokeWidth={2.3} aria-hidden="true" />
        </button>
      </motion.div>
    </div>
  );
}
