import { describe, expect, it } from "vitest";
import { presetRange } from "./range";
import { foregroundFor } from "./theme";

describe("report date presets", () => {
  it("this month / last month / this year", () => {
    expect(presetRange("this_month", "2026-12-21")).toEqual(["2026-12-01", "2026-12-31"]);
    expect(presetRange("today", "2026-12-21")).toEqual(["2026-12-21", "2026-12-21"]);
    expect(presetRange("yesterday", "2027-01-01")).toEqual(["2026-12-31", "2026-12-31"]);
    expect(presetRange("last_month", "2026-12-21")).toEqual(["2026-11-01", "2026-11-30"]);
    expect(presetRange("last_month", "2027-01-05")).toEqual(["2026-12-01", "2026-12-31"]);
    expect(presetRange("this_month", "2028-02-10")).toEqual(["2028-02-01", "2028-02-29"]);
    expect(presetRange("this_year", "2026-12-21")).toEqual(["2026-01-01", "2026-12-31"]);
  });
});

describe("theme text colour", () => {
  it("picks readable text on the primary colour", () => {
    expect(foregroundFor("#4f46e5")).toBe("#ffffff");
    expect(foregroundFor("#0f172a")).toBe("#ffffff");
    expect(foregroundFor("#facc15")).toBe("#0f172a");
  });
});
