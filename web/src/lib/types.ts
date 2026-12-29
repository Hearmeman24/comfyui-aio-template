// Types of the HTTP API. Source of truth: internal_docs/contract.md.
import type {
  ComfyProcessState,
  DownloadJobState,
  FileLocation,
  LockState,
  PackInstallState,
  Readiness,
} from "@/generated/states";

export type Bytes = number | null; // null = size unknown
export type LoraSource = "civitai" | "huggingface" | "direct";
export type TokenKind = "hf" | "civitai" | "openrouter";
export type GpuFitStatus = "recommended" | "untested" | "below_recommended" | "unknown";
export type MediaKind = "image" | "video";

export interface Volume {
  present: boolean;
  free: Bytes;
  total: Bytes;
  /** Space used on a network volume whose size df cannot show. */
  used?: Bytes;
}

export interface TileFile {
  name: string;
  size: Bytes;
  location: FileLocation;
  shared_with: string[];
  gated: boolean;
}

export interface PrecisionGroup {
  env: string;
  label: string;
  options: string[];
  selected: string;
  recommended: string;
}

export interface Tile {
  id: string;
  section: string;
  title: string;
  logo: string;
  about_url: string | null;
  /** What to know before installing: disk, RAM, license. */
  note?: string | null;
  readiness: Readiness;
  detail: string | null;
  size: Bytes;
  free_on_uninstall: Bytes;
  /** Bytes not on the volume yet: what Install downloads. */
  download_size?: Bytes;
  workflows: { name: string; path: string }[];
  files: TileFile[];
  precision: PrecisionGroup[];
  packs: string[];
  update_available: boolean;
  gpu_fit: { status: GpuFitStatus; detail: string };
  /** Parts of a kit a user can install on their own; files are names in `files`. Null for other tiles. */
  groups?: { id: string; label: string; files: string[]; installed: boolean }[] | null;
}

export interface Job {
  id: string;
  kind: "model" | "lora";
  name: string;
  state: DownloadJobState;
  done_bytes: number;
  total: Bytes;
  error: string | null;
  tiles: string[];
}

export interface Lora {
  id: string;
  name: string;
  version: string | null;
  file: string;
  size: Bytes;
  base_model: string;
  trigger_words: string[];
  source: LoraSource;
  thumb_url: string | null;
  thumb_kind: MediaKind | null;
  owned: boolean;
  job: string | null;
  description: string[];
  gallery: { url: string; kind: MediaKind }[];
  civitai_url: string | null;
}

export interface LoraVersion {
  id: string;
  name: string;
  base_model: string | null;
  trigger_words: string[];
  size: Bytes;
  file: string;
}

export interface LoraPreview {
  source: LoraSource;
  name: string;
  creator: string | null;
  downloads: number | null;
  thumb_url: string | null;
  thumb_kind: MediaKind | null;
  gallery: { url: string; kind: MediaKind }[];
  description: string[];
  civitai_url: string | null;
  versions: LoraVersion[];
}

export interface FamilySetting {
  kind: "precision";
  env: string;
  label: string;
  options: string[];
  selected: string;
  default: string;
  tiles: string[];
  cleanup: { files: number; size: Bytes } | null;
}

export interface Section {
  id: string;
  title: string;
  subtitle: string;
  kit: boolean;
  settings: FamilySetting[];
}

export interface PackStatus {
  name: string;
  state: PackInstallState | "not_installed" | "installed";
  error: string | null;
}

export interface AppState {
  pod: {
    gpu: string | null;
    vram_gb: number | null;
    sage: boolean;
    volume: Volume;
    container_disk: { free: Bytes; total: Bytes };
  };
  comfy: { state: ComfyProcessState; restart_blocked_reason: string | null; restart_needed: boolean };
  tokens: Record<TokenKind, { set: boolean; last4: string | null }>;
  lock: { state: LockState; other_pods: string[] };
  catalogue: { loaded_at: string; source_errors: string[]; refreshing: boolean };
  sections: Section[];
  tiles: Tile[];
  jobs: Job[];
  packs: PackStatus[];
  loras: Lora[];
}

export interface OutputItem {
  path: string;
  name: string;
  kind: MediaKind;
  size: number;
  mtime: number;
}
