import {
  useRef,
  type CSSProperties,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
} from "react";

interface GlassCardProps {
  children: ReactNode;
  className?: string;
  style?: CSSProperties;
}

/**
 * Primary glass panel with lightweight cursor-tracked radial rim optics.
 * Writes `--mx` / `--my` directly onto the childless `.glass-optic-glint`
 * overlay so descendant elements never incur style recalculation.
 */
export function GlassCard({ children, className, style }: GlassCardProps) {
  const glintRef = useRef<HTMLDivElement>(null);

  const handlePointerMove = (e: ReactPointerEvent<HTMLElement>) => {
    if (e.pointerType !== "mouse") return;
    const glint = glintRef.current;
    if (!glint) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    glint.style.setProperty("--mx", `${x.toFixed(1)}px`);
    glint.style.setProperty("--my", `${y.toFixed(1)}px`);
    glint.dataset.active = "true";
  };

  const handlePointerLeave = () => {
    const glint = glintRef.current;
    if (!glint) return;
    glint.dataset.active = "false";
  };

  return (
    <section
      className={className ? `glass-panel relative ${className}` : "glass-panel relative"}
      style={style}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
    >
      <div ref={glintRef} className="glass-optic-glint" aria-hidden="true" />
      {children}
    </section>
  );
}
