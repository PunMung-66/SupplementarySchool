import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

/** The uploaded logo, or — when there is none — the school name as text. */
export function SchoolBrand({ className, imgClassName, textClassName, showName }: {
  className?: string; imgClassName?: string; textClassName?: string; showName?: boolean;
}) {
  const { theme } = useTheme();
  const name = theme.school_name || "ครูหมวย";
  return (
    <div className={cn("flex items-center gap-2", className)}>
      {theme.logo_url && <img src={theme.logo_url} alt={name} className={cn("h-9 w-auto max-w-[7rem] object-contain", imgClassName)} />}
      {(!theme.logo_url || showName) && <span className={cn("font-bold text-primary", textClassName)}>{name}</span>}
    </div>
  );
}
