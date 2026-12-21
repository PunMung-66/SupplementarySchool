import { useEffect, useState } from "react";
import { Search, X } from "lucide-react";
import { cn } from "@/lib/utils";

/** Search input that reports its value after the user stops typing (the list reloads from the server). */
export function SearchBox({ onSearch, placeholder = "Search…", className, delay = 250 }: {
  onSearch: (q: string) => void; placeholder?: string; className?: string; delay?: number;
}) {
  const [value, setValue] = useState("");
  useEffect(() => {
    const t = window.setTimeout(() => onSearch(value.trim()), delay);
    return () => window.clearTimeout(t);
  }, [value, delay, onSearch]);
  return (
    <div className={cn("relative w-full max-w-xs", className)}>
      <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
      <input value={value} onChange={(e) => setValue(e.target.value)} placeholder={placeholder} aria-label="Search"
        className="h-9 w-full rounded-md border border-border bg-card pl-8 pr-8 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40" />
      {value && (
        <button type="button" onClick={() => setValue("")} className="absolute right-2 top-2.5 text-muted-foreground hover:text-foreground" aria-label="Clear search">
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}
