"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { formatBytes } from "@/lib/format";
import { useServiceUrl } from "@/lib/links";

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="flex flex-col gap-2 rounded-xl bg-surface p-5 shadow-hairline">
      <span className="text-label-md text-muted-foreground">{label}</span>
      <span className="text-2xl font-semibold tracking-tight">{value}</span>
      {note && <span className="text-body-sm text-instruction">{note}</span>}
    </div>
  );
}

export function StatusPage() {
  const { state, act } = useApp();
  const jupyter = useServiceUrl(8888);
  const [lines, setLines] = useState<string[] | null>(null);
  const [logError, setLogError] = useState(false);
  const logRef = useRef<HTMLPreElement>(null);

  useEffect(() => {
    let live = true;
    const load = () =>
      api
        .bootLog()
        .then((l) => live && (setLines(l), setLogError(false)))
        .catch(() => live && setLogError(true));
    void load();
    const t = setInterval(load, 5000);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, []);
  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [lines]);

  if (!state) return <div className="h-48 rounded-xl bg-surface" aria-busy="true" aria-label="Loading status" />;
  const { pod, comfy, lock } = state;
  const vol = pod.volume;
  const starting = comfy.state === "starting" || comfy.state === "stopping" || comfy.state === "killing";
  const blocked = comfy.restart_blocked_reason;

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-page-md">Status</h1>
      <div className="grid grid-cols-fill-lg gap-4">
        <Stat label="GPU" value={pod.gpu ?? "Not detected"} note={pod.vram_gb ? `${pod.vram_gb} GB VRAM` : undefined} />
        <Stat
          label="Network volume"
          value={!vol.present ? "Not attached" : vol.free === null ? "Attached" : `${formatBytes(vol.free)} free`}
          note={
            vol.present
              ? [`${vol.total !== null && vol.free !== null ? formatBytes(vol.total - vol.free) + " used of " + formatBytes(vol.total) : ""}`, lock.other_pods.length ? `Also in use by ${lock.other_pods.length} other ${lock.other_pods.length === 1 ? "pod" : "pods"}` : ""].filter(Boolean).join(" · ")
              : "Attach a network volume to the pod to install models."
          }
        />
        <Stat label="Container disk" value={`${formatBytes(pod.container_disk.free)} free`} note="Fast local copies sync to the volume in the background" />
        <Stat label="SageAttention" value={pod.sage ? "Enabled" : "Off"} note={pod.sage ? "Faster attention is on for ComfyUI" : "ComfyUI runs without it"} />
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap gap-3">
          <Button disabled={starting || !!blocked} onClick={() => void act(() => api.restartComfy())}>
            {starting ? "Restarting…" : blocked ? "Restart after queue" : "Restart ComfyUI"}
          </Button>
          {jupyter && (
            <Button asChild variant="outline">
              <a href={jupyter} target="_blank" rel="noreferrer">
                Open JupyterLab
              </a>
            </Button>
          )}
        </div>
        {blocked && <span className="text-label-md text-muted-foreground">{blocked}.</span>}
        {comfy.restart_needed && !blocked && <span className="text-label-md text-warning">New nodes or keys are waiting for a restart.</span>}
      </div>

      {(state.packs.length > 0 || state.catalogue.source_errors.length > 0) && (
        <section className="flex flex-col gap-2.5">
          <h2 className="text-title-md">Node packs and catalogue</h2>
          <ul className="flex flex-col gap-1.5 rounded-xl bg-surface p-4 text-body-sm shadow-hairline">
            {state.packs.map((p) => (
              <li key={p.name} className="flex flex-wrap justify-between gap-2">
                <span>{p.name}</span>
                <span className={p.error ? "text-destructive" : "text-muted-foreground"}>{p.error ?? p.state.replace(/_/g, " ")}</span>
              </li>
            ))}
            {state.catalogue.source_errors.map((e) => (
              <li key={e} className="text-warning">
                {e}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="flex flex-col gap-2.5">
        <h2 className="text-title-md">Boot log</h2>
        {logError && <span className="text-label-md text-destructive">Couldn&apos;t read the log. It will retry.</span>}
        <pre
          ref={logRef}
          tabIndex={0}
          aria-label="ComfyUI boot log"
          className="max-h-96 overflow-auto rounded-xl bg-surface p-4 text-label-md leading-loose text-instruction"
        >
          {lines === null ? "Loading…" : lines.length === 0 ? "The log is empty." : lines.join("\n")}
        </pre>
      </section>
    </div>
  );
}
