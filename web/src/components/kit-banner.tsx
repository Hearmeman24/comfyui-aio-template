"use client";

import { useState } from "react";
import { Check, CircleCheck, Download, ExternalLink } from "lucide-react";
import { GpuFit } from "@/components/gpu-fit";
import { Button } from "@/components/ui/button";
import { chip, canInstall, isBusy } from "@/lib/readiness";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Job, Tile } from "@/lib/types";

/** The InfluencerMaxxing 101 kit. The crop keeps her whole face; the text sits centred on the dark left side.
 *  A user picks which parts of the kit to download. */
export function KitBanner({
  tile,
  jobs,
  onInstall,
  onOpen,
}: {
  tile: Tile;
  jobs: Job[];
  onInstall: (groups?: string[]) => void;
  onOpen: () => void;
}) {
  const groups = tile.groups ?? [];
  const [picked, setPicked] = useState<Set<string>>(() => new Set(groups.filter((g) => !g.installed).map((g) => g.id)));
  const { label } = chip(tile, jobs);
  const busy = isBusy(tile.readiness);
  const pending = groups.filter((g) => !g.installed);
  const idle = canInstall(tile.readiness) || (!busy && pending.length > 0 && groups.length > 0);
  const chosen = pending.filter((g) => picked.has(g.id));
  // Parts share files (the H3 text encoder), so sum each file once; files already on disk cost nothing.
  const sizeOf = (names: string[]) => {
    const want = new Set(names);
    let total = 0;
    for (const f of tile.files) if (want.has(f.name) && f.location === "absent") total += f.size ?? 0;
    return total;
  };
  const size = groups.length ? sizeOf(chosen.flatMap((g) => g.files)) : tile.size;
  const toggle = (id: string) =>
    setPicked((p) => {
      const n = new Set(p);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  return (
    <div className="relative overflow-hidden rounded-2xl bg-surface desktop:flex desktop:min-h-banner desktop:items-center desktop:bg-background">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/im101.webp" alt="InfluencerMaxxing 101 kit" className="block aspect-banner w-full object-cover object-right desktop:absolute desktop:inset-0 desktop:aspect-auto desktop:h-full" />
      <div aria-hidden className="absolute inset-0 hidden bg-linear-to-r from-background via-background/80 to-transparent desktop:block" />
      <div className="relative flex flex-col gap-3 p-5 desktop:w-3/5 desktop:max-w-140 desktop:py-7 desktop:pl-9">
        <span className="text-label-md font-medium text-brand">InfluencerMaxxing 101</span>
        <h3 className="text-2xl font-semibold tracking-tight">Start your AI influencer in 20 minutes</h3>
        <p className="text-body-sm text-instruction">Already have the kit? Pick the parts you use and download their models.</p>

        {groups.length > 0 && (
          <div role="group" aria-label="Kit parts" className="flex flex-wrap gap-2">
            {groups.map((g) => {
              const on = g.installed || picked.has(g.id);
              return (
                <button
                  key={g.id}
                  type="button"
                  role="checkbox"
                  aria-checked={on}
                  disabled={g.installed || busy}
                  onClick={() => toggle(g.id)}
                  className={cn(
                    "inline-flex h-control-sm items-center gap-2 rounded-pill border px-3 text-label-md font-medium transition-colors disabled:cursor-default",
                    g.installed
                      ? "border-success/40 bg-success/10 text-success"
                      : on
                        ? "border-brand bg-brand/10 text-foreground hover:bg-brand/20"
                        : "border-border-strong text-muted-foreground hover:bg-surface-raised hover:text-foreground",
                  )}
                >
                  <span className={cn("inline-flex size-4 items-center justify-center rounded-sm border", on ? "border-transparent bg-brand text-primary-foreground" : "border-border-strong", g.installed && "bg-success")}>
                    {on && <Check aria-hidden className="size-3" strokeWidth={3} />}
                  </span>
                  {g.label}
                  <span className="font-normal text-muted-foreground">{g.installed ? "Installed" : formatBytes(sizeOf(g.files))}</span>
                </button>
              );
            })}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2">
          {idle ? (
            <Button onClick={() => onInstall(groups.length ? chosen.map((g) => g.id) : undefined)} disabled={groups.length > 0 && chosen.length === 0}>
              <Download />
              {groups.length && chosen.length === 0 ? "Pick a part" : `Download · ${formatBytes(size)}`}
            </Button>
          ) : (
            <Button onClick={onOpen} disabled={busy} variant={tile.readiness === "ready" ? "outline" : "default"}>
              {tile.readiness === "ready" && <CircleCheck className="text-success" />}
              {busy ? label : tile.readiness === "ready" ? "Kit models ready" : label}
            </Button>
          )}
          {tile.about_url && (
            <Button asChild variant="quiet">
              <a href={tile.about_url} target="_blank" rel="noreferrer" className="text-foreground">
                See what&apos;s inside
                <ExternalLink className="size-3.5 text-muted-foreground" />
              </a>
            </Button>
          )}
          <GpuFit fit={tile.gpu_fit} />
          {!idle && (
            <Button variant="ghost" onClick={onOpen}>
              Details
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
