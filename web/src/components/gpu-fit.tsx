"use client";

import { useState } from "react";
import { CircleCheck, Info } from "lucide-react";
import type { Tile } from "@/lib/types";

type Fit = Tile["gpu_fit"];

/** Small GPU-fit mark. Shows nothing for untested/unknown. Never blocks anything. */
export function GpuFit({ fit, inline = false, toggle = false }: { fit: Fit; inline?: boolean; toggle?: boolean }) {
  const [open, setOpen] = useState(false);
  if (fit.status !== "recommended" && fit.status !== "below_recommended") return null;
  const ok = fit.status === "recommended";
  const Icon = ok ? CircleCheck : Info;
  const tone = ok ? "text-success" : "text-muted-foreground";
  const label = ok ? "Fits this GPU" : "Below recommended";
  const mark = (
    <>
      <Icon aria-hidden className="size-4 shrink-0" />
      {!ok && <span className="text-label-md font-medium">{label}</span>}
    </>
  );
  if (toggle) {
    return (
      <div className="flex flex-col gap-1">
        <button type="button" aria-expanded={open} aria-label={`${label}. ${fit.detail}`} title={fit.detail} onClick={() => setOpen((o) => !o)} className={`inline-flex h-control items-center gap-1.5 rounded-pill px-2 ${tone}`}>
          {mark}
        </button>
        {open && <span className="text-label-md text-instruction">{fit.detail}</span>}
      </div>
    );
  }
  return (
    <>
      <span title={fit.detail} className={`inline-flex items-center gap-1.5 ${tone}`}>
        {mark}
        <span className="sr-only">{ok ? `${label}. ${fit.detail}` : fit.detail}</span>
      </span>
      {inline && <span className="text-label-md text-muted-foreground">{fit.detail}</span>}
    </>
  );
}
