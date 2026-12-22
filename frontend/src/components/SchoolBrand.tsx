import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

/** Round logo followed by the school name (or only the name when no logo is uploaded). */
export function SchoolBrand({ className, imgClassName, textClassName, hideName }: {
  className?: string; imgClassName?: string; textClassName?: string; hideName?: boolean;
}) {
  const { theme } = useTheme();
  const name = theme.school_name || "ครูหมวย";
  return (
    <div className={cn("flex min-w-0 items-center gap-2", className)}>
      {theme.logo_url && <img src={theme.logo_url} alt="" className={cn("h-10 w-10 shrink-0 rounded-full object-cover", imgClassName)} />}
      {(!theme.logo_url || !hideName) && <span className={cn("min-w-0 font-bold leading-tight text-primary", textClassName)}>{name}</span>}
    </div>
  );
}
