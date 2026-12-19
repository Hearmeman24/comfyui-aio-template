"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError } from "./api";
import type { AppState } from "./types";

export type Toast = { id: number; text: string; tone: "error" | "info" };

interface Ctx {
  state: AppState | null;
  /** Set when the last poll failed; the page keeps showing the last good state. */
  offline: string | null;
  refresh: () => Promise<void>;
  /** Run an API action: refresh afterwards, show the server's sentence as a toast on failure. Returns true on success. */
  act: (fn: () => Promise<unknown>) => Promise<boolean>;
  toasts: Toast[];
  dismiss: (id: number) => void;
  notify: (text: string, tone?: Toast["tone"]) => void;
  /** bytes per second, measured between polls */
  speed: number;
}

const AppCtx = createContext<Ctx | null>(null);

export function useApp(): Ctx {
  const c = useContext(AppCtx);
  if (!c) throw new Error("useApp outside AppStateProvider");
  return c;
}

/** Polls GET /api/state every 1 s while a job runs or ComfyUI isn't running, else every 5 s. */
export function AppStateProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AppState | null>(null);
  const [offline, setOffline] = useState<string | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [speed, setSpeed] = useState(0);
  const seq = useRef(0);
  const prev = useRef<{ at: number; bytes: number } | null>(null);

  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const notify = useCallback((text: string, tone: Toast["tone"] = "info") => {
    const id = ++seq.current;
    setToasts((t) => [...t, { id, text, tone }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), tone === "error" ? 9000 : 5000);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const next = await api.state();
      const bytes = next.jobs.filter((j) => j.state === "running").reduce((a, j) => a + j.done_bytes, 0);
      const now = Date.now();
      if (prev.current && now > prev.current.at) {
        const rate = ((bytes - prev.current.bytes) / (now - prev.current.at)) * 1000;
        setSpeed((s) => (rate > 0 ? (s === 0 ? rate : s * 0.6 + rate * 0.4) : s * 0.5));
      }
      prev.current = { at: now, bytes };
      setState(next);
      setOffline(null);
    } catch (e) {
      setOffline(e instanceof ApiError ? e.message : "Can't reach the All-in-One server on this pod.");
    }
  }, []);

  const busy = !state || state.comfy.state !== "running" || state.jobs.some((j) => j.state === "running" || j.state === "queued");
  const interval = busy ? 1000 : 5000;
  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), interval);
    return () => clearInterval(t);
  }, [refresh, interval]);

  const act = useCallback(
    async (fn: () => Promise<unknown>) => {
      try {
        await fn();
        await refresh();
        return true;
      } catch (e) {
        notify(e instanceof Error ? e.message : "Something went wrong. Try again.", "error");
        await refresh();
        return false;
      }
    },
    [refresh, notify],
  );

  const value = useMemo(() => ({ state, offline, refresh, act, toasts, dismiss, notify, speed }), [state, offline, refresh, act, toasts, dismiss, notify, speed]);
  return <AppCtx.Provider value={value}>{children}</AppCtx.Provider>;
}
