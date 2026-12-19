"""Browse and zip ComfyUI outputs. Paths never escape the output dir."""
from __future__ import annotations

import asyncio
import os
import zipfile
from pathlib import Path

IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
VIDEO = {".mp4", ".webm", ".mov", ".mkv"}


def kind_of(name: str) -> str | None:
    ext = os.path.splitext(name)[1].lower()
    return "image" if ext in IMAGE else "video" if ext in VIDEO else None


def list_outputs(root: Path, limit: int = 5000) -> list[dict]:
    items = []
    if not root.is_dir():
        return items
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            k = kind_of(f)
            if not k:
                continue
            p = Path(dirpath) / f
            try:
                st = p.stat()
            except OSError:
                continue
            items.append({"path": str(p.relative_to(root)), "name": f, "kind": k,
                          "size": st.st_size, "mtime": st.st_mtime})
    items.sort(key=lambda i: i["mtime"], reverse=True)
    return items[:limit]


def safe_path(root: Path, rel: str) -> Path | None:
    try:
        p = (root / rel).resolve()
        base = root.resolve()
    except (OSError, ValueError):
        return None
    if p == base or base not in p.parents or not p.is_file():
        return None
    return p


class _Pipe:
    """File-like sink that forwards zip bytes to the HTTP response."""

    def __init__(self, resp, loop):
        self.resp, self.loop, self.pos = resp, loop, 0

    def write(self, data) -> int:
        asyncio.run_coroutine_threadsafe(self.resp.write(bytes(data)), self.loop).result()
        self.pos += len(data)
        return len(data)

    def tell(self) -> int:
        return self.pos

    def flush(self) -> None:
        pass


def write_zip(sink, files: list[tuple[Path, str]]) -> None:
    with zipfile.ZipFile(sink, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as z:
        for path, arc in files:
            z.write(path, arc)
