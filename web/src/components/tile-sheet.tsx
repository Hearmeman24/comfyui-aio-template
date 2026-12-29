"use client";

import { useState } from "react";
import { Dialog, DialogDescription, DialogTitle, SheetContent } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { GpuFit } from "@/components/gpu-fit";
import { Chip } from "@/components/chip";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { chip, canInstall, isBusy, isInstalled, keptNote, shownSize } from "@/lib/readiness";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Tile } from "@/lib/types";

const LOCATION: Record<string, string> = { staged: "copying to volume", dangling: "link broken", absent: "" };

export function TileSheet({ tileId, family, onClose, onChangeSettings }: { tileId: string | null; family: string; onClose: () => void; onChangeSettings?: () => void }) {
  const { state } = useApp();
  const tile = state?.tiles.find((t) => t.id === tileId) ?? null;
  return (
    <Dialog open={!!tile} onOpenChange={(o) => !o && onClose()}>
      {tile && state && <SheetBody key={tile.id} tile={tile} family={family} onClose={onClose} onChangeSettings={onChangeSettings} />}
    </Dialog>
  );
}

function SheetBody({ tile, family, onClose, onChangeSettings }: { tile: Tile; family: string; onClose: () => void; onChangeSettings?: () => void }) {
  const { state, act } = useApp();
  const [confirming, setConfirming] = useState(false);
  const [working, setWorking] = useState(false);
  if (!state) return null;
  const installed = isInstalled(tile.readiness);
  const c = chip(tile, state.jobs);
  const otherPods = state.lock.other_pods.length > 0;
  const free = state.pod.volume.free;
  const kept = keptNote(tile, state.tiles);

  const install = async () => {
    setWorking(true);
    const ok = await act(() => api.install(tile.id));
    setWorking(false);
    if (ok) onClose();
  };
  const uninstall = async () => {
    setWorking(true);
    const ok = await act(() => api.uninstall(tile.id, otherPods));
    setWorking(false);
    if (ok) onClose();
  };

  let footnote: string;
  if (tile.detail) footnote = tile.detail;
  else if (tile.readiness === "saving_to_volume") footnote = "Ready to use. Copying to your volume: keep the pod running a few minutes.";
  else if (installed) footnote = confirming ? "" : kept;
  else footnote = free === null ? "" : `${formatBytes(free)} free on the volume.`;

  return (
    <SheetContent aria-describedby={undefined}>
      <div className="flex items-center gap-3.5 pr-12">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`/${tile.logo}.webp`} alt="" className="size-12 rounded-xl" />
        <div className="flex min-w-0 flex-1 flex-col">
          <DialogTitle className="text-title-lg">{tile.title}</DialogTitle>
          <DialogDescription className="text-label-md text-muted-foreground">{family}</DialogDescription>
        </div>
      </div>
      <div className="flex flex-col items-start gap-2">
        <Chip tone={c.tone}>{c.label}</Chip>
        {(tile.gpu_fit.status === "recommended" || tile.gpu_fit.status === "below_recommended") && (
          <div className="flex flex-col gap-1">
            <GpuFit fit={tile.gpu_fit} />
            <span className="text-label-md text-muted-foreground">{tile.gpu_fit.detail}</span>
          </div>
        )}
      </div>

      {tile.note && <p className="text-body-sm">{tile.note}</p>}

      {tile.precision.length > 0 && (
        <p className="text-body-sm">
          Precision: {tile.precision.map((g) => g.selected).join(", ")}
          {onChangeSettings && (
            <>
              {" · "}
              <button type="button" onClick={onChangeSettings} className="text-brand underline-offset-2 hover:underline">
                Change
              </button>
            </>
          )}
        </p>
      )}

      <div className="flex flex-col gap-2">
        <span className="text-label-md text-muted-foreground">Workflows</span>
        {tile.workflows.map((w) => (
          <div key={w.path} className="rounded-lg bg-surface-raised px-3 py-2.5">
            {w.name}
          </div>
        ))}
      </div>

      <div className="flex flex-col gap-2">
        <span className="text-label-md text-muted-foreground">Models</span>
        {tile.files.map((f) => {
          const note = [f.shared_with.length ? "shared" : "", f.gated ? "gated" : "", installed ? LOCATION[f.location] : ""].filter(Boolean).join(" · ");
          return (
            <div key={f.name} className="flex justify-between gap-3 border-b border-border py-1.5 text-body-sm">
              <span className="wrap-anywhere">{f.name}</span>
              <span className="text-right whitespace-nowrap text-muted-foreground">
                {formatBytes(f.size, "?")}
                {note && ` · ${note}`}
              </span>
            </div>
          );
        })}
      </div>

      <div className="mt-auto flex flex-col gap-2.5">
        {footnote && <span className={cn("text-label-md", tile.detail ? "text-warning" : "text-muted-foreground")}>{footnote}</span>}
        {confirming ? (
          <div className="flex flex-col gap-2.5 rounded-xl bg-background p-3.5">
            <span className="text-body-sm">
              {otherPods ? "Another pod is using this volume. " : ""}Uninstall {tile.title}? This frees {tile.free_on_uninstall === 0 ? "no space" : formatBytes(tile.free_on_uninstall)}. {kept}
            </span>
            <div className="flex gap-2">
              <Button variant="outline" className="flex-1" onClick={() => setConfirming(false)}>
                Keep it
              </Button>
              <Button variant="destructive" className="flex-1" disabled={working} onClick={() => void uninstall()}>
                Uninstall
              </Button>
            </div>
          </div>
        ) : (
          <>
            {tile.update_available && (
              <Button variant="outline" disabled={working} onClick={() => void act(() => api.update(tile.id))}>
                Update
              </Button>
            )}
            {installed ? (
              <Button size="default" className="h-12 text-body-md" onClick={() => setConfirming(true)}>
                {tile.free_on_uninstall === 0 ? "Uninstall" : `Uninstall · frees ${formatBytes(tile.free_on_uninstall)}`}
              </Button>
            ) : (
              <Button
                className="h-12 text-body-md"
                disabled={working || !canInstall(tile.readiness)}
                onClick={() => void install()}
              >
                {isBusy(tile.readiness) ? c.label : `Install · ${formatBytes(shownSize(tile))}`}
              </Button>
            )}
          </>
        )}
      </div>
    </SheetContent>
  );
}
