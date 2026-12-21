import { Badge } from "@/components/ui/badge";
import { fmtQuota, PACKAGE_STATUS, type PackageStatus, type QuotaUnit } from "@/lib/api";

export function PackageBadge({ status, remaining, unit }: { status: PackageStatus; remaining?: number | null; unit?: QuotaUnit | null }) {
  const st = PACKAGE_STATUS[status];
  return (
    <Badge variant={st.variant}>
      {remaining != null && `เหลือ ${fmtQuota(remaining, unit)} · `}{st.label}
    </Badge>
  );
}
