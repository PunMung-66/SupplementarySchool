import { useMemo, useState } from "react";
import { FileSpreadsheet, Printer } from "lucide-react";
import { presetRange, RANGE_LABEL, type RangePreset } from "@/lib/range";
import { Button } from "@/components/ui/button";
import { DateInput, Select } from "@/components/ui/input";
import { SearchBox } from "@/components/SearchBox";

/** Date range (presets or custom) + search + Excel / print, shared by every report table. */
export function useReportRange() {
  const [preset, setPreset] = useState<RangePreset>("this_month");
  const [custom, setCustom] = useState<[string, string]>(() => presetRange("this_month"));
  const [start, end] = useMemo(() => (preset === "custom" ? custom : presetRange(preset)), [preset, custom]);
  return { preset, setPreset, custom, setCustom, start, end };
}

export function ReportToolbar({ range, onSearch, excelUrl, searchPlaceholder, before }: {
  range: ReturnType<typeof useReportRange>; onSearch: (q: string) => void; excelUrl: string; searchPlaceholder?: string;
  before?: React.ReactNode;
}) {
  const { preset, setPreset, custom, setCustom } = range;
  return (
    <div className="no-print flex flex-wrap items-center gap-2">
      {before}
      <SearchBox onSearch={onSearch} placeholder={searchPlaceholder} />
      <Select value={preset} onChange={(e) => setPreset(e.target.value as RangePreset)} className="w-36" aria-label="Date range">
        {Object.entries(RANGE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </Select>
      {preset === "custom" && (
        <>
          <DateInput value={custom[0]} onChange={(v) => v && setCustom([v, custom[1]])} className="w-40" />
          <span className="text-muted-foreground">–</span>
          <DateInput value={custom[1]} onChange={(v) => v && setCustom([custom[0], v])} className="w-40" />
        </>
      )}
      <div className="ml-auto flex gap-2">
        <Button variant="outline" asChild><a href={excelUrl}><FileSpreadsheet className="h-4 w-4" />Excel</a></Button>
        <Button variant="outline" onClick={() => window.print()}><Printer className="h-4 w-4" />Print</Button>
      </div>
    </div>
  );
}
