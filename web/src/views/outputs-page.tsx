"use client";

import { useEffect, useState } from "react";
import { Media } from "@/components/media";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { api, ApiError, outputUrl } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { formatBytes } from "@/lib/format";
import type { OutputItem } from "@/lib/types";

export function OutputsPage() {
  const { notify } = useApp();
  const [items, setItems] = useState<OutputItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [zipping, setZipping] = useState(false);

  useEffect(() => {
    let live = true;
    const load = () =>
      api.outputs().then(
        (i) => live && (setItems(i), setError(null)),
        (e) => live && setError(e instanceof ApiError ? e.message : "Couldn't list the outputs."),
      );
    void load();
    const t = setInterval(load, 10000);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, []);

  const toggle = (path: string) =>
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(path)) n.delete(path);
      else n.add(path);
      return n;
    });

  const chosen = (items ?? []).filter((i) => selected.has(i.path));
  const total = chosen.reduce((a, i) => a + i.size, 0);

  const zip = async () => {
    setZipping(true);
    try {
      const blob = await api.zipOutputs(chosen.map((i) => i.path));
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "outputs.zip";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      notify(e instanceof Error ? e.message : "The zip could not be made.", "error");
    } finally {
      setZipping(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-page-md">Outputs</h1>
        <div className="flex items-center gap-3">
          {chosen.length > 0 && (
            <>
              <span className="text-body-sm text-muted-foreground">{chosen.length} selected</span>
              <Button variant="ghost" size="sm" onClick={() => setSelected(new Set())}>
                Clear
              </Button>
            </>
          )}
          <Button disabled={chosen.length === 0 || zipping} onClick={() => void zip()}>
            {zipping ? "Zipping…" : chosen.length ? `Download zip · ${formatBytes(total)}` : "Download zip"}
          </Button>
        </div>
      </div>
      {error && (
        <p role="alert" className="text-body-sm text-destructive">
          {error}
        </p>
      )}
      {items === null && !error && <div className="h-48 rounded-xl bg-surface" aria-busy="true" aria-label="Loading outputs" />}
      {items?.length === 0 && <p className="text-muted-foreground">Nothing here yet. Images and videos you make in ComfyUI show up in this list.</p>}
      {items && items.length > 0 && (
        <div className="grid grid-cols-2 gap-3 tablet:grid-cols-fill-sm">
          {items.map((o) => (
            <div key={o.path} className="relative aspect-portrait overflow-hidden rounded-lg bg-surface">
              <Media src={outputUrl(o.path)} kind={o.kind} alt={o.name} />
              <Checkbox
                checked={selected.has(o.path)}
                onCheckedChange={() => toggle(o.path)}
                aria-label={`Select ${o.name}`}
                className="absolute top-2 left-2"
              />
              <span className="pointer-events-none absolute inset-x-0 bottom-0 truncate bg-media-scrim px-2.5 py-2 text-label-md text-on-media">{o.name}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
