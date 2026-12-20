"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { formatBytes, formatDuration } from "@/lib/format";
import type { Job } from "@/lib/types";

function meta(j: Job): { text: string; error: boolean } {
  switch (j.state) {
    case "queued":
      return { text: "Queued", error: false };
    case "running":
      return { text: `${formatBytes(j.done_bytes)}${j.total ? ` of ${formatBytes(j.total)}` : ""}`, error: false };
    case "done":
      return { text: "Done", error: false };
    case "cancelled":
      return { text: "Cancelled", error: false };
    case "failed":
      return { text: j.error ?? "The download failed.", error: true };
  }
}

export function DownloadsTray() {
  const { state, act, speed } = useApp();
  const [open, setOpen] = useState(false);
  if (!state) return null;
  const { jobs, comfy } = state;
  if (jobs.length === 0 && !comfy.restart_needed) return null;

  const active = jobs.filter((j) => j.state === "running" || j.state === "queued");
  const failed = jobs.filter((j) => j.state === "failed");
  const left = active.reduce((a, j) => a + Math.max(0, (j.total ?? j.done_bytes) - j.done_bytes), 0);
  const eta = speed > 1e5 ? formatDuration(left / speed) : "";

  let title = "Downloads";
  let sub = "";
  if (active.length) {
    title = `Downloading · ${jobs.length - active.filter((j) => !(j.total && j.done_bytes >= j.total)).length} of ${jobs.length} done`;
    sub = [`${formatBytes(left)} left`, speed > 1e5 ? `${formatBytes(speed)}/s` : "", eta ? `${eta} to go` : ""].filter(Boolean).join(" · ");
  } else if (failed.length) {
    title = `${failed.length} ${failed.length === 1 ? "download" : "downloads"} failed`;
    sub = "Open the list to retry.";
  } else if (jobs.length) {
    title = "Downloads finished";
  } else {
    title = "ComfyUI needs a restart";
  }

  return (
    <div className="fixed right-5 bottom-5 z-tray desktop:right-panel-tray w-[calc(100%-2.5rem)] max-w-tray overflow-hidden rounded-box bg-surface-raised shadow-tray">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-3 px-4 py-3.5 text-left"
      >
        <span className="flex flex-col">
          <span className="font-medium">{title}</span>
          {sub && <span className="text-label-md text-muted-foreground">{sub}</span>}
        </span>
        <span className="flex items-center gap-1 text-muted-foreground">
          <span className="text-label-md">{open ? "Hide" : "Show"}</span>
          {open ? <ChevronDown className="size-4" /> : <ChevronUp className="size-4" />}
        </span>
      </button>
      {open && (
        <div className="flex max-h-80 flex-col overflow-y-auto border-t border-border">
          {jobs.map((j) => {
            const m = meta(j);
            const pct = j.total ? Math.round((j.done_bytes / j.total) * 100) : 0;
            return (
              <div key={j.id} className="flex flex-col gap-1.5 border-b border-border px-4 py-3">
                <div className="flex items-start justify-between gap-3 text-body-sm">
                  <span className="wrap-anywhere">
                    {j.name}
                    {j.kind === "lora" && " (LoRA)"}
                  </span>
                  {(j.state === "queued" || j.state === "running") && (
                    <Button variant="quiet" size="xs" onClick={() => void act(() => api.cancelJob(j.id))}>
                      Cancel
                    </Button>
                  )}
                  {(j.state === "failed" || j.state === "cancelled") && (
                    <Button variant="quiet" size="xs" onClick={() => void act(() => api.retryJob(j.id))}>
                      Retry
                    </Button>
                  )}
                </div>
                {j.state !== "cancelled" && <Progress value={j.state === "done" ? 100 : pct} tone={j.state === "failed" ? "destructive" : j.state === "done" ? "success" : "brand"} aria-label={`${j.name} progress`} />}
                <span className={m.error ? "text-label-md text-destructive-hover" : "text-label-md text-muted-foreground"}>{m.text}</span>
              </div>
            );
          })}
          {comfy.restart_needed && (
            <div className="flex items-center justify-between gap-3 bg-surface px-4 py-3">
              <span className="text-label-md text-warning">Restart ComfyUI to load new nodes.</span>
              <Button size="xs" variant="outline" disabled={!!comfy.restart_blocked_reason || comfy.state !== "running"} title={comfy.restart_blocked_reason ?? undefined} onClick={() => void act(() => api.restartComfy())}>
                {comfy.restart_blocked_reason ? "Restart after queue" : "Restart"}
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
