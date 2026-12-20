// Typed client for the AIO backend (internal_docs/contract.md). With NEXT_PUBLIC_AIO_MOCK=1 every call is
// answered by lib/mock.ts instead of the network.
import type { AppState, Bytes, LoraPreview, OutputItem, TokenKind } from "./types";

export const MOCK = process.env.NEXT_PUBLIC_AIO_MOCK === "1";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

type Method = "GET" | "POST" | "DELETE";

async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  if (process.env.NEXT_PUBLIC_AIO_MOCK === "1") {
    const { mockRequest } = await import("./mock");
    return (await mockRequest(method, path, body)) as T;
  }
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Can't reach the All-in-One server on this pod. Check that the pod is running, then try again.", 0);
  }
  if (!res.ok) {
    let message = `The server answered ${res.status}.`;
    try {
      const data = (await res.json()) as { error?: string };
      if (data.error) message = data.error;
    } catch {
      /* keep the generic message */
    }
    throw new ApiError(message, res.status);
  }
  return (await res.json()) as T;
}

const enc = encodeURIComponent;

export const api = {
  state: () => request<AppState>("GET", "/api/state"),
  install: (tile: string, groups?: string[]) => request<{ ok: true }>("POST", `/api/tiles/${enc(tile)}/install`, groups ? { groups } : {}),
  uninstall: (tile: string, confirmOtherPods = false) =>
    request<{ ok: true; freed: Bytes }>("POST", `/api/tiles/${enc(tile)}/uninstall`, { confirm_other_pods: confirmOtherPods }),
  update: (tile: string) => request<{ ok: true }>("POST", `/api/tiles/${enc(tile)}/update`),
  setFamilyPrecision: (env: string, profile: string) => request<{ ok: true }>("POST", "/api/families/precision", { env, profile }),
  cleanupFamilyPrecision: (env: string) => request<{ ok: true; freed: Bytes }>("POST", "/api/families/precision/cleanup", { env }),
  refreshCatalogue: () => request<{ ok: true; changed: boolean; source_errors: string[] }>("POST", "/api/catalogue/refresh"),
  cancelJob: (id: string) => request<{ ok: true }>("POST", `/api/jobs/${enc(id)}/cancel`),
  retryJob: (id: string) => request<{ ok: true }>("POST", `/api/jobs/${enc(id)}/retry`),
  restartComfy: () => request<{ ok: true }>("POST", "/api/comfy/restart"),
  setToken: (kind: TokenKind, value: string) => request<{ ok: true }>("POST", "/api/tokens", { kind, value }),
  clearToken: (kind: TokenKind) => request<{ ok: true }>("DELETE", `/api/tokens/${kind}`),
  resolveLora: (source: string) => request<LoraPreview>("POST", "/api/loras/resolve", { source }),
  addLora: (source: string, versionId?: string, baseModel?: string) =>
    request<{ ok: true; id: string }>("POST", "/api/loras", { source, version_id: versionId, base_model: baseModel }),
  deleteLora: (id: string) => request<{ ok: true }>("DELETE", `/api/loras/${enc(id)}`),
  outputs: async () => (await request<{ items: OutputItem[] }>("GET", "/api/outputs")).items,
  bootLog: async () => (await request<{ lines: string[] }>("GET", "/api/logs/boot")).lines,
  /** Streams a zip of the chosen outputs and returns it as a Blob. */
  zipOutputs: async (paths: string[]): Promise<Blob> => {
    if (process.env.NEXT_PUBLIC_AIO_MOCK === "1") return new Blob(["mock zip"], { type: "application/zip" });
    const res = await fetch("/api/outputs/zip", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ paths }),
    });
    if (!res.ok) throw new ApiError("The zip could not be made. Try fewer files.", res.status);
    return res.blob();
  },
};

/** URL of an output file. */
export function outputUrl(path: string): string {
  if (process.env.NEXT_PUBLIC_AIO_MOCK === "1") {
    const name = path.split("/").pop() ?? path;
    if (name.endsWith(".mp4")) return "/mock/clip.mp4";
    const posters = ["/minimax-poster.webp", "/im101.webp", "/mock/hm1girl_a.jpg", "/mock/hm1girl_b.jpg", "/mock/realism.jpg"];
    let h = 0;
    for (const c of name) h = (h * 31 + c.charCodeAt(0)) % posters.length;
    return posters[h];
  }
  return `/api/outputs/file?path=${enc(path)}`;
}

/** A LoRA thumbnail or gallery URL. CivitAI media goes through the pod's cache (GET /api/media). */
export function mediaUrl(url: string | null): string | null {
  if (!url) return null;
  try {
    const host = new URL(url, "http://local").hostname;
    if (host === "image.civitai.com") return `/api/media?url=${enc(url)}`;
  } catch {
    /* relative URL: use as is */
  }
  return url;
}
