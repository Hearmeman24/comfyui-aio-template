import type { Bytes } from "./types";

const GB = 1e9;
const MB = 1e6;

/** "22.1 GB", "412 MB". null means the size is unknown. */
export function formatBytes(n: Bytes, unknown = "size unknown"): string {
  if (n === null) return unknown;
  if (n <= 0) return "0 GB";
  if (n >= 1e12) return `${trim(n / 1e12)} TB`;
  if (n >= 10 * GB) return `${Math.round(n / GB)} GB`;
  if (n >= GB) return `${trim(n / GB)} GB`;
  if (n >= MB) return `${Math.round(n / MB)} MB`;
  return `${Math.max(1, Math.round(n / 1e3))} KB`;
}

function trim(v: number): string {
  return v.toFixed(1).replace(/\.0$/, "");
}

export function formatCount(n: number): string {
  return n.toLocaleString("en-US");
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "";
  if (seconds < 60) return `${Math.max(1, Math.round(seconds))} s`;
  const m = Math.round(seconds / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

/** "just now", "5 min ago", "2 h ago" for an ISO timestamp. */
export function formatAgo(iso: string, now = Date.now()): string {
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000);
  if (s < 45) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}
