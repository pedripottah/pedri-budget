/** Display formatting and live input preview helpers for VND. */

export function formatVnd(amount: number): string {
  const rounded = Math.trunc(amount);
  return `${rounded.toLocaleString("en-US")} ₫`;
}

export function formatSignedVnd(amount: number, type?: "income" | "expense"): string {
  const absFormatted = formatVnd(Math.abs(amount));
  if (type === "income") return `+${absFormatted}`;
  if (type === "expense") return `-${absFormatted}`;
  if (amount > 0) return `+${absFormatted}`;
  if (amount < 0) return `-${absFormatted}`;
  return absFormatted;
}

function formatScaled(value: number, suffix: string): string {
  const fixed = value.toFixed(1);
  return `${fixed.endsWith(".0") ? fixed.slice(0, -2) : fixed}${suffix}`;
}

export function formatVndCompact(amount: number): string {
  const sign = amount < 0 ? "-" : "";
  const abs = Math.abs(Math.trunc(amount));
  if (abs >= 1_000_000_000) return `${sign}${formatScaled(abs / 1_000_000_000, "B")}`;
  if (abs >= 1_000_000) return `${sign}${formatScaled(abs / 1_000_000, "M")}`;
  if (abs >= 1_000) return `${sign}${formatScaled(abs / 1_000, "k")}`;
  return `${sign}${abs}`;
}

const MULTIPLIERS: Record<string, number> = {
  "": 1,
  k: 1_000,
  m: 1_000_000,
  b: 1_000_000_000,
};

/**
 * Lightweight preview parser for instant UI feedback while typing shorthand
 * like "45k" or "1.5m". The backend parser remains the authoritative validator.
 */
export function previewParseVnd(raw: string): number | null {
  let cleaned = raw.trim().replace(/\s*(?:₫|đ|vnd)$/i, "").trim();
  if (!cleaned || cleaned.startsWith("-") || cleaned.startsWith("+")) return null;

  const match = cleaned.match(/^(.+?)\s*([kmb])?$/i);
  if (!match) return null;

  const body = match[1].trim();
  const suffix = (match[2] ?? "").toLowerCase();

  let numStr: string;
  if (body.includes(",")) {
    if (!/^\d{1,3}(?:,\d{3})+(?:\.\d+)?$/.test(body)) return null;
    numStr = body.replaceAll(",", "");
  } else {
    if (!/^\d+(?:_\d+)*(?:\.\d+)?$/.test(body)) return null;
    numStr = body.replaceAll("_", "");
  }

  const scaled = Number(numStr) * (MULTIPLIERS[suffix] ?? 1);
  if (!Number.isFinite(scaled) || scaled <= 0 || !Number.isInteger(scaled)) return null;
  return scaled;
}

export function todayIso(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

const SHORT_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function formatShortDate(iso: string): string {
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  const month = Number(parts[1]) - 1;
  const day = Number(parts[2]);
  if (Number.isNaN(month) || Number.isNaN(day) || month < 0 || month > 11) return iso;
  return `${SHORT_MONTHS[month]} ${day}`;
}

export function formatPeriodRange(startIso: string, endIso: string): string {
  const startParts = startIso.split("-");
  const endParts = endIso.split("-");
  if (startParts.length !== 3 || endParts.length !== 3) return `${startIso} – ${endIso}`;
  if (startParts[0] === endParts[0] && startParts[1] === endParts[1]) {
    const monthName = SHORT_MONTHS[Number(startParts[1]) - 1] ?? startParts[1];
    return `${monthName} ${Number(startParts[2])}–${Number(endParts[2])}, ${startParts[0]}`;
  }
  if (startParts[0] === endParts[0]) {
    return `${formatShortDate(startIso)} – ${formatShortDate(endIso)}, ${startParts[0]}`;
  }
  return `${formatShortDate(startIso)}, ${startParts[0]} – ${formatShortDate(endIso)}, ${endParts[0]}`;
}

export function shortenComparisonLabel(prevLabel: string, currentStartIso: string): string {
  const year = currentStartIso.split("-")[0];
  if (!year) return prevLabel;
  const commaSuffix = `, ${year}`;
  if (prevLabel.endsWith(commaSuffix)) {
    return prevLabel.slice(0, -commaSuffix.length);
  }
  const spaceSuffix = ` ${year}`;
  if (prevLabel.endsWith(spaceSuffix)) {
    return prevLabel.slice(0, -spaceSuffix.length);
  }
  return prevLabel;
}
