import { useEffect, useState } from "react";
import { api, type Teacher } from "./api";

/** Active teachers for pickers. */
export function useTeachers(): Teacher[] {
  const [list, setList] = useState<Teacher[]>([]);
  useEffect(() => { api<Teacher[]>("/api/teachers?active_only=true").then(setList).catch(() => {}); }, []);
  return list;
}
