import { act, renderHook } from "@testing-library/react";
import { useState } from "react";
import { clearAllDrafts, DRAFT_TTL_MS, loadDraft, saveDraft, useFormDraft } from "./draft";

function useForm(key: string | null, init = { name: "" }) {
  const [f, setF] = useState(init);
  const draft = useFormDraft(key, f, setF);
  return { f, setF, draft };
}

beforeEach(() => localStorage.clear());

test("typing saves a draft that comes back when the form is opened again", () => {
  const a = renderHook(() => useForm("student:new"));
  expect(a.result.current.draft.restored).toBe(false);
  act(() => a.result.current.setF({ name: "น้องเอ" }));
  a.unmount();  // Cancel / close / page change
  const b = renderHook(() => useForm("student:new"));
  expect(b.result.current.f).toEqual({ name: "น้องเอ" });
  expect(b.result.current.draft.restored).toBe(true);
});

test("an untouched form stores nothing", () => {
  const a = renderHook(() => useForm("course:new"));
  a.unmount();
  expect(localStorage.length).toBe(0);
  const b = renderHook(() => useForm("course:new"));
  expect(b.result.current.draft.restored).toBe(false);
});

test("a successful save clears the draft", () => {
  const a = renderHook(() => useForm("student:new"));
  act(() => a.result.current.setF({ name: "x" }));
  act(() => a.result.current.draft.clear());
  a.unmount();
  expect(loadDraft("student:new")).toBeNull();
});

test("ล้างฟอร์ม puts the form back as opened and forgets the draft", () => {
  saveDraft("student:new", { name: "old" });
  const a = renderHook(() => useForm("student:new"));
  expect(a.result.current.f.name).toBe("old");
  act(() => a.result.current.draft.discard());
  expect(a.result.current.f.name).toBe("");
  expect(a.result.current.draft.restored).toBe(false);
  expect(loadDraft("student:new")).toBeNull();
});

test("drafts expire after 7 days", () => {
  const now = Date.now();
  saveDraft("k", { name: "old" }, now - DRAFT_TTL_MS - 1000);
  expect(loadDraft("k", now)).toBeNull();
  expect(localStorage.length).toBe(0);
  saveDraft("k", { name: "new" }, now - DRAFT_TTL_MS + 60_000);
  expect(loadDraft("k", now)?.data).toEqual({ name: "new" });
});

test("Log out wipes every draft and nothing else", () => {
  saveDraft("a", { name: "1" });
  saveDraft("b", { name: "2" });
  localStorage.setItem("km:scan-mirror", "1");
  clearAllDrafts();
  expect(loadDraft("a")).toBeNull();
  expect(loadDraft("b")).toBeNull();
  expect(localStorage.getItem("km:scan-mirror")).toBe("1");
});

test("drafts are per form: editing one student doesn't fill another", () => {
  const a = renderHook(() => useForm("student:edit:1", { name: "A" }));
  act(() => a.result.current.setF({ name: "A2" }));
  a.unmount();
  const b = renderHook(() => useForm("student:edit:2", { name: "B" }));
  expect(b.result.current.f.name).toBe("B");
  const c = renderHook(() => useForm(null));
  act(() => c.result.current.setF({ name: "zz" }));
  expect(localStorage.length).toBe(1);
});
