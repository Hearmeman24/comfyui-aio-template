import json
from pathlib import Path

import pytest

from aio.readiness import gpu_fit

GUT = json.loads((Path(__file__).resolve().parent.parent / "gut.json").read_text())
RULES = GUT["gpu_fit"]
SECTIONS = ["minimax", "kit", "image", "wan", "ltx", "magi"]
CASES = [
    ("NVIDIA RTX PRO 6000 Blackwell Server Edition", 95.6, {s: "recommended" for s in SECTIONS}),
    ("NVIDIA H100 80GB HBM3", 79.6, {"minimax": "recommended"}),
    ("NVIDIA GeForce RTX 5090", 31.8, {"image": "recommended", "ltx": "recommended",
                                       "minimax": "below_recommended", "wan": "below_recommended"}),
    ("NVIDIA RTX 6000 Ada Generation", 47.5, {"image": "untested", "minimax": "below_recommended"}),
    ("NVIDIA A40", 45.0, {"image": "untested"}),
    ("NVIDIA GeForce RTX 4090", 24.0, {"image": "below_recommended"}),
    (None, None, {s: "unknown" for s in SECTIONS}),
]


@pytest.mark.parametrize("gpu,vram,expect", CASES, ids=[str(c[0]) for c in CASES])
def test_gpu_fit(gpu, vram, expect):
    for section, status in expect.items():
        got = gpu_fit(RULES[section], section, gpu, vram)
        assert got["status"] == status, (section, got)
        assert got["detail"]


def test_below_recommended_detail_is_neutral():
    d = gpu_fit(RULES["minimax"], "MiniMax H3", "NVIDIA GeForce RTX 5090", 31.8)["detail"]
    assert d == ("Recommended: RTX PRO 6000, H200 or H100 (80 GB+). This GPU has 32 GB, so ComfyUI "
                 "moves part of the model to system RAM. That works, but runs slower.")
    assert "crash" not in d


def test_recommended_detail():
    d = gpu_fit(RULES["image"], "Image models", "NVIDIA GeForce RTX 5090", 31.8)["detail"]
    assert d == "Fully supported on this GeForce RTX 5090."
