import { fmtThaiDate, parseThaiDate } from "./time";
import { checkRequired } from "@/components/ui/input";
import { buildEditPayload } from "@/components/AttendanceDialogs";

describe("DD/MM/YYYY with the Buddhist year", () => {
  it("formats ISO dates", () => {
    expect(fmtThaiDate("2026-12-21")).toBe("21/12/2569");
    expect(fmtThaiDate("2027-01-05")).toBe("05/01/2570");
    expect(fmtThaiDate(null)).toBe("-");
  });
  it("parses what staff type", () => {
    expect(parseThaiDate("21/12/2569")).toBe("2026-12-21");
    expect(parseThaiDate("21/12/2026")).toBe("2026-12-21");
    expect(parseThaiDate("1/2/69")).toBe("2026-02-01");
    expect(parseThaiDate("2026-12-21")).toBe("2026-12-21");
    expect(parseThaiDate("31/02/2569")).toBeNull();
    expect(parseThaiDate("hello")).toBeNull();
  });
  it("round-trips", () => {
    expect(parseThaiDate(fmtThaiDate("2028-02-29"))).toBe("2028-02-29");
  });
});

describe("required fields", () => {
  it("lists empty ones with a Thai message", () => {
    expect(checkRequired({ name: " ", price: "0", t: null }, { name: "ชื่อ", price: "ราคา", t: "ครู" }))
      .toEqual({ name: "กรุณากรอกชื่อ", t: "กรุณากรอกครู" });
  });
});

describe("course / pay-per-visit on an existing check-in", () => {
  const rec = { status: "present" as const, check_in_at: null, check_out_at: null, billable_hours: 2, note: null, enrollment_id: null, fee: null, pay_per_visit: false };
  const base = { status: "present" as const, check_in: "", check_out: "", hours: "2", note: "" };
  it("assigns a course", () => {
    expect(buildEditPayload(rec, { ...base, enrollment: "7", ppv: false })).toEqual({ enrollment_id: 7 });
  });
  it("switches to pay per visit without sending the course", () => {
    expect(buildEditPayload({ ...rec, enrollment_id: 7 }, { ...base, enrollment: "7", ppv: true })).toEqual({ pay_per_visit: true });
  });
  it("switches back to a course", () => {
    expect(buildEditPayload({ ...rec, pay_per_visit: true, fee: 500 }, { ...base, enrollment: "7", ppv: false, fee: "500" }))
      .toEqual({ pay_per_visit: false, enrollment_id: 7 });
  });
});
