"use client";

import { useState } from "react";
import { Tooltip } from "radix-ui";
import { Gpu } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Tile } from "@/lib/types";

type Fit = Tile["gpu_fit"];

/** Small GPU-fit mark (a GPU icon, green fits / amber below) with a hover card. `corner` sits it on a tile's artwork. Shows nothing for untested/unknown. Never blocks anything. */
export function GpuFit({ fit, inline = false, toggle = false, corner = false }: { fit: Fit; inline?: boolean; toggle?: boolean; corner?: boolean }) {
  const [open, setOpen] = useState(false);
  if (fit.status !== "recommended" && fit.status !== "below_recommended") return null;
  const ok = fit.status === "recommended";
  // A GPU icon, not a check mark: a check beside "Ready" read as "this model is ready".
  const Icon = Gpu;
  const tone = ok ? "text-success hover:bg-success/10" : "text-warning hover:bg-warning/10";
  const label = ok ? "Fits this GPU" : "Below recommended";
  const mark = (
    <>
      <Icon aria-hidden className="size-4 shrink-0" />
      {toggle && !ok && <span className="truncate text-label-md font-medium">{label}</span>}
    </>
  );
  // Radix positions the card and flips or shifts it so it never leaves the screen.
  const withCard = (trigger: React.ReactElement) => (
    <Tooltip.Provider delayDuration={100}>
      <Tooltip.Root>
        <Tooltip.Trigger asChild>{trigger}</Tooltip.Trigger>
        <Tooltip.Portal>
          <Tooltip.Content side="top" sideOffset={8} collisionPadding={12} className="z-overlay flex w-64 flex-col gap-1 rounded-lg bg-surface-raised p-3 shadow-modal">
            <span className={cn("flex items-center gap-1.5 text-label-md font-medium", ok ? "text-success" : "text-warning")}>
              <Icon aria-hidden className="size-3.5" />
              {label}
            </span>
            <span className="text-label-md text-instruction">{fit.detail}</span>
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
    </Tooltip.Provider>
  );
  if (toggle) {
    return (
      <div className="flex flex-col gap-1">
        {withCard(
        <button type="button" aria-expanded={open} aria-label={`${label}. ${fit.detail}`} onClick={() => setOpen((o) => !o)} className={cn("inline-flex h-control items-center gap-1.5 rounded-pill px-3 transition-colors", tone)}>
          {mark}
        </button>,
        )}
        {open && <span className="text-label-md text-instruction">{fit.detail}</span>}
      </div>
    );
  }
  return (
    <>
      {withCard(
        <span className={cn("inline-flex size-hit items-center justify-center rounded-pill transition-colors", corner && "bg-surface/80 shadow-overlay", tone)}>
          {mark}
          <span className="sr-only">{`${label}. ${fit.detail}`}</span>
        </span>,
      )}
      {inline && <span className="text-label-md text-muted-foreground">{fit.detail}</span>}
    </>
  );
}
