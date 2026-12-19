"use client";

import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FamilySettingsButton } from "@/components/family-settings";
import { KitBanner } from "@/components/kit-banner";
import { TileCard } from "@/components/tile-card";
import { TileSheet } from "@/components/tile-sheet";
import { Progress } from "@/components/ui/progress";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { formatAgo, formatBytes } from "@/lib/format";

export function ModelsPage() {
  const { state, act, notify } = useApp();
  const [open, setOpen] = useState<string | null>(null);
  const [gear, setGear] = useState<string | null>(null);
  if (!state) return <ModelsSkeleton />;
  const { volume, gpu, vram_gb, sage } = state.pod;
  const used = volume.total !== null && volume.free !== null ? volume.total - volume.free : null;
  const pct = volume.total && used !== null ? Math.round((used / volume.total) * 100) : 0;
  const openSection = state.sections.find((s) => state.tiles.some((t) => t.id === open && t.section === s.id));

  return (
    <div className="flex flex-col gap-10">
      <div className="flex items-center justify-end gap-3">
        <span className="hidden text-label-md text-muted-foreground tablet:inline">Checked {formatAgo(state.catalogue.loaded_at)}</span>
        <Button
          variant="outline"
          size="sm"
          disabled={state.catalogue.refreshing}
          onClick={async () => {
            let res: { changed: boolean; source_errors: string[] } | null = null;
            if (await act(async () => void (res = await api.refreshCatalogue()))) {
              const r = res as { changed: boolean; source_errors: string[] } | null;
              notify(r?.changed ? "New workflows found" : "Up to date");
              r?.source_errors.forEach((e) => notify(e, "error"));
            }
          }}
        >
          <RefreshCw className={state.catalogue.refreshing ? "animate-spin" : undefined} />
          Check for updates
        </Button>
      </div>
      {state.catalogue.source_errors.length > 0 && (
        <ul className="flex flex-col gap-1 rounded-box bg-surface p-4 text-body-sm text-warning shadow-hairline">
          {state.catalogue.source_errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-box bg-surface px-5 py-3.5 shadow-hairline">
        <div className="flex flex-1 basis-64 flex-col gap-1.5">
          <div className="flex justify-between gap-3 text-label-md text-muted-foreground">
            <span>Network volume · /workspace</span>
            <span>{!volume.present ? "not attached" : volume.free === null || volume.total === null ? "attached" : `${formatBytes(volume.free)} free of ${formatBytes(volume.total)}`}</span>
          </div>
          {volume.total !== null && <Progress value={pct} aria-label="Volume used" className="h-1.5 bg-surface-raised" />}
        </div>
        <div className="text-label-md text-muted-foreground">
          {gpu ?? "GPU not detected"}
          {vram_gb ? ` · ${vram_gb} GB VRAM` : ""}
          {sage ? " · SageAttention on" : ""}
        </div>
      </div>

      {state.sections.map((sec) => {
        const tiles = state.tiles.filter((t) => t.section === sec.id);
        const kit = sec.kit ? tiles[0] : undefined;
        const rest = sec.kit ? tiles.slice(1) : tiles;
        return (
          <section key={sec.id} aria-labelledby={`sec-${sec.id}`} className="flex flex-col gap-4">
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <h2 id={`sec-${sec.id}`} className="text-title-lg">
                {sec.title}
              </h2>
              <div className="flex items-center gap-2">
                <span className="text-label-md text-muted-foreground">{sec.subtitle}</span>
                <FamilySettingsButton section={sec} tiles={state.tiles} open={gear === sec.id} onOpenChange={(o) => setGear(o ? sec.id : null)} />
              </div>
            </div>
            {kit && (
              <KitBanner
                tile={kit}
                jobs={state.jobs}
                onOpen={() => setOpen(kit.id)}
                onInstall={() => void act(() => api.install(kit.id))}
              />
            )}
            {rest.length > 0 && (
              <div className="grid grid-cols-2 gap-3 tablet:grid-cols-fill-md tablet:gap-4">
                {rest.map((t) => (
                  <TileCard key={t.id} tile={t} jobs={state.jobs} onOpen={() => setOpen(t.id)} />
                ))}
              </div>
            )}
          </section>
        );
      })}
      <TileSheet
        tileId={open}
        family={openSection?.title ?? ""}
        onClose={() => setOpen(null)}
        onChangeSettings={
          openSection && openSection.settings.length > 0
            ? () => {
                setOpen(null);
                setGear(openSection.id);
              }
            : undefined
        }
      />
    </div>
  );
}

function ModelsSkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-busy="true" aria-label="Loading models">
      <div className="h-16 rounded-box bg-surface" />
      <div className="grid grid-cols-2 gap-3 tablet:grid-cols-fill-md tablet:gap-4">
        {Array.from({ length: 8 }, (_, i) => (
          <div key={i} className="h-52 rounded-xl bg-surface" />
        ))}
      </div>
    </div>
  );
}
