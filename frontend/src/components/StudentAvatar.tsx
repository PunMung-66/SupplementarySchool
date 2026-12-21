import { UserRound } from "lucide-react";
import { cn } from "@/lib/utils";

export function StudentAvatar({ url, className }: { url: string | null | undefined; className?: string }) {
  if (url) return <img src={url} alt="" className={cn("rounded-lg object-cover", className)} />;
  return (
    <div className={cn("flex items-center justify-center rounded-lg bg-muted text-muted-foreground", className)}>
      <UserRound className="h-1/2 w-1/2" />
    </div>
  );
}
