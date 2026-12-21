import { addDays, fmtTime, hoursLabel, monthGrid, toLocalInput, todayBkk, weekStart } from "./time";
import { buildEditPayload } from "@/components/AttendanceDialogs";

describe("time helpers (Asia/Bangkok)", () => {
  it("formats UTC to Bangkok time", () => {
    expect(fmtTime("2026-12-21T09:05:00Z")).toBe("16:05");
    expect(fmtTime(null)).toBe("-");
  });
  it("crosses the date boundary", () => {
    expect(toLocalInput("2026-12-20T23:30:00Z")).toBe("2026-12-21T06:30");
    expect(todayBkk(new Date("2026-12-20T23:30:00Z"))).toBe("2026-12-21");
  });
  it("builds a month grid starting on Sunday", () => {
    const g = monthGrid(2026, 12); // 1 Dec 2026 is a Tuesday
    expect(g.slice(0, 3)).toEqual([null, null, "2026-12-01"]);
    expect(g.filter(Boolean)).toHaveLength(31);
  });
  it("labels hours", () => {
    expect(hoursLabel(1.5)).toBe("1.5 ชม.");
    expect(hoursLabel(2)).toBe("2 ชม.");
  });
});

describe("buildEditPayload", () => {
  const rec = { status: "present" as const, check_in_at: "2026-12-20T09:00:00Z", check_out_at: "2026-12-20T11:00:00Z", billable_hours: 2, note: null };
  it("sends only changed fields plus reason", () => {
    const body = buildEditPayload(rec, { status: "present", check_in: "2026-12-20T16:00", check_out: "2026-12-20T17:30", hours: "2", note: "" }, "สแกนออกช้า");
    expect(body).toEqual({ reason: "สแกนออกช้า", check_out_at: "2026-12-20T17:30" });
  });
  it("clears hours to null when emptied", () => {
    const body = buildEditPayload(rec, { status: "present", check_in: "2026-12-20T16:00", check_out: "2026-12-20T18:00", hours: "", note: "x" }, "r");
    expect(body).toEqual({ reason: "r", billable_hours: null, note: "x" });
  });
});

describe("buildEditPayload packages", () => {
  const rec = { status: "present" as const, check_in_at: null, check_out_at: null, billable_hours: null, note: null, enrollment_id: 5, fee: null };
  const base = { status: "present" as const, check_in: "", check_out: "", hours: "", note: "" };
  it("unlinks the package and sets a fee", () => {
    expect(buildEditPayload(rec, { ...base, enrollment: "", fee: "350" }, "จ่ายรายครั้ง")).toEqual({ reason: "จ่ายรายครั้ง", enrollment_id: null, fee: 350 });
  });
  it("leaves package untouched when unchanged", () => {
    expect(buildEditPayload(rec, { ...base, enrollment: "5", fee: "" }, "r")).toEqual({ reason: "r" });
  });
});

describe("week helpers", () => {
  it("finds Monday of the week", () => {
    expect(weekStart("2026-12-21")).toBe("2026-12-21"); // Monday
    expect(weekStart("2026-12-27")).toBe("2026-12-21"); // Sunday
    expect(weekStart("2027-01-01")).toBe("2026-12-28"); // across the year
  });
  it("adds days across month ends", () => {
    expect(addDays("2026-12-30", 3)).toBe("2027-01-02");
  });
});

describe("buildEditPayload teacher", () => {
  const rec = { status: "present" as const, check_in_at: null, check_out_at: null, billable_hours: null, note: null, teacher_id: null };
  const base = { status: "present" as const, check_in: "", check_out: "", hours: "", note: "" };
  it("sends teacher_id only when changed", () => {
    expect(buildEditPayload(rec, { ...base, teacher: "" }, "r")).toEqual({ reason: "r" });
    expect(buildEditPayload(rec, { ...base, teacher: "3" }, "r")).toEqual({ reason: "r", teacher_id: 3 });
    expect(buildEditPayload({ ...rec, teacher_id: 3 }, { ...base, teacher: "" }, "r")).toEqual({ reason: "r", teacher_id: null });
  });
});
