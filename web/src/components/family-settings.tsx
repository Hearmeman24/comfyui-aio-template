"use client";

import { useSyncExternalStore } from "react";
import { Popover as PopoverPrimitive } from "radix-ui";
import { Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogDescription, DialogTitle, BottomSheetContent } from "@/components/ui/dialog";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { AppState, FamilySetting, Section } from "@/lib/types";

const query = "(max-width: 699px)";
const subscribe = (cb: () => void) => {
  const m = window.matchMedia(query);
  m.addEventListener("change", cb);
  return () => m.removeEventListener("change", cb);
};
const useIsPhone = () =>
  useSyncExternalStore(
    subscribe,
    () => window.matchMedia(query).matches,
    () => false,
  );

function SettingRow({ setting, tiles }: { setting: FamilySetting; tiles: AppState["tiles"] }) {
  const { act } = useApp();
  const affected = tiles.filter((t) => setting.tiles.includes(t.id));
  const id = `fam-${setting.env}`;
  return (
    <div className="flex flex-col gap-2.5">
      <span id={id} className="text-body-sm font-medium">
        {setting.label}
      </span>
      <div role="radiogroup" aria-labelledby={id} className="flex gap-1 rounded-pill bg-background p-1">
        {setting.options.map((o) => (
          <button
            key={o}
            type="button"
            role="radio"
            aria-checked={o === setting.selected}
            onClick={() => o !== setting.selected && void act(() => api.setFamilyPrecision(setting.env, o))}
            className={cn(
              "flex h-control-sm flex-1 flex-col items-center justify-center rounded-pill text-body-sm font-medium",
              o === setting.selected ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {o}
            {o === setting.default && <span className="text-label-sm opacity-70">Default</span>}
          </button>
        ))}
      </div>
      <span className="text-label-md text-muted-foreground">Affects: {affected.map((t) => t.title).join(", ")}</span>
      {setting.cleanup && (
        <div className="flex flex-col gap-2 rounded-xl bg-background p-3">
          <span className="text-label-md text-instruction">
            {setting.cleanup.files} {setting.cleanup.files === 1 ? "file" : "files"} no longer used
          </span>
          <Button size="sm" variant="outline" onClick={() => void act(() => api.cleanupFamilyPrecision(setting.env))}>
            Delete old files · {formatBytes(setting.cleanup.size)}
          </Button>
        </div>
      )}
    </div>
  );
}

function Body({ section, tiles }: { section: Section; tiles: AppState["tiles"] }) {
  return (
    <div className="flex flex-col gap-5">
      {section.settings.map((s) => (
        <SettingRow key={s.env} setting={s} tiles={tiles} />
      ))}
    </div>
  );
}

/** Gear on a section header. Popover on desktop, bottom sheet on a phone. */
export function FamilySettingsButton({
  section,
  tiles,
  open,
  onOpenChange,
}: {
  section: Section;
  tiles: AppState["tiles"];
  open: boolean;
  onOpenChange: (o: boolean) => void;
}) {
  const phone = useIsPhone();
  if (section.settings.length === 0) return null;
  const gear = (
    <button
      type="button"
      aria-label={`${section.title} settings`}
      onClick={phone ? () => onOpenChange(true) : undefined}
      className="inline-flex size-control-sm items-center justify-center rounded-pill text-muted-foreground hover:bg-surface-raised hover:text-foreground"
    >
      <Settings2 className="size-4" />
    </button>
  );
  if (phone) {
    return (
      <>
        {gear}
        <Dialog open={open} onOpenChange={onOpenChange}>
          <BottomSheetContent aria-describedby={undefined}>
            <DialogTitle className="text-title-lg pr-12">{section.title} settings</DialogTitle>
            <DialogDescription className="sr-only">Precision for the models in this section.</DialogDescription>
            <Body section={section} tiles={tiles} />
          </BottomSheetContent>
        </Dialog>
      </>
    );
  }
  return (
    <PopoverPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <PopoverPrimitive.Trigger asChild>{gear}</PopoverPrimitive.Trigger>
      <PopoverPrimitive.Portal>
        <PopoverPrimitive.Content align="end" sideOffset={8} aria-label={`${section.title} settings`} className="z-overlay w-96 rounded-2xl bg-surface p-5 shadow-modal">
          <Body section={section} tiles={tiles} />
        </PopoverPrimitive.Content>
      </PopoverPrimitive.Portal>
    </PopoverPrimitive.Root>
  );
}
