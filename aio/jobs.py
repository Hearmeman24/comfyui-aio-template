"""Download queue: one DownloadJob per destination path, app-wide.

Each job runs the runtime's hf_download_manager.py on a one-line manifest, in
its own session so cancel can killpg it together with aria2c / gdown. Jobs are
memory only; staged and dangling files are recovered by sync at app start.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import signal
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

from .states import JOB_TABLE, DownloadJobState, JobEvent, transition

MAX_RUNNING = 3
LOCAL_STAGE_HEADROOM = 2.5  # same factor the manager uses
KILL_GRACE_SECS = 5


@dataclass
class DownloadJob:
    id: str
    kind: str                    # "model" | "lora"
    dest: Path
    url: str                     # as stored: never carries a token
    name: str
    min_size_mb: float | None = None
    total: int | None = None
    tiles: set[str] = field(default_factory=set)
    civitai: bool = False        # append the CivitAI token to the manifest URL
    state: DownloadJobState = DownloadJobState.QUEUED
    error: str | None = None     # failed only
    pid: int | None = None       # running only
    reserved: int = 0            # local-stage bytes this job holds (running only)
    peak: int = 0                # most bytes seen while running: progress never goes backwards
    created: float = field(default_factory=time.time)

    def stage_dirs(self, local_stage: Path) -> list[Path]:
        return [local_stage / self.dest.name, self.dest.parent / ".hf_stage" / self.dest.name]


def plain_error(raw: str | None, civitai_without_token: bool = False) -> str:
    """A sentence a user can act on. Never the manager's raw text: it can hold
    a URL, and a presigned URL's query string is a live signature."""
    text = raw or ""
    # aria2c says only "exit status 24" (HTTP authorization failed) for a 401.
    refused = re.search(r"\b40[13]\b|unauthori|forbidden|gated|GatedRepo|exit status 24\b", text, re.I)
    if civitai_without_token and (refused or not text):
        return ("CivitAI only lets signed-in accounts download this model. Add your CivitAI token "
                "in Settings, then retry.")
    if refused:
        return ("The server refused access. If this is a gated Hugging Face model, accept its "
                "license on Hugging Face and add your token in Settings; for CivitAI, add your CivitAI token.")
    if re.search(r"\b404\b|not found|EntryNotFound|RepositoryNotFound", text, re.I):
        return "The file was not found at its link. It may have been moved or deleted upstream."
    if "floor" in text or "final verify" in text:
        return "The download finished but the file is too small, so it was discarded. Retry it."
    if "deadline" in text:
        return ("The download took over an hour and was stopped. Retry it; "
                "a single very large file needs a faster connection.")
    if "stalled" in text:
        return "The download stalled for five minutes with no progress. Retry it."
    if re.search(r"No space|ENOSPC|disk", text, re.I):
        return "The disk ran out of space. Free some space and retry."
    return "The download failed. Retry it, and check the pod's internet connection."


def dir_bytes(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return total


class Jobs:
    def __init__(self, *, manager_py: Path, work_dir: Path, local_stage: Path,
                 stage_local: bool, hf_token: Callable[[], str | None],
                 civitai_token: Callable[[], str | None],
                 before_start: Callable[[], Awaitable[None]] | None = None,
                 on_settled: Callable[["DownloadJob"], Awaitable[None]] | None = None):
        self.manager_py = manager_py
        self.work_dir = work_dir
        self.local_stage = local_stage
        self.stage_local = stage_local
        self.hf_token = hf_token
        self.civitai_token = civitai_token
        self.before_start = before_start
        self.on_settled = on_settled
        self.jobs: dict[str, DownloadJob] = {}
        self.by_dest: dict[str, str] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._lock = asyncio.Lock()

    # -- reads ------------------------------------------------------------------
    def for_dest(self, dest: Path | str) -> DownloadJob | None:
        jid = self.by_dest.get(str(dest))
        return self.jobs.get(jid) if jid else None

    def running(self) -> list[DownloadJob]:
        return [j for j in self.jobs.values() if j.state is DownloadJobState.RUNNING]

    def active(self) -> bool:
        return any(j.state in (DownloadJobState.QUEUED, DownloadJobState.RUNNING)
                   for j in self.jobs.values())

    def done_bytes(self, job: DownloadJob) -> int:
        match job.state:
            case DownloadJobState.RUNNING:
                # The finished file is moved out of the stage dirs before the job ends,
                # so the bytes counted there drop to 0 for a moment: keep the high-water mark.
                n = sum(dir_bytes(d) for d in job.stage_dirs(self.local_stage) if d.is_dir())
                job.peak = max(job.peak, n)
                return job.peak
            case DownloadJobState.DONE:
                try:
                    return job.dest.stat().st_size
                except OSError:
                    return job.total or 0
            case DownloadJobState.QUEUED | DownloadJobState.FAILED | DownloadJobState.CANCELLED:
                return 0

    # -- writes -----------------------------------------------------------------
    def _move(self, job: DownloadJob, event: JobEvent) -> None:
        job.state = transition(JOB_TABLE, job.state, event)
        if event is JobEvent.RETRY:
            job.peak = 0
        if job.state is not DownloadJobState.RUNNING:
            job.pid = None
        if job.state is not DownloadJobState.FAILED:
            job.error = None

    def ensure(self, dest: Path, url: str, *, kind: str = "model", name: str | None = None,
               tile: str | None = None, min_size_mb: float | None = None,
               total: int | None = None, civitai: bool = False) -> DownloadJob:
        """The one job for `dest`: joins a queued/running one, retries a failed or
        cancelled one, or creates a new one."""
        job = self.for_dest(dest)
        if job is not None:
            match job.state:
                case DownloadJobState.QUEUED | DownloadJobState.RUNNING:
                    pass
                case DownloadJobState.FAILED | DownloadJobState.CANCELLED:
                    job.url, job.min_size_mb, job.civitai = url, min_size_mb, civitai
                    self._move(job, JobEvent.RETRY)
                case DownloadJobState.DONE:
                    job = None
        if job is None:
            job = DownloadJob(id=uuid.uuid4().hex[:10], kind=kind, dest=Path(dest), url=url,
                              name=name or Path(dest).name, min_size_mb=min_size_mb,
                              total=total, civitai=civitai)
            self.jobs[job.id] = job
            self.by_dest[str(dest)] = job.id
        if tile:
            job.tiles.add(tile)
        if total and not job.total:
            job.total = total
        return job

    def retry(self, job_id: str) -> DownloadJob:
        job = self.jobs[job_id]
        self._move(job, JobEvent.RETRY)
        return job

    def forget_tile(self, tile: str) -> None:
        for j in self.jobs.values():
            j.tiles.discard(tile)

    async def cancel(self, job_id: str) -> None:
        job = self.jobs[job_id]
        was = job.state
        pid = job.pid
        self._move(job, JobEvent.CANCEL)
        if was is DownloadJobState.RUNNING:
            job.reserved = 0
            if pid:
                await kill_group(pid)
            task = self._tasks.get(job_id)
            if task:
                await asyncio.wait([task], timeout=KILL_GRACE_SECS)
            self.clean_partial(job)

    def clean_partial(self, job: DownloadJob) -> None:
        """Remove a cancelled job's stage and any link it published into it."""
        stages = job.stage_dirs(self.local_stage)
        for d in stages:
            shutil.rmtree(d, ignore_errors=True)
        for p in (job.dest, job.dest.with_name(job.dest.name + ".partial")):
            if p.is_symlink():
                target = os.path.normpath(os.path.join(p.parent, os.readlink(p)))
                if not p.exists() or any(target.startswith(str(d) + "/") for d in stages):
                    p.unlink(missing_ok=True)

    async def pump(self) -> None:
        """Start queued jobs while fewer than MAX_RUNNING run. Two jobs with the
        same basename never run together: they would share a stage dir."""
        async with self._lock:
            while True:
                running = self.running()
                if len(running) >= MAX_RUNNING:
                    return
                busy = {j.dest.name for j in running}
                nxt = next((j for j in sorted(self.jobs.values(), key=lambda j: j.created)
                            if j.state is DownloadJobState.QUEUED and j.dest.name not in busy), None)
                if nxt is None:
                    return
                if self.before_start:
                    await self.before_start()
                await self._start(nxt)

    def _stage_env(self, job: DownloadJob) -> str:
        """App-wide local-stage reservation: the manager's own is per process."""
        if not self.stage_local or not job.total:
            return "0"
        # The stage is keyed by file name. Another folder's file of the same name
        # (MAGI-2 has two config.json) may still wait there for its copy to the
        # volume, and the manager would delete it: stage beside the destination.
        if (self.local_stage / job.dest.name).exists():
            return "0"
        try:
            self.local_stage.mkdir(parents=True, exist_ok=True)
            free = shutil.disk_usage(self.local_stage).free
        except OSError:
            return "0"
        held = sum(j.reserved for j in self.running())
        if free - held > job.total * LOCAL_STAGE_HEADROOM:
            job.reserved = job.total
            return "1"
        return "0"

    async def _start(self, job: DownloadJob) -> None:
        self.work_dir.mkdir(parents=True, exist_ok=True)
        manifest = self.work_dir / f"{job.id}.tsv"
        status = self.work_dir / f"{job.id}.json"
        status.unlink(missing_ok=True)
        url = job.url
        token = self.civitai_token() if job.civitai else None
        if token:
            url += ("&" if "?" in url else "?") + "token=" + token
        line = f"{url}\t{job.dest}"
        if job.min_size_mb is not None:
            line += f"\t{job.min_size_mb}"
        fd = os.open(manifest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(line + "\n")
        env = {k: v for k, v in os.environ.items()
               if k not in ("PROVISION_STATUS_FILE", "HF_TOKEN", "HF_STATUS_FILE")}
        env["HF_STATUS_FILE"] = str(status)
        env["HF_LOCAL_STAGE"] = str(self.local_stage)
        env["HF_STAGE_LOCAL"] = self._stage_env(job)
        if self.hf_token():
            env["HF_TOKEN"] = self.hf_token()
        log = open(self.work_dir / f"{job.id}.log", "ab")
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, str(self.manager_py), str(manifest),
                stdout=log, stderr=asyncio.subprocess.STDOUT, env=env,
                start_new_session=True)
        except OSError:
            log.close()
            self._move(job, JobEvent.START)
            job.reserved = 0
            self._move(job, JobEvent.FAIL)
            job.error = "The downloader could not be started on this pod."
            return
        self._move(job, JobEvent.START)
        job.pid = proc.pid
        self._tasks[job.id] = asyncio.create_task(self._watch(job, proc, manifest, status, log))

    async def _watch(self, job, proc, manifest: Path, status: Path, log) -> None:
        try:
            await proc.wait()
        finally:
            log.close()
            manifest.unlink(missing_ok=True)  # it may carry a token
        job.reserved = 0
        if job.state is not DownloadJobState.RUNNING:
            return  # cancelled meanwhile
        entry = {}
        try:
            entry = json.loads(status.read_text()).get(job.dest.name, {})
        except (OSError, ValueError):
            pass
        if entry.get("status") == "done" and job.dest.exists():
            self._move(job, JobEvent.FINISH)
        else:
            self._move(job, JobEvent.FAIL)
            job.error = plain_error(entry.get("error"), civitai_without_token=
                                    job.civitai and not self.civitai_token())
        self._tasks.pop(job.id, None)
        if self.on_settled:
            await self.on_settled(job)
        await self.pump()


async def kill_group(pid: int, grace: float = KILL_GRACE_SECS) -> None:
    """SIGTERM the job's whole session (manager + aria2c/gdown), then SIGKILL."""
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.time() + grace
    while time.time() < deadline:
        try:
            os.killpg(pid, 0)
        except ProcessLookupError:
            return
        await asyncio.sleep(0.1)
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
