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
