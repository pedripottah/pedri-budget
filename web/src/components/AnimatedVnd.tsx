import { useEffect, useRef, type CSSProperties } from "react";
import { animate, useReducedMotion } from "motion/react";
import { formatVnd } from "../lib/vnd";
import { EASE_OUT } from "../lib/motion";

interface AnimatedVndProps {
  value: number;
  format?: (n: number) => string;
  className?: string;
  style?: CSSProperties;
}

/**
 * Smoothly interpolates monetary VND figures on updates with zero React
 * re-renders per frame and locked tabular-nums alignment.
 */
export function AnimatedVnd({
  value,
  format = formatVnd,
  className,
  style,
}: AnimatedVndProps) {
  const spanRef = useRef<HTMLSpanElement>(null);
  const currentValRef = useRef<number>(value);
  const mountedRef = useRef(false);
  const prefersReduced = useReducedMotion();

  useEffect(() => {
    const el = spanRef.current;
    if (!mountedRef.current) {
      mountedRef.current = true;
      currentValRef.current = value;
      if (el) el.textContent = format(value);
      return;
    }

    if (prefersReduced || currentValRef.current === value) {
      currentValRef.current = value;
      if (el) el.textContent = format(value);
      return;
    }

    const controls = animate(currentValRef.current, value, {
      duration: 0.42,
      ease: EASE_OUT,
      onUpdate(latest) {
        const rounded = Math.round(latest);
        currentValRef.current = rounded;
        if (spanRef.current) {
          spanRef.current.textContent = format(rounded);
        }
      },
    });

    return () => controls.stop();
  }, [value, format, prefersReduced]);

  return (
    <span
      ref={spanRef}
      className={className ? `money ${className}` : "money"}
      style={style}
    >
      {format(value)}
    </span>
  );
}
