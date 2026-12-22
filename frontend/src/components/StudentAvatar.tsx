import { UserRound } from "lucide-react";
import { cn } from "@/lib/utils";

export function StudentAvatar({ url, className, round }: { url: string | null | undefined; className?: string; round?: boolean }) {
  const shape = round ? "rounded-full" : "rounded-lg";
  if (url) return <img src={url} alt="" className={cn(shape, "object-cover", className)} />;
  return (
    <div className={cn("flex items-center justify-center bg-muted text-muted-foreground", shape, className)}>
      <UserRound className="h-1/2 w-1/2" />
    </div>
  );
}
