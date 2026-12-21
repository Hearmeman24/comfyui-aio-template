import type { Readiness } from "@/generated/states";
import type { Bytes, Job, Tile } from "./types";

export type Tone = "brand" | "success" | "warning" | "info" | "destructive" | "muted";

const LABEL: Record<Readiness, string> = {
  not_installed: "Not installed",
  queued: "Queued",
  downloading: "Downloading",
  saving_to_volume: "Ready · saving to volume",
  ready: "Ready",
  missing_files: "Files missing",
  needs_pack: "Installing nodes",
  needs_restart: "Restart to load nodes",
  needs_token: "Needs token",
  update_available: "Update available",
  unsupported: "Not supported",
  failed: "Failed",
};

const TONE: Record<Readiness, Tone> = {
  not_installed: "muted",
  queued: "brand",
  downloading: "brand",
  saving_to_volume: "success",
  ready: "success",
  missing_files: "warning",
  needs_pack: "warning",
  needs_restart: "warning",
  needs_token: "warning",
  update_available: "info",
  unsupported: "muted",
  failed: "destructive",
};

/** The tile's share of its running jobs, 0-100, or null when there is nothing to measure. */
export function tilePercent(tile: Tile, jobs: Job[]): number | null {
  const mine = jobs.filter((j) => j.tiles.includes(tile.id) && j.total);
  const total = mine.reduce((a, j) => a + (j.total ?? 0), 0);
  if (!total) return null;
  return Math.round((mine.reduce((a, j) => a + Math.min(j.done_bytes, j.total ?? 0), 0) / total) * 100);
}

export function chip(tile: Tile, jobs: Job[]): { label: string; tone: Tone } {
  let label = LABEL[tile.readiness];
  if (tile.readiness === "downloading") {
    const pct = tilePercent(tile, jobs);
    if (pct !== null) label = `Downloading ${pct}%`;
  }
  if (tile.readiness === "needs_token") label = tile.files.some((f) => f.gated) ? "Needs HF token" : label;
  return { label, tone: TONE[tile.readiness] };
}

/** Files are on this pod (or being copied to the volume): the tile can be uninstalled. */
export const isInstalled = (r: Readiness) =>
  r === "ready" || r === "needs_restart" || r === "update_available" || r === "saving_to_volume" || r === "needs_pack";

/** The tile can start (or restart) a download now. */
export const canInstall = (r: Readiness) => r === "not_installed" || r === "failed" || r === "missing_files";

export const isBusy = (r: Readiness) => r === "queued" || r === "downloading";

/** Which of the tile's models stay after an uninstall, and why. Empty when they all go. */
export function keptNote(tile: Tile, tiles: Tile[]): string {
  const shared = tile.files.filter((f) => f.shared_with.length > 0);
  const nothingFreed = tile.free_on_uninstall === 0;
  if (!shared.length) return nothingFreed ? "Its models stay: they were here before you installed this." : "";
  if (nothingFreed && shared.length < tile.files.length) return "Its models stay: other tiles use them, or they were here before.";
  const users = [...new Set(shared.flatMap((f) => f.shared_with))].map((id) => tiles.find((t) => t.id === id)?.title ?? id);
  const names = users.length > 3 ? [...users.slice(0, 2), `${users.length - 2} more`] : users;
  const list = names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  return `${nothingFreed ? "Its" : "Shared"} models stay: ${list} ${users.length === 1 ? "uses" : "use"} them.`;
}

/** What a tile card shows: what Install would download before it is installed, else its full size. */
export function shownSize(tile: Tile): Bytes {
  return tile.readiness === "not_installed" && tile.download_size !== undefined ? tile.download_size : tile.size;
}
