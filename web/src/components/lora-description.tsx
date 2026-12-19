"use client";

import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Media } from "@/components/media";
import { mediaUrl } from "@/lib/api";
import type { LoraPreview, LoraVersion } from "@/lib/types";

export function LoraDescription({
  preview,
  version,
  onClose,
}: {
  preview: LoraPreview | null;
  version: LoraVersion | null;
  onClose: () => void;
}) {
  const gallery = preview?.gallery.slice(0, 6) ?? [];
  const meta = [version?.name ? `${version.name} version` : null, version?.base_model, preview?.creator ? `by ${preview.creator}` : null].filter(Boolean).join(" · ");
  return (
    <Dialog open={!!preview} onOpenChange={(o) => !o && onClose()}>
      {preview && (
        <DialogContent aria-describedby={undefined}>
          {gallery.length > 0 && (
            <div className="grid grid-cols-3 gap-0.5">
              {gallery.map((g) => (
                <div key={g.url} className="relative aspect-portrait bg-surface-raised">
                  <Media src={mediaUrl(g.url) ?? g.url} kind={g.kind} />
                </div>
              ))}
            </div>
          )}
          <div className="flex flex-col gap-4 p-6">
            <div className="flex flex-col gap-1 pr-12">
              <DialogTitle className="text-title-lg">{preview.name}</DialogTitle>
              <DialogDescription className="text-body-sm text-muted-foreground">{meta}</DialogDescription>
            </div>
            {version && (
              <div className="flex flex-wrap items-center gap-2 text-body-sm">
                <span className="text-muted-foreground">Trigger</span>
                <code className="rounded-sm bg-surface-raised px-2 py-0.5">{version.trigger_words.join(", ") || "none needed"}</code>
              </div>
            )}
            {preview.description.length === 0 && <p className="text-instruction">This LoRA has no description.</p>}
            {preview.description.map((p, i) => (
              <p key={i} className="max-w-prose text-instruction">
                {p}
              </p>
            ))}
            {preview.civitai_url && (
              <a href={preview.civitai_url} target="_blank" rel="noreferrer" className="self-start">
                View on CivitAI
              </a>
            )}
          </div>
        </DialogContent>
      )}
    </Dialog>
  );
}
