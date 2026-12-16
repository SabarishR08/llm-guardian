import type { GuardianEvent } from "./types";

function download(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

const stamp = () => new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);

// Formula triggers: ASCII =, +, -, @, tab, CR, LF and full-width equivalents.
const FORMULA_PREFIX_RE = /^[=+\-@\t\r\n\uff1d\uff0b\uff0d\uff20]/;

/**
 * Neutralize CSV formula injection and RFC 4180-quote a cell value.
 * Note: Leading-apostrophe mitigation prevents formula execution on initial
 * open in spreadsheet applications, but re-saving a CSV in some tools may
 * strip the apostrophe.
 */
export function sanitizeCsvCell(value: string | number | null | undefined): string {
  if (typeof value === "number") {
    return Number.isFinite(value) ? String(value) : "";
  }
  const text = value ?? "";
  const trimmed = text.replace(/^[ \t\r\n]+/, "");
  const neutralized =
    text.length > 0 && (FORMULA_PREFIX_RE.test(text) || FORMULA_PREFIX_RE.test(trimmed))
      ? `'${text}`
      : text;
  return `"${neutralized.replace(/"/g, '""')}"`;
}

export function exportEventsCSV(events: GuardianEvent[]) {
  const headers = [
    "id",
    "timestamp",
    "direction",
    "source",
    "target",
    "tool",
    "category",
    "verdict",
    "severity",
    "riskScore",
    "latencyMs",
    "explanation",
  ];
  const rows = events.map((e) =>
    [
      e.id,
      e.timestamp,
      e.direction,
      e.source,
      e.target,
      e.tool ?? "",
      e.category,
      e.verdict,
      e.severity,
      e.riskScore,
      e.latencyMs,
      e.explanation,
    ]
      .map(sanitizeCsvCell)
      .join(","),
  );
  download(
    `guardian-events-${stamp()}.csv`,
    [headers.join(","), ...rows].join("\n"),
    "text/csv",
  );
}

export function exportJSON(data: unknown, name: string) {
  download(`guardian-${name}-${stamp()}.json`, JSON.stringify(data, null, 2), "application/json");
}
