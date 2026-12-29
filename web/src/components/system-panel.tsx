"use client";

import { useState } from "react";
import { Activity, Box, CircleCheck, CircleDashed, Gpu, HardDrive, KeyRound, MemoryStick, RefreshCw, RotateCw, ScrollText, SquareArrowOutUpRight, SquareTerminal, Zap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { formatAgo, formatBytes } from "@/lib/format";
import { useServiceUrl } from "@/lib/links";
import { cn } from "@/lib/utils";
import type { ComfyProcessState } from "@/generated/states";
import type { TokenKind } from "@/lib/types";

const COMFY: Record<ComfyProcessState, { label: string; dot: string }> = {
  absent: { label: "Not started", dot: "bg-muted-foreground" },
  starting: { label: "Starting", dot: "bg-warning" },
  running: { label: "Running", dot: "bg-success" },
  stopping: { label: "Stopping", dot: "bg-warning" },
  killing: { label: "Stopping", dot: "bg-warning" },
  crashed: { label: "Crashed", dot: "bg-destructive" },
};

const TOKENS: { kind: TokenKind; label: string; hint: string }[] = [
  { kind: "hf", label: "Hugging Face", hint: "Gated models" },
  { kind: "civitai", label: "CivitAI", hint: "LoRA downloads" },
  { kind: "openrouter", label: "OpenRouter", hint: "Auto Prompt workflows" },
];

function Heading({ children, action }: { children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="flex h-control-sm items-center justify-between gap-2">
      <h2 className="text-label-md font-medium tracking-wide text-muted-foreground uppercase">{children}</h2>
      {action}
    </div>
  );
}

function Row({ icon: Icon, label, value, tone }: { icon: typeof Gpu; label: string; value: React.ReactNode; tone?: string }) {
  return (
    <div className="flex items-center gap-3 py-1.5">
      <span className="inline-flex size-hit shrink-0 items-center justify-center rounded-md bg-surface-raised text-instruction">
        <Icon aria-hidden className="size-4" />
      </span>
      <span className="sr-only">{label}: </span>
      <span title={label} className={cn("min-w-0 flex-1 truncate text-body-sm", tone)}>
        {value}
      </span>
    </div>
  );
}

function TokenRow({ kind, label, hint }: { kind: TokenKind; label: string; hint: string }) {
  const { state, act, notify } = useApp();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState("");
  const status = state?.tokens[kind];
  const id = `drawer-token-${kind}`;
  return (
    <div className="flex flex-col gap-2 py-1.5">
      <div className="flex items-center gap-3">
        <span className={cn("inline-flex size-hit shrink-0 items-center justify-center rounded-md", status?.set ? "bg-success/10 text-success" : "bg-surface-raised text-muted-foreground")}>
          {status?.set ? <CircleCheck aria-hidden className="size-4" /> : <CircleDashed aria-hidden className="size-4" />}
        </span>
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="text-body-sm">{label}</span>
          <span className="text-label-sm text-muted-foreground">{status?.set ? `Saved · ends ${status.last4 ?? "••••"}` : hint}</span>
        </span>
        {status?.set && !editing ? (
          <Button size="xs" variant="ghost" onClick={() => void act(() => api.clearToken(kind))}>
            Remove
          </Button>
        ) : (
          <Button size="xs" variant="quiet" aria-expanded={editing} aria-controls={id} onClick={() => setEditing((e) => !e)}>
            {editing ? "Cancel" : "Add"}
          </Button>
        )}
      </div>
      {editing && (
        <form
          className="flex gap-2"
          onSubmit={async (e) => {
            e.preventDefault();
            if (!value.trim()) return;
            if (await act(() => api.setToken(kind, value.trim()))) {
              setValue("");
              setEditing(false);
              notify(`${label} token saved.`);
            }
          }}
        >
          <Input id={id} aria-label={`${label} token`} type="password" autoComplete="off" autoFocus value={value} onChange={(e) => setValue(e.target.value)} placeholder="Paste token" className="h-control-sm" />
          <Button type="submit" size="sm" disabled={!value.trim()}>
            Save
          </Button>
        </form>
      )}
    </div>
  );
}

/** System health, workflow updates and tokens. An always-on drawer on desktop; the Settings page on smaller screens. */
export function SystemPanel({ onStatus }: { onStatus: () => void }) {
  const { state, act, notify } = useApp();
  const jupyter = useServiceUrl(8888);
  const comfyUrl = useServiceUrl(8188);
  if (!state) return <div className="h-96 rounded-2xl bg-surface" aria-busy="true" aria-label="Loading system" />;
  const { pod, comfy, catalogue } = state;
  const vol = pod.volume;
  const c = COMFY[comfy.state];
  const busy = comfy.state === "starting" || comfy.state === "stopping" || comfy.state === "killing";
  const blocked = comfy.restart_blocked_reason;
  const used = vol.total !== null && vol.free !== null ? vol.total - vol.free : null;

  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-1">
        <Heading
          action={
            <div className="flex items-center gap-2">
              {comfy.state === "running" && comfyUrl ? (
                <Button asChild size="xs" variant={comfy.restart_needed ? "quiet" : "default"}>
                  <a href={comfyUrl} target="_blank" rel="noreferrer">
                    <SquareArrowOutUpRight className="size-3.5" />
                    Open ComfyUI
                  </a>
                </Button>
              ) : (
                <Button size="xs" disabled>
                  <SquareArrowOutUpRight className="size-3.5" />
                  Open ComfyUI
                </Button>
              )}
              <Button size="xs" variant={comfy.restart_needed ? "default" : "quiet"} disabled={busy || !!blocked} title={blocked ?? undefined} className={cn(comfy.restart_needed && "ring-2 ring-brand ring-offset-2 ring-offset-surface disabled:opacity-80")} onClick={() => void act(() => api.restartComfy())}>
              <RotateCw className={cn("size-3.5", busy && "animate-spin")} />
                Restart
              </Button>
            </div>
          }
        >
          System
        </Heading>
        <Row
          icon={Activity}
          label="ComfyUI"
          value={
            <span className="inline-flex items-center gap-2">
              <span aria-hidden className={cn("size-2 rounded-full", c.dot)} />
              ComfyUI · {c.label}
            </span>
          }
        />
        {comfy.restart_needed && <span className="pl-10 text-label-md text-brand">{blocked ? "New nodes are installed. Restart once the downloads finish." : "New nodes are installed. Restart ComfyUI to load them."}</span>}
        <Row icon={Gpu} label="GPU" value={pod.gpu ? pod.gpu.replace(/^NVIDIA /, "") : "GPU not detected"} />
        <Row icon={MemoryStick} label="VRAM" value={pod.vram_gb ? `${pod.vram_gb} GB VRAM` : "VRAM unknown"} />
        <Row icon={Zap} label="SageAttention" value={pod.sage ? "SageAttention on" : "SageAttention off"} tone={pod.sage ? undefined : "text-muted-foreground"} />
        <Row icon={Box} label="Container disk" value={`${formatBytes(pod.container_disk.free)} free on pod disk`} />
        <div className="flex flex-col gap-2">
          <Row
            icon={HardDrive}
            label="Network volume"
            tone={vol.present ? undefined : "text-warning"}
            value={!vol.present ? "No network volume" : vol.free === null || vol.total === null ? (vol.used != null ? `${formatBytes(vol.used)} used` : "Volume attached") : `${formatBytes(vol.free)} free of ${formatBytes(vol.total)}`}
          />
          {vol.total !== null && used !== null && <Progress value={Math.round((used / vol.total) * 100)} aria-label="Volume used" className="ml-10 h-1.5 w-auto bg-surface-raised" />}
        </div>
      </section>

      <section className="flex flex-col gap-1 border-t border-border pt-5">
        <Heading
          action={
            <Button
              size="xs"
              variant="quiet"
              disabled={catalogue.refreshing}
              onClick={async () => {
                let res: { changed: boolean; source_errors: string[] } | null = null;
                if (await act(async () => void (res = await api.refreshCatalogue()))) {
                  const r = res as { changed: boolean; source_errors: string[] } | null;
                  notify(r?.changed ? "Updates found. Open a tile marked Update available." : "Up to date");
                  r?.source_errors.forEach((e) => notify(e, "error"));
                }
              }}
            >
              <RefreshCw className={cn("size-3.5", catalogue.refreshing && "animate-spin")} />
              Check
            </Button>
          }
        >
          Updates
        </Heading>
        <Row icon={RefreshCw} label="Last checked" value={`Checked ${formatAgo(catalogue.loaded_at)}`} tone="text-muted-foreground" />
      </section>

      <section className="flex flex-col gap-1 border-t border-border pt-5">
        <Heading>
          <span className="inline-flex items-center gap-1.5">
            <KeyRound aria-hidden className="size-3.5" />
            Tokens
          </span>
        </Heading>
        {TOKENS.map((t) => (
          <TokenRow key={t.kind} {...t} />
        ))}
        <p className="pt-1 text-label-md text-muted-foreground">Kept in this pod&apos;s memory only. Restarting the pod clears them.</p>
      </section>

      <section className="flex flex-wrap gap-2 border-t border-border pt-5">
        <Button size="sm" variant="quiet" onClick={onStatus}>
          <ScrollText />
          Boot log
        </Button>
        {jupyter && (
          <Button asChild size="sm" variant="quiet">
            <a href={jupyter} target="_blank" rel="noreferrer" className="text-foreground">
              <SquareTerminal />
              JupyterLab
            </a>
          </Button>
        )}
      </section>
    </div>
  );
}
