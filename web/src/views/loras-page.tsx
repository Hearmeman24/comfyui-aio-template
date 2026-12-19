"use client";

import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { LoraCard } from "@/components/lora-card";
import { LoraDescription } from "@/components/lora-description";
import { Media } from "@/components/media";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError, mediaUrl } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { BASE_MODELS, logoFor } from "@/lib/base-models";
import { formatBytes, formatCount } from "@/lib/format";
import type { Lora, LoraPreview, LoraVersion } from "@/lib/types";
import { cn } from "@/lib/utils";

function fromLora(l: Lora): { preview: LoraPreview; version: LoraVersion } {
  const version: LoraVersion = { id: l.id, name: l.version ?? "", base_model: l.base_model, trigger_words: l.trigger_words, size: l.size, file: l.file };
  return {
    preview: { source: l.source, name: l.name, creator: null, downloads: null, thumb_url: l.thumb_url, thumb_kind: l.thumb_kind, gallery: l.gallery, description: l.description, civitai_url: l.civitai_url, versions: [version] },
    version,
  };
}

export function LorasPage() {
  const { state, act, notify } = useApp();
  const [source, setSource] = useState("");
  const [preview, setPreview] = useState<{ source: string; data: LoraPreview } | null>(null);
  const [looking, setLooking] = useState(false);
  const [lookError, setLookError] = useState<string | null>(null);
  const [versionId, setVersionId] = useState<string | null>(null);
  const [baseModel, setBaseModel] = useState(BASE_MODELS[0]);
  const [adding, setAdding] = useState(false);
  const [describe, setDescribe] = useState<{ preview: LoraPreview; version: LoraVersion | null } | null>(null);
  const [deleting, setDeleting] = useState<Lora | null>(null);

  const lookUp = async (value = source) => {
    const s = value.trim();
    if (!s) return;
    setLooking(true);
    setLookError(null);
    try {
      const data = await api.resolveLora(s);
      setPreview({ source: s, data });
      setVersionId(data.versions[0]?.id ?? null);
    } catch (e) {
      setPreview(null);
      setLookError(e instanceof ApiError ? e.message : "Couldn't look that up. Try again.");
    } finally {
      setLooking(false);
    }
  };

  const version = preview?.data.versions.find((v) => v.id === versionId) ?? preview?.data.versions[0] ?? null;
  const needsBase = !!version && !version.base_model;

  const add = async () => {
    if (!preview || !version) return;
    setAdding(true);
    const ok = await act(() => api.addLora(preview.source, version.id, needsBase ? baseModel : undefined));
    setAdding(false);
    if (ok) {
      notify(`Downloading ${version.name}. Progress is in the downloads list.`);
    }
  };

  const loras = state?.loras ?? [];
  const groups = [...new Set(loras.map((l) => l.base_model))].sort().map((base) => ({ base, items: loras.filter((l) => l.base_model === base) }));
  const noVolume = state ? !state.pod.volume.present : false;

  return (
    <div className="flex flex-col gap-8">
      <h1 className="text-page-md">LoRAs</h1>
      <section aria-label="Add a LoRA" className="flex flex-col gap-4 rounded-2xl bg-surface p-5 shadow-hairline">
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void lookUp();
          }}
        >
          <label htmlFor="lora-source" className="text-label-md text-muted-foreground">
            Paste a CivitAI link or ID, a Hugging Face link, or any direct link
          </label>
          <div className="flex flex-col gap-2 tablet:flex-row">
            <Input
              id="lora-source"
              value={source}
              placeholder="https://civitai.com/models/…"
              onChange={(e) => setSource(e.target.value)}
              onPaste={(e) => {
                const text = e.clipboardData.getData("text");
                if (text.trim()) void lookUp(text);
              }}
              aria-invalid={!!lookError}
              aria-describedby={lookError ? "lora-error" : undefined}
            />
            <Button type="submit" variant="outline" disabled={looking || !source.trim()}>
              {looking ? "Looking up…" : "Look up"}
            </Button>
          </div>
          {lookError && (
            <p id="lora-error" role="alert" className="text-body-sm text-destructive">
              {lookError}
            </p>
          )}
        </form>

        {preview && version && (
          <div className="flex flex-wrap items-stretch gap-5">
            <div className="relative aspect-portrait w-thumb flex-none overflow-hidden rounded-xl bg-surface-raised">
              {preview.data.thumb_url && preview.data.thumb_kind ? (
                <Media src={mediaUrl(preview.data.thumb_url) ?? ""} kind={preview.data.thumb_kind} />
              ) : (
                <div className="flex size-full items-center justify-center text-body-sm text-muted-foreground">No preview</div>
              )}
            </div>
            <div className="flex min-w-0 flex-1 basis-80 flex-col gap-3">
              <div className="flex flex-col gap-0.5">
                <span className="text-title-md wrap-anywhere">{preview.data.name}</span>
                <span className="text-body-sm text-muted-foreground">
                  {[preview.data.creator ? `by ${preview.data.creator}` : null, preview.data.downloads !== null ? `${formatCount(preview.data.downloads)} downloads` : null].filter(Boolean).join(" · ") || "From " + preview.data.source}
                </span>
              </div>
              {preview.data.versions.length > 1 && (
                <div className="flex flex-col gap-1.5">
                  <span id="ver-label" className="text-label-md text-muted-foreground">
                    Version
                  </span>
                  <div role="radiogroup" aria-labelledby="ver-label" className="flex flex-wrap gap-2">
                    {preview.data.versions.map((v) => (
                      <button
                        key={v.id}
                        type="button"
                        role="radio"
                        aria-checked={v.id === version.id}
                        onClick={() => setVersionId(v.id)}
                        className={cn(
                          "h-control-sm rounded-pill px-3.5 text-body-sm font-medium",
                          v.id === version.id ? "bg-primary text-primary-foreground" : "border border-border-strong text-instruction hover:bg-surface-raised",
                        )}
                      >
                        {v.name}
                        {v.base_model ? ` · ${v.base_model}` : ""}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-body-sm">
                {version.base_model ? (
                  <span className="rounded-pill bg-brand/10 px-2.5 py-0.5 font-medium text-brand">{version.base_model}</span>
                ) : (
                  <label className="flex items-center gap-2 text-muted-foreground">
                    Works with
                    <select
                      value={baseModel}
                      onChange={(e) => setBaseModel(e.target.value)}
                      className="h-control-sm rounded-md border border-border-strong bg-background px-2 text-foreground"
                    >
                      {BASE_MODELS.map((b) => (
                        <option key={b}>{b}</option>
                      ))}
                    </select>
                  </label>
                )}
                <span className="text-muted-foreground">Trigger</span>
                <code className="rounded-sm bg-surface-raised px-2 py-0.5">{version.trigger_words.join(", ") || "none needed"}</code>
                <span className="text-muted-foreground">{formatBytes(version.size)}</span>
              </div>
              <div className="mt-auto flex flex-wrap gap-2">
                <Button disabled={adding || noVolume} onClick={() => void add()}>
                  Download {version.name}
                </Button>
                <Button variant="outline" disabled={preview.data.description.length === 0 && preview.data.gallery.length === 0} onClick={() => setDescribe({ preview: preview.data, version })}>
                  Read description
                </Button>
              </div>
              {noVolume && <span className="text-label-md text-warning">Attach a network volume to download LoRAs.</span>}
            </div>
          </div>
        )}
      </section>

      {!state ? (
        <div className="h-48 rounded-xl bg-surface" aria-busy="true" aria-label="Loading LoRAs" />
      ) : groups.length === 0 ? (
        <p className="text-muted-foreground">No LoRAs on this volume yet. Paste a link above to add one.</p>
      ) : (
        groups.map((g) => (
          <section key={g.base} aria-label={g.base} className="flex flex-col gap-3">
            <div className="flex items-center gap-2.5">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={`/${logoFor(g.base)}.webp`} alt="" className="size-6 rounded-sm" />
              <h2 className="text-title-md">{g.base}</h2>
              <span className="text-body-sm text-muted-foreground">
                {g.items.length} {g.items.length === 1 ? "LoRA" : "LoRAs"}
              </span>
            </div>
            <div className="grid grid-cols-fill-md gap-4">
              {g.items.map((l) => (
                <LoraCard
                  key={l.id}
                  lora={l}
                  job={state.jobs.find((j) => j.id === l.job)}
                  canDescribe={l.description.length > 0}
                  onDescribe={() => setDescribe(fromLora(l))}
                  onDelete={() => setDeleting(l)}
                  onCopyFailed={() => notify("Couldn't copy. Select the trigger word and copy it by hand.", "error")}
                />
              ))}
            </div>
          </section>
        ))
      )}

      <LoraDescription preview={describe?.preview ?? null} version={describe?.version ?? null} onClose={() => setDescribe(null)} />
      <ConfirmDialog
        open={!!deleting}
        title={`Delete ${deleting?.name ?? "this LoRA"}?`}
        body="The file is removed from your volume. You can download it again later."
        action="Delete"
        onClose={() => setDeleting(null)}
        onConfirm={() => {
          const l = deleting;
          setDeleting(null);
          if (l) void act(() => api.deleteLora(l.id));
        }}
      />
    </div>
  );
}
