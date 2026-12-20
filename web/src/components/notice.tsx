import { CircleAlert, Info, TriangleAlert } from "lucide-react";
import { cn } from "@/lib/utils";

type Tone = "warning" | "error" | "info";

const TONES: Record<Tone, { box: string; icon: string; Icon: typeof Info }> = {
  warning: { box: "bg-warning/10 shadow-hairline", icon: "text-warning", Icon: TriangleAlert },
  error: { box: "bg-destructive/10 shadow-hairline", icon: "text-destructive", Icon: CircleAlert },
  info: { box: "bg-info/10 shadow-hairline", icon: "text-info", Icon: Info },
};

/** One tinted notice: icon, a short bold title, the explanation, and an optional action on the right. */
export function Notice({
  tone,
  title,
  children,
  action,
  role = "status",
}: {
  tone: Tone;
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
  role?: "status" | "alert";
}) {
  const t = TONES[tone];
  return (
    <div role={role} className={cn("flex flex-wrap items-center gap-x-4 gap-y-3 rounded-box p-4", t.box)}>
      <t.Icon aria-hidden className={cn("size-5 shrink-0 self-start", t.icon)} />
      <div className="flex min-w-0 flex-1 basis-64 flex-col gap-0.5">
        <span className="text-body-md font-medium text-foreground">{title}</span>
        {children && <span className="text-body-sm text-instruction">{children}</span>}
      </div>
      {action}
    </div>
  );
}
