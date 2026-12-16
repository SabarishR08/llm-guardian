import { describe, expect, it, vi, beforeEach } from "vitest";
import { exportEventsCSV, sanitizeCsvCell } from "./export";
import type { GuardianEvent } from "./types";

describe("sanitizeCsvCell", () => {
  it.each([
    ["=CMD|'/C calc'!A0", `"'=CMD|'/C calc'!A0"`],
    ["+1+1", `"'+1+1"`],
    ["-2+3", `"'-2+3"`],
    ["@SUM(1+1)", `"'@SUM(1+1)"`],
    ["\t=1+1", `"'\t=1+1"`],
    ["\r=1+1", `"'\r=1+1"`],
    ["\n=1+1", `"'\n=1+1"`],
    [" =1+1", `"' =1+1"`],
    ["  \t+1+1", `"'  \t+1+1"`],
    ["\uff1d1+1", `"'\uff1d1+1"`],
    ["\uff0b1+1", `"'\uff0b1+1"`],
    ["\uff0d1+1", `"'\uff0d1+1"`],
    ["\uff20SUM(1)", `"'\uff20SUM(1)"`],
  ])("neutralizes dangerous prefix %j", (input, expected) => {
    expect(sanitizeCsvCell(input)).toBe(expected);
  });

  it("preserves normal strings, empty values, and numeric values including negatives", () => {
    expect(sanitizeCsvCell("normal text")).toBe(`"normal text"`);
    expect(sanitizeCsvCell("")).toBe(`""`);
    expect(sanitizeCsvCell(null)).toBe(`""`);
    expect(sanitizeCsvCell(undefined)).toBe(`""`);
    expect(sanitizeCsvCell(0)).toBe("0");
    expect(sanitizeCsvCell(95.5)).toBe("95.5");
    expect(sanitizeCsvCell(-42)).toBe("-42");
    expect(sanitizeCsvCell(-3.14)).toBe("-3.14");
  });

  it("escapes embedded quotes, commas, carriage returns, and newlines", () => {
    expect(sanitizeCsvCell('a, "b"\r\nc')).toBe(`"a, ""b""\r\nc"`);
  });
});

describe("exportEventsCSV", () => {
  let capturedBlob: Blob | null = null;

  beforeEach(() => {
    capturedBlob = null;
    vi.stubGlobal("URL", {
      createObjectURL: vi.fn((blob: Blob) => {
        capturedBlob = blob;
        return "blob:mock";
      }),
      revokeObjectURL: vi.fn(),
    });
    const anchor = { href: "", download: "", click: vi.fn(), remove: vi.fn() };
    vi.stubGlobal("document", {
      createElement: vi.fn(() => anchor),
      body: { appendChild: vi.fn() },
    });
  });

  it("sanitizes and quotes all fields in exported CSV", async () => {
    const events: GuardianEvent[] = [
      {
        id: "evt-1",
        timestamp: "2026-12-16T00:00:00Z",
        direction: "inbound",
        source: "=1+1",
        target: "agent, \"alpha\"",
        tool: "@tool",
        category: "prompt_injection",
        verdict: "BLOCK",
        severity: "high",
        riskScore: 88.5,
        latencyMs: 14,
        explanation: "line1\nline2",
        recommendedAction: "Block request",
        signals: [],
        preview: "line1",
        llmReasoned: false,
      },
    ];

    exportEventsCSV(events);
    expect(capturedBlob).not.toBeNull();
    const csvText = await capturedBlob!.text();
    const lines = csvText.split("\n");
    expect(lines[0]).toBe(
      "id,timestamp,direction,source,target,tool,category,verdict,severity,riskScore,latencyMs,explanation",
    );
    expect(lines.slice(1).join("\n")).toBe(
      `"evt-1","2026-12-16T00:00:00Z","inbound","'=1+1","agent, ""alpha""","'@tool","prompt_injection","BLOCK","high",88.5,14,"line1\nline2"`,
    );
  });
});
