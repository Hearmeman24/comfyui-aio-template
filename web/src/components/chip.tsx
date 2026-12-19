import { cn } from "@/lib/utils";
import type { Tone } from "@/lib/readiness";

const TONES: Record<Tone, string> = {
  brand: "bg-brand/10 text-brand",
  success: "bg-success/10 text-success",
  warning: "bg-warning/10 text-warning",
  info: "bg-info/10 text-info",
  destructive: "bg-destructive/10 text-destructive",
  muted: "bg-surface-raised text-muted-foreground",
};

export function Chip({ tone, className, children }: { tone: Tone; className?: string; children: React.ReactNode }) {
  return (
    <span className={cn("inline-flex h-hit items-center self-start rounded-pill px-2.5 text-label-md font-medium", TONES[tone], className)}>
      {children}
    </span>
  );
}
