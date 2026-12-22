import { useId } from "react";

function starPoints(
  cx: number,
  cy: number,
  outerR: number,
  innerR: number,
  rotationDeg = -90
): string {
  const pts: string[] = [];
  for (let i = 0; i < 10; i++) {
    const r = i % 2 === 0 ? outerR : innerR;
    const angle = ((rotationDeg + i * 36) * Math.PI) / 180;
    const x = cx + r * Math.cos(angle);
    const y = cy + r * Math.sin(angle);
    pts.push(`${x.toFixed(2)},${y.toFixed(2)}`);
  }
  return pts.join(" ");
}

const PERIMETER_ANGLES = [-90, -18, 54, 126, 198];

/**
 * Custom geometric crystal-glass UEFA Champions League Starball mark
 * for the TopDock brand slot in `[data-theme="ucl"]`.
 */
export function StarballLogo() {
  const uid = useId().replace(/:/g, "");
  const clipId = `starball-clip-${uid}`;
  const sphereGradId = `starball-sphere-${uid}`;
  const rimGradId = `starball-rim-${uid}`;
  const starGradId = `starball-star-${uid}`;
  const glossGradId = `starball-gloss-${uid}`;

  const centerStar = starPoints(18, 18, 6.2, 2.6, -90);
  const perimeterStars = PERIMETER_ANGLES.map((deg) => {
    const rad = (deg * Math.PI) / 180;
    const cx = 18 + 13.2 * Math.cos(rad);
    const cy = 18 + 13.2 * Math.sin(rad);
    return {
      deg,
      cx,
      cy,
      points: starPoints(cx, cy, 5.4, 2.35, deg + 180),
    };
  });

  return (
    <span
      className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full"
      style={{
        boxShadow:
          "0 0 18px -4px rgba(0, 229, 255, 0.42), 0 0 12px -4px rgba(255, 31, 143, 0.24), 0 6px 16px -4px rgba(1, 3, 18, 0.72)",
      }}
      aria-hidden="true"
    >
      <span
        className="starball-rim-shimmer pointer-events-none absolute -inset-[1.5px] rounded-full"
        style={{
          background:
            "conic-gradient(from 215deg, rgba(255,255,255,0.68), rgba(0,229,255,0.62), rgba(37,99,235,0.4), rgba(255,31,143,0.52), rgba(255,255,255,0.68))",
          opacity: 0.78,
        }}
      />
      <svg viewBox="0 0 36 36" className="relative h-9 w-9" fill="none">
        <defs>
          <clipPath id={clipId}>
            <circle cx="18" cy="18" r="15.8" />
          </clipPath>
          <radialGradient id={sphereGradId} cx="35%" cy="28%" r="78%">
            <stop offset="0%" stopColor="#173896" />
            <stop offset="48%" stopColor="#071447" />
            <stop offset="100%" stopColor="#030824" />
          </radialGradient>
          <linearGradient id={rimGradId} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#ffffff" stopOpacity="0.95" />
            <stop offset="30%" stopColor="#00e5ff" stopOpacity="0.9" />
            <stop offset="60%" stopColor="#2563eb" stopOpacity="0.72" />
            <stop offset="86%" stopColor="#ff1f8f" stopOpacity="0.82" />
            <stop offset="100%" stopColor="#ffffff" stopOpacity="0.78" />
          </linearGradient>
          <linearGradient id={starGradId} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#ffffff" stopOpacity="0.98" />
            <stop offset="55%" stopColor="#dbeafe" stopOpacity="0.88" />
            <stop offset="100%" stopColor="#a5f3fc" stopOpacity="0.78" />
          </linearGradient>
          <radialGradient id={glossGradId} cx="32%" cy="22%" r="55%">
            <stop offset="0%" stopColor="#ffffff" stopOpacity="0.46" />
            <stop offset="55%" stopColor="#e0f2fe" stopOpacity="0.1" />
            <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Outer sphere body */}
        <circle cx="18" cy="18" r="16.2" fill={`url(#${sphereGradId})`} />

        {/* Clipped Starball constellation */}
        <g clipPath={`url(#${clipId})`}>
          {/* Geodesic glass connectors from central star to perimeter */}
          {perimeterStars.map((star) => (
            <line
              key={`link-${star.deg}`}
              x1="18"
              y1="18"
              x2={star.cx.toFixed(2)}
              y2={star.cy.toFixed(2)}
              stroke="rgba(224, 242, 254, 0.34)"
              strokeWidth="0.8"
            />
          ))}

          {/* Perimeter pentagon ring */}
          <polygon
            points={perimeterStars
              .map((s) => `${s.cx.toFixed(2)},${s.cy.toFixed(2)}`)
              .join(" ")}
            fill="none"
            stroke="rgba(224, 242, 254, 0.22)"
            strokeWidth="0.7"
          />

          {/* 5 perimeter interlocking stars */}
          {perimeterStars.map((star) => (
            <polygon
              key={`star-${star.deg}`}
              points={star.points}
              fill={`url(#${starGradId})`}
              fillOpacity="0.88"
              stroke="rgba(255,255,255,0.72)"
              strokeWidth="0.45"
              strokeLinejoin="round"
            />
          ))}

          {/* Luminous central 5-point star */}
          <polygon
            points={centerStar}
            fill={`url(#${starGradId})`}
            stroke="#ffffff"
            strokeWidth="0.65"
            strokeLinejoin="round"
          />

          {/* Upper-left crescent crystal reflection */}
          <ellipse
            cx="13.2"
            cy="9.8"
            rx="8.2"
            ry="4.2"
            transform="rotate(-24 13.2 9.8)"
            fill={`url(#${glossGradId})`}
          />
        </g>

        {/* Prismatic outer rim stroke */}
        <circle
          cx="18"
          cy="18"
          r="16.2"
          stroke={`url(#${rimGradId})`}
          strokeWidth="1.25"
        />
      </svg>
    </span>
  );
}

/**
 * Miniature crisp Starball icon for the TopDock theme cycling button.
 */
export function StarballIcon({ size = 16 }: { size?: number }) {
  const uid = useId().replace(/:/g, "");
  const clipId = `starball-icon-clip-${uid}`;
  const centerStar = starPoints(12, 12, 4.4, 1.9, -90);
  const perimeterStars = PERIMETER_ANGLES.map((deg) => {
    const rad = (deg * Math.PI) / 180;
    const cx = 12 + 8.8 * Math.cos(rad);
    const cy = 12 + 8.8 * Math.sin(rad);
    return {
      deg,
      points: starPoints(cx, cy, 3.6, 1.6, deg + 180),
    };
  });

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <defs>
        <clipPath id={clipId}>
          <circle cx="12" cy="12" r="9.6" />
        </clipPath>
      </defs>
      <circle
        cx="12"
        cy="12"
        r="9.8"
        stroke="currentColor"
        strokeWidth="1.5"
        fill="rgba(0, 229, 255, 0.12)"
      />
      <g clipPath={`url(#${clipId})`}>
        {perimeterStars.map((star) => (
          <polygon
            key={star.deg}
            points={star.points}
            fill="currentColor"
            fillOpacity="0.82"
          />
        ))}
        <polygon points={centerStar} fill="currentColor" />
      </g>
    </svg>
  );
}
