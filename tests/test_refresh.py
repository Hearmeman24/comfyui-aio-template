"""Folder+match tiles and the "Check for updates" refresh, on copies of the fixture sources."""
import asyncio
import json
import shutil

import pytest

from aio.catalogue import Catalogue, assign_workflows

# The explicit per-tile lists gut.json carried before folder+match (2026-12-19).
OLD_LISTS = {
    "minimax-t2v": [
        "MiniMax H3/MiniMax - T2V - Auto Prompt.json",
        "MiniMax H3/MiniMax - T2V - Custom Prompt.json",
        "MiniMax H3/Upscaling/MiniMax - T2V - Auto Prompt - Upscaling.json",
        "MiniMax H3/Upscaling/MiniMax - T2V - Custom Prompt - Upscaling.json"
    ],
    "minimax-i2v": [
        "MiniMax H3/MiniMax - I2V - Auto Prompt.json",
        "MiniMax H3/MiniMax - I2V - Custom Prompt.json",
        "MiniMax H3/Upscaling/MiniMax - I2V - Auto Prompt - Upscaling.json",
        "MiniMax H3/Upscaling/MiniMax - I2V - Custom Prompt - Upscaling.json"
    ],
    "minimax-r2v": [
        "MiniMax H3/MiniMax - R2V - Auto Prompt.json",
        "MiniMax H3/Upscaling/MiniMax - R2V - Auto Prompt - Upscaling.json"
    ],
    "minimax-refmods": [
        "MiniMax H3/MiniMax - RefMod.json",
        "MiniMax H3/RefMod Studio/RefMod - Audio.json",
        "MiniMax H3/RefMod Studio/RefMod - Images.json",
        "MiniMax H3/RefMod Studio/RefMod - Video.json"
    ],
    "wan22-t2v": [
        "Wan 2.2/Video Generation/Wan2.2_T2V.json"
    ],
    "wan22-i2v": [
        "Wan 2.2/Video Generation/Wan2.2_I2V.json"
    ],
    "wan22-t2i": [
        "Wan 2.2/Image Generation/Wan2.2_Text-To-Image.json"
    ]
}


@pytest.fixture
def copied(tmp_path, source_dirs, cfg_factory):
    dirs = {}
    for sid, d in source_dirs.items():
        dirs[sid] = tmp_path / "src" / sid
        shutil.copytree(d, dirs[sid], ignore=shutil.ignore_patterns(".git"))
    cfg = cfg_factory(AIO_SOURCE_DIRS=json.dumps({k: str(v) for k, v in dirs.items()}))
    return cfg, dirs


def test_folder_match_reproduces_the_old_lists(copied):
    cfg, _ = copied
    cat = Catalogue(cfg)
    for tid, files in OLD_LISTS.items():
        assert sorted(cat.by_id[tid].workflows) == sorted(files), tid
        assert sorted(cat.resolve(tid).workflows) == sorted(files), tid
    assert "minimax-more" not in cat.by_id and "wan22-more" not in cat.by_id  # empty: hidden


def test_first_match_wins_and_rest_is_unmatched():
    got, rest = assign_workflows(["a T2V.json", "T2V I2V.json", "x.json", "SVI T2V.json"],
                                 [("t2v", r"\bT2V\b"), ("i2v", r"\bI2V\b")], "SVI")
    assert got == {"t2v": ["T2V I2V.json", "a T2V.json"], "i2v": []} and rest == ["x.json"]


def test_refresh_picks_up_new_workflows_and_flags_updates(copied):
    from aio.server import App
    cfg, dirs = copied

    async def go():
        app = App(cfg, refresh_sources=False)
        app.catalogue = Catalogue(cfg)
        t2v = app.catalogue.resolve("minimax-t2v", app._precision(app.catalogue.by_id["minimax-t2v"]))
        app.ledger.tiles["minimax-t2v"] = {"files": [], "workflows": {}, "resolved_hash": t2v.hash}
        before = app.tile_view(app.catalogue.by_id["minimax-t2v"], {}, {})
        assert before["update_available"] is False

        mm = dirs["minimax"] / "workflows/MiniMax H3"
        shutil.copy(mm / "MiniMax - T2V - Auto Prompt.json", mm / "MiniMax - T2V - Foo.json")
        shutil.copy(mm / "MiniMax - T2V - Auto Prompt.json", mm / "MiniMax - Bar.json")
        img = dirs["minimax"] / "workflows/MiniMax H3 Image"
        shutil.copy(next(img.glob("*.json")), img / "MiniMax H3 Image - New.json")

        a, b = await asyncio.gather(app.refresh(), app.refresh())   # single flight
        assert a == b and a["ok"] and a["changed"] and a["source_errors"] == []
        assert not app.refreshing
        cat = app.catalogue
        assert "MiniMax H3/MiniMax - T2V - Foo.json" in cat.by_id["minimax-t2v"].workflows
        assert cat.by_id["minimax-more"].workflows == ["MiniMax H3/MiniMax - Bar.json"]
        assert "MiniMax H3 Image/MiniMax H3 Image - New.json" in cat.resolve("minimax-image").workflows
        view = app.tile_view(cat.by_id["minimax-t2v"], {}, {})
        assert view["update_available"] is True
        assert "MiniMax H3/MiniMax - T2V - Foo.json" in [w["path"] for w in view["workflows"]]
        assert app.ledger.tiles["minimax-t2v"]["resolved_hash"] == t2v.hash   # nothing installed changed
        state = await app.state()
        assert state["catalogue"]["refreshing"] is False
        assert "minimax-more" in [t["id"] for t in state["tiles"]]
    asyncio.run(go())
