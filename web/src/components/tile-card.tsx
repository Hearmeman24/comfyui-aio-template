import { GpuFit } from "@/components/gpu-fit";
import { Chip } from "@/components/chip";
import { chip, shownSize } from "@/lib/readiness";
import { formatBytes } from "@/lib/format";
import type { Job, Tile } from "@/lib/types";

export function TileCard({ tile, jobs, onOpen }: { tile: Tile; jobs: Job[]; onOpen: () => void }) {
  const c = chip(tile, jobs);
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label={`${tile.title}, ${c.label}`}
      className="flex h-full flex-col rounded-xl border border-border bg-surface text-left transition-colors hover:border-border-strong"
    >
      <div className="relative flex h-32 w-full items-center justify-center rounded-t-xl bg-surface-raised">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`/${tile.logo}.webp`} alt="" className="size-16 rounded-xl shadow-overlay" />
        <span className="absolute top-2 right-2">
          <GpuFit fit={tile.gpu_fit} corner />
        </span>
      </div>
      <div className="flex w-full flex-1 flex-col gap-2 p-4">
        <div className="flex items-baseline justify-between gap-2">
          <span className="min-h-card-title text-title-sm">{tile.title}</span>
          <span className="text-label-md whitespace-nowrap text-muted-foreground" title={shownSize(tile) !== tile.size && tile.size !== null ? `${formatBytes(tile.size)} in total, part of it already on your volume` : undefined}>
            {formatBytes(shownSize(tile), "")}
          </span>
        </div>
        <div className="mt-auto flex items-center">
          <Chip tone={c.tone} className="whitespace-nowrap">{c.label}</Chip>
        </div>
      </div>
    </button>
  );
}
