"use client";

import * as React from "react";
import { Progress as ProgressPrimitive } from "radix-ui";
import { cn } from "@/lib/utils";

type Tone = "brand" | "success" | "destructive";

const TONES: Record<Tone, string> = {
  brand: "bg-brand",
  success: "bg-success",
  destructive: "bg-destructive",
};

function Progress({
  className,
  value,
  tone = "brand",
  ...props
}: React.ComponentProps<typeof ProgressPrimitive.Root> & { tone?: Tone }) {
  return (
    <ProgressPrimitive.Root
      data-slot="progress"
      value={value}
      className={cn("relative h-1 w-full overflow-hidden rounded-pill bg-background", className)}
      {...props}
    >
      <ProgressPrimitive.Indicator
        className={cn("h-full w-full transition-transform", TONES[tone])}
        style={{ transform: `translateX(-${100 - (value ?? 0)}%)` }}
      />
    </ProgressPrimitive.Root>
  );
}

export { Progress };
