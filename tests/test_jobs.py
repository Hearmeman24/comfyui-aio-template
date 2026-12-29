"""Job layer with the REAL hf_download_manager.py / volume_sync.py and a fake
aria2c on PATH serving bytes slowly, sized by a local http.server."""
import asyncio
import os
import shutil
import stat
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from aio import ledger as L
from aio.jobs import Jobs
from aio.readiness import file_location
from aio.states import DownloadJobState as J, FileLocation as F

SIZE = 20 * 64 * 1024  # what the fake aria2c writes

FAKE_ARIA = f"""#!{os.sys.executable}
import os, sys, time
a = sys.argv[1:]
d, o = a[a.index("-d") + 1], a[a.index("-o") + 1]
with open(os.environ["FAKE_PIDS"], "a") as f:
    f.write(f"{{os.getpid()}}\\n")
delay = float(os.environ.get("FAKE_DELAY", "0"))
with open(os.path.join(d, o), "wb") as f:
    for _ in range(20):
        f.write(b"\\0" * 65536); f.flush(); time.sleep(delay)
"""

SLOW_SYNC = """import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import volume_sync_real as vs
real = vs.land
def land(dest, target):
    time.sleep(1.0)
    return real(dest, target)
vs.land = land
sys.exit(vs.main())
"""


class Sized(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(206)
        self.send_header("Content-Range", f"bytes 0-0/{SIZE}")
        self.send_header("Content-Length", "1")
        self.end_headers()
        self.wfile.write(b"\0")

    def log_message(self, *a):
        pass


@pytest.fixture
def env(tmp_path, runtime_dir, monkeypatch):
    rt = tmp_path / "rt/src"
    rt.mkdir(parents=True)
    for f in ("hf_download_manager.py", "volume_sync.py"):
        shutil.copy(runtime_dir / "src" / f, rt / f)
    shutil.copy(runtime_dir / "src/volume_sync.py", rt / "volume_sync_real.py")
    # The real manager polls every 10 s; only the poll interval is shortened.
    m = rt / "hf_download_manager.py"
    text = m.read_text()
    assert "SNAPSHOT_INTERVAL = 10 " in text
    m.write_text(text.replace("SNAPSHOT_INTERVAL = 10 ", "SNAPSHOT_INTERVAL = 0.5 "))
    (rt / "volume_sync.py").write_text(SLOW_SYNC)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    aria = bin_ / "aria2c"
    aria.write_text(FAKE_ARIA)
    aria.chmod(aria.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_PIDS", str(tmp_path / "pids"))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Sized)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield {"tmp": tmp_path, "rt": tmp_path / "rt", "url": f"http://127.0.0.1:{srv.server_port}/f.safetensors"}
    srv.shutdown()


def make_jobs(e) -> Jobs:
    return Jobs(manager_py=e["rt"] / "src/hf_download_manager.py", work_dir=e["tmp"] / "work",
                local_stage=e["tmp"] / "hf_stage", stage_local=True,
                hf_token=lambda: None, civitai_token=lambda: None)


async def until(cond, timeout=30.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("timed out")


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # a zombie still answers kill(0); check its state where we can
    return True


def test_same_dest_is_one_job(tmp_path):
    jobs = Jobs(manager_py=Path("x"), work_dir=tmp_path, local_stage=tmp_path / "s", stage_local=False,
                hf_token=lambda: None, civitai_token=lambda: None)
    dest = tmp_path / "models/vae/a.safetensors"
    a = jobs.ensure(dest, "https://h/a", tile="t1")
    b = jobs.ensure(dest, "https://h/a", tile="t2")
    assert a is b and a.tiles == {"t1", "t2"} and len(jobs.jobs) == 1


def test_download_stages_then_syncs_to_volume(env, monkeypatch):
    from aio.sync import SyncRunner

    async def go():
        jobs = make_jobs(env)
        dest = env["tmp"] / "volume/models/loras/a.safetensors"
        job = jobs.ensure(dest, env["url"], min_size_mb=1, total=SIZE)
        await jobs.pump()
        await until(lambda: job.state is not J.RUNNING)
        assert job.state is J.DONE, job.error
        assert file_location(dest, env["tmp"] / "hf_stage") is F.STAGED
        sync = SyncRunner(volume_sync_py=env["rt"] / "src/volume_sync.py", work_dir=env["tmp"] / "work",
                          local_stage=env["tmp"] / "hf_stage", enabled=True, staged=lambda: [dest])
        await sync.kick()
        await until(lambda: not sync.active)
        assert file_location(dest, env["tmp"] / "hf_stage") is F.ON_VOLUME
        assert dest.stat().st_size == SIZE
    asyncio.run(go())


def test_same_name_in_two_folders_keeps_both(env):
    async def go():
        jobs = make_jobs(env)
        root = env["tmp"] / "volume/models/magi2"
        first, second = (jobs.ensure(root / d / "config.safetensors", env["url"], min_size_mb=1, total=SIZE)
                         for d in ("text_encoder", "turbo_vae"))
        await jobs.pump()
        await until(lambda: first.state is J.DONE and second.state is J.DONE)
        # the first is still staged when the second downloads: it must survive
        for job in (first, second):
            assert job.dest.stat().st_size == SIZE
    asyncio.run(go())


def test_cancel_leaves_no_process_and_no_link(env, monkeypatch):
    monkeypatch.setenv("FAKE_DELAY", "0.3")

    async def go():
        jobs = make_jobs(env)
        dest = env["tmp"] / "volume/models/loras/b.safetensors"
        job = jobs.ensure(dest, env["url"], min_size_mb=1, total=SIZE)
        await jobs.pump()
        pids = env["tmp"] / "pids"
        await until(lambda: pids.exists() and pids.read_text().strip())
        manager_pid = job.pid
        await jobs.cancel(job.id)
        assert job.state is J.CANCELLED
        aria_pid = int(pids.read_text().split()[0])
        # unkilled, the fake aria2c would live ~6 s more
        await until(lambda: not alive(aria_pid) and not alive(manager_pid), timeout=2)
        assert not dest.exists() and not dest.is_symlink()
        assert not any(d.exists() for d in job.stage_dirs(env["tmp"] / "hf_stage"))
        await asyncio.sleep(1.5)  # nothing comes back
        assert not dest.exists() and not dest.is_symlink()
    asyncio.run(go())


def test_uninstall_during_sync_leaves_nothing_recreated(env, cfg_factory):
    from aio.server import App

    async def go():
        cfg = cfg_factory(runtime=env["rt"])
        app = App(cfg, refresh_sources=False)
        dest = cfg.models / "vae/c.safetensors"
        app.ledger.tiles["t"] = {"files": [str(dest)], "workflows": {}}
        app.ledger.files[str(dest)] = {"url": env["url"], "source": L.OWNED}
        job = app.jobs.ensure(dest, env["url"], tile="t", min_size_mb=1, total=SIZE)
        await app.jobs.pump()
        await until(lambda: job.state is J.DONE)
        await app.sync.kick()
        assert app.sync.active            # slow sync is sleeping before its copy
        await asyncio.sleep(0.3)
        await app.uninstall("t")
        assert not app.sync.active
        await asyncio.sleep(2.0)          # a surviving copy would have landed by now
        assert not dest.exists() and not dest.is_symlink()
        assert not dest.with_name(dest.name + ".partial").exists()
        assert not any(d.exists() for d in job.stage_dirs(cfg.local_stage))
        assert "t" not in app.ledger.tiles and str(dest) not in app.ledger.files
    asyncio.run(go())


def test_uninstall_never_deletes_adopted_or_shared(env, cfg_factory):
    from aio.server import App

    async def go():
        cfg = cfg_factory(runtime=env["rt"])
        app = App(cfg, refresh_sources=False)
        mine, theirs, shared = (cfg.models / f"vae/{n}.safetensors" for n in ("mine", "theirs", "shared"))
        for p in (mine, theirs, shared):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x" * 10)
        app.ledger.tiles["a"] = {"files": [str(mine), str(theirs), str(shared)], "workflows": {}}
        app.ledger.tiles["b"] = {"files": [str(shared)], "workflows": {}}
        app.ledger.files.update({str(mine): {"source": L.OWNED}, str(theirs): {"source": L.ADOPTED},
                                 str(shared): {"source": L.OWNED}})
        freed = await app.uninstall("a")
        assert freed == 10 and not mine.exists() and theirs.exists() and shared.exists()
    asyncio.run(go())


def test_family_cleanup_matches_what_it_deletes(cfg_factory, source_dirs, tmp_path):
    import json as _json
    from aio.catalogue import Catalogue
    from aio.server import App

    async def go():
        cfg = cfg_factory(AIO_SOURCE_DIRS=_json.dumps({k: str(v) for k, v in source_dirs.items()}))
        app = App(cfg, refresh_sources=False)
        app.catalogue = Catalogue(cfg)
        env = "QWEN_IMAGE_PRECISION"
        assert app.family_settings("image")[0]["cleanup"] is None
        old = cfg.models / "diffusion_models/old_profile.safetensors"
        kept = cfg.models / "diffusion_models/still_listed.safetensors"
        for p in (old, kept):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x" * 7)
        app.ledger.tiles["qwen-image-2512"] = {"files": [str(kept)], "old_files": [str(old), str(kept)],
                                               "workflows": {}}
        app.ledger.files.update({str(old): {"source": "owned"}, str(kept): {"source": "owned"}})
        s = next(x for x in app.family_settings("image") if x["env"] == env)
        assert s["cleanup"] == {"files": 1, "size": 7}
        assert await app.cleanup_precision(env) == 7
        assert not old.exists() and kept.exists()
        assert next(x for x in app.family_settings("image") if x["env"] == env)["cleanup"] is None
    asyncio.run(go())


def test_free_on_uninstall_is_what_uninstall_frees(cfg_factory, source_dirs):
    """Old-precision files count, files other tiles use don't."""
    import json as _json
    from aio.catalogue import Catalogue
    from aio.server import App

    async def go():
        cfg = cfg_factory(AIO_SOURCE_DIRS=_json.dumps({k: str(v) for k, v in source_dirs.items()}))
        app = App(cfg, refresh_sources=False)
        app.catalogue = Catalogue(cfg)
        mine, old, shared = (cfg.models / f"vae/{n}.safetensors" for n in ("mine", "old", "shared"))
        for p, n in ((mine, 10), (old, 7), (shared, 100)):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x" * n)
            app.ledger.files[str(p)] = {"url": "", "source": L.OWNED}
        app.ledger.tiles["qwen-image-2512"] = {"files": [str(mine), str(shared)], "old_files": [str(old)],
                                               "workflows": {}}
        app.ledger.tiles["qwen-image-edit"] = {"files": [str(shared)], "workflows": {}}

        def shown(tid):
            return app.tile_view(app.catalogue.by_id[tid], L.file_tiles(app.ledger.tiles), {})["free_on_uninstall"]
        assert shown("qwen-image-edit") == 0
        assert shown("qwen-image-2512") == 17
        assert await app.uninstall("qwen-image-2512") == 17
        assert shown("qwen-image-edit") == 100
    asyncio.run(go())


def test_progress_never_goes_backwards(tmp_path):
    """The finished file leaves the stage dir before the job ends; progress must hold."""
    jobs = Jobs(manager_py=Path("x"), work_dir=tmp_path, local_stage=tmp_path / "s", stage_local=False,
                hf_token=lambda: None, civitai_token=lambda: None)
    dest = tmp_path / "models/vae/a.safetensors"
    job = jobs.ensure(dest, "https://h/a", total=100)
    job.state = J.RUNNING
    stage = job.stage_dirs(jobs.local_stage)[0]
    stage.mkdir(parents=True)
    (stage / "part").write_bytes(b"x" * 100)
    assert jobs.done_bytes(job) == 100
    (stage / "part").unlink()
    assert jobs.done_bytes(job) == 100
