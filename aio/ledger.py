"""Stored state on the volume, the per-pod write lock and pod heartbeats.

ledger.json (atomic tmp + os.replace):
  tiles: id -> {files: [dest], workflows: {rel: sha256}, precision: {env: profile},
                resolved_hash, packs: [repo]}
  files: dest -> {url, source: "owned" | "adopted"}
  packs: name -> {repo, sha}
  loras: dest -> {source, name, version, base_model, trigger_words, thumb_src, thumb_kind,
                  description, gallery, civitai_url}
  precision: swap-group env -> profile the user chose (one per env, shared by tiles)

Everything else (file -> tiles, file location, readiness, progress) is derived.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .states import LockState

LOCK_STALE_SECS = 120
HEARTBEAT_FRESH_SECS = 90
OWNED, ADOPTED = "owned", "adopted"


def empty() -> dict:
    return {"tiles": {}, "files": {}, "packs": {}, "loras": {}, "precision": {}}


class Ledger:
    def __init__(self, path: Path):
        self.path = path
        self.data = empty()
        try:
            loaded = json.loads(path.read_text())
            if isinstance(loaded, dict):
                for k in self.data:
                    if isinstance(loaded.get(k), dict):
                        self.data[k] = loaded[k]
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(self.data, indent=1, sort_keys=True))
        os.replace(tmp, self.path)

    @property
    def tiles(self) -> dict:
        return self.data["tiles"]

    @property
    def files(self) -> dict:
        return self.data["files"]

    @property
    def loras(self) -> dict:
        return self.data["loras"]

    @property
    def packs(self) -> dict:
        return self.data["packs"]


# --- pure functions ----------------------------------------------------------

def migrate_renamed(data: dict, renamed: dict) -> bool:
    """Move installed tiles whose id gut.json renamed (old -> new) onto the new
    id, merging when several old tiles became one. The new tile shows as
    update_available, and updating it fetches whatever it now needs."""
    changed = False
    for old, new in renamed.items():
        entry = data["tiles"].pop(old, None) if isinstance(new, str) and not old.startswith("_") else None
        if entry is None:
            continue
        cur = data["tiles"].setdefault(new, {"files": [], "old_files": [], "precision": {}, "workflows": {},
                                             "packs": [], "resolved_hash": ""})
        for k in ("files", "old_files", "packs"):
            cur[k] = list(dict.fromkeys(cur.get(k, []) + entry.get(k, [])))
        cur["workflows"] = {**entry.get("workflows", {}), **cur.get("workflows", {})}
        cur["precision"] = {**entry.get("precision", {}), **cur.get("precision", {})}
        cur["resolved_hash"] = ""   # differs from any real hash: shows as an update
        changed = True
    return changed


def file_tiles(tiles: dict) -> dict[str, list[str]]:
    """dest -> installed tiles listing it."""
    out: dict = {}
    for tid, t in tiles.items():
        for dest in t.get("files", []):
            out.setdefault(dest, []).append(tid)
    return out


def uninstall_plan(data: dict, tile_id: str) -> list[str]:
    """Files to delete when `tile_id` is uninstalled: only those the app
    downloaded (`owned`) and that no other installed tile lists."""
    tile = data["tiles"].get(tile_id)
    if not tile:
        return []
    others = set()
    for tid, t in data["tiles"].items():
        if tid != tile_id:
            others.update(t.get("files", []))
    return [d for d in tile.get("files", [])
            if data["files"].get(d, {}).get("source") == OWNED and d not in others]


# --- write lock and heartbeats -----------------------------------------------

def lock_state(lock_path: Path, pod_id: str, now: float | None = None) -> LockState:
    """free | mine | other. A lock whose mtime is older than LOCK_STALE_SECS is
    free (its pod stopped renewing it)."""
    now = time.time() if now is None else now
    try:
        st = lock_path.stat()
        owner = lock_path.read_text().strip()
    except OSError:
        return LockState.FREE
    if now - st.st_mtime > LOCK_STALE_SECS:
        return LockState.FREE
    return LockState.MINE if owner == pod_id else LockState.OTHER


def acquire_lock(lock_path: Path, pod_id: str) -> bool:
    match lock_state(lock_path, pod_id):
        case LockState.MINE:
            os.utime(lock_path)
            return True
        case LockState.OTHER:
            return False
        case LockState.FREE:
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path.unlink(missing_ok=True)  # stale or absent
            try:
                fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                return lock_state(lock_path, pod_id) is LockState.MINE
            with os.fdopen(fd, "w") as f:
                f.write(pod_id)
            return True


def release_lock(lock_path: Path, pod_id: str) -> None:
    if lock_state(lock_path, pod_id) is LockState.MINE:
        lock_path.unlink(missing_ok=True)


def beat(pods_dir: Path, pod_id: str) -> None:
    pods_dir.mkdir(parents=True, exist_ok=True)
    (pods_dir / pod_id).touch()


def other_pods(pods_dir: Path, pod_id: str, now: float | None = None) -> list[str]:
    now = time.time() if now is None else now
    out = []
    try:
        entries = list(pods_dir.iterdir())
    except OSError:
        return []
    for p in entries:
        try:
            if p.name != pod_id and now - p.stat().st_mtime < HEARTBEAT_FRESH_SECS:
                out.append(p.name)
        except OSError:
            continue
    return sorted(out)
