"""Pure functions: uninstall plan, readiness, file location, alias rule."""
import os
import time

from aio import ledger as L
from aio.catalogue import merge_registries, node_types
from aio.readiness import TileFacts, file_location, readiness
from aio.states import DownloadJobState as J, FileLocation as F, LockState, Readiness as R


def test_uninstall_plan_keeps_shared_and_adopted():
    data = {"tiles": {"a": {"files": ["/m/x", "/m/shared", "/m/adopted"]},
                      "b": {"files": ["/m/shared"]}},
            "files": {"/m/x": {"source": "owned"}, "/m/shared": {"source": "owned"},
                      "/m/adopted": {"source": "adopted"}}}
    assert L.uninstall_plan(data, "a") == ["/m/x"]
    assert L.uninstall_plan(data, "b") == []          # a still lists it
    assert L.uninstall_plan(data, "missing") == []


def test_file_location(tmp_path):
    stage = tmp_path / "hf_stage"
    (stage / "a.safetensors").mkdir(parents=True)
    target = stage / "a.safetensors/a.safetensors"
    target.write_bytes(b"x")
    d = tmp_path / "models"
    d.mkdir()
    assert file_location(d / "none", stage) is F.ABSENT
    (d / "real").write_bytes(b"x")
    assert file_location(d / "real", stage) is F.ON_VOLUME
    os.symlink(target, d / "staged")
    assert file_location(d / "staged", stage) is F.STAGED
    vol_stage = d / ".hf_stage/v"
    vol_stage.mkdir(parents=True)
    (vol_stage / "v").write_bytes(b"x")
    os.symlink(vol_stage / "v", d / "volstaged")
    assert file_location(d / "volstaged", stage) is F.STAGED
    os.symlink(tmp_path / "gone", d / "dangling")
    assert file_location(d / "dangling", stage) is F.DANGLING
    os.symlink(d / "real", d / "userlink")
    assert file_location(d / "userlink", stage) is F.ON_VOLUME


def test_readiness_order():
    on = {"/m/a": F.ON_VOLUME}
    assert readiness(TileFacts(installed=False))[0] is R.NOT_INSTALLED
    assert readiness(TileFacts(installed=True, error="x"))[0] is R.UNSUPPORTED
    assert readiness(TileFacts(installed=False, unknown_types=["Foo"]))[0] is R.UNSUPPORTED
    assert readiness(TileFacts(installed=True, jobs=[J.RUNNING, J.FAILED]))[0] is R.FAILED
    assert readiness(TileFacts(installed=True, jobs=[J.QUEUED, J.RUNNING]))[0] is R.DOWNLOADING
    assert readiness(TileFacts(installed=True, jobs=[J.QUEUED, J.DONE]))[0] is R.QUEUED
    missing = {"/m/a": F.ABSENT}
    assert readiness(TileFacts(installed=True, locations=missing, gated={"/m/a"}))[0] is R.NEEDS_TOKEN
    assert readiness(TileFacts(installed=True, locations=missing, gated={"/m/a"}, hf_token=True))[0] is R.MISSING_FILES
    assert readiness(TileFacts(installed=True, locations={"/m/a": F.DANGLING}))[0] is R.MISSING_FILES
    assert readiness(TileFacts(installed=True, locations=on, packs_missing=["P"]))[0] is R.NEEDS_PACK
    assert readiness(TileFacts(installed=True, locations=on, packs_loaded=False))[0] is R.NEEDS_RESTART
    assert readiness(TileFacts(installed=True, locations={"/m/a": F.STAGED}))[0] is R.SAVING_TO_VOLUME
    assert readiness(TileFacts(installed=True, locations=on, update_available=True))[0] is R.UPDATE_AVAILABLE
    assert readiness(TileFacts(installed=True, locations=on, jobs=[J.DONE, J.CANCELLED])) == (R.READY, None)


def test_alias_rule():
    regs = {"a": {"same.pth": {"url": "u1"}, "clash.pth": {"url": "u1"}, "alias.pth": {"url": "u1"}},
            "b": {"same.pth": {"url": "u1"}, "clash.pth": {"url": "u2"}, "alias.pth": {"url": "u2"}}}
    merged, clashes = merge_registries(regs, {"alias.pth": "byte-identical"})
    assert clashes == {"clash.pth"}
    assert set(merged) == {"same.pth", "clash.pth", "alias.pth"}


def test_node_types_include_subgraphs_but_not_instance_ids():
    doc = {"nodes": [{"type": "KSampler"}, {"type": "sg-1"}],
           "definitions": {"subgraphs": [{"id": "sg-1", "nodes": [{"type": "VAEDecode"}]}]}}
    assert node_types(doc) == {"KSampler", "VAEDecode"}


def test_write_lock(tmp_path):
    lock = tmp_path / "write.lock"
    assert L.lock_state(lock, "a") is LockState.FREE
    assert L.acquire_lock(lock, "a")
    assert L.lock_state(lock, "a") is LockState.MINE
    assert L.lock_state(lock, "b") is LockState.OTHER
    assert not L.acquire_lock(lock, "b")
    old = time.time() - L.LOCK_STALE_SECS - 5
    os.utime(lock, (old, old))
    assert L.acquire_lock(lock, "b")             # stale lock is taken over
    L.release_lock(lock, "a")                    # not a's: untouched
    assert L.lock_state(lock, "b") is LockState.MINE


def test_family_default_precision():
    from aio.catalogue import recommended_profile
    defaults = {"minimax_quant": "int8", "QWEN_IMAGE_PRECISION": "fp8", "BOOGU_PRECISION": "fp8"}
    mm = {"env": "minimax_quant", "default": "int8", "profiles": dict.fromkeys(["int8", "fp8", "nvfp4", "bf16"])}
    q = {"env": "QWEN_IMAGE_PRECISION", "default": "bf16", "profiles": dict.fromkeys(["bf16", "fp8"])}
    nv = {"env": "X", "default": "nvfp4", "profiles": dict.fromkeys(["nvfp4", "int8", "bf16"])}
    nv_owner = {"env": "Y", "default": "bf16", "profiles": dict.fromkeys(["nvfp4", "bf16"])}
    table = [  # group, compute cap, owner defaults, expected
        (mm, 12.0, defaults, "int8"), (mm, None, defaults, "int8"),
        (q, 8.6, defaults, "fp8"),      # owner default wins; no Ampere fallback any more
        (q, 9.0, {}, "bf16"),           # no owner default: the template's own
        (nv, 12.0, {}, "nvfp4"), (nv, 10.0, {}, "nvfp4"),
        (nv, 9.0, {}, "int8"), (nv, 8.6, {}, "int8"), (nv, None, {}, "int8"),
        (nv_owner, 9.0, {"Y": "nvfp4"}, "bf16"), (nv_owner, 12.0, {"Y": "nvfp4"}, "nvfp4"),
        (mm, 9.0, {"minimax_quant": "nonsense"}, "int8"),
    ]
    for group, cc, d, want in table:
        assert recommended_profile(group, cc, d) == want, (group["env"], cc, d)


def test_legacy_false_profile_is_accepted_not_offered():
    from aio.server import legacy_profile, profile_options
    g = {"profiles": dict.fromkeys(["int8", "fp8", "nvfp4", "false", "bf16"])}
    assert profile_options(g) == ["int8", "fp8", "nvfp4", "bf16"]
    assert legacy_profile("false", g) == "bf16" and legacy_profile("fp8", g) == "fp8"


def test_part_files_keeps_shared_and_unlisted_files():
    from types import SimpleNamespace as N
    from aio.catalogue import part_files
    files = [N(name=n) for n in ("krea", "h3img", "te32b", "swap", "unlisted")]
    parts = [{"id": "photos", "models": ["krea"]},
             {"id": "carousel", "models": ["h3img", "te32b"]},
             {"id": "swap", "models": ["swap", "te32b"]}]
    names = lambda chosen: [f.name for f in part_files(files, parts, chosen)]
    assert names(["swap"]) == ["te32b", "swap", "unlisted"]
    assert names(["photos", "carousel"]) == ["krea", "h3img", "te32b", "unlisted"]
    assert names([]) == ["unlisted"]
    assert names(["x"]) == ["unlisted"]
    assert [f.name for f in part_files(files, [], [])] == [f.name for f in files]


def test_loader_values_ignore_notes():
    import json
    from aio.catalogue import loader_values
    doc = {"nodes": [{"type": "UNETLoader", "widgets_values": ["ref2va.safetensors"]},
                     {"type": "MarkdownNote", "widgets_values": ["also try fl2va.safetensors"]}],
           "definitions": {"subgraphs": [{"nodes": [{"type": "VAELoader", "widgets_values": ["vae.safetensors"]}]}]}}
    got = loader_values(json.dumps(doc))
    assert "ref2va" in got and "vae.safetensors" in got and "fl2va" not in got


def test_renamed_tiles_merge_into_the_new_id():
    data = L.empty()
    data["tiles"] = {"t2v": {"files": ["/a", "/b"], "workflows": {"w1": "h1"}, "precision": {"q": "int8"}, "resolved_hash": "x"},
                     "i2v": {"files": ["/b", "/c"], "workflows": {"w2": "h2"}, "resolved_hash": "y"},
                     "keep": {"files": ["/k"], "resolved_hash": "z"}}
    assert L.migrate_renamed(data, {"_note": "x", "t2v": "fl2va", "i2v": "fl2va", "absent": "other"})
    assert sorted(data["tiles"]) == ["fl2va", "keep"]
    new = data["tiles"]["fl2va"]
    assert new["files"] == ["/a", "/b", "/c"] and new["workflows"] == {"w1": "h1", "w2": "h2"}
    assert new["precision"] == {"q": "int8"} and new["resolved_hash"] == ""
    assert not L.migrate_renamed(data, {"t2v": "fl2va"})   # second run: nothing left to move


def test_tree_size_skips_symlinks(tmp_path):
    from aio.server import tree_size
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "m.bin").write_bytes(b"x" * 100)
    outside = tmp_path.parent / f"{tmp_path.name}-stage.bin"
    outside.write_bytes(b"y" * 1000)
    (tmp_path / "a" / "staged.bin").symlink_to(outside)
    assert tree_size(tmp_path) == 100


def test_volume_quota_without_a_key_is_unknown():
    import asyncio
    from aio.server import volume_quota
    assert asyncio.run(volume_quota(None, "abc")) is None
    assert asyncio.run(volume_quota("k", 'x"; drop')) is None
