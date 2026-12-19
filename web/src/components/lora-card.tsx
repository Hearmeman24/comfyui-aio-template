"use client";

import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Media } from "@/components/media";
import { Progress } from "@/components/ui/progress";
import { mediaUrl } from "@/lib/api";
import { formatBytes } from "@/lib/format";
import type { Job, Lora } from "@/lib/types";

export function LoraCard({
  lora,
  job,
  canDescribe,
  onDescribe,
  onDelete,
  onCopyFailed,
}: {
  lora: Lora;
  job: Job | undefined;
  canDescribe: boolean;
  onDescribe: () => void;
  onDelete: () => void;
  onCopyFailed: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const trigger = lora.trigger_words.join(", ");
  const thumb = mediaUrl(lora.thumb_url);
  const downloading = job && (job.state === "running" || job.state === "queued");
  const pct = job?.total ? Math.round((job.done_bytes / job.total) * 100) : 0;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(trigger);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      onCopyFailed();
    }
  };

  return (
    <article className="flex flex-col overflow-hidden rounded-xl bg-surface shadow-hairline">
      <div className="relative aspect-portrait bg-surface-raised">
        {thumb && lora.thumb_kind ? (
          <Media src={thumb} kind={lora.thumb_kind} />
        ) : (
          <div className="absolute inset-0 flex items-center justify-center text-body-sm text-muted-foreground">No preview</div>
        )}
        {lora.version && (
          <span className="absolute top-2.5 left-2.5 rounded-pill bg-media-scrim px-2.5 py-0.5 text-label-md text-on-media">{lora.version}</span>
        )}
      </div>
      <div className="flex flex-col gap-2.5 p-3.5">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="font-medium wrap-anywhere">{lora.name}</span>
          <span className="text-label-md text-muted-foreground wrap-anywhere">
            {lora.file} · {formatBytes(lora.size)}
          </span>
        </div>
        {downloading ? (
          <div className="flex flex-col gap-1.5">
            <Progress value={pct} aria-label={`Downloading ${lora.name}`} />
            <span className="text-label-md text-muted-foreground">{job.state === "queued" ? "Queued" : `Downloading ${pct}%`}</span>
          </div>
        ) : job?.state === "failed" ? (
          <span className="text-label-md text-destructive">{job.error ?? "The download failed."}</span>
        ) : (
          <div className="flex min-w-0 items-center gap-2">
            <code className="min-w-0 flex-1 truncate rounded-sm bg-surface-raised px-2 py-1.5 text-label-md">{trigger || "no trigger word"}</code>
            {trigger && (
              <Button variant="quiet" size="xs" aria-label="Copy trigger word" onClick={() => void copy()}>
                {copied ? <Check /> : <Copy />}
                {copied ? "Copied" : "Copy"}
              </Button>
            )}
          </div>
        )}
        <div className="flex gap-2">
          <Button variant="quiet" size="sm" className="flex-1" disabled={!canDescribe} onClick={onDescribe}>
            Description
          </Button>
          {lora.owned && (
            <Button variant="destructive" size="sm" aria-label={`Delete ${lora.name}`} onClick={onDelete}>
              Delete
            </Button>
          )}
        </div>
      </div>
    </article>
  );
}
