"""The image bakes the source repos where the app looks for them."""
import json
import re
from pathlib import Path

from aio import config as config_mod

ROOT = Path(__file__).resolve().parent.parent


def test_baked_sources_match_app_paths():
    gut = json.loads((ROOT / "gut.json").read_text())
    cfg_dirs = {str(Path("/opt/aio/sources") / s["repo"].split("/")[-1])
                for s in gut["sources"].values()}
    baked = set(re.findall(r"git clone [^\n]*? (/opt/aio/sources/[\w.-]+)",
                           (ROOT / "Dockerfile").read_text()))
    assert baked == cfg_dirs
    # and each clone uses the branch gut.json names
    for s in gut["sources"].values():
        assert re.search(rf"--branch {s['branch']} https://github.com/{s['repo']}\.git",
                         (ROOT / "Dockerfile").read_text()), s["repo"]


def test_cluster_sized_volume_reports_unknown(monkeypatch, tmp_path):
    import shutil
    from collections import namedtuple
    from aio import server
    U = namedtuple("U", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda p: U(2 * 2**50, 1 * 2**50, 1 * 2**50))
    assert server.disk(tmp_path) == {"free": None, "total": None}
    monkeypatch.setattr(shutil, "disk_usage", lambda p: U(200 * 2**30, 10, 199 * 2**30))
    assert server.disk(tmp_path) == {"free": 199 * 2**30, "total": 200 * 2**30}


def test_boot_log_strips_colour_codes():
    from aio.server import ANSI
    assert ANSI.sub("", "\x1b[32m[INFO]\x1b[0m Starting server") == "[INFO] Starting server"
