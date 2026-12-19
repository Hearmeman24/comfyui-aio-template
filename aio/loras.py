"""LoRAs: resolve CivitAI / Hugging Face / direct links with the runtime's
vendored LoRA Manager (imported, not rewritten), and list the loras folder."""
from __future__ import annotations

import hashlib
import html.parser
import os
import sys
import threading
from pathlib import Path

GALLERY_ITEMS = 6
THUMB_SUFFIX = ".preview"


class ResolveError(Exception):
    """Message is a plain sentence safe to show."""


def import_lora_manager(runtime_dir: Path):
    for sub in ("vendor/civitai_downloader", "vendor/lora_manager"):
        p = str(runtime_dir / sub)
        if p not in sys.path:
            sys.path.insert(0, p)
    import lora_manager  # noqa: PLC0415
    return lora_manager


class _Text(html.parser.HTMLParser):
    BLOCK = {"p", "br", "li", "div", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "blockquote", "pre"}

    def __init__(self):
        super().__init__()
        self.parts, self.cur, self.skip = [], [], 0

    def _flush(self):
        text = " ".join("".join(self.cur).split())
        if text:
            self.parts.append(text)
        self.cur = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag in self.BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag in self.BLOCK:
            self._flush()

    def handle_data(self, data):
        if not self.skip:
            self.cur.append(data)


def paragraphs(html_text: str | None, limit: int = 40) -> list[str]:
    p = _Text()
    p.feed(html_text or "")
    p.close()
    p._flush()
    return p.parts[:limit]


def media_kind(image: dict) -> str:
    return "video" if image.get("type") == "video" else "image"


def lora_id(rel: str) -> str:
    return hashlib.sha1(rel.encode()).hexdigest()[:12]


def proxied(url: str | None) -> str | None:
    """Media URLs go out raw; the UI wraps image.civitai.com in /api/media."""
    return url or None


class Resolver:
    def __init__(self, runtime_dir: Path, loras_dir: Path, civitai_token, hf_token):
        self.lm = import_lora_manager(runtime_dir)
        loras_dir.mkdir(parents=True, exist_ok=True)
        self.mgr = self.lm.Manager(loras_dir)
        self.civitai_token = civitai_token
        self.hf_token = hf_token
        self._lock = threading.Lock()
        self.cache: dict[str, dict] = {}   # source -> {"preview", "versions": {id: download}}

    def _media(self, image: dict) -> dict | None:
        params = "width=450,optimized=true" if media_kind(image) == "video" else "width=450"
        url = self.lm.civitai_media_url(image.get("url"), params)
        return {"url": url, "kind": media_kind(image)} if url else None

    def resolve(self, source: str) -> dict:
        """LoraPreview plus `_downloads`: version id -> what to download."""
        with self._lock:
            self.mgr.session_token = self.civitai_token() or ""
            hf = self.hf_token()
            if hf:
                os.environ["HF_TOKEN"] = hf
            try:
                result = self._resolve(source)
            except self.lm.UserError as e:
                raise ResolveError(str(e)) from None
            except self.lm.dwa.DownloaderError:
                raise ResolveError("CivitAI could not be reached or refused the request. Try again.") from None
            except Exception:  # noqa: BLE001 - never show a raw exception
                raise ResolveError("That link could not be resolved. Check it and try again.") from None
            finally:
                os.environ.pop("HF_TOKEN", None)
        self.cache[source.strip()] = result
        return result

    def _resolve(self, source: str) -> dict:
        r = self.mgr.resolve(source)
        if r["kind"] == "civitai":
            return self._civitai(r)
        size = r.get("sizeBytes")
        src = "huggingface" if r.get("source") == "huggingface" else "direct"
        return {
            "source": src, "name": r["filename"], "creator": None, "downloads": None,
            "thumb_url": None, "thumb_kind": None, "gallery": [], "description": [],
            "civitai_url": None,
            "versions": [{"id": "file", "name": r["filename"], "base_model": None,
                          "trigger_words": [], "size": size, "file": r["filename"]}],
            "_downloads": {"file": {"url": r["url"], "file": r["filename"], "size": size,
                                    "civitai": False, "thumb": None, "base_model": None,
                                    "trigger_words": [], "version": None}},
        }

    def _civitai(self, r: dict) -> dict:
        model = r["model"]
        raw = self.mgr._civitai()._fetch_model(str(model["id"])) or {}
        raw_versions = {str(v.get("id")): v for v in raw.get("modelVersions") or []}
        versions, downloads = [], {}
        for v in r["versions"]:
            vid = str(v["id"])
            rv = raw_versions.get(vid, {})
            f = self.lm.preferred_file(v["files"])
            words = [str(w) for w in rv.get("trainedWords") or [] if w][:12]
            images = [i for i in rv.get("images") or [] if isinstance(i, dict)]
            thumb = self._media(images[0]) if images else None
            versions.append({"id": vid, "name": v.get("name") or vid, "base_model": v.get("baseModel"),
                             "trigger_words": words, "size": f.get("sizeBytes") or None,
                             "file": self.lm.safe_filename(f["name"])})
            downloads[vid] = {
                "url": f"{self.lm.dwa.CIVITAI_API_BASE}/download/models/{vid}?fileId={f['id']}",
                "file": self.lm.safe_filename(f["name"]), "size": f.get("sizeBytes") or None,
                "civitai": True, "thumb": thumb, "base_model": v.get("baseModel"),
                "trigger_words": words, "version": v.get("name"),
                "gallery": [m for m in (self._media(i) for i in images[:GALLERY_ITEMS]) if m],
            }
        first = downloads[versions[0]["id"]] if versions else {}
        thumb = first.get("thumb")
        return {
            "source": "civitai", "name": model.get("name") or "", "creator": model.get("creator"),
            "downloads": model.get("downloads"),
            "thumb_url": proxied(thumb["url"]) if thumb else None,
            "thumb_kind": thumb["kind"] if thumb else None,
            "gallery": [{"url": proxied(m["url"]), "kind": m["kind"]} for m in first.get("gallery", [])],
            "description": paragraphs(raw.get("description")),
            "civitai_url": f"https://civitai.com/models/{model['id']}",
            "versions": versions,
            "_downloads": downloads,
        }


def public(preview: dict) -> dict:
    return {k: v for k, v in preview.items() if not k.startswith("_")}


def list_loras(loras_dir: Path, ledger_loras: dict, jobs_by_dest, tile_files: set[str] = frozenset()) -> list[dict]:
    """Ledger LoRAs (owned, deletable) plus every other .safetensors in loras/
    (read-only). Files a model tile brought in belong to that tile, not here."""
    out, seen = [], set(tile_files)
    for dest, meta in ledger_loras.items():
        p = Path(dest)
        seen.add(dest)
        rel = str(p.relative_to(loras_dir)) if p.is_relative_to(loras_dir) else p.name
        try:
            size = p.stat().st_size
        except OSError:
            size = None
        job = jobs_by_dest(dest)
        out.append({"id": lora_id(rel), "name": meta.get("name") or p.stem, "version": meta.get("version"),
                    "file": rel, "size": size, "base_model": meta.get("base_model") or "",
                    "trigger_words": meta.get("trigger_words") or [], "source": meta.get("source", "direct"),
                    "thumb_url": proxied(meta.get("thumb_src")), "thumb_kind": meta.get("thumb_kind"),
                    "description": meta.get("description") or [], "gallery": meta.get("gallery") or [],
                    "civitai_url": meta.get("civitai_url"), "owned": True, "job": job.id if job else None})
    if loras_dir.is_dir():
        for root, dirs, files in os.walk(loras_dir):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                p = Path(root) / f
                if not f.endswith(".safetensors") or str(p) in seen:
                    continue
                rel = str(p.relative_to(loras_dir))
                try:
                    size = p.stat().st_size
                except OSError:
                    size = None
                out.append({"id": lora_id(rel), "name": p.stem, "version": None, "file": rel,
                            "size": size, "base_model": "", "trigger_words": [], "source": "direct",
                            "thumb_url": None, "thumb_kind": None, "description": [], "gallery": [],
                            "civitai_url": None, "owned": False, "job": None})
    return out
