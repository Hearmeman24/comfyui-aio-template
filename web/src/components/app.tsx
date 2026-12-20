"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { DownloadsTray } from "@/components/downloads-tray";
import { Notice } from "@/components/notice";
import { SystemPanel } from "@/components/system-panel";
import { Header, PAGES, type PageId } from "@/components/header";
import { AppStateProvider, useApp } from "@/lib/app-state";
import { LorasPage } from "@/views/loras-page";
import { ModelsPage } from "@/views/models-page";
import { OutputsPage } from "@/views/outputs-page";
import { SettingsPage } from "@/views/settings-page";
import { StatusPage } from "@/views/status-page";
import { cn } from "@/lib/utils";

function Toasts() {
  const { toasts, dismiss } = useApp();
  return (
    <div role="status" aria-live="polite" className="fixed top-24 left-1/2 z-modal flex w-[calc(100%-2.5rem)] max-w-tray -translate-x-1/2 flex-col gap-2">
      {toasts.map((t) => (
        <div key={t.id} className={cn("flex items-start gap-3 rounded-box bg-surface-raised p-3.5 text-body-sm shadow-tray", t.tone === "error" && "text-destructive-hover")}>
          <span className="flex-1">{t.text}</span>
          <button type="button" aria-label="Dismiss" onClick={() => dismiss(t.id)} className="inline-flex size-6 items-center justify-center text-muted-foreground hover:text-foreground">
            <X className="size-4" />
          </button>
        </div>
      ))}
    </div>
  );
}

function Shell() {
  const { state, offline } = useApp();
  const [page, setPage] = useState<PageId>("models");

  useEffect(() => {
    const read = () => {
      const h = window.location.hash.slice(1);
      if (PAGES.some((p) => p.id === h)) setPage(h as PageId);
    };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  const go = (p: PageId) => {
    setPage(p);
    window.history.replaceState(null, "", `#${p}`);
  };

  const noVolume = state ? !state.pod.volume.present : false;
  return (
    <div className="min-h-dvh pb-32 desktop:pr-panel">
      <Header page={page} onPage={go} />
      <main className="mx-auto flex w-full max-w-content flex-col gap-6 px-5 pt-2 tablet:px-gutter">
        {offline && (
          <Notice tone="error" role="alert" title="Can't reach this pod">
            {offline}
          </Notice>
        )}
        {noVolume && (
          <Notice tone="warning" title="No network volume attached">
            Models, LoRAs and outputs are saved on this pod&rsquo;s own disk and are lost when the pod is terminated. To keep them, deploy with a network volume.
          </Notice>
        )}
        {page === "models" && <ModelsPage />}
        {page === "loras" && <LorasPage />}
        {page === "outputs" && <OutputsPage />}
        {page === "status" && <StatusPage />}
        {page === "settings" && <SettingsPage onStatus={() => go("status")} />}
      </main>
      <aside aria-label="System" className="fixed inset-y-0 right-0 hidden w-panel overflow-y-auto border-l border-border bg-surface px-5 py-6 desktop:block">
        <SystemPanel onStatus={() => go("status")} />
      </aside>
      <DownloadsTray />
      <Toasts />
    </div>
  );
}

export function App() {
  return (
    <AppStateProvider>
      <Shell />
    </AppStateProvider>
  );
}
