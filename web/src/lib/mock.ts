// Mock backend for NEXT_PUBLIC_AIO_MOCK=1. Answers every endpoint of internal_docs/contract.md from in-memory
// fixtures and moves jobs along in real time. Scenario switches, read from the page URL:
//   ?mock=novolume   no network volume   ?mock=starting   ComfyUI is starting   ?mock=otherpod   another pod holds the volume
import type { ComfyProcessState, DownloadJobState, Readiness } from "@/generated/states";
import type {
  AppState,
  FamilySetting,
  Bytes,
  Job,
  Lora,
  LoraPreview,
  OutputItem,
  Tile,
  TileFile,
  TokenKind,
} from "./types";

const GB = 1e9;
const MB = 1e6;
const KIT_URL = "https://hearmemanai.com/influencer-maxxing/?utm_source=runpod&utm_medium=aio-template&utm_campaign=im101";

function scenario(): string[] {
  if (typeof window === "undefined") return [];
  return (new URLSearchParams(window.location.search).get("mock") ?? "").split(",");
}

class MockError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

// ---- Fixtures: tiles --------------------------------------------------------------------------------

const f = (name: string, gb: number, shared: string[] = [], gated = false, location: TileFile["location"] = "absent"): TileFile => ({
  name,
  size: Math.round(gb * GB),
  location,
  shared_with: shared,
  gated,
});

const MM_SHARED = (other: string) => [
  f("qwen3vl_32b_minimax_h3_int8_convrot.safetensors", 33.4, [other]),
  f("minimax_h3_video_vae_fp16.safetensors", 1.2, [other]),
  f("minimax_h3_audio_vae_fp32.safetensors", 0.4, [other]),
];
const FL2VA_FILES = [f("minimax_h3_fl2va_pruned_int8_convrot.safetensors", 22.1), ...MM_SHARED("minimax-ref2va")];
const REF2VA_FILES = [f("minimax_h3_ref2va_pruned_int8_convrot.safetensors", 22.1), f("taeh3.safetensors", 0.2), ...MM_SHARED("minimax-fl2va")];
const MM_IMAGE_FILES = [f("minimax_h3_image_int8_convrot.safetensors", 18.2), ...MM_SHARED("minimax-fl2va").slice(0, 1)];
const QWEN_FILES = [
  f("qwen_image_2512_bf16.safetensors", 20.4),
  f("qwen_2.5_vl_7b_fp8_scaled.safetensors", 9.4, ["qwen-image-edit", "qwen-image-2-1"]),
  f("qwen_image_vae.safetensors", 0.25, ["qwen-image-edit", "qwen-image-2-1"]),
];
const WAN_FILES = [
  f("wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors", 14.3),
  f("wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors", 14.3),
  f("umt5_xxl_fp8_e4m3fn_scaled.safetensors", 6.7, ["wan22-i2v", "wan22-t2i"]),
];
const LTX_FILES = [
  f("ltx-2.5-22b-distilled-fp8.safetensors", 27.1),
  f("gemma_3_12B_it_fp8_scaled.safetensors", 13.2),
  f("ltx-2.5-video-vae.safetensors", 1.9),
];
const KIT_FILES = [
  f("krea2_turbo_bf16.safetensors", 18.5),
  f("qwen3vl_4b_bf16.safetensors", 8.9),
  f("seedvr2_ema_7b_fp16.safetensors", 16.6),
  f("minimax_h3_image_pruned_int8_convrot.safetensors", 14.2),
  f("qwen3vl_32b_minimax_h3_int8_convrot.safetensors", 33.4, ["minimax-fl2va"]),
  f("minimax_h3_ref2va_int8_convrot.safetensors", 22.1),
  f("h3_character_swap_v1.5.safetensors", 1.1),
  f("sam3.1_multiplex_fp16.safetensors", 1.7),
];
// The kit's parts; a file two parts share (the H3 text encoder) is counted once.
const KIT_GROUPS = [
  { id: "photos", label: "Text and image to image", files: ["krea2_turbo_bf16.safetensors", "qwen3vl_4b_bf16.safetensors", "seedvr2_ema_7b_fp16.safetensors"] },
  { id: "carousel", label: "Carousel generator", files: ["minimax_h3_image_pruned_int8_convrot.safetensors", "qwen3vl_32b_minimax_h3_int8_convrot.safetensors"] },
  { id: "swap", label: "Character swapper", files: ["minimax_h3_ref2va_int8_convrot.safetensors", "qwen3vl_32b_minimax_h3_int8_convrot.safetensors", "h3_character_swap_v1.5.safetensors", "sam3.1_multiplex_fp16.safetensors"] },
];


interface TileSeed {
  id: string;
  section: string;
  title: string;
  logo: string;
  readiness: Readiness;
  files: TileFile[];
  workflows: string[];
  detail?: string;
  packs?: string[];
  update?: boolean;
  note?: string;
}

const MAGI_FILES = [
  ...Array.from({ length: 41 }, (_, i) => f(`MAGI-2-INT4-ConvRot/model-${String(i + 1).padStart(5, "0")}-of-00041.safetensors`, i < 3 || i > 38 ? 0.6 : 6.7)),
  f("text_encoder/config.json", 0.000004),
  f("turbo_vae/config.json", 0.000001),
];

const SEEDS: TileSeed[] = [
  { id: "minimax-fl2va", section: "minimax", title: "Text and image to video", logo: "minimax", readiness: "downloading", files: FL2VA_FILES, workflows: ["MiniMax - T2V - Auto Prompt", "MiniMax - T2V - Custom Prompt", "MiniMax - I2V - Auto Prompt", "MiniMax - I2V - Custom Prompt"] },
  { id: "minimax-ref2va", section: "minimax", title: "Reference to video and RefMods", logo: "minimax", readiness: "ready", files: REF2VA_FILES, workflows: ["MiniMax - R2V - Auto Prompt", "MiniMax - RefMod", "RefMod - Audio", "RefMod - Images", "RefMod - Video"] },
  { id: "minimax-upscaling", section: "minimax", title: "Upscaling", logo: "minimax", readiness: "not_installed", files: [...FL2VA_FILES, REF2VA_FILES[0]], workflows: ["MiniMax - T2V - Auto Prompt - Upscaling", "MiniMax - I2V - Auto Prompt - Upscaling", "MiniMax - R2V - Auto Prompt - Upscaling"] },
  { id: "minimax-image", section: "minimax", title: "H3 Image", logo: "minimax", readiness: "update_available", files: MM_IMAGE_FILES, workflows: ["H3 Image · Text to image", "H3 Image · Edit"], update: true },
  { id: "p-h3-image", section: "minimax", title: "P-H3 Image", logo: "minimax", readiness: "needs_token", files: [f("p_h3_image_bf16.safetensors", 41, [], true)], workflows: ["P-H3 · Text to image", "P-H3 · Edit"], detail: "This model is gated on Hugging Face. Add your Hugging Face token in Settings, then install." },
  { id: "im101", section: "kit", title: "InfluencerMaxxing 101", logo: "im101", readiness: "not_installed", files: KIT_FILES, workflows: ["Kit - Photos", "Kit - Carousel", "Kit - Video"] },
  { id: "qwen-image-2512", section: "image", title: "Qwen Image 2512", logo: "qwen", readiness: "saving_to_volume", files: QWEN_FILES, workflows: ["Qwen Image 2512", "Qwen Image 2512 · PiD 4K"] },
  { id: "qwen-image-edit", section: "image", title: "Qwen Image Edit", logo: "qwen", readiness: "needs_restart", files: QWEN_FILES, workflows: ["Qwen Image Edit", "Multi-angle edit", "Image to dataset"], packs: ["ComfyUI-Impact-Pack"] },
  { id: "qwen-image-2-1", section: "image", title: "Qwen Image 2.1", logo: "qwen", readiness: "missing_files", files: QWEN_FILES, workflows: ["Qwen Image 2.1", "Qwen Image 2.1 · Reference"], detail: "One file is missing from the volume. Install again to fetch it." },
  { id: "z-image", section: "image", title: "Z-Image Turbo", logo: "zimage", readiness: "ready", files: [f("z_image_turbo_bf16.safetensors", 12.3), f("qwen_3_4b.safetensors", 8, ["krea-2"])], workflows: ["Z-Image Turbo", "Z-Image Turbo · Upscale"] },
  { id: "krea-2", section: "image", title: "Krea 2", logo: "krea", readiness: "needs_pack", files: [f("krea2_bf16.safetensors", 18.5), f("qwen_3_4b.safetensors", 8, ["z-image"])], workflows: ["Krea 2", "Krea 2 · PiD 4K"], packs: ["ComfyUI-KJNodes"], detail: "Installing the ComfyUI-KJNodes node pack the workflows need." },
  { id: "boogu", section: "image", title: "Boogu", logo: "boogu", readiness: "failed", files: [f("boogu_base_bf16.safetensors", 30)], workflows: ["Boogu Base", "Boogu Turbo", "Boogu Edit"], detail: "The last download failed. See the downloads list, then retry." },
  { id: "moss", section: "image", title: "MOSS Image", logo: "moss", readiness: "unsupported", files: [f("moss_image_bf16.safetensors", 24)], workflows: ["MOSS Image"], detail: "Needs 48 GB of VRAM. This GPU has 32 GB." },
  { id: "ideogram-4-6", section: "image", title: "Ideogram 4.6", logo: "ideogram", readiness: "not_installed", files: [f("ideogram_4_6_bf16.safetensors", 29)], workflows: ["Text to image", "Image edit"] },
  { id: "ming-image", section: "image", title: "Ming Image 0.2", logo: "ming", readiness: "not_installed", files: [f("ming_image_0.2_design_int8_convrot.safetensors", 6.2), f("ming_image_0.2_ling_mini_2.0_int8_convrot.safetensors", 19.5), f("qwen3.8_27b_w4a8.safetensors", 17.3)], workflows: ["Text to image", "Image edit"] },
  { id: "flux-klein-3", section: "image", title: "Flux Klein 3", logo: "flux", readiness: "needs_token", files: [f("flux3_klein_9b.safetensors", 19, [], true)], workflows: ["Text to image", "Image edit"], detail: "Gated on Hugging Face: add your Hugging Face token in Settings and accept the license first." },
  { id: "wan22-t2v", section: "wan", title: "Text to video", logo: "wan", readiness: "not_installed", files: WAN_FILES, workflows: ["Wan 2.2 T2V"] },
  { id: "wan22-i2v", section: "wan", title: "Image to video", logo: "wan", readiness: "not_installed", files: WAN_FILES, workflows: ["Wan 2.2 I2V"] },
  { id: "wan22-t2i", section: "wan", title: "Text to image", logo: "wan", readiness: "not_installed", files: WAN_FILES, workflows: ["Wan 2.2 T2I"] },
  { id: "wan-scail-2", section: "wan", title: "SCAIL-2", logo: "wan", readiness: "not_installed", files: WAN_FILES, workflows: ["SCAIL-2"] },
  { id: "ltx25", section: "ltx", title: "LTX 2.5", logo: "ltx", readiness: "not_installed", files: LTX_FILES, workflows: ["LTX 2.5 · Text to video", "LTX 2.5 · Image to video"] },
  { id: "magi2", section: "magi", title: "Text and image to video", logo: "magi", readiness: "not_installed", files: MAGI_FILES, workflows: ["MAGI-2_480p_text_to_video", "MAGI-2_480p_image_to_video"], packs: ["Magi2-ComfyUI-HmAI"], note: "Alpha, very experimental. Needs about 305 GB of free space and 256 GB of system RAM. With less RAM it reads from disk at every step, which is slower. Non-commercial use only (MAGI Model Community License)." },
];

function sum(files: TileFile[]): Bytes {
  return files.reduce<number>((a, x) => a + (x.size ?? 0), 0);
}

function gpuFit(s: TileSeed): Tile["gpu_fit"] {
  if (s.id === "moss") return { status: "untested", detail: "Not tested on this GPU yet." };
  if (s.id === "flux-klein-3") return { status: "unknown", detail: "" };
  if (s.section === "image" || s.section === "ltx") return { status: "recommended", detail: "Tested on an RTX 5090 (32 GB). Runs comfortably." };
  return { status: "below_recommended", detail: "This model is tuned for 48 GB of VRAM. On this 32 GB GPU it will offload part of the model to system RAM, which is slower." };
}

function makeTile(s: TileSeed): Tile {
  const installed = ["ready", "needs_restart", "update_available", "saving_to_volume", "needs_pack"].includes(s.readiness);
  const files = s.files.map((x) => ({
    ...x,
    location: (installed ? (s.readiness === "saving_to_volume" ? "staged" : "on_volume") : s.readiness === "missing_files" && x.name.includes("vae") ? "absent" : s.readiness === "missing_files" ? "on_volume" : "absent") as TileFile["location"],
  }));
  return {
    id: s.id,
    section: s.section,
    title: s.title,
    logo: s.logo,
    note: s.note ?? null,
    about_url: s.id === "im101" ? KIT_URL : null,
    readiness: s.readiness,
    detail: s.detail ?? null,
    size: sum(files),
    free_on_uninstall: sum(files.filter((x) => x.shared_with.length === 0)),
    workflows: s.workflows.map((name) => ({ name, path: `${s.section}/${name}.json` })),
    files,
    precision: [],
    packs: s.packs ?? [],
    update_available: s.update ?? false,
    gpu_fit: gpuFit(s),
    groups: s.id === "im101" ? KIT_GROUPS.map((g) => ({ ...g, installed: false })) : null,
  };
}

// ---- Fixtures: LoRAs, previews, outputs ---------------------------------------------------------------

const HM1GIRL_PREVIEW: LoraPreview = {
  source: "civitai",
  name: "HM1Girl, attractive girls LoRA for Krea 2 / MOSS",
  creator: "HearmemanAI",
  downloads: 2496,
  thumb_url: "/mock/hm1girl_a.jpg",
  thumb_kind: "image",
  gallery: [
    { url: "/mock/hm1girl_a.jpg", kind: "image" },
    { url: "/mock/hm1girl_b.jpg", kind: "image" },
    { url: "/mock/clip.mp4", kind: "video" },
  ],
  description: [
    "A phone-camera realism LoRA for generating a variety of women, from casual selfies and mirror shots to everyday portraits. It gives a consistent phone-photo look and leaves appearance, expression, camera angle and setting to your prompt.",
    "Two versions on this page: pick Krea2 for Krea 2 and MOSS for MOSS Image. The trigger is not necessary; hm1girl is the trained word if you want it.",
    "Prompt style: describe the woman, her expression, the camera angle and the setting the way you would caption a phone photo.",
  ],
  civitai_url: "https://civitai.com/models/2967466",
  versions: [
    { id: "v-krea2", name: "Krea2", base_model: "Krea 2", trigger_words: ["hm1girl"], size: 109 * MB, file: "HM1Girl-V1.safetensors" },
    { id: "v-moss", name: "MOSS", base_model: "MOSS Image", trigger_words: [], size: 69 * MB, file: "HM1Girl-MOSS.safetensors" },
  ],
};

const HF_PREVIEW: LoraPreview = {
  source: "huggingface",
  name: "h3_character_swap_v1.5",
  creator: null,
  downloads: null,
  thumb_url: null,
  thumb_kind: null,
  gallery: [],
  description: [],
  civitai_url: null,
  versions: [{ id: "main", name: "main", base_model: null, trigger_words: [], size: 1.1 * GB, file: "h3_character_swap_v1.5.safetensors" }],
};


const civ = (p: LoraPreview) => ({ description: p.description, gallery: p.gallery, civitai_url: p.civitai_url });

function seedLoras(): Lora[] {
  return [
    { id: "l1", name: "HM1Girl", version: "Krea2", file: "HM1Girl-V1.safetensors", size: 109 * MB, base_model: "Krea 2", trigger_words: ["hm1girl"], source: "civitai", thumb_url: "/mock/hm1girl_b.jpg", thumb_kind: "image", owned: true, job: null, ...civ(HM1GIRL_PREVIEW) },
    { id: "l2", name: "Realism Enhancer Krea2", version: "v1.0", file: "realism_enhancer_krea2.safetensors", size: 148 * MB, base_model: "Krea 2", trigger_words: [], source: "civitai", thumb_url: "/mock/realism.jpg", thumb_kind: "image", owned: true, job: null, description: ["Boosts realism and skin detail without changing the face."], gallery: [{ url: "/mock/realism.jpg", kind: "image" }], civitai_url: "https://civitai.com/models/1" },
    { id: "l3", name: "Bounce Motion", version: "v2", file: "bounce_motion_v2.safetensors", size: 312 * MB, base_model: "Wan 2.2", trigger_words: ["bnc_motion"], source: "civitai", thumb_url: "/mock/clip.mp4", thumb_kind: "video", owned: true, job: null, description: ["Adds a bouncing motion to Wan 2.2 clips."], gallery: [{ url: "/mock/clip.mp4", kind: "video" }], civitai_url: "https://civitai.com/models/2" },
    { id: "l4", name: "h3_character_swap_v1.5", version: "Hugging Face", file: "h3_character_swap_v1.5.safetensors", size: 1.1 * GB, base_model: "MiniMax H3", trigger_words: [], source: "huggingface", thumb_url: null, thumb_kind: null, owned: true, job: null, description: [], gallery: [], civitai_url: null },
    { id: "l5", name: "mila_v3_krea2", version: "v3", file: "mila_v3_krea2.safetensors", size: 296 * MB, base_model: "Krea 2", trigger_words: ["mila"], source: "civitai", thumb_url: "/mock/hm1girl_a.jpg", thumb_kind: "image", owned: true, job: "j-lora", description: [], gallery: [], civitai_url: null },
  ];
}

function seedOutputs(): OutputItem[] {
  const now = Date.now() / 1000;
  const mk = (name: string, kind: "image" | "video", size: number, ago: number): OutputItem => ({ path: `ComfyUI/${name}`, name, kind, size, mtime: now - ago });
  return [
    mk("ComfyUI_00004.png", "image", 3.1 * MB, 60),
    mk("MiniMax_00009.mp4", "video", 41 * MB, 400),
    mk("Krea2_00012.png", "image", 2.4 * MB, 900),
    mk("ComfyUI_00003.png", "image", 3.0 * MB, 1300),
    mk("MiniMax_00007.mp4", "video", 63 * MB, 2200),
    mk("Z_Image_00002.png", "image", 2.2 * MB, 3000),
    mk("Qwen_00021.png", "image", 2.9 * MB, 5000),
    mk("ComfyUI_00001.png", "image", 3.3 * MB, 9000),
  ];
}


const BOOT_LOG = [
  "✅ DNS preflight ok",
  "✅ Synced All-in-One catalogue (wan, minimax, qwen, ltx2)",
  "✅ SageAttention 2 probe passed (sm_120)",
  "▶️  Starting ComfyUI",
  "✅ ComfyUI ready on 8188 in 41 s",
];

// ---- Mutable state ----------------------------------------------------------------------------------

interface JobRuntime {
  job: Job;
  speed: number; // bytes per second
}

const FAMILIES: (Omit<FamilySetting, "cleanup"> & { section: string })[] = [
  { section: "minimax", kind: "precision", env: "MINIMAX_QUANT", label: "MiniMax H3 video and H3 Image", options: ["int8", "fp8", "bf16"], selected: "int8", default: "int8", tiles: ["minimax-fl2va", "minimax-ref2va", "minimax-upscaling", "minimax-image"] },
  { section: "image", kind: "precision", env: "QWEN_2512_PRECISION", label: "Qwen Image 2512", options: ["bf16", "fp8"], selected: "fp8", default: "fp8", tiles: ["qwen-image-2512"] },
  { section: "image", kind: "precision", env: "BOOGU_PRECISION", label: "Boogu", options: ["bf16", "fp8"], selected: "fp8", default: "fp8", tiles: ["boogu"] },
];

class MockServer {
  families = structuredClone(FAMILIES);
  oldFiles: Record<string, { prev: string; gb: number }> = {};
  tiles = SEEDS.map(makeTile);
  loras = seedLoras();
  outputs = seedOutputs();
  tokens: Record<TokenKind, string | null> = { hf: "hf_xxxxxxxxxxxxa9f2", civitai: null, openrouter: null };
  comfy: ComfyProcessState;
  restartNeeded = true;
  jobs: JobRuntime[] = [];
  savingUntil = Date.now() + 20_000;
  restartAt = 0;
  loadedAt = Date.now() - 41_000;
  refreshUntil = 0;
  refreshes = 0;
  last = Date.now();
  seq = 100;
  flags = scenario();

  constructor() {
    this.comfy = this.flags.includes("starting") ? "starting" : "running";
    if (this.flags.includes("starting")) this.restartAt = Date.now() + 15_000;
    const job = (id: string, kind: Job["kind"], name: string, state: DownloadJobState, done: number, total: number | null, speed: number, tiles: string[], error: string | null = null) =>
      this.jobs.push({ speed, job: { id, kind, name, state, done_bytes: done, total, error, tiles } });
    job("j1", "model", "minimax_h3_fl2va_pruned_int8_convrot.safetensors", "running", 9.3 * GB, 22.1 * GB, 412 * MB, ["minimax-fl2va"]);
    job("j2", "model", "minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors", "running", 0.9 * GB, 1.3 * GB, 60 * MB, ["minimax-fl2va"]);
    job("j3", "model", "taeh3.safetensors", "queued", 0, 0.2 * GB, 40 * MB, ["minimax-ref2va"]);
    job("j-lora", "lora", "mila_v3_krea2.safetensors", "running", 172 * MB, 296 * MB, 18 * MB, []);
    job("j5", "model", "boogu_base_bf16.safetensors", "failed", 4.2 * GB, 30 * GB, 0, ["boogu"], "Hugging Face says 403: accept the license on huggingface.co, then retry.");
    job("j6", "model", "minimax_h3_video_vae_fp16.safetensors", "done", 1.2 * GB, 1.2 * GB, 0, ["minimax-ref2va"]);
  }

  /** Move running jobs along by the time since the last call. */
  tick(): void {
    const now = Date.now();
    const dt = Math.min(5, (now - this.last) / 1000);
    this.last = now;
    let running = 0;
    for (const r of this.jobs) if (r.job.state === "running") running++;
    for (const r of this.jobs) {
      if (r.job.state === "queued" && running < 3) {
        r.job.state = "running";
        running++;
      }
      if (r.job.state === "running" && r.job.total !== null) {
        r.job.done_bytes = Math.min(r.job.total, r.job.done_bytes + r.speed * dt);
        if (r.job.done_bytes >= r.job.total) r.job.state = "done";
      }
    }
    if (this.comfy === "starting" && now > this.restartAt) this.comfy = "running";
    if (this.comfy === "stopping" && now > this.restartAt) {
      this.comfy = "starting";
      this.restartAt = now + 6000;
    }
    for (const t of this.tiles) this.settle(t, now);
    for (const l of this.loras) if (l.job) {
      const r = this.jobs.find((j) => j.job.id === l.job);
      if (r?.job.state === "done") l.job = null;
    }
  }

  private settle(t: Tile, now: number): void {
    if (t.id === "qwen-image-2512" && t.readiness === "saving_to_volume" && now > this.savingUntil) {
      t.readiness = "ready";
      t.files.forEach((x) => (x.location = "on_volume"));
      return;
    }
    const mine = this.jobs.filter((r) => r.job.tiles.includes(t.id));
    if (mine.length === 0) return;
    const states = mine.map((r) => r.job.state);
    if (states.includes("failed")) t.readiness = "failed";
    else if (states.includes("running")) t.readiness = "downloading";
    else if (states.includes("queued")) t.readiness = states.every((s) => s === "queued") ? "queued" : "downloading";
    else if (states.every((s) => s === "done") && ["downloading", "queued", "failed"].includes(t.readiness)) {
      t.readiness = "ready";
      t.files.forEach((x) => (x.location = "on_volume"));
    }
  }

  state(): AppState {
    this.tick();
    const noVolume = this.flags.includes("novolume");
    const otherPod = this.flags.includes("otherpod");
    const set = (k: TokenKind) => ({ set: this.tokens[k] !== null, last4: this.tokens[k]?.slice(-4) ?? null });
    return structuredClone({
      pod: {
        gpu: "RTX 5090",
        vram_gb: 32,
        sage: true,
        volume: noVolume ? { present: false, free: null, total: null } : { present: true, free: 612 * GB, total: 1000 * GB },
        container_disk: { free: 171 * GB, total: 200 * GB },
      },
      comfy: {
        state: this.comfy,
        restart_blocked_reason: this.comfy === "running" && this.jobs.some((r) => r.job.kind === "model" && r.job.state === "running") ? "A job is running" : null,
        restart_needed: this.restartNeeded,
      },
      tokens: { hf: set("hf"), civitai: set("civitai"), openrouter: set("openrouter") },
      lock: otherPod ? { state: "other", other_pods: ["k3x9f2mz1q"] } : { state: "mine", other_pods: [] },
      catalogue: { loaded_at: new Date(this.loadedAt).toISOString(), source_errors: this.sourceErrors(), refreshing: Date.now() < this.refreshUntil },
      sections: [
        { id: "minimax", title: "MiniMax H3", subtitle: "Video with sound, and H3 images", kit: false },
        { id: "kit", title: "InfluencerMaxxing 101 kit", subtitle: "Models for the kit's workflows", kit: true },
        { id: "image", title: "Image models", subtitle: "One tile per model", kit: false },
        { id: "wan", title: "Wan 2.2", subtitle: "One tile per workflow", kit: false },
        { id: "ltx", title: "LTX 2.5", subtitle: "Text and image to video", kit: false },
        { id: "magi", title: "MAGI-2 (alpha)", subtitle: "Video with sound", kit: false },
      ].map((sec) => ({ ...sec, settings: this.families.filter((f) => f.section === sec.id).map((f) => ({ kind: f.kind, env: f.env, label: f.label, options: f.options, selected: f.selected, default: f.default, tiles: f.tiles, cleanup: this.oldFiles[f.env] ? { files: 2, size: this.oldFiles[f.env].gb * GB } : null })) })),
      tiles: this.tiles.map((t) => {
        const fams = this.families.filter((f) => f.tiles.includes(t.id));
        return {
          ...t,
          precision: fams.map((f) => ({ env: f.env, label: f.label, options: f.options, selected: f.selected, recommended: f.default })),
        };
      }),
      jobs: this.jobs.map((r) => r.job),
      packs: [
        { name: "ComfyUI-Impact-Pack", state: "installed", error: null },
        { name: "ComfyUI-KJNodes", state: "installing_deps", error: null },
      ],
      loras: this.loras,
    } satisfies AppState);
  }

  sourceErrors(): string[] {
    return this.flags.includes("sourceerror") ? ["comfyui-wan: GitHub unreachable, using the copy baked into the image"] : [];
  }

  tile(id: string): Tile {
    const t = this.tiles.find((x) => x.id === id);
    if (!t) throw new MockError("That model isn't in this catalogue.", 404);
    return t;
  }

  newJob(name: string, kind: Job["kind"], size: number, tiles: string[]): string {
    const id = `j${++this.seq}`;
    this.jobs.push({ speed: 120 * MB + (this.seq % 5) * 60 * MB, job: { id, kind, name, state: "queued", done_bytes: 0, total: size, error: null, tiles } });
    return id;
  }

  handle(method: string, path: string, body: Record<string, unknown> | undefined): unknown {
    const url = new URL(path, "http://mock");
    const p = url.pathname;
    let m: RegExpMatchArray | null;
    if (method === "GET" && p === "/api/state") return this.state();
    if (method === "GET" && p === "/api/outputs") return { items: this.outputs };
    if (method === "GET" && p === "/api/logs/boot") return { lines: BOOT_LOG };
    if (method === "POST" && p === "/api/catalogue/refresh") {
      this.refreshUntil = Date.now() + 1500;
      this.loadedAt = this.refreshUntil;
      this.refreshes++;
      return { ok: true, changed: this.refreshes % 2 === 0, source_errors: this.sourceErrors() };
    }
    if (method === "POST" && p === "/api/comfy/restart") {
      if (this.jobs.some((r) => r.job.state === "running")) throw new MockError("A download is running. Restart when the queue is empty.", 409);
      this.comfy = "stopping";
      this.restartAt = Date.now() + 3000;
      this.restartNeeded = false;
      return { ok: true };
    }
    if (method === "POST" && p === "/api/tokens") {
      const kind = body?.kind as TokenKind;
      if (!["hf", "civitai", "openrouter"].includes(kind) || !body?.value) throw new MockError("Paste the token first.", 400);
      this.tokens[kind] = String(body.value);
      if (kind === "openrouter") this.restartNeeded = true;
      return { ok: true };
    }
    if (method === "DELETE" && (m = p.match(/^\/api\/tokens\/(\w+)$/))) {
      this.tokens[m[1] as TokenKind] = null;
      return { ok: true };
    }
    if (method === "POST" && p === "/api/loras/resolve") {
      const src = String(body?.source ?? "").trim();
      if (!src) throw new MockError("Paste a CivitAI, Hugging Face or direct link first.", 400);
      if (src.includes("huggingface.co")) return HF_PREVIEW;
      if (src.includes("civitai") || /^\d+$/.test(src)) return HM1GIRL_PREVIEW;
      if (/^https?:\/\//.test(src)) return { ...HF_PREVIEW, source: "direct", name: src.split("/").pop() ?? "LoRA", versions: [{ ...HF_PREVIEW.versions[0], name: "file", file: src.split("/").pop() ?? "lora.safetensors" }] } satisfies LoraPreview;
      throw new MockError("That doesn't look like a link or a CivitAI ID. Paste the page address.", 422);
    }
    if (method === "POST" && p === "/api/loras") {
      const src = String(body?.source ?? "");
      const prev = src.includes("huggingface.co") ? HF_PREVIEW : HM1GIRL_PREVIEW;
      const ver = prev.versions.find((v) => v.id === body?.version_id) ?? prev.versions[0];
      const id = `l${++this.seq}`;
      const job = this.newJob(ver.file, "lora", ver.size ?? 100 * MB, []);
      this.loras.push({ id, name: prev.name.split(",")[0], version: ver.name, file: ver.file, size: ver.size, base_model: (body?.base_model as string) ?? ver.base_model ?? "Other", trigger_words: ver.trigger_words, source: prev.source, thumb_url: prev.thumb_url, thumb_kind: prev.thumb_kind, owned: true, job, ...civ(prev) });
      return { ok: true, id };
    }
    if (method === "DELETE" && (m = p.match(/^\/api\/loras\/([^/]+)$/))) {
      this.loras = this.loras.filter((l) => l.id !== m![1]);
      return { ok: true };
    }
    if (method === "POST" && (m = p.match(/^\/api\/jobs\/([^/]+)\/(cancel|retry)$/))) {
      const r = this.jobs.find((x) => x.job.id === m![1]);
      if (!r) throw new MockError("That download is gone.", 404);
      if (m[2] === "cancel") r.job.state = "cancelled";
      else {
        r.job.state = "queued";
        r.job.error = null;
        r.speed = 150 * MB;
      }
      return { ok: true };
    }
    if (method === "POST" && p === "/api/families/precision") {
      const fam = this.families.find((x) => x.env === body?.env);
      if (!fam || !fam.options.includes(String(body?.profile))) throw new MockError("That precision isn't available for this family.", 400);
      if (fam.selected !== body?.profile) {
        this.oldFiles[fam.env] = { prev: fam.selected, gb: 22 };
        fam.selected = String(body?.profile);
      }
      return { ok: true };
    }
    if (method === "POST" && p === "/api/families/precision/cleanup") {
      const old = this.oldFiles[String(body?.env)];
      delete this.oldFiles[String(body?.env)];
      return { ok: true, freed: (old?.gb ?? 0) * GB };
    }
    if (method === "POST" && (m = p.match(/^\/api\/tiles\/([^/]+)\/(install|uninstall|update)$/))) {
      const t = this.tile(m[1]);
      const action = m[2];
      if (action === "install") {
        if (t.readiness === "needs_token") throw new MockError("Add your Hugging Face token in Settings first.", 409);
        const pending = t.files.filter((x) => x.location !== "on_volume");
        const ids = pending.map((x) => this.newJob(x.name, "model", x.size ?? 1 * GB, [t.id]));
        void ids;
        if (t.groups && Array.isArray(body?.groups)) t.groups.forEach((g) => (g.installed ||= (body.groups as string[]).includes(g.id)));
        t.readiness = "queued";
        return { ok: true };
      }
      if (action === "uninstall") {
        if (this.flags.includes("otherpod") && !body?.confirm_other_pods) throw new MockError("Another pod is using this volume. Uninstall anyway?", 409);
        t.readiness = "not_installed";
        t.files.forEach((x) => (x.location = "absent"));
        this.jobs = this.jobs.filter((r) => !r.job.tiles.includes(t.id));
        return { ok: true, freed: t.free_on_uninstall };
      }
      if (action === "update") {
        t.update_available = false;
        t.readiness = "ready";
        return { ok: true };
      }
      return { ok: true };
    }
    throw new MockError(`Mock: no endpoint for ${method} ${p}.`, 404);
  }
}

let server: MockServer | null = null;

export async function mockRequest(method: string, path: string, body: unknown): Promise<unknown> {
  server ??= new MockServer();
  await new Promise((r) => setTimeout(r, 120));
  try {
    return server.handle(method, path, body as Record<string, unknown> | undefined);
  } catch (e) {
    if (e instanceof MockError) {
      const { ApiError } = await import("./api");
      throw new ApiError(e.message, e.status);
    }
    throw e;
  }
}
