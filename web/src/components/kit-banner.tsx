"use client";

import { GpuFit } from "@/components/gpu-fit";
import { Button } from "@/components/ui/button";
import { chip, canInstall, isBusy } from "@/lib/readiness";
import { formatBytes } from "@/lib/format";
import type { Job, Tile } from "@/lib/types";

/** The InfluencerMaxxing 101 kit: the image keeps its natural ratio so her face is never cropped. */
export function KitBanner({
  tile,
  jobs,
  onInstall,
  onOpen,
}: {
  tile: Tile;
  jobs: Job[];
  onInstall: () => void;
  onOpen: () => void;
}) {
  const { label } = chip(tile, jobs);
  const idle = canInstall(tile.readiness);
  const busy = isBusy(tile.readiness);
  return (
    <div className="relative overflow-hidden rounded-2xl bg-background desktop:aspect-banner">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/im101.webp" alt="InfluencerMaxxing 101 kit" className="block h-auto w-full" />
      <div className="flex flex-col justify-center gap-4 bg-surface p-5 desktop:absolute desktop:inset-y-0 desktop:left-0 desktop:w-5/12 desktop:max-w-120 desktop:bg-transparent desktop:py-0 desktop:pl-10">
        <span className="text-body-sm font-medium text-brand">InfluencerMaxxing 101</span>
        <h3 className="text-2xl font-semibold tracking-tight desktop:text-banner">Start your AI influencer in 20 minutes</h3>
        <p className="text-instruction">
          Train her LoRA from one photo, then make photos, 8-slide carousels and videos of her. Already have the kit? Download the models its workflows run on.
        </p>
        <div className="flex flex-wrap gap-2">
          {idle ? (
            <Button onClick={onInstall}>Download kit models · {formatBytes(tile.size)}</Button>
          ) : (
            <Button onClick={onOpen} disabled={busy} variant={tile.readiness === "ready" ? "outline" : "default"}>
              {busy ? label : tile.readiness === "ready" ? "Kit models ready" : label}
            </Button>
          )}
          {tile.about_url && (
            <Button asChild variant="quiet">
              <a href={tile.about_url} target="_blank" rel="noreferrer" className="text-foreground">
                See what&apos;s inside
              </a>
            </Button>
          )}
          <GpuFit fit={tile.gpu_fit} toggle />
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
