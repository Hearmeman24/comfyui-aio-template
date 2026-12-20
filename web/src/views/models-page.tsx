"use client";

import { useState } from "react";
import { FamilySettingsButton } from "@/components/family-settings";
import { KitBanner } from "@/components/kit-banner";
import { Notice } from "@/components/notice";
import { TileCard } from "@/components/tile-card";
import { TileSheet } from "@/components/tile-sheet";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";

export function ModelsPage() {
  const { state, act } = useApp();
  const [open, setOpen] = useState<string | null>(null);
  const [gear, setGear] = useState<string | null>(null);
  if (!state) return <ModelsSkeleton />;
  const openSection = state.sections.find((s) => state.tiles.some((t) => t.id === open && t.section === s.id));

  return (
    <div className="flex flex-col gap-10">
      {state.catalogue.source_errors.length > 0 && (
        <Notice tone="warning" title="Some workflow sources couldn't be checked">
          {state.catalogue.source_errors.join(" ")}
        </Notice>
      )}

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
                <FamilySettingsButton section={sec} tiles={state.tiles} open={gear === sec.id} onOpenChange={(o) => setGear(o ? sec.id : null)} />
              </div>
            </div>
            {kit && (
              <KitBanner
                tile={kit}
                jobs={state.jobs}
                onOpen={() => setOpen(kit.id)}
                onInstall={(groups) => void act(() => api.install(kit.id, groups))}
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
