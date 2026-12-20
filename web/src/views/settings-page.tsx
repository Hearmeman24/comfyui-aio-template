"use client";

import { SystemPanel } from "@/components/system-panel";

/** Phones and tablets: the desktop drawer's content as a page. */
export function SettingsPage({ onStatus }: { onStatus: () => void }) {
  return (
    <div className="flex max-w-form flex-col gap-6">
      <h1 className="text-page-md">Settings</h1>
      <div className="rounded-2xl bg-surface p-5 shadow-hairline">
        <SystemPanel onStatus={onStatus} />
      </div>
    </div>
  );
}
