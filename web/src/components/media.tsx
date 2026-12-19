"use client";

import { useRef } from "react";
import { cn } from "@/lib/utils";
import type { MediaKind } from "@/lib/types";

/** Fills its frame. A video is a muted still that plays while hovered or focused. */
export function Media({ src, kind, className, alt = "" }: { src: string; kind: MediaKind; className?: string; alt?: string }) {
  const ref = useRef<HTMLVideoElement>(null);
  if (kind === "image") {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt={alt} loading="lazy" className={cn("absolute inset-0 size-full object-cover", className)} />;
  }
  const play = () => void ref.current?.play().catch(() => undefined);
  const stop = () => {
    const v = ref.current;
    if (!v) return;
    v.pause();
    v.currentTime = 0;
  };
  return (
    <video
      ref={ref}
      src={`${src}#t=0.1`}
      muted
      loop
      playsInline
      preload="metadata"
      aria-label={alt || undefined}
      onMouseEnter={play}
      onMouseLeave={stop}
      className={cn("absolute inset-0 size-full object-cover", className)}
    />
  );
}
