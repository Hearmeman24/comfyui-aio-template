"""aiohttp app: serves web/out and the /api described in internal_docs/contract.md."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urljoin, urlparse

import aiohttp
from aiohttp import web

from . import catalogue as catalogue_mod
from . import ledger as L
from . import loras as loras_mod
from . import outputs as outputs_mod
from . import packs as packs_mod
from .comfy import Comfy
from .config import Config
from .jobs import Jobs
from .readiness import TileFacts, file_location, gpu_fit, readiness
from .states import ComfyProcessState, DownloadJobState, FileLocation, Readiness
from .sync import SyncRunner, delete_file, sweep_orphan_stages
from .tokens import Tokens

log = logging.getLogger("aio")
FLOOR_MB = 10.0
DONE_JOBS_KEPT = 50
# Frontend-only node types: never in /object_info, so never "missing".
VIRTUAL_TYPES = {"Note", "MarkdownNote", "Reroute", "PrimitiveNode", "GetNode", "SetNode",
                 "Fast Bypasser (rgthree)", "Fast Muter (rgthree)", "Fast Groups Bypasser (rgthree)",
                 "Fast Groups Muter (rgthree)", "Bookmark (rgthree)", "Label (rgthree)",
                 "Fast Actions Button (rgthree)", "Node Combiner (rgthree)", "Image Comparer (rgthree)"}
MEDIA_HOST = "image.civitai.com"
MEDIA_MAX = 60 * 1024 * 1024


class UserError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class App:
    def __init__(self, cfg: Config, refresh_sources: bool = True):
        self.cfg = cfg
        self.refresh_sources = refresh_sources
        self.tokens = Tokens()
        self.ledger = L.Ledger(cfg.state_dir / "ledger.json")
        self.lock_path = cfg.state_dir / "write.lock"
        self.pods_dir = cfg.state_dir / "pods"
        self.catalogue: catalogue_mod.Catalogue | None = None
        self.sizes: dict[str, int] = {}
        self.sizes_path = cfg.state_dir / "sizes.json"
        try:
            self.sizes = json.loads(self.sizes_path.read_text())
        except (OSError, ValueError):
            pass
        self.loaded_types: set[str] | None = None
        self.gpu, self.vram_gb, self.compute_cap = gpu_info()
        self.sync = SyncRunner(volume_sync_py=cfg.runtime_dir / "src/volume_sync.py",
                               work_dir=cfg.container_dir, local_stage=cfg.local_stage,
                               enabled=cfg.volume_present, staged=self.owned_dests)
        self.jobs = Jobs(manager_py=cfg.runtime_dir / "src/hf_download_manager.py",
                         work_dir=cfg.container_dir / "jobs", local_stage=cfg.local_stage,
                         stage_local=cfg.stage_local, hf_token=lambda: self.tokens.get("hf"),
                         civitai_token=lambda: self.tokens.get("civitai"),
                         before_start=self.sync.stop, on_settled=self._job_settled)
        self.packs = packs_mod.Packs(volume_dir=cfg.volume_custom_nodes,
                                     baked_dir=cfg.comfy_dir / "custom_nodes",
                                     wheels=cfg.state_dir / "wheels",
                                     markers=cfg.container_dir / "packs")
        self.comfy = Comfy(comfy_dir=cfg.comfy_dir, spec_path=cfg.container_dir / "comfy_spec.json",
                           url=cfg.comfy_url,
                           fallback_log=cfg.root / f"comfyui_{cfg.pod_id}_nohup.log",
                           openrouter=lambda: self.tokens.get("openrouter"))
        self._resolver: loras_mod.Resolver | None = None
        self._refresh: asyncio.Task | None = None
        self._bg: list[asyncio.Task] = []
        self.vol_quota: int | None = None   # bytes, from RunPod's API
        self.vol_used: int | None = None    # bytes, measured on the volume

    # ---------------------------------------------------------------- helpers
    def owned_dests(self) -> list[Path]:
        return [Path(d) for d, f in self.ledger.files.items() if f.get("source") == L.OWNED]

    def dest(self, rel: str) -> Path:
        return self.cfg.models / rel

    def cat(self) -> catalogue_mod.Catalogue:
        if self.catalogue is None:
            raise UserError("The catalogue is still loading. Try again in a few seconds.", 503)
        return self.catalogue

    def resolver(self) -> loras_mod.Resolver:
        if self._resolver is None:
            self._resolver = loras_mod.Resolver(self.cfg.runtime_dir, self.cfg.loras,
                                                lambda: self.tokens.get("civitai"),
                                                lambda: self.tokens.get("hf"))
        return self._resolver

    def take_lock(self) -> None:
        if not L.acquire_lock(self.lock_path, self.cfg.pod_id):
            raise UserError("Another pod is downloading to this network volume. "
                            "Wait for it to finish, then try again.", 409)

    def size_of(self, url: str) -> int | None:
        return self.sizes.get(url)

    def volume_view(self) -> dict:
        cfg = self.cfg
        d = disk(cfg.root if cfg.volume_present else None)
        if cfg.volume_present and d["total"] is None and self.vol_used is not None:
            d["used"] = self.vol_used
            if self.vol_quota:
                d = {"free": max(0, self.vol_quota - self.vol_used), "total": self.vol_quota, "used": self.vol_used}
        return {"present": cfg.volume_present, "used": None, **d}

    # ---------------------------------------------------------------- lifecycle
    async def start(self) -> None:
        for d in (self.cfg.container_dir, self.cfg.state_dir):
            d.mkdir(parents=True, exist_ok=True)
        L.beat(self.pods_dir, self.cfg.pod_id)
        loop = asyncio.get_running_loop()
        self.catalogue = await loop.run_in_executor(
            None, lambda: catalogue_mod.Catalogue(self.cfg, refresh=self.refresh_sources))
        if L.migrate_renamed(self.ledger.data, self.catalogue.gut.get("renamed_tiles") or {}):
            self.ledger.save()
        await self.recover()
        self._bg += [asyncio.create_task(self._loop(self._heartbeat, 30)),
                     asyncio.create_task(self._loop(self._comfy_tick, 2)),
                     asyncio.create_task(self._loop(self._fetch_sizes, 60)),
                     asyncio.create_task(self._loop(self._volume_tick, 300))]

    async def stop(self) -> None:
        for t in self._bg:
            t.cancel()

    async def _loop(self, fn, every: float) -> None:
        while True:
            try:
                await fn()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - a background loop must survive
                log.exception("background task failed")
            await asyncio.sleep(every)

    @property
    def refreshing(self) -> bool:
        return self._refresh is not None and not self._refresh.done()

    async def refresh(self) -> dict:
        """Re-fetch the sources and re-resolve every tile. Single-flight: a call
        during a refresh waits on the same one. Installed files are never
        touched; a changed resolution shows as update_available."""
        if not self.refreshing:
            self._refresh = asyncio.create_task(self._do_refresh())
        return await asyncio.shield(self._refresh)

    async def _do_refresh(self) -> dict:
        old = self.cat()
        new = await asyncio.get_running_loop().run_in_executor(
            None, lambda: catalogue_mod.Catalogue(self.cfg, refresh=self.refresh_sources))

        def fingerprint(cat):
            return {t.id: cat.resolve(t.id, self._precision_in(cat, t)).hash for t in cat.tiles}
        loop = asyncio.get_running_loop()
        before = await loop.run_in_executor(None, fingerprint, old)
        after = await loop.run_in_executor(None, fingerprint, new)
        newer = set(self.packs.newer)
        await self.packs.check([packs_mod.PackSpec(n, k["repo"], k["sha"]) for n, k in packs_mod.KNOWN.items()])
        self.catalogue = new
        return {"ok": True, "changed": before != after or newer != self.packs.newer, "source_errors": new.source_errors}

    async def recover(self) -> None:
        """Start-up Sync duties: sweep orphan stages, re-queue dangling owned
        files (only when no other pod is active), restart the sync runner."""
        alone = not L.other_pods(self.pods_dir, self.cfg.pod_id)
        await asyncio.get_running_loop().run_in_executor(
            None, sweep_orphan_stages, self.cfg.models, self.cfg.local_stage, alone)
        if alone:
            urls = {}
            for d in self.owned_dests():
                if file_location(d, self.cfg.local_stage) is FileLocation.DANGLING:
                    d.unlink(missing_ok=True)
                    urls[d] = self.ledger.files[str(d)]
            if urls and L.acquire_lock(self.lock_path, self.cfg.pod_id):
                ft = L.file_tiles(self.ledger.tiles)
                for d, f in urls.items():
                    lora = str(d) in self.ledger.loras
                    job = self.jobs.ensure(d, f["url"], kind="lora" if lora else "model",
                                           min_size_mb=f.get("min_size_mb"),
                                           civitai=bool(f.get("civitai")))
                    job.tiles.update(ft.get(str(d), []))
                await self.jobs.pump()
        await self.sync.kick()

    async def _heartbeat(self) -> None:
        L.beat(self.pods_dir, self.cfg.pod_id)
        installing = any(i.state.value in ("queued", "cloning", "installing_deps")
                         for i in self.packs.installs.values())
        if self.jobs.active() or self.sync.active or installing:
            L.acquire_lock(self.lock_path, self.cfg.pod_id)
        else:
            L.release_lock(self.lock_path, self.cfg.pod_id)

    async def _volume_tick(self) -> None:
        # df on a RunPod network volume shows the whole storage cluster, so the volume's
        # own size comes from RunPod's API (the pod's own key, which RunPod sets), and
        # the space used is measured by walking the volume.
        if not self.cfg.volume_present:
            return
        if self.vol_quota is None:
            self.vol_quota = await volume_quota(os.environ.get("RUNPOD_API_KEY"), os.environ.get("RUNPOD_POD_ID"))
        if shutil.disk_usage(self.cfg.root).total > SHARED_FS_BYTES:
            self.vol_used = await asyncio.to_thread(tree_size, self.cfg.root)

    async def _comfy_tick(self) -> None:
        before = self.comfy.state
        await self.comfy.tick()
        if self.comfy.state is ComfyProcessState.RUNNING and (
                before is not ComfyProcessState.RUNNING or self.loaded_types is None):
            self.loaded_types = await self.comfy.object_info_types()
        elif self.comfy.state is not ComfyProcessState.RUNNING:
            self.loaded_types = None

    async def _fetch_sizes(self) -> None:
        if not self.catalogue:
            return
        urls = set()
        for t in self.catalogue.tiles:
            for f in self.catalogue.resolve(t.id, self._precision(t)).files:
                urls.add(f.url)
        todo = [u for u in urls if u not in self.sizes]
        if not todo:
            return
        hf = self.tokens.get("hf")
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s:
            for u in todo:
                size = await remote_size(s, u, hf)
                if size:
                    self.sizes[u] = size
        tmp = self.sizes_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.sizes))
        os.replace(tmp, self.sizes_path)

    async def _job_settled(self, job) -> None:
        if job.state is DownloadJobState.DONE:
            if job.kind == "lora":
                await self._save_thumb(Path(job.dest))
            if not self.jobs.running():
                await self.sync.kick()

    # ---------------------------------------------------------------- tiles
    def _precision(self, tile) -> dict:
        return self._precision_in(self.cat(), tile)

    def _precision_in(self, cat, tile) -> dict:
        """selected per swap-group env: the user's stored choice for that env
        (one choice per env, shared by every tile in it, e.g. minimax_quant for
        H3 video and H3 Image), else the GPU-aware recommendation."""
        chosen = self.ledger.data.setdefault("precision", {})
        out = {}
        for g in cat.precision_groups(tile):
            c = legacy_profile(chosen.get(g["env"]), g)
            out[g["env"]] = c if c in g["profiles"] else catalogue_mod.recommended_profile(g, self.compute_cap, cat.gut.get("precision_defaults"))
        return out

    async def install(self, tile_id: str, precision: dict | None = None, parts: list[str] | None = None) -> None:
        """Install (or update) a tile. A kit with parts installs the chosen parts
        plus any already installed; with none chosen, the installed ones, or all."""
        cat = self.cat()
        tile = cat.by_id.get(tile_id)
        if not tile:
            raise UserError("There is no such tile.", 404)
        prec = self._precision(tile)
        prec.update(precision or {})
        for g in cat.precision_groups(tile):
            if prec.get(g["env"], g["default"]) not in g["profiles"]:
                raise UserError("That precision is not offered for this tile.")
        res = cat.resolve(tile_id, prec)
        if res.error:
            raise UserError(res.error, 409)
        self.take_lock()
        self.ledger.data.setdefault("precision", {}).update(res.precision)
        old = self.ledger.tiles.get(tile_id, {})
        chosen: list[str] = []
        files = res.files
        if tile.parts:
            ids = [p["id"] for p in tile.parts]
            if any(p not in ids for p in parts or []):
                raise UserError("That part is not offered for this kit.")
            have = old.get("parts", ids if old else [])
            asked = parts if parts is not None else ([] if old else ids)
            chosen = [i for i in ids if i in set(have) | set(asked)]
            if not chosen:
                raise UserError("Pick at least one part of the kit to install.")
            files = catalogue_mod.part_files(res.files, tile.parts, chosen)
        dests = [str(self.dest(f.rel)) for f in files]
        stale = sorted((set(old.get("files", [])) | set(old.get("old_files", []))) - set(dests))
        entry = {"files": dests, "old_files": stale, "precision": res.precision,
                 "resolved_hash": res.hash, "workflows": dict(old.get("workflows", {})),
                 "packs": []}
        if tile.parts:
            entry["parts"] = chosen
        hf = bool(self.tokens.get("hf"))
        for f, d in zip(files, dests):
            dest = Path(d)
            loc = file_location(dest, self.cfg.local_stage)
            known = self.ledger.files.get(d)
            if known is None:
                floor = (f.min_size_mb or FLOOR_MB) * 1024 * 1024
                present = loc in (FileLocation.ON_VOLUME, FileLocation.STAGED) and dest.stat().st_size >= floor
                self.ledger.files[d] = {"url": f.url, "source": L.ADOPTED if present else L.OWNED,
                                        "min_size_mb": f.min_size_mb}
                if present:
                    continue
            if loc in (FileLocation.ON_VOLUME, FileLocation.STAGED):
                continue
            if f.gated and not hf:
                continue  # readiness says needs_token; queued once a token is saved
            self.jobs.ensure(dest, f.url, tile=tile_id, min_size_mb=f.min_size_mb,
                             total=self.size_of(f.url))
        # Workflows: never clobber a copy the user edited.
        for rel, data in res.workflows.items():
            out = self.cfg.workflows / rel
            new = sha256(data)
            if out.is_file():
                cur = sha256(out.read_bytes())
                if cur not in (new, old.get("workflows", {}).get(rel)):
                    continue
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            entry["workflows"][rel] = new
        needed = packs_mod.needed(res.node_types, cat.packs_for(tile, res.precision),
                                  self.cfg.comfy_dir / "custom_nodes")
        entry["packs"] = [p.dir for p in needed]
        self.ledger.tiles[tile_id] = entry
        self.ledger.save()
        for spec in needed:
            if not self.packs.present(spec.dir) or spec.dir in self.packs.newer:
                inst = self.packs.request(spec)
                asyncio.create_task(self._run_pack(inst))
        await self.jobs.pump()

    def default_profile(self, group: dict) -> str:
        return catalogue_mod.recommended_profile(
            group, self.compute_cap, self.cat().gut.get("precision_defaults"))

    def env_tiles(self, env: str) -> list:
        cat = self.cat()
        return [t for t in cat.tiles if any(g["env"] == env for g in cat.precision_groups(t))]

    async def set_precision(self, env: str, profile: str) -> None:
        """One choice per swap-group env (a family setting), shared by every
        tile using it: store it, then re-resolve each installed tile using the
        env. New files queue; the old profile's files are only offered for
        delete (cleanup_precision), never auto-deleted."""
        tiles = self.env_tiles(env)
        if profile == LEGACY_PROFILE:
            profile = "bf16"
        groups = [g for t in tiles for g in self.cat().precision_groups(t) if g["env"] == env]
        if not groups or any(profile not in g["profiles"] for g in groups):
            raise UserError("That precision is not offered here.")
        self.ledger.data.setdefault("precision", {})[env] = profile
        self.ledger.save()
        for t in tiles:
            if t.id in self.ledger.tiles:
                await self.install(t.id)

    def cleanup_files(self, env: str) -> list[str]:
        """Earlier profiles' owned files of `env` that no installed tile needs:
        exactly what cleanup_precision deletes."""
        tiles = [t.id for t in self.env_tiles(env) if t.id in self.ledger.tiles]
        return sorted({d for tid in tiles for d in self.stale_files(tid)})

    async def cleanup_precision(self, env: str) -> int:
        """Delete the previous profiles' owned files no installed tile needs."""
        tiles = [t.id for t in self.env_tiles(env) if t.id in self.ledger.tiles]
        doomed = self.cleanup_files(env)
        await self.sync.stop()
        freed = 0
        try:
            for d in doomed:
                job = self.jobs.for_dest(d)
                if job and job.state in (DownloadJobState.QUEUED, DownloadJobState.RUNNING):
                    await self.jobs.cancel(job.id)
                freed += delete_file(Path(d), self.cfg.local_stage)
                self.ledger.files.pop(d, None)
            for tid in tiles:
                self.ledger.tiles[tid]["old_files"] = [
                    d for d in self.ledger.tiles[tid].get("old_files", []) if d not in doomed]
            self.ledger.save()
        finally:
            await self.sync.kick()
        return freed

    def family_settings(self, section_id: str) -> list[dict]:
        cat = self.cat()
        chosen = self.ledger.data.get("precision") or {}
        out: dict = {}
        for t in cat.tiles:
            if t.section != section_id:
                continue
            for g in cat.precision_groups(t):
                s = out.get(g["env"])
                if s is None:
                    default = self.default_profile(g)
                    c = legacy_profile(chosen.get(g["env"]), g)
                    sel = c if c in g["profiles"] else default
                    s = out[g["env"]] = {"kind": "precision", "env": g["env"], "label": "",
                                         "options": profile_options(g), "selected": sel,
                                         "default": default, "tiles": [], "_titles": []}
                s["tiles"].append(t.id)
                s["_titles"].append(t.title)
        for s in out.values():
            doomed = self.cleanup_files(s["env"])
            size = 0
            for d in doomed:
                try:
                    size += Path(d).stat().st_size
                except OSError:
                    pass
            s["cleanup"] = {"files": len(doomed), "size": size} if doomed else None
            titles = s.pop("_titles")
            s["label"] = titles[0] if len(titles) == 1 else ", ".join(titles[:-1]) + " and " + titles[-1]
        return list(out.values())

    def tile_files(self) -> set[str]:
        out = set(self.ledger.files)
        for t in self.ledger.tiles.values():
            out.update(t.get("files", []))
        return out

    def stale_files(self, tile_id: str) -> list[str]:
        """The previous precision's owned files that no installed tile lists."""
        listed = L.file_tiles(self.ledger.tiles)
        return [d for d in self.ledger.tiles.get(tile_id, {}).get("old_files", [])
                if self.ledger.files.get(d, {}).get("source") == L.OWNED and d not in listed]

    async def _run_pack(self, inst) -> None:
        if await self.packs.run(inst):
            self.ledger.packs[inst.spec.dir] = {"repo": inst.spec.repo, "sha": inst.spec.sha}
            self.ledger.save()
            self.comfy.restart_needed = True

    async def queue_gated(self) -> None:
        """A Hugging Face token arrived: queue gated files installed tiles still miss."""
        if not self.catalogue:
            return
        for tid, t in self.ledger.tiles.items():
            if tid not in self.catalogue.by_id:
                continue
            res = self.catalogue.resolve(tid, t.get("precision"))
            for f in res.files:
                d = self.dest(f.rel)
                if f.gated and str(d) in t["files"] and file_location(d, self.cfg.local_stage) in (
                        FileLocation.ABSENT, FileLocation.DANGLING):
                    self.take_lock()
                    self.jobs.ensure(d, f.url, tile=tid, min_size_mb=f.min_size_mb,
                                     total=self.size_of(f.url))
        await self.jobs.pump()

    def uninstall_files(self, tile_id: str) -> list[str]:
        """Exactly what uninstall deletes: the tile's owned files, including an
        earlier precision's, that no other installed tile lists."""
        return list(dict.fromkeys(L.uninstall_plan(self.ledger.data, tile_id) + self.stale_files(tile_id)))

    async def uninstall(self, tile_id: str, confirm_other_pods: bool = False) -> int:
        if tile_id not in self.ledger.tiles:
            raise UserError("This tile is not installed.", 404)
        others = L.other_pods(self.pods_dir, self.cfg.pod_id)
        if others and not confirm_other_pods:
            raise UserError("Another pod is using this network volume and may need these files. "
                            "Confirm to delete them anyway.", 409)
        data = self.ledger.data
        doomed = self.uninstall_files(tile_id)
        self.jobs.forget_tile(tile_id)
        for d in doomed:
            job = self.jobs.for_dest(d)
            if job and job.state in (DownloadJobState.QUEUED, DownloadJobState.RUNNING) and not job.tiles:
                await self.jobs.cancel(job.id)
        await self.sync.stop()   # nothing may copy a file back after we delete it
        freed = 0
        try:
            for d in doomed:
                freed += delete_file(Path(d), self.cfg.local_stage)
                self.ledger.files.pop(d, None)
            for rel, digest in data["tiles"][tile_id].get("workflows", {}).items():
                p = self.cfg.workflows / rel
                if p.is_file() and sha256(p.read_bytes()) == digest:
                    p.unlink()
            del self.ledger.tiles[tile_id]
            self.ledger.save()
        finally:
            await self.sync.kick()
        return freed

    # ---------------------------------------------------------------- views
    def tile_view(self, tile, ft: dict, packs_state: dict) -> dict:
        cat = self.cat()
        installed = self.ledger.tiles.get(tile.id)
        prec = self._precision(tile)
        res = cat.resolve(tile.id, prec)
        by_dest = {str(self.dest(f.rel)): f for f in res.files}
        dests = installed["files"] if installed else list(by_dest)
        if installed and tile.parts:
            # The parts not installed yet still show, so their sizes can be offered.
            dests = list(dict.fromkeys(dests + list(by_dest)))
        files, locs, gated, total = [], {}, set(), 0
        left: int | None = 0  # bytes still to download; None when a missing file has no size
        for d in dests:
            f = by_dest.get(d)
            url = (f.url if f else self.ledger.files.get(d, {}).get("url"))
            loc = file_location(Path(d), self.cfg.local_stage)
            size = self.size_of(url) if url else None
            if size is None:
                total = None
            elif total is not None:
                total += size
            locs[d] = loc
            if loc in (FileLocation.ABSENT, FileLocation.DANGLING) and left is not None:
                left = None if size is None else left + size
            if f and f.gated:
                gated.add(d)
            files.append({"name": f.name if f else Path(d).name, "size": size, "location": loc.value,
                          "shared_with": [t for t in ft.get(d, []) if t != tile.id],
                          "gated": bool(f and f.gated)})
        free = None
        if installed:
            free = 0
            for d in self.uninstall_files(tile.id):
                try:
                    free += Path(d).stat().st_size
                except OSError:
                    pass
        needed = packs_mod.needed(res.node_types, cat.packs_for(tile, prec),
                                  self.cfg.comfy_dir / "custom_nodes")
        missing = [p for p in needed if not self.packs.present(p.dir)]
        unknown: list[str] = []
        packs_loaded = True
        if self.loaded_types is not None and not res.error:
            absent = set(res.node_types) - self.loaded_types - VIRTUAL_TYPES - packs_mod.provided_by(missing)
            fresh = [p for p in needed if (i := self.packs.installs.get(p.dir)) and i.finished_at
                     and (self.comfy.started_at or 0) < i.finished_at]
            if absent and fresh:
                packs_loaded = False
            else:
                unknown = sorted(absent)
        update = bool(installed and (installed.get("resolved_hash") != res.hash
                                     or any(p.dir in self.packs.newer for p in needed)))
        jobs = [j.state for d in dests if (j := self.jobs.for_dest(d)) and tile.id in j.tiles]
        state, detail = readiness(TileFacts(
            installed=bool(installed), error=res.error, jobs=jobs, locations=locs, gated=gated,
            hf_token=bool(self.tokens.get("hf")), packs_missing=[p.dir for p in missing],
            packs_loaded=packs_loaded, unknown_types=unknown, update_available=update))
        stale = self.stale_files(tile.id) if installed else []
        if stale and state in (Readiness.READY, Readiness.SAVING_TO_VOLUME, Readiness.UPDATE_AVAILABLE):
            gb = sum(Path(d).stat().st_size for d in stale if Path(d).exists()) / 1e9
            detail = (f"Files from the previous precision ({gb:.1f} GB) are still on disk. "
                      "Delete them from this family's settings.")
        precision = []
        for g in cat.precision_groups(tile):
            precision.append({"env": g["env"], "label": g.get("label") or "Precision",
                              "options": profile_options(g), "selected": prec.get(g["env"], g["default"]),
                              "recommended": self.default_profile(g)})
        section = next((s for s in cat.sections if s["id"] == tile.section), {})
        fit = gpu_fit((cat.gut.get("gpu_fit") or {}).get(tile.section), section.get("title", tile.title),
                      self.gpu, self.vram_gb)
        return {"id": tile.id, "section": tile.section, "gpu_fit": fit, "title": tile.title, "logo": tile.logo,
                "about_url": tile.about_url, "note": tile.raw.get("note"), "readiness": state.value, "detail": detail,
                "size": total, "free_on_uninstall": free,
                "download_size": left,
                "workflows": [{"name": Path(r).stem, "path": r} for r in sorted(res.workflows)],
                "files": files, "precision": precision, "packs": [p.dir for p in needed],
                "update_available": update,
                "groups": [{"id": p["id"], "label": p["title"],
                            "files": [Path(d).name for d in dests
                                      if Path(d).name in set(p.get("models") or [])],
                            "installed": bool(installed) and p["id"] in installed.get("parts", [])}
                           for p in tile.parts] or None}

    def job_view(self, j) -> dict:
        return {"id": j.id, "kind": j.kind, "name": j.name, "state": j.state.value,
                "done_bytes": self.jobs.done_bytes(j), "total": j.total, "error": j.error,
                "tiles": sorted(j.tiles)}

    async def state(self) -> dict:
        cfg = self.cfg
        restart_reason = await self.comfy.busy_reason()
        if not restart_reason and not self.comfy.can_restart():
            restart_reason = "ComfyUI has not started yet, so it cannot be restarted from here."
        tiles, sections, errors, loaded_at = [], [], [], ""
        if self.catalogue:
            ft = L.file_tiles(self.ledger.tiles)
            tiles = [self.tile_view(t, ft, {}) for t in self.catalogue.tiles]
            sections = [{"id": s["id"], "title": s["title"], "subtitle": s.get("subtitle", ""),
                         "kit": bool(s.get("kit")), "settings": self.family_settings(s["id"])}
                        for s in self.catalogue.sections]
            errors, loaded_at = self.catalogue.source_errors, self.catalogue.loaded_at
        jobs = sorted(self.jobs.jobs.values(), key=lambda j: j.created)
        done = [j for j in jobs if j.state is DownloadJobState.DONE]
        jobs = [j for j in jobs if j.state is not DownloadJobState.DONE] + done[-DONE_JOBS_KEPT:]
        pack_names = set(self.ledger.packs) | set(self.packs.installs)
        packs = []
        for name in sorted(pack_names):
            inst = self.packs.installs.get(name)
            if inst:
                packs.append({"name": name, "state": inst.state.value, "error": inst.error})
            else:
                packs.append({"name": name, "state": "installed" if self.packs.present(name) else "not_installed",
                              "error": None})
        spec_argv = []
        try:
            spec_argv = json.loads(self.comfy.spec_path.read_text())["argv"]
        except (OSError, ValueError, KeyError):
            pass
        return {
            "pod": {"gpu": self.gpu, "vram_gb": self.vram_gb,
                    "sage": "--use-sage-attention" in spec_argv,
                    "volume": self.volume_view(),
                    "container_disk": disk(Path("/"))},
            "comfy": {"state": self.comfy.state.value, "restart_blocked_reason": restart_reason,
                      "restart_needed": self.comfy.restart_needed},
            "tokens": self.tokens.public(),
            "lock": {"state": L.lock_state(self.lock_path, cfg.pod_id).value,
                     "other_pods": L.other_pods(self.pods_dir, cfg.pod_id)},
            "catalogue": {"loaded_at": loaded_at, "source_errors": errors, "refreshing": self.refreshing},
            "sections": sections, "tiles": tiles,
            "jobs": [self.job_view(j) for j in jobs],
            "packs": packs,
            "loras": loras_mod.list_loras(cfg.loras, self.ledger.loras, self.jobs.for_dest, self.tile_files()),
        }

    # ---------------------------------------------------------------- loras
    async def add_lora(self, source: str, version_id: str | None, base_model: str | None) -> str:
        r = self.resolver()
        loop = asyncio.get_running_loop()
        preview = r.cache.get(source.strip())
        if preview is None:
            preview = await loop.run_in_executor(None, r.resolve, source)
        downloads = preview["_downloads"]
        vid = str(version_id) if version_id else preview["versions"][0]["id"]
        if vid not in downloads:
            raise UserError("That version is not available for download.")
        dl = downloads[vid]
        dest = self.cfg.loras / dl["file"]
        if str(dest) not in self.ledger.loras and (dest.exists() or dest.is_symlink()):
            raise UserError("A LoRA with this file name is already in your loras folder.", 409)
        self.take_lock()
        size = dl.get("size")
        floor = round(size * 0.9 / 1024 / 1024, 3) if size else 0.05
        self.ledger.files[str(dest)] = {"url": dl["url"], "source": L.OWNED, "min_size_mb": floor,
                                        "civitai": dl["civitai"]}
        thumb = dl.get("thumb")
        self.ledger.loras[str(dest)] = {
            "source": preview["source"], "name": preview["name"], "version": dl.get("version"),
            "base_model": base_model or dl.get("base_model") or "",
            "trigger_words": dl.get("trigger_words") or [],
            "thumb_src": thumb["url"] if thumb else None, "thumb_kind": thumb["kind"] if thumb else None,
            "description": preview.get("description") or [],
            "gallery": [{"url": m["url"], "kind": m["kind"]} for m in dl.get("gallery") or []],
            "civitai_url": preview.get("civitai_url")}
        self.ledger.save()
        self.jobs.ensure(dest, dl["url"], kind="lora", name=preview["name"] or dl["file"],
                         min_size_mb=floor, total=size, civitai=dl["civitai"])
        await self.jobs.pump()
        return loras_mod.lora_id(dl["file"])

    async def delete_lora(self, lid: str) -> None:
        for dest, meta in list(self.ledger.loras.items()):
            p = Path(dest)
            rel = str(p.relative_to(self.cfg.loras)) if p.is_relative_to(self.cfg.loras) else p.name
            if loras_mod.lora_id(rel) != lid:
                continue
            if self.ledger.files.get(dest, {}).get("source") != L.OWNED:
                break
            job = self.jobs.for_dest(dest)
            if job and job.state in (DownloadJobState.QUEUED, DownloadJobState.RUNNING):
                await self.jobs.cancel(job.id)
            await self.sync.stop()
            try:
                delete_file(p, self.cfg.local_stage)
                for t in p.parent.glob(p.stem + loras_mod.THUMB_SUFFIX + ".*"):
                    t.unlink(missing_ok=True)
                self.ledger.loras.pop(dest, None)
                self.ledger.files.pop(dest, None)
                self.ledger.save()
            finally:
                await self.sync.kick()
            return
        raise UserError("Only LoRAs downloaded by this app can be deleted here.", 403)

    def _thumb_beside(self, url: str) -> Path | None:
        for dest, meta in self.ledger.loras.items():
            if meta.get("thumb_src") == url:
                p = Path(dest)
                ext = ".mp4" if meta.get("thumb_kind") == "video" else ".jpg"
                return p.with_name(p.stem + loras_mod.THUMB_SUFFIX + ext)
        return None

    async def _save_thumb(self, dest: Path) -> None:
        meta = self.ledger.loras.get(str(dest)) or {}
        url = meta.get("thumb_src")
        target = self._thumb_beside(url) if url else None
        if target is None or target.exists():
            return
        data = await fetch_media(url)
        if data:
            target.write_bytes(data[0])

    async def media(self, url: str) -> tuple[bytes, str]:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != MEDIA_HOST:
            raise UserError("Only CivitAI images can be shown here.", 403)
        beside = self._thumb_beside(url)
        ctype = "video/mp4" if "optimized=true" in url else "image/jpeg"
        if beside and beside.is_file():
            return beside.read_bytes(), ctype
        cache = self.cfg.state_dir / "media2" / hashlib.sha1(url.encode()).hexdigest()  # media/ held truncated copies
        if cache.is_file():
            return cache.read_bytes(), ctype
        got = await fetch_media(url)
        if not got:
            raise UserError("The image could not be loaded from CivitAI.", 502)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(got[0])
        return got


# -------------------------------------------------------------------- utilities

LEGACY_PROFILE = "false"  # minimax's old alias for bf16: accepted, never offered


def profile_options(group: dict) -> list[str]:
    return [p for p in group["profiles"] if p != LEGACY_PROFILE or "bf16" not in group["profiles"]]


def legacy_profile(profile: str | None, group: dict) -> str | None:
    return "bf16" if profile == LEGACY_PROFILE and "bf16" in group["profiles"] else profile


def gpu_info() -> tuple[str | None, float | None, float | None]:
    """name, total VRAM in GB, compute capability; read once at start."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,compute_cap",
                              "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        name, mem, cc = out.splitlines()[0].rsplit(",", 2)
        return name.strip(), round(float(mem) / 1024, 1), float(cc)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None, None, None


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
SHARED_FS_BYTES = 64 * 2**40


def disk(path: Path | None) -> dict:
    if path is None:
        return {"free": None, "total": None}
    try:
        u = shutil.disk_usage(path)
    except OSError:
        return {"free": None, "total": None}
    # A RunPod network volume reports its whole storage cluster (petabytes),
    # not the volume's own size, so its free space is unknown here.
    if u.total > SHARED_FS_BYTES:
        return {"free": None, "total": None}
    return {"free": u.free, "total": u.total}


def tree_size(root: Path) -> int:
    """Bytes of regular files under root. Symlinks are skipped: a staged model's
    symlink points at the pod's local disk, not the volume."""
    total, stack = 0, [str(root)]
    while stack:
        try:
            it = os.scandir(stack.pop())
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    elif e.is_file(follow_symlinks=False):
                        total += e.stat(follow_symlinks=False).st_size
                except OSError:
                    pass
    return total


async def volume_quota(api_key: str | None, pod_id: str | None) -> int | None:
    """The attached network volume's size in bytes, or None. Never raises."""
    if not api_key or not pod_id or not re.fullmatch(r"[a-z0-9]+", pod_id):
        return None
    q = {"query": 'query { pod(input: {podId: "%s"}) { networkVolume { size } } }' % pod_id}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
            async with s.post("https://api.runpod.io/graphql", json=q,
                              headers={"Authorization": f"Bearer {api_key}"}) as r:
                body = await r.json(content_type=None)
        gb = (((body.get("data") or {}).get("pod") or {}).get("networkVolume") or {}).get("size")
        return int(gb) * 10**9 if gb else None
    except Exception:  # noqa: BLE001 - unknown size is shown as "used" only
        log.info("network volume size unavailable from RunPod's API")
        return None


HF_RESOLVE = re.compile(r"^/([^/]+/[^/]+)/resolve/([^/]+)/(.+)$")


async def hf_listed_size(session: aiohttp.ClientSession, url: str) -> int | None:
    """A gated repo refuses the file without a token, but its file listing is public,
    so the size can be shown before the user adds a Hugging Face token."""
    u = urlparse(url)
    m = HF_RESOLVE.match(u.path)
    if not m:
        return None
    repo, rev, path = m.groups()
    folder = path.rsplit("/", 1)[0] if "/" in path else ""
    api = f"https://huggingface.co/api/models/{repo}/tree/{rev}/{folder}".rstrip("/")
    async with session.get(api) as r:
        if r.status != 200:
            return None
        for f in await r.json(content_type=None):
            if f.get("path") == path:
                size = (f.get("lfs") or {}).get("size") or f.get("size")
                return int(size) if size else None
    return None


async def remote_size(session: aiohttp.ClientSession, url: str, hf_token: str | None) -> int | None:
    # Follow redirects by hand (at most 5): the auth header only goes to Hugging Face, and a
    # renamed HF repo answers with a relative Location, which has to be joined to the URL.
    try:
        for _ in range(5):
            headers = {"Range": "bytes=0-0"}
            host = urlparse(url).hostname or ""
            if host.endswith("huggingface.co") and hf_token:
                headers["Authorization"] = f"Bearer {hf_token}"
            async with session.get(url, headers=headers, allow_redirects=False) as r:
                linked = r.headers.get("X-Linked-Size")
                if linked and linked.isdigit():
                    return int(linked)
                if r.status in (301, 302, 307, 308) and r.headers.get("Location"):
                    url = urljoin(url, r.headers["Location"])
                    continue
                if r.status in (401, 403) and host.endswith("huggingface.co"):
                    return await hf_listed_size(session, url)
                cr = r.headers.get("Content-Range", "")
                total = cr.rsplit("/", 1)[1] if "/" in cr else ""
                return int(total) if total.isdigit() else None
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
        return None
    return None


async def fetch_media(url: str) -> tuple[bytes, str] | None:
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as s:
            async with s.get(url) as r:
                if r.status != 200 or (r.content_length or 0) > MEDIA_MAX:
                    return None
                # read() with a size returns what is buffered, not the whole
                # body: read to the end, capped, and check against the length.
                data = bytearray()
                async for chunk in r.content.iter_chunked(64 * 1024):
                    data += chunk
                    if len(data) > MEDIA_MAX:
                        return None
                if r.content_length is not None and len(data) != r.content_length:
                    return None
                return bytes(data), r.headers.get("Content-Type", "application/octet-stream")
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        return None


# -------------------------------------------------------------------- routes

def build(app_state: App) -> web.Application:
    A = app_state
    routes = web.RouteTableDef()

    async def body(req) -> dict:
        if not req.can_read_body:
            return {}
        try:
            data = await req.json()
        except ValueError:
            raise UserError("The request body is not valid JSON.") from None
        return data if isinstance(data, dict) else {}

    @routes.get("/api/state")
    async def get_state(req):
        return web.json_response(await A.state())

    @routes.post("/api/tiles/{id}/install")
    async def install(req):
        b = await body(req)
        parts = b.get("groups")
        if parts is not None and not (isinstance(parts, list) and all(isinstance(p, str) for p in parts)):
            raise UserError("Pick the kit parts to install.")
        await A.install(req.match_info["id"], b.get("precision") or None, parts)
        return web.json_response({"ok": True})

    @routes.post("/api/tiles/{id}/update")
    async def update(req):
        await A.install(req.match_info["id"])
        return web.json_response({"ok": True})

    @routes.post("/api/catalogue/refresh")
    async def catalogue_refresh(req):
        A.cat()
        return web.json_response(await A.refresh())

    @routes.post("/api/families/precision")
    async def precision(req):
        b = await body(req)
        if not isinstance(b.get("env"), str) or not isinstance(b.get("profile"), str):
            raise UserError("Pick a precision.")
        await A.set_precision(b["env"], b["profile"])
        return web.json_response({"ok": True})

    @routes.post("/api/families/precision/cleanup")
    async def precision_cleanup(req):
        b = await body(req)
        if not isinstance(b.get("env"), str):
            raise UserError("Pick which setting to clean up.")
        freed = await A.cleanup_precision(b["env"])
        return web.json_response({"ok": True, "freed": freed})

    @routes.post("/api/tiles/{id}/uninstall")
    async def uninstall(req):
        b = await body(req)
        freed = await A.uninstall(req.match_info["id"], bool(b.get("confirm_other_pods")))
        return web.json_response({"ok": True, "freed": freed})

    @routes.post("/api/jobs/{id}/cancel")
    async def cancel(req):
        jid = req.match_info["id"]
        if jid not in A.jobs.jobs:
            raise UserError("There is no such download.", 404)
        try:
            await A.jobs.cancel(jid)
        except Exception as e:  # InvalidTransition
            raise UserError("This download can no longer be cancelled.", 409) from e
        if not A.jobs.running():
            await A.sync.kick()
        await A.jobs.pump()
        return web.json_response({"ok": True})

    @routes.post("/api/jobs/{id}/retry")
    async def retry(req):
        jid = req.match_info["id"]
        if jid not in A.jobs.jobs:
            raise UserError("There is no such download.", 404)
        A.take_lock()
        try:
            A.jobs.retry(jid)
        except Exception as e:
            raise UserError("Only a failed or cancelled download can be retried.", 409) from e
        await A.jobs.pump()
        return web.json_response({"ok": True})

    @routes.post("/api/comfy/restart")
    async def restart(req):
        reason = await A.comfy.busy_reason()
        if reason:
            raise UserError(reason, 409)
        if not A.comfy.can_restart():
            raise UserError("ComfyUI cannot be restarted right now. Wait until it has started.", 409)
        asyncio.create_task(A.comfy.restart())
        return web.json_response({"ok": True})

    @routes.post("/api/tokens")
    async def set_token(req):
        b = await body(req)
        try:
            A.tokens.set(str(b.get("kind")), str(b.get("value") or ""))
        except ValueError as e:
            raise UserError(str(e)) from None
        if b.get("kind") == "openrouter":
            A.comfy.restart_needed = True
        if b.get("kind") == "hf":
            await A.queue_gated()
        return web.json_response({"ok": True})

    @routes.delete("/api/tokens/{kind}")
    async def clear_token(req):
        A.tokens.clear(req.match_info["kind"])
        if req.match_info["kind"] == "openrouter":
            A.comfy.restart_needed = True
        return web.json_response({"ok": True})

    @routes.post("/api/loras/resolve")
    async def lora_resolve(req):
        b = await body(req)
        src = str(b.get("source") or "").strip()
        if not src:
            raise UserError("Paste a CivitAI link or ID, a Hugging Face link, or a direct link.")
        try:
            preview = await asyncio.get_running_loop().run_in_executor(None, A.resolver().resolve, src)
        except loras_mod.ResolveError as e:
            raise UserError(str(e)) from None
        return web.json_response(loras_mod.public(preview))

    @routes.post("/api/loras")
    async def lora_add(req):
        b = await body(req)
        src = str(b.get("source") or "").strip()
        if not src:
            raise UserError("Paste a link first.")
        try:
            lid = await A.add_lora(src, b.get("version_id"), b.get("base_model"))
        except loras_mod.ResolveError as e:
            raise UserError(str(e)) from None
        return web.json_response({"ok": True, "id": lid})

    @routes.delete("/api/loras/{id}")
    async def lora_delete(req):
        await A.delete_lora(req.match_info["id"])
        return web.json_response({"ok": True})

    @routes.get("/api/media")
    async def media(req):
        data, ctype = await A.media(req.query.get("url", ""))
        return web.Response(body=data, content_type=ctype.split(";")[0],
                            headers={"Cache-Control": "public, max-age=86400"})

    @routes.get("/api/outputs")
    async def outputs(req):
        items = await asyncio.get_running_loop().run_in_executor(
            None, outputs_mod.list_outputs, A.cfg.outputs)
        return web.json_response({"items": items})

    @routes.get("/api/outputs/file")
    async def output_file(req):
        p = outputs_mod.safe_path(A.cfg.outputs, req.query.get("path", ""))
        if p is None:
            raise UserError("That file is not in the outputs folder.", 404)
        return web.FileResponse(p)

    @routes.post("/api/outputs/zip")
    async def output_zip(req):
        b = await body(req)
        files = []
        for rel in b.get("paths") or []:
            p = outputs_mod.safe_path(A.cfg.outputs, str(rel))
            if p is None:
                raise UserError("One of the selected files is not in the outputs folder.", 404)
            files.append((p, str(p.relative_to(A.cfg.outputs.resolve()))))
        if not files:
            raise UserError("Select at least one output.")
        resp = web.StreamResponse(headers={
            "Content-Type": "application/zip",
            "Content-Disposition": 'attachment; filename="outputs.zip"'})
        await resp.prepare(req)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, outputs_mod.write_zip, outputs_mod._Pipe(resp, loop), files)
        await resp.write_eof()
        return resp

    @routes.get("/api/logs/boot")
    async def boot_log(req):
        path = A.comfy.fallback_log
        try:
            path = Path(json.loads(A.comfy.spec_path.read_text()).get("log") or path)
        except (OSError, ValueError):
            pass
        lines = [ANSI.sub("", ln) for ln in tail(path, 200)]
        return web.json_response({"lines": lines})

    @web.middleware
    async def errors(req, handler):
        try:
            return await handler(req)
        except UserError as e:
            return web.json_response({"error": str(e)}, status=e.status)
        except web.HTTPException:
            raise
        except Exception:  # noqa: BLE001 - never leak a raw exception
            log.exception("request failed: %s", req.path)
            return web.json_response({"error": "Something went wrong on the pod. Try again."}, status=500)

    async def static(req):
        root = A.cfg.web_dir
        rel = req.match_info.get("tail", "").strip("/")
        for cand in ([root / rel, root / f"{rel}.html", root / rel / "index.html"] if rel
                     else [root / "index.html"]):
            try:
                c = cand.resolve()
            except OSError:
                continue
            if c.is_file() and (c == root.resolve() or root.resolve() in c.parents):
                return web.FileResponse(c)
        if (root / "404.html").is_file():
            return web.FileResponse(root / "404.html", status=404)
        return web.Response(status=404, text="Not found")

    app = web.Application(middlewares=[errors], client_max_size=1024 * 1024)
    app.add_routes(routes)
    app.router.add_get("/{tail:(?!api/).*}", static)

    async def on_start(_):
        await A.start()

    async def on_stop(_):
        await A.stop()

    app.on_startup.append(on_start)
    app.on_cleanup.append(on_stop)
    return app


def tail(path: Path, n: int) -> list[str]:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 256 * 1024))
            data = f.read().decode(errors="replace")
    except OSError:
        return []
    return data.splitlines()[-n:]
