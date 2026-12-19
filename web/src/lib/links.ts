"use client";

import { useSyncExternalStore } from "react";

/** ComfyUI and Jupyter live on the RunPod proxy: https://<pod>-8188.proxy.runpod.net. Derived from this page's host. */
export function serviceUrl(port: 8188 | 8888, loc: Pick<Location, "protocol" | "host" | "hostname">): string {
  if (loc.host.includes("-3000.")) return `${loc.protocol}//${loc.host.replace("-3000.", `-${port}.`)}/`;
  return `${loc.protocol}//${loc.hostname}:${port}/`;
}

const subscribe = () => () => undefined;

/** The link, or null in the static HTML (it has no host to read yet). */
export function useServiceUrl(port: 8188 | 8888): string | null {
  return useSyncExternalStore(
    subscribe,
    () => serviceUrl(port, window.location),
    () => null,
  );
}
