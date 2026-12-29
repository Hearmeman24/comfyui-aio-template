"""On-demand node packs: source on the volume's custom_nodes, deps from a wheel
cache on the volume (the boot hook reinstalls them with --no-index).

Which packs a tile needs is derived: packs whose node types the tile's
workflows use (KNOWN below is data: what each pack provides), plus the packs
its source template's flag asks for (`custom_nodes.flag_repos`, e.g. IM101).
A pack already in /ComfyUI/custom_nodes is baked and skipped.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .states import PACK_TABLE, PackEvent, PackInstallState, transition

# dir name -> repo, pinned sha (HEAD on 2026-12-19), node types it provides
KNOWN = {
    "ComfyUI-Impact-Pack": {
        "repo": "https://github.com/ltdrdata/ComfyUI-Impact-Pack.git",
        "sha": "cefd6ec120317b39b02d7ee441dca09b431014a7",
        "provides": {"ToBasicPipe", "FromBasicPipe_v2", "FromBasicPipe", "ImageListToImageBatch",
                     "ImpactSwitch", "DetailerForEach", "FaceDetailer", "SAMLoader"},
    },
    "ComfyUI_essentials": {
        "repo": "https://github.com/cubiq/ComfyUI_essentials.git",
        "sha": "9d9f4bedfc9f0321c19faf71855e228c93bd0dc9",
        "provides": {"SimpleMath+", "ImageResize+", "GetImageSize+", "ImageCrop+"},
    },
    "Magi2-ComfyUI-HmAI": {  # our own pack: always the newest version
        "repo": "https://github.com/Hearmeman24/Magi2-ComfyUI-HmAI.git",
        "sha": None,
        "provides": {"HmAIMagi2Loader", "HmAIMagi2TextEncode", "HmAIMagi2FirstFrame",
                     "HmAIMagi2References", "HmAIMagi2Sampler", "HmAIMagi2Decode"},
    },
}


@dataclass(frozen=True)
class PackSpec:
    dir: str
    repo: str
    sha: str | None


def parse_repo(spec: str) -> PackSpec:
    """`https://github.com/o/Name.git|sha` -> PackSpec("Name", url, sha)."""
    url, _, sha = spec.partition("|")
    name = url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
    return PackSpec(name, url, sha or None)


def needed(node_types: list[str], flag_repos: list[str], baked_dir: Path) -> list[PackSpec]:
    out: dict[str, PackSpec] = {}
    types = set(node_types)
    for name, k in KNOWN.items():
        if types & k["provides"]:
            out[name] = PackSpec(name, k["repo"], k["sha"])
    for spec in flag_repos:
        p = parse_repo(spec)
        out.setdefault(p.dir, p)
    return [p for p in out.values() if not (baked_dir / p.dir).is_dir()]


def provided_by(packs: list[PackSpec]) -> set[str]:
    out: set = set()
    for p in packs:
        out |= KNOWN.get(p.dir, {}).get("provides", set())
    return out


@dataclass
class Install:
    spec: PackSpec
    state: PackInstallState = PackInstallState.QUEUED
    error: str | None = None
    finished_at: float | None = None


class Packs:
    def __init__(self, *, volume_dir: Path, baked_dir: Path, wheels: Path, markers: Path):
        self.volume_dir = volume_dir
        self.baked_dir = baked_dir
        self.wheels = wheels
        self.markers = markers   # container disk: deps installed in THIS container
        self.installs: dict[str, Install] = {}
        self.newer: set[str] = set()   # unpinned packs with a newer version on GitHub
        self._lock = asyncio.Lock()

    def marker(self, name: str) -> Path:
        return self.markers / f"{name}.deps_ok"

    def present(self, name: str) -> bool:
        """Source on disk and deps installed in this container (or baked)."""
        if (self.baked_dir / name).is_dir():
            return True
        src = self.volume_dir / name
        return src.is_dir() and (self.marker(name).exists() or not (src / "requirements.txt").exists())

    def _move(self, inst: Install, event: PackEvent) -> None:
        inst.state = transition(PACK_TABLE, inst.state, event)
        if inst.state is not PackInstallState.FAILED:
            inst.error = None

    def request(self, spec: PackSpec) -> Install:
        inst = self.installs.get(spec.dir)
        if inst is None:
            inst = self.installs[spec.dir] = Install(spec)
        elif inst.state is PackInstallState.FAILED:
            self._move(inst, PackEvent.RETRY)
        elif inst.state is PackInstallState.INSTALLED and spec.dir in self.newer:
            self._move(inst, PackEvent.UPDATE)
        return inst

    async def check(self, specs: list[PackSpec]) -> None:
        """Note which unpinned packs on the volume are behind GitHub. When GitHub
        does not answer, what was known before stands."""
        for spec in specs:
            dest = self.volume_dir / spec.dir
            if spec.sha or not (dest / ".git").exists():
                continue
            have = await _output(GIT + ["-C", str(dest), "rev-parse", "HEAD"], 30)
            newest = await _output(GIT + ["ls-remote", spec.repo, "HEAD"], 30)
            if not have or not newest:
                continue
            if newest.split()[0] == have.strip():
                self.newer.discard(spec.dir)
            else:
                self.newer.add(spec.dir)

    async def run(self, inst: Install) -> bool:
        async with self._lock:
            match inst.state:
                case PackInstallState.QUEUED:
                    pass
                case PackInstallState.INSTALLED:
                    return True
                case PackInstallState.CLONING | PackInstallState.INSTALLING_DEPS | PackInstallState.FAILED:
                    return False
            self._move(inst, PackEvent.START)
            dest = self.volume_dir / inst.spec.dir
            if not dest.is_dir():
                ok = await self._clone(inst.spec, dest)
                if not ok:
                    self._move(inst, PackEvent.FAIL)
                    inst.error = f"{inst.spec.dir} could not be downloaded from GitHub. Retry later."
                    return False
            elif inst.spec.dir in self.newer:
                if not await self._pull(dest):
                    self._move(inst, PackEvent.FAIL)
                    inst.error = f"{inst.spec.dir} could not be updated from GitHub. Retry later."
                    return False
                # The new version may need other packages: not present until they are in.
                self.marker(inst.spec.dir).unlink(missing_ok=True)
                self.newer.discard(inst.spec.dir)
            self._move(inst, PackEvent.CLONED)
            if not await self._deps(dest):
                self._move(inst, PackEvent.FAIL)
                inst.error = f"{inst.spec.dir}'s Python requirements could not be installed."
                return False
            self.markers.mkdir(parents=True, exist_ok=True)
            self.marker(inst.spec.dir).touch()
            self._move(inst, PackEvent.DEPS_INSTALLED)
            inst.finished_at = time.time()
            return True

    async def _pull(self, dest: Path) -> bool:
        for cmd in (["fetch", "-q", "--depth=1", "origin", "HEAD"], ["reset", "-q", "--hard", "FETCH_HEAD"]):
            if await _run(GIT + ["-C", str(dest)] + cmd, 600) != 0:
                return False
        return True

    async def _clone(self, spec: PackSpec, dest: Path) -> bool:
        tmp = dest.with_name(f".{dest.name}.cloning")
        shutil.rmtree(tmp, ignore_errors=True)
        ref = spec.sha or "HEAD"
        steps = [["git", "init", "-q", str(tmp)],
                 ["git", "-C", str(tmp), "remote", "add", "origin", spec.repo],
                 ["git", "-C", str(tmp), "fetch", "-q", "--depth=1", "origin", ref],
                 ["git", "-C", str(tmp), "checkout", "-q", "FETCH_HEAD"]]
        for cmd in steps:
            if await _run(cmd, 600) != 0:
                shutil.rmtree(tmp, ignore_errors=True)
                return False
        os.replace(tmp, dest)
        return True

    async def _deps(self, src: Path) -> bool:
        req = src / "requirements.txt"
        if not req.exists():
            return True
        self.wheels.mkdir(parents=True, exist_ok=True)
        pip = [sys.executable, "-m", "pip"]
        log = self.markers / f"{src.name}.pip.log"
        self.markers.mkdir(parents=True, exist_ok=True)
        # Cache only what pip would add to this environment. A plain `pip wheel
        # -r` resolves torch from PyPI too, and the image's torch==…+cu130 pin
        # is not there, so any pack that depends on torch cannot resolve.
        report = self.markers / f"{src.name}.report.json"
        keep = self.markers / "keep-constraint.txt"
        keep.write_text(keep_constraint())
        if await _run(pip + ["install", "--dry-run", "--quiet", "--report", str(report),
                             "-c", str(keep), "-r", str(req)], 1800, log) != 0:
            return False
        try:
            items = json.loads(report.read_text()).get("install", [])
        except (OSError, ValueError):
            return False
        pins = [f"{i['metadata']['name']}=={i['metadata']['version']}" for i in items]
        # Wheels land on the volume first so the boot hook can reinstall offline.
        if pins and await _run(pip + ["wheel", "--no-deps", "-q", "-w", str(self.wheels)] + pins,
                               1800, log) != 0:
            return False
        return await _run(pip + ["install", "-q", "--no-index", "--find-links", str(self.wheels),
                                 "-c", str(keep), "-r", str(req)], 1800, log) == 0


# A pack may not move these: ComfyUI and the baked packs import them. pip then
# picks older pack deps instead (ComfyUI_essentials: rembg 2.0.90, not a
# Pillow 13 upgrade).
KEEP = ("numpy", "pillow", "opencv-python", "opencv-python-headless", "opencv-contrib-python",
        "safetensors", "transformers", "huggingface-hub", "onnxruntime-gpu")


def keep_constraint() -> str:
    from importlib import metadata
    lines = []
    for name in KEEP:
        try:
            lines.append(f"{name}=={metadata.version(name)}")
        except metadata.PackageNotFoundError:
            continue
    return "\n".join(lines) + "\n"


# A network volume can belong to another user id; git refuses such a folder otherwise.
GIT = ["git", "-c", "safe.directory=*"]


async def _output(cmd: list[str], timeout: float) -> str | None:
    """What cmd prints, or None when it fails or takes too long."""
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return None
    return out.decode() if proc.returncode == 0 else None


async def _run(cmd: list[str], timeout: float, log: Path | None = None) -> int:
    out = open(log, "ab") if log else None
    try:
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=out or asyncio.subprocess.DEVNULL,
                                                    stderr=out or asyncio.subprocess.DEVNULL)
        try:
            return await asyncio.wait_for(proc.wait(), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            return 1
    finally:
        if out:
            out.close()
