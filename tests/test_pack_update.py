"""Updating an unpinned node pack on a running pod, against real git repositories."""
import asyncio
import json
import subprocess
from pathlib import Path

import pytest

from aio import packs as packs_mod
from aio.states import PackInstallState as P

NAME = "Magi2-ComfyUI-HmAI"


def git(d, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(d), *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, text):
    (repo / "nodes.py").write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", text)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q")
    (origin / "requirements.txt").write_text("")
    commit(origin, "one")
    volume = tmp_path / "custom_nodes"
    volume.mkdir()
    packs = packs_mod.Packs(volume_dir=volume, baked_dir=tmp_path / "baked", wheels=tmp_path / "wheels",
                            markers=tmp_path / "markers")
    deps = {"ok": True}

    async def fake_deps(src):
        return deps["ok"]
    monkeypatch.setattr(packs, "_deps", fake_deps)
    return origin, packs, packs_mod.PackSpec(NAME, str(origin), None), deps


def installed(packs):
    return (packs.volume_dir / NAME / "nodes.py").read_text()


def test_update_fetches_the_newest_version(setup):
    origin, packs, spec, _ = setup

    async def go():
        assert await packs.run(packs.request(spec))
        await packs.check([spec])
        assert packs.newer == set()
        commit(origin, "two")
        await packs.check([spec])
        assert packs.newer == {NAME} and installed(packs) == "one"
        inst = packs.request(spec)
        assert inst.state is P.QUEUED and await packs.run(inst)
        assert installed(packs) == "two" and packs.newer == set() and packs.present(NAME)
        await packs.check([spec])
        assert packs.newer == set()
    asyncio.run(go())


def test_update_after_an_app_restart(setup):
    """installs is in memory only: a pack already on the volume still updates."""
    origin, packs, spec, _ = setup

    async def go():
        await packs.run(packs.request(spec))
        packs.installs.clear()
        commit(origin, "two")
        await packs.check([spec])
        assert await packs.run(packs.request(spec)) and installed(packs) == "two"
    asyncio.run(go())


def test_github_down_keeps_the_old_version_and_the_offer(setup):
    origin, packs, spec, _ = setup

    async def go():
        await packs.run(packs.request(spec))
        commit(origin, "two")
        await packs.check([spec])
        away = origin.rename(origin.with_name("away"))
        await packs.check([spec])
        assert packs.newer == {NAME}
        inst = packs.request(spec)
        assert not await packs.run(inst) and inst.state is P.FAILED and "could not be updated" in inst.error
        assert installed(packs) == "one" and packs.present(NAME) and packs.newer == {NAME}
        away.rename(origin)
        assert await packs.run(packs.request(spec)) and installed(packs) == "two"
    asyncio.run(go())


def test_failed_requirements_can_be_retried(setup):
    origin, packs, spec, deps = setup

    async def go():
        await packs.run(packs.request(spec))
        commit(origin, "two")
        await packs.check([spec])
        deps["ok"] = False
        assert not await packs.run(packs.request(spec))
        assert not packs.present(NAME)
        deps["ok"] = True
        assert await packs.run(packs.request(spec)) and packs.present(NAME)
    asyncio.run(go())


def test_pinned_packs_are_never_checked(setup):
    origin, packs, spec, _ = setup

    async def go():
        await packs.run(packs.request(spec))
        commit(origin, "two")
        await packs.check([packs_mod.PackSpec(NAME, spec.repo, "0" * 40)])
        assert packs.newer == set()
    asyncio.run(go())


@pytest.mark.skipif("magi2" not in (Path(__file__).resolve().parent.parent / "gut.json").read_text(), reason="the MAGI-2 tile is hidden until Sand AI permits it")
def test_tile_offers_the_update_and_install_requests_it(cfg_factory, source_dirs, monkeypatch):
    from aio.catalogue import Catalogue
    from aio.server import App
    cfg = cfg_factory(AIO_SOURCE_DIRS=json.dumps({k: str(v) for k, v in source_dirs.items()}))

    async def go():
        app = App(cfg, refresh_sources=False)
        app.catalogue = Catalogue(cfg)
        tile = app.catalogue.by_id["magi2"]
        res = app.catalogue.resolve("magi2", app._precision(tile))
        app.ledger.tiles["magi2"] = {"files": [], "workflows": {}, "resolved_hash": res.hash}
        assert app.tile_view(tile, {}, {})["update_available"] is False
        app.packs.newer.add(NAME)
        assert app.tile_view(tile, {}, {})["update_available"] is True

        ran = []

        async def run(inst):
            ran.append(inst.spec.dir)
            return True

        async def pump():
            pass
        monkeypatch.setattr(app.packs, "present", lambda name: True)
        monkeypatch.setattr(app.packs, "run", run)
        monkeypatch.setattr(app.jobs, "pump", pump)
        await app.install("magi2")
        await asyncio.sleep(0)
        assert ran == [NAME] and app.comfy.restart_needed
    asyncio.run(go())
