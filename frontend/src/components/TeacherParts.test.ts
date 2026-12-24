import { partsBody } from "@/components/TeacherParts";
import { checkinLabel, copyBody } from "@/components/CheckinCopyMove";
import type { Attendance } from "@/lib/api";

describe("teacher parts", () => {
  it("builds the parts on the day, and refuses incomplete rows", () => {
    expect(partsBody("2026-12-20", [{ teacher: "3", from: "17:00", to: "18:00" }, { teacher: "4", from: "18:00", to: "19:00" }]))
      .toEqual({ parts: [
        { teacher_id: 3, start_at: "2026-12-20T17:00:00", end_at: "2026-12-20T18:00:00" },
        { teacher_id: 4, start_at: "2026-12-20T18:00:00", end_at: "2026-12-20T19:00:00" },
      ] });
    expect("error" in partsBody("2026-12-20", [{ teacher: "", from: "17:00", to: "18:00" }])).toBe(true);
    expect("error" in partsBody("2026-12-20", [{ teacher: "3", from: "18:00", to: "17:00" }])).toBe(true);
    expect("error" in partsBody("2026-12-20", [])).toBe(true);
  });
});

describe("copy check-in", () => {
  const src = {
    id: 9, student_id: 5, attend_date: "2026-12-14", status: "present", enrollment_id: 7, pay_per_visit: false,
    check_in_at: "2026-12-14T09:00:00Z", check_out_at: "2026-12-14T10:00:00Z", course_name: "คณิต", teacher_name: "หมวย",
    unassigned: false,
  } as unknown as Attendance;
  it("copies course, status and times to the new day", () => {
    expect(copyBody(src, "2026-12-21", "16:00", "17:00", "2", null)).toEqual({
      student_id: 5, attend_date: "2026-12-21", status: "present", enrollment_id: 7, no_package: false,
      check_in_at: "2026-12-21T16:00:00", check_out_at: "2026-12-21T17:00:00", teacher_id: 2, teachers: null,
    });
  });
  it("labels a check-in for the calendar", () => {
    expect(checkinLabel(src)).toBe("16:00–17:00 คณิต · ครูหมวย");
  });
});
