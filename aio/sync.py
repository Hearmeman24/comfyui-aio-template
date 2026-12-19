"""The app's single volume_sync.py runner, plus start-up recovery.

The runner copies staged files (symlinks into /hf_stage) onto the volume. It is
killed before any delete and before a download starts (the manager sweeps
`*.partial` in its destination dir, which would race an in-flight copy), and
restarted once downloads are idle.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sys
from pathlib import Path
from typing import Callable

from .jobs import kill_group
from .readiness import file_location
from .states import FileLocation


class SyncRunner:
    def __init__(self, *, volume_sync_py: Path, work_dir: Path, local_stage: Path,
                 enabled: bool, staged: Callable[[], list[Path]]):
        self.volume_sync_py = volume_sync_py
        self.work_dir = work_dir
        self.local_stage = local_stage
        self.enabled = enabled          # False without a volume: nothing to move
        self.staged = staged            # owned dests currently staged
        self.proc: asyncio.subprocess.Process | None = None
        self._dests: list[Path] = []
        self._lock = asyncio.Lock()

    @property
    def active(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    async def kick(self) -> None:
        """Start a run over every staged owned file, unless one is running."""
        async with self._lock:
            if not self.enabled or self.active:
                return
            dests = [d for d in self.staged()
                     if file_location(d, self.local_stage) is FileLocation.STAGED]
            if not dests:
                return
            self.work_dir.mkdir(parents=True, exist_ok=True)
            manifest = self.work_dir / "sync.tsv"
            manifest.write_text("".join(f"sync://{d.name}\t{d}\n" for d in dests))
            self._dests = dests
            log = open(self.work_dir / "sync.log", "ab")
            try:
                self.proc = await asyncio.create_subprocess_exec(
                    sys.executable, str(self.volume_sync_py), str(manifest),
                    stdout=log, stderr=asyncio.subprocess.STDOUT, start_new_session=True)
            finally:
                log.close()
            asyncio.create_task(self._reap(self.proc))

    async def _reap(self, proc) -> None:
        await proc.wait()
        # Files staged while this run was going are picked up by the next one.
        if proc is self.proc:
            self.proc = None
            await self.kick()

    async def stop(self) -> None:
        """Kill the runner (safe: the symlink stays) and drop its half copies."""
        async with self._lock:
            proc, self.proc = self.proc, None
            if proc is None or proc.returncode is not None:
                return
            await kill_group(proc.pid)
            try:
                await asyncio.wait_for(proc.wait(), 10)
            except asyncio.TimeoutError:
                pass
            for d in self._dests:
                p = d.with_name(d.name + ".partial")
                if p.is_file() and not p.is_symlink():
                    p.unlink(missing_ok=True)


def stage_root(target: Path, local_stage: Path) -> Path | None:
    """The per-file stage dir holding `target`: <stage>/<dest name>/..."""
    t = str(target)
    ls = str(local_stage).rstrip("/") + "/"
    if t.startswith(ls):
        return Path(ls) / t[len(ls):].split("/", 1)[0]
    if "/.hf_stage/" in t:
        head, rest = t.split("/.hf_stage/", 1)
        return Path(head) / ".hf_stage" / rest.split("/", 1)[0]
    return None


def delete_file(dest: Path, local_stage: Path) -> int:
    """Delete one owned file and, when staged, its stage copy. Returns bytes freed."""
    freed = 0
    if dest.is_symlink():
        target = Path(os.path.normpath(os.path.join(dest.parent, os.readlink(dest))))
        if file_location(dest, local_stage) is FileLocation.STAGED:
            try:
                freed = target.stat().st_size
            except OSError:
                pass
            dest.unlink(missing_ok=True)
            stage = stage_root(target, local_stage)
            if stage:
                shutil.rmtree(stage, ignore_errors=True)
            else:
                target.unlink(missing_ok=True)
        else:
            dest.unlink(missing_ok=True)
    elif dest.is_file():
        freed = dest.stat().st_size
        dest.unlink(missing_ok=True)
    dest.with_name(dest.name + ".partial").unlink(missing_ok=True)
    return freed


def sweep_orphan_stages(models_root: Path, local_stage: Path, volume_stages: bool) -> list[Path]:
    """Remove stage dirs that no symlink under models/ points into (a kill between
    volume_sync's os.replace and its stage unlink). Volume-side `.hf_stage` dirs
    are swept only when no other pod is active: theirs may be in flight."""
    targets: list[str] = []
    stage_parents: list[Path] = []
    if models_root.is_dir():
        for root, dirs, files in os.walk(models_root):
            if ".hf_stage" in dirs:
                stage_parents.append(Path(root) / ".hf_stage")
            for name in files + dirs:
                p = os.path.join(root, name)
                if os.path.islink(p):
                    targets.append(os.path.normpath(os.path.join(root, os.readlink(p))))
    removed = []
    candidates = [local_stage] + (stage_parents if volume_stages else [])
    for parent in candidates:
        if not parent.is_dir():
            continue
        for d in parent.iterdir():
            prefix = str(d) + "/"
            if not any(t.startswith(prefix) or t == str(d) for t in targets):
                shutil.rmtree(d, ignore_errors=True) if d.is_dir() else d.unlink(missing_ok=True)
                removed.append(d)
    return removed
