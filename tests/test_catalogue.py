"""Every gut.json tile resolved through the REAL provisioner.py against the four repos."""
import json
from pathlib import Path

import pytest

from aio.catalogue import Catalogue

pytestmark = pytest.mark.usefixtures("source_dirs")


@pytest.fixture(scope="module")
def cat(runtime_dir, source_dirs, tmp_path_factory):
    from aio import config
    env = {"AIO_ROOT": str(tmp_path_factory.mktemp("vol")), "RUNTIME_DIR": str(runtime_dir),
           "AIO_SOURCE_DIRS": json.dumps({k: str(v) for k, v in source_dirs.items()})}
    return Catalogue(config.load(env))


def test_sources_load(cat):
    assert cat.source_errors == []
    assert cat.clashes == set(), "an unaliased name clash disables tiles"


def test_every_tile_resolves_into_the_merged_registry(cat):
    for tile in cat.tiles:
        res = cat.resolve(tile.id)
        assert res.error is None, (tile.id, res.error)
        assert res.files, tile.id
        for f in res.files:
            assert f.name in cat.merged, (tile.id, f.name)
            assert f.rel == f"{cat.sources[tile.source].registry[f.name]['subdir']}/{f.name}"
        if tile.id != "im101":
            assert res.workflows, tile.id


def test_per_workflow_tiles_install_only_their_workflows(cat):
    for tile in cat.tiles:
        if tile.workflows is not None:
            assert sorted(cat.resolve(tile.id).workflows) == sorted(tile.workflows), tile.id


def test_ltx25_excludes_ltx23_and_keeps_gated(cat):
    reg = cat.sources["ltx2"].registry
    files = cat.resolve("ltx25").files
    names = {f.name for f in files}
    assert names == {n for n, e in reg.items() if e.get("flag") == "download_ltx25"}
    assert not any("2.3" in n or "ltx23" in n.lower() for n in names)
    assert any(f.gated for f in files), "gated entries must be resolved, not dropped"
    assert sorted(cat.resolve("ltx25").workflows) == ["LTX2.5/video_ltx2_5_i2v.json",
                                                       "LTX2.5/video_ltx2_5_t2v.json"]


def test_precision_switch_changes_files(cat):
    tile = cat.by_id["qwen-image-2512"]
    groups = cat.precision_groups(tile)
    assert [g["env"] for g in groups] == ["QWEN_IMAGE_PRECISION"]
    a = {f.name for f in cat.resolve(tile.id, {"QWEN_IMAGE_PRECISION": "bf16"}).files}
    b = {f.name for f in cat.resolve(tile.id, {"QWEN_IMAGE_PRECISION": "fp8"}).files}
    assert a != b
    ws = cat.resolve(tile.id, {"QWEN_IMAGE_PRECISION": "fp8"}).workflows
    blob = b"".join(ws.values()).decode()
    assert all(n in b for n in b) and any(n in blob for n in b - a)


def test_im101_kit_brings_its_packs(cat):
    from aio.packs import needed
    tile = cat.by_id["im101"]
    packs = needed([], cat.packs_for(tile), cat.cfg.comfy_dir / "custom_nodes")
    assert "ComfyUI-SeedVR2_VideoUpscaler" in {p.dir for p in packs}


def test_packs_derived_from_node_types(cat):
    from aio.packs import needed
    for tid in ("qwen-image-2512", "z-image"):
        res = cat.resolve(tid)
        got = {p.dir for p in needed(res.node_types, [], cat.cfg.comfy_dir / "custom_nodes")}
        assert {"ComfyUI-Impact-Pack", "ComfyUI_essentials"} <= got, tid


def test_minimax_tiles_split_by_model(cat):
    names = lambda tid: {f.name for f in cat.resolve(tid).files}
    fl2va = "minimax_h3_fl2va_pruned_int8_convrot.safetensors"
    ref2va = "minimax_h3_ref2va_pruned_int8_convrot.safetensors"
    assert fl2va in names("minimax-fl2va") and ref2va not in names("minimax-fl2va")
    assert ref2va in names("minimax-ref2va") and fl2va not in names("minimax-ref2va")
    assert {fl2va, ref2va} <= names("minimax-upscaling")
    assert all(w.startswith("MiniMax H3/Upscaling/") for w in cat.resolve("minimax-upscaling").workflows)


def test_kit_parts_cover_every_kit_model(cat):
    tile = cat.by_id["im101"]
    listed = {m for p in tile.parts for m in p["models"]}
    assert {f.name for f in cat.resolve("im101").files} == listed


@pytest.mark.skipif("magi2" not in (Path(__file__).resolve().parent.parent / "gut.json").read_text(), reason="the MAGI-2 tile is hidden until Sand AI permits it")
def test_magi2_tile_keeps_same_named_files_apart(cat):
    from aio.packs import needed
    res = cat.resolve("magi2")
    names = {f.name for f in res.files}
    assert {"text_encoder/config.json", "turbo_vae/config.json"} <= names
    assert names == set(cat.sources["aio"].registry)
    assert [p.dir for p in needed(res.node_types, [], cat.cfg.comfy_dir / "custom_nodes")] == ["Magi2-ComfyUI-HmAI"]
