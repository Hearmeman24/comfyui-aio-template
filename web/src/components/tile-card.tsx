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
      className="flex flex-col rounded-xl border border-border bg-surface text-left transition-colors hover:border-border-strong"
    >
      <div className="flex h-32 w-full items-center justify-center rounded-t-xl bg-surface-raised">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`/${tile.logo}.webp`} alt="" className="size-16 rounded-xl shadow-overlay" />
      </div>
      <div className="flex w-full flex-col gap-2 p-4">
        <div className="flex items-baseline justify-between gap-2">
          <span className="text-title-sm">{tile.title}</span>
          <span className="text-label-md whitespace-nowrap text-muted-foreground" title={shownSize(tile) !== tile.size && tile.size !== null ? `${formatBytes(tile.size)} in total, part of it already on your volume` : undefined}>
            {formatBytes(shownSize(tile), "")}
          </span>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1.5">
          <Chip tone={c.tone}>{c.label}</Chip>
          <GpuFit fit={tile.gpu_fit} />
        </div>
      </div>
    </button>
  );
}
