"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Chip } from "@/components/chip";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import type { TokenKind } from "@/lib/types";

const FIELDS: { kind: TokenKind; label: string }[] = [
  { kind: "hf", label: "Hugging Face token" },
  { kind: "civitai", label: "CivitAI token" },
  { kind: "openrouter", label: "OpenRouter key (Auto Prompt workflows)" },
];

function TokenRow({ kind, label }: { kind: TokenKind; label: string }) {
  const { state, act, notify } = useApp();
  const [value, setValue] = useState("");
  const status = state?.tokens[kind];
  const id = `token-${kind}`;
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!value.trim()) return;
        if (await act(() => api.setToken(kind, value.trim()))) {
          setValue("");
          notify(`${label} saved.`);
        }
      }}
    >
      <div className="flex flex-1 basis-72 flex-col gap-1.5">
        <label htmlFor={id} className="text-label-md text-muted-foreground">
          {label}
        </label>
        <Input
          id={id}
          type="password"
          autoComplete="off"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder={status?.set ? `Saved · ends ${status.last4 ?? "••••"}` : "Paste token"}
        />
      </div>
      <div className="flex h-control items-center">
        <Chip tone={status?.set ? "success" : "muted"}>{status?.set ? "Set" : "Not set"}</Chip>
      </div>
      <Button type="submit" variant="outline" disabled={!value.trim()}>
        Save
      </Button>
      {status?.set && (
        <Button type="button" variant="ghost" onClick={() => void act(() => api.clearToken(kind))}>
          Remove
        </Button>
      )}
    </form>
  );
}

export function SettingsPage() {
  return (
    <div className="flex max-w-form flex-col gap-6">
      <h1 className="text-page-md">Settings</h1>
      <section className="flex flex-col gap-4 rounded-2xl bg-surface p-5 shadow-hairline">
        <div className="flex flex-col gap-1">
          <h2 className="text-title-md">Tokens</h2>
          <p className="text-body-sm text-muted-foreground">Kept in this pod&apos;s memory only. Restarting the pod clears them. Saved tokens can&apos;t be read back, only replaced or removed.</p>
        </div>
        {FIELDS.map((f) => (
          <TokenRow key={f.kind} {...f} />
        ))}
        <p className="text-label-md text-muted-foreground">Saving the OpenRouter key needs a ComfyUI restart before Auto Prompt workflows can use it. The downloads panel offers the restart once the queue is empty.</p>
      </section>
    </div>
  );
}
