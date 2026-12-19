"""The runtime's vendored lora_manager resolve functions, imported (not
rewritten), resolving a CivitAI and a Hugging Face fixture offline."""
import json
import struct

import pytest

from aio import loras

MODEL = {
    "id": 111, "name": "Film Look", "type": "LORA", "creator": {"username": "maker"},
    "stats": {"downloadCount": 42},
    "description": "<p>A <b>film</b> look.</p><ul><li>Use 0.8</li></ul><script>x</script>",
    "modelVersions": [
        {"id": 222, "modelId": 111, "name": "v2", "baseModel": "Qwen Image", "trainedWords": ["filmlook"],
         "images": [{"url": "https://image.civitai.com/key/uuid-1/clip.mp4", "type": "video", "nsfwLevel": 8},
                    {"url": "https://image.civitai.com/key/uuid-2/a.jpeg", "type": "image", "nsfwLevel": 1}],
         "files": [{"id": 333, "name": "film_v2.safetensors", "sizeKB": 1024, "type": "Model",
                    "primary": True, "metadata": {"format": "SafeTensor"}, "hashes": {}}]},
        {"id": 220, "modelId": 111, "name": "v1", "baseModel": "SDXL 1.0", "trainedWords": [],
         "images": [], "files": [{"id": 330, "name": "film_v1.safetensors", "sizeKB": 512,
                                  "type": "Model", "primary": True, "metadata": {}, "hashes": {}}]},
    ],
}
HEADER = json.dumps({"lora_unet_x.lora_down.weight": {"dtype": "F16", "shape": [1], "data_offsets": [0, 2]}}).encode()
BLOB = struct.pack("<Q", len(HEADER)) + HEADER + b"\0\0"


class Resp:
    def __init__(self, status, body=b"", headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}

    def json(self):
        return json.loads(self.body)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self.body), chunk_size):
            yield self.body[i:i + chunk_size]

    def close(self):
        pass


class FakeSession:
    headers: dict = {}

    def get(self, url, headers=None, **kw):
        if url.endswith("/v1/models/111"):
            return Resp(200, json.dumps(MODEL).encode())
        if "/v1/" in url:
            return Resp(404)
        if "huggingface.co" in url:
            rng = (headers or {}).get("Range", "bytes=0-")
            lo, hi = rng.removeprefix("bytes=").split("-")
            part = BLOB[int(lo):int(hi) + 1] if hi else BLOB
            return Resp(206, part, {"Content-Range": f"bytes {lo}-{hi}/{len(BLOB)}"})
        raise AssertionError(f"unexpected fetch {url}")


@pytest.fixture
def resolver(runtime_dir, tmp_path, monkeypatch):
    r = loras.Resolver(runtime_dir, tmp_path / "loras", lambda: None, lambda: None)
    monkeypatch.setattr(r.mgr, "session", FakeSession())
    monkeypatch.setattr(r.lm, "_host_is_public", lambda host: True)
    return r


def test_civitai(resolver):
    p = resolver.resolve("https://civitai.com/models/111")
    assert p["source"] == "civitai" and p["name"] == "Film Look" and p["creator"] == "maker"
    assert [v["id"] for v in p["versions"]] == ["222", "220"]          # newest first = default
    v2 = p["versions"][0]
    assert v2["base_model"] == "Qwen Image" and v2["trigger_words"] == ["filmlook"]
    assert v2["file"] == "film_v2.safetensors" and v2["size"] == 1024 * 1024
    # first showcase item whatever its rating, raw CDN URL, no blur
    assert p["thumb_kind"] == "video" and p["thumb_url"].startswith("https://image.civitai.com/key/uuid-1/")
    assert len(p["gallery"]) == 2
    assert p["description"] == ["A film look.", "Use 0.8"]
    dl = p["_downloads"]["222"]
    assert dl["url"].endswith("/download/models/222?fileId=333") and "token" not in dl["url"]
    assert "_downloads" not in loras.public(p)


def test_huggingface(resolver):
    p = resolver.resolve("https://huggingface.co/o/r/blob/main/my_lora.safetensors")
    assert p["source"] == "huggingface" and p["name"] == "my_lora.safetensors"
    assert p["versions"][0]["size"] == len(BLOB) and p["description"] == [] and p["thumb_url"] is None
    assert p["_downloads"]["file"]["url"] == "https://huggingface.co/o/r/resolve/main/my_lora.safetensors"


def test_errors_are_plain(resolver):
    with pytest.raises(loras.ResolveError) as e:
        resolver.resolve("https://civitai.com/models/999")
    assert "http" not in str(e.value)


def test_tile_files_are_not_listed_as_loras(tmp_path):
    from aio.loras import list_loras
    d = tmp_path / "loras"
    d.mkdir()
    (d / "speed_lora.safetensors").write_bytes(b"x")   # brought in by a model tile
    (d / "mine.safetensors").write_bytes(b"x")         # dropped in by the user
    out = list_loras(d, {}, lambda dest: None, {str(d / "speed_lora.safetensors")})
    assert [l["file"] for l in out] == ["mine.safetensors"]
