"""ComfyProcess: watch the ComfyUI process the runtime launched, and restart it.

The launch spec (argv, cwd, env, log file) is captured once from
/proc/<pid>/{cmdline,cwd,environ,fd/1} and saved 0600 on the container disk,
so a restart relaunches exactly what start.sh launched, logging in append mode
to the same nohup log the runtime's triage instructions point at.
"""
from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import time
from pathlib import Path

import aiohttp

from .states import COMFY_TABLE, ComfyEvent, ComfyProcessState, transition

TERM_TIMEOUT = 30
START_TIMEOUT = 180
SECRET_ENV = ("OPENROUTER_API_KEY",)


def find_pid(proc_root: Path, main_py: str) -> int | None:
    try:
        entries = [p for p in proc_root.iterdir() if p.name.isdigit()]
    except OSError:
        return None
    for p in entries:
        try:
            argv = (p / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if any(a.decode(errors="replace") == main_py for a in argv[:3]):
            return int(p.name)
    return None


def capture_spec(proc_root: Path, pid: int) -> dict:
    d = proc_root / str(pid)
    argv = [a.decode() for a in (d / "cmdline").read_bytes().split(b"\0") if a]
    env = {}
    for item in (d / "environ").read_bytes().split(b"\0"):
        k, sep, v = item.decode(errors="replace").partition("=")
        if sep and k not in SECRET_ENV:
            env[k] = v
    try:
        log = os.readlink(d / "fd/1")
    except OSError:
        log = None
    return {"argv": argv, "cwd": os.readlink(d / "cwd"), "env": env,
            "log": log if log and log.startswith("/") and not log.startswith("/dev/") else None}


class Comfy:
    def __init__(self, *, comfy_dir: Path, spec_path: Path, url: str,
                 fallback_log: Path, proc_root: Path = Path("/proc"),
                 openrouter: callable = lambda: None):
        self.main_py = str(comfy_dir / "main.py")
        self.spec_path = spec_path
        self.url = url
        self.fallback_log = fallback_log
        self.proc_root = proc_root
        self.openrouter = openrouter
        self.state = ComfyProcessState.ABSENT
        self.pid: int | None = None
        self.child: subprocess.Popen | None = None
        self.started_at: float | None = None   # when the current process began serving
        self.restart_needed = False
        self._since = time.time()

    def _move(self, event: ComfyEvent) -> None:
        self.state = transition(COMFY_TABLE, self.state, event)
        self._since = time.time()

    def _alive(self) -> bool:
        if self.child is not None:
            return self.child.poll() is None
        return self.pid is not None and (self.proc_root / str(self.pid)).exists()

    async def _answers(self) -> bool:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3)) as s:
                async with s.get(self.url + "/system_stats") as r:
                    return r.status == 200
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            return False

    async def tick(self) -> None:
        """Called every ~2 s: advances the machine on what it observes."""
        match self.state:
            case ComfyProcessState.ABSENT | ComfyProcessState.CRASHED:
                pid = find_pid(self.proc_root, self.main_py)
                if pid:
                    self.pid, self.child = pid, None
                    self._save_spec_once(pid)
                    self._move(ComfyEvent.FOUND)
                    self.started_at = time.time()
            case ComfyProcessState.RUNNING:
                if not self._alive():
                    self._move(ComfyEvent.EXITED)
            case ComfyProcessState.STARTING:
                if not self._alive():
                    self._move(ComfyEvent.EXITED)
                elif await self._answers():
                    self._move(ComfyEvent.ANSWERED)
                    self.started_at = time.time()
                    self.restart_needed = False
                elif time.time() - self._since > START_TIMEOUT:
                    self._move(ComfyEvent.START_TIMEOUT)
            case ComfyProcessState.STOPPING | ComfyProcessState.KILLING:
                pass  # driven by restart()

    def _save_spec_once(self, pid: int) -> None:
        if self.spec_path.exists():
            return
        try:
            spec = capture_spec(self.proc_root, pid)
        except OSError:
            return
        self.spec_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.spec_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(spec, f)

    async def busy_reason(self) -> str | None:
        """Why a restart must wait, as a sentence; None when it may go ahead."""
        if self.state is not ComfyProcessState.RUNNING:
            return None
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3)) as s:
                async with s.get(self.url + "/queue") as r:
                    q = await r.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            return None
        if q.get("queue_running") or q.get("queue_pending"):
            return "ComfyUI is running a prompt. Restart when the queue is empty."
        return None

    def can_restart(self) -> bool:
        return self.spec_path.exists() and (self.state, ComfyEvent.RESTART) in COMFY_TABLE

    async def restart(self) -> None:
        spec = json.loads(self.spec_path.read_text())
        if self.state is ComfyProcessState.RUNNING:
            self._move(ComfyEvent.RESTART)   # -> stopping
            await self._stop()
        else:
            self._move(ComfyEvent.RESTART)   # absent/crashed -> starting
        self._launch(spec)

    async def _stop(self) -> None:
        pid = self.pid
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, TypeError):
            pass
        deadline = time.time() + TERM_TIMEOUT
        while self._alive() and time.time() < deadline:
            await asyncio.sleep(0.5)
        if self._alive():
            self._move(ComfyEvent.TERM_TIMEOUT)  # -> killing
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            while self._alive():
                await asyncio.sleep(0.2)
        if self.child is not None:
            self.child.wait()
        self._move(ComfyEvent.EXITED)  # -> starting

    def _launch(self, spec: dict) -> None:
        env = dict(spec["env"])
        key = self.openrouter()
        if key:
            env["OPENROUTER_API_KEY"] = key
        log_path = spec.get("log") or str(self.fallback_log)
        with open(log_path, "ab") as log:
            self.child = subprocess.Popen(spec["argv"], cwd=spec["cwd"], env=env,
                                          stdin=subprocess.DEVNULL, stdout=log,
                                          stderr=subprocess.STDOUT, start_new_session=True)
        self.pid = self.child.pid
        self._since = time.time()

    async def object_info_types(self) -> set[str] | None:
        if self.state is not ComfyProcessState.RUNNING:
            return None
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s:
                async with s.get(self.url + "/object_info") as r:
                    return set((await r.json()).keys())
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            return None
