"""Shared fixtures. The runtime comes from RUNTIME_DIR, else `origin/stable` of a
sibling comfyui-runtime checkout. The four template repos come from
AIO_SOURCE_DIRS (JSON {source id: path}) or AIO_SOURCES (<dir>/<repo name>).
Missing inputs skip locally and FAIL under CI: a green run that checked
nothing is worse than a red one."""
import json
import os
import subprocess
import sys
import tarfile
import io
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))


def _missing(msg):
    if os.environ.get("CI"):
        pytest.fail(msg)
    pytest.skip(msg)


@pytest.fixture(scope="session")
def runtime_dir(tmp_path_factory) -> Path:
    if os.environ.get("RUNTIME_DIR"):
        return Path(os.environ["RUNTIME_DIR"])
    sibling = REPO.parent / "comfyui-runtime"
    if (sibling / ".git").exists():
        out = tmp_path_factory.mktemp("runtime")
        blob = subprocess.run(["git", "-C", str(sibling), "archive", "origin/stable"],
                              capture_output=True, check=True).stdout
        tarfile.open(fileobj=io.BytesIO(blob)).extractall(out, filter="data")
        return out
    _missing("no comfyui-runtime: set RUNTIME_DIR")


@pytest.fixture(scope="session")
def source_dirs() -> dict:
    if os.environ.get("AIO_SOURCE_DIRS"):
        return {k: Path(v) for k, v in json.loads(os.environ["AIO_SOURCE_DIRS"]).items()}
    root = os.environ.get("AIO_SOURCES")
    if root:
        gut = json.loads((REPO / "gut.json").read_text())
        return {sid: Path(root) / s["repo"].split("/")[-1] for sid, s in gut["sources"].items()}
    _missing("no template repos: set AIO_SOURCE_DIRS or AIO_SOURCES")


@pytest.fixture
def cfg_factory(tmp_path, runtime_dir):
    from aio import config

    def make(**over):
        env = {"AIO_ROOT": str(tmp_path / "volume"), "RUNTIME_DIR": str(over.pop("runtime", runtime_dir)),
               "COMFYUI_DIR": str(tmp_path / "ComfyUI"), "AIO_CONTAINER_DIR": str(tmp_path / "container"),
               "HF_LOCAL_STAGE": str(tmp_path / "hf_stage"), "RUNPOD_POD_ID": "pod-a"}
        env.update(over)
        return config.load(env)
    return make
