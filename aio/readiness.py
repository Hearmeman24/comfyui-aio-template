"""Derived, never stored: where a file is, and how ready a tile is."""
from __future__ import annotations

import os

from dataclasses import dataclass, field
from pathlib import Path
from typing import assert_never

from .states import DownloadJobState, FileLocation, Readiness

def file_location(dest: Path, local_stage: Path = Path("/hf_stage")) -> FileLocation:
    """absent | staged (a symlink into a download stage) | on_volume | dangling.

    A symlink pointing anywhere else (a user's own link) counts as on_volume:
    its bytes are not ours to move.
    """
    if dest.is_symlink():
        if not dest.exists():
            return FileLocation.DANGLING
        target = os.path.normpath(os.path.join(dest.parent, os.readlink(dest)))
        if target.startswith(str(local_stage).rstrip("/") + "/") or "/.hf_stage/" in target:
            return FileLocation.STAGED
        return FileLocation.ON_VOLUME
    if dest.is_file():
        return FileLocation.ON_VOLUME
    return FileLocation.ABSENT


@dataclass
class TileFacts:
    installed: bool
    error: str | None = None                       # catalogue said this tile can't be offered
    jobs: list[DownloadJobState] = field(default_factory=list)
    locations: dict[str, FileLocation] = field(default_factory=dict)
    gated: set[str] = field(default_factory=set)   # dests that need an HF token
    hf_token: bool = False
    packs_missing: list[str] = field(default_factory=list)
    packs_loaded: bool = True                      # False: installed packs not in ComfyUI yet
    unknown_types: list[str] = field(default_factory=list)  # with ComfyUI up, types nobody provides
    update_available: bool = False


def readiness(f: TileFacts) -> tuple[Readiness, str | None]:
    if f.error:
        return Readiness.UNSUPPORTED, f.error
    if f.unknown_types:
        return Readiness.UNSUPPORTED, ("This tile needs ComfyUI nodes this pod does not have: "
                                       + ", ".join(sorted(f.unknown_types)[:5]) + ".")
    if not f.installed:
        return Readiness.NOT_INSTALLED, None
    failed = running = queued = 0
    for s in f.jobs:
        match s:
            case DownloadJobState.FAILED:
                failed += 1
            case DownloadJobState.RUNNING:
                running += 1
            case DownloadJobState.QUEUED:
                queued += 1
            case DownloadJobState.DONE | DownloadJobState.CANCELLED:
                pass
            case _:
                assert_never(s)
    if failed:
        return Readiness.FAILED, "A download failed. Retry it from the queue."
    if running:
        return Readiness.DOWNLOADING, None
    if queued:
        return Readiness.QUEUED, None
    missing, staged = [], 0
    for dest, loc in f.locations.items():
        match loc:
            case FileLocation.ABSENT | FileLocation.DANGLING:
                missing.append(dest)
            case FileLocation.STAGED:
                staged += 1
            case FileLocation.ON_VOLUME:
                pass
            case _:
                assert_never(loc)
    if missing and not f.hf_token and any(d in f.gated for d in missing):
        return Readiness.NEEDS_TOKEN, ("Some of these models are gated on Hugging Face. "
                                       "Add your Hugging Face token in Settings to download them.")
    if missing:
        return Readiness.MISSING_FILES, f"{len(missing)} file(s) are missing. Install again to download them."
    if f.packs_missing:
        return Readiness.NEEDS_PACK, "Extra ComfyUI nodes are needed. Install again to add them."
    if not f.packs_loaded:
        return Readiness.NEEDS_RESTART, "Restart ComfyUI to load the new nodes."
    if staged:
        return Readiness.SAVING_TO_VOLUME, "Saving to volume, keep the pod running."
    if f.update_available:
        return Readiness.UPDATE_AVAILABLE, "A newer version of this tile is available."
    return Readiness.READY, None


def _norm(s: str) -> str:
    return "".join(s.lower().split())


def gpu_fit(rule: dict | None, section_title: str, gpu: str | None, vram_gb: float | None) -> dict:
    """recommended | untested | below_recommended | unknown, plus hover text. Never blocks.
    Matching is a case- and space-insensitive substring of the nvidia-smi name,
    so "RTX PRO 6000" does not match "RTX 6000 Ada"."""
    if not gpu:
        return {"status": "unknown", "detail": "No GPU was detected on this pod."}
    short = gpu.removeprefix("NVIDIA ").strip()
    rule = rule or {}
    if any(_norm(r) in _norm(gpu) for r in rule.get("recommended", [])):
        return {"status": "recommended", "detail": f"Fully supported on this {short}."}
    need = rule.get("min_vram_gb")
    # nvidia-smi reports usable MiB: an 80 GB card reads ~79.6 GB.
    if need and vram_gb is not None and vram_gb + 1 < need:
        cards = rule.get("recommended", [])
        names = cards[0] if len(cards) == 1 else ", ".join(cards[:-1]) + " or " + cards[-1] if cards else "a larger GPU"
        return {"status": "below_recommended",
                "detail": f"Recommended: {names} ({need} GB+). This GPU has {round(vram_gb)} GB, so ComfyUI "
                          "moves part of the model to system RAM. That works, but runs slower."}
    return {"status": "untested", "detail": f"Not tested on this {short}, but it has enough VRAM."}
