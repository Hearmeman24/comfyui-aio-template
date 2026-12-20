"use client";

import { Button } from "@/components/ui/button";
import { useApp } from "@/lib/app-state";
import { useServiceUrl } from "@/lib/links";
import { cn } from "@/lib/utils";
import type { ComfyProcessState } from "@/generated/states";

export const PAGES = [
  { id: "models", label: "Models" },
  { id: "loras", label: "LoRAs" },
  { id: "outputs", label: "Outputs" },
  { id: "status", label: "Status" },
  { id: "settings", label: "Settings" },
] as const;
export type PageId = (typeof PAGES)[number]["id"];

const COMFY: Record<ComfyProcessState, { label: string; dot: string }> = {
  absent: { label: "not started", dot: "bg-muted-foreground" },
  starting: { label: "starting", dot: "bg-warning" },
  running: { label: "running", dot: "bg-success" },
  stopping: { label: "stopping", dot: "bg-warning" },
  killing: { label: "stopping", dot: "bg-warning" },
  crashed: { label: "crashed", dot: "bg-destructive" },
};

export function Header({ page, onPage }: { page: PageId; onPage: (p: PageId) => void }) {
  const { state } = useApp();
  const comfy = state ? COMFY[state.comfy.state] : null;
  const running = state?.comfy.state === "running";
  const comfyUrl = useServiceUrl(8188);
  return (
    <header className="mx-auto flex w-full max-w-shell flex-wrap items-center justify-between gap-x-4 gap-y-3 px-5 py-5 tablet:px-gutter">
      <div className="flex flex-none items-center gap-2.5 tablet:flex-1 tablet:basis-48">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/hm.webp" alt="HearmemanAI" className="size-8 rounded-md" />
        <div className="text-wordmark whitespace-nowrap">All-in-One</div>
      </div>
      <nav aria-label="Main" className="order-last flex w-full max-w-full justify-center tablet:order-none tablet:w-auto">
        <div className="flex max-w-full gap-0.5 overflow-x-auto tablet:gap-1 rounded-pill bg-surface p-1 tablet:p-1.5 shadow-floating">
          {PAGES.map((p) => (
            <button
              key={p.id}
              type="button"
              aria-current={page === p.id ? "page" : undefined}
              onClick={() => onPage(p.id)}
              className={cn(
                p.id === "settings" && "desktop:hidden",
                "h-control-sm shrink-0 rounded-pill px-2 text-body-sm font-medium whitespace-nowrap tablet:px-4 tablet:text-label-lg",
                page === p.id ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {p.label}
            </button>
          ))}
        </div>
      </nav>
      <div className="flex min-w-0 flex-1 items-center justify-end gap-2 tablet:basis-48">
        {comfy && (
          <span role="status" className="inline-flex desktop:hidden h-hit items-center gap-1.5 rounded-pill bg-surface px-2.5 text-label-md tablet:px-3 text-muted-foreground">
            <span aria-hidden className={cn("size-2 rounded-full", comfy.dot)} />
            <span className="hidden tablet:inline">ComfyUI {comfy.label}</span>
            <span className="sr-only tablet:hidden">ComfyUI {comfy.label}</span>
          </span>
        )}
        {running && comfyUrl ? (
          <Button asChild size="sm" className="desktop:hidden">
            <a href={comfyUrl} target="_blank" rel="noreferrer">
              Open ComfyUI
            </a>
          </Button>
        ) : (
          <Button size="sm" disabled className="desktop:hidden">
            Open ComfyUI
          </Button>
        )}
      </div>
    </header>
  );
}
