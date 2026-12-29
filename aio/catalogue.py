"""The tile catalogue: gut.json tiles resolved against the template repos.

A tile is resolved by running the runtime's REAL provisioner.py on a synthetic
template.json (the tile as one flag) with an explicit environment, then reading
back its manifest (url -> dest) and the workflows it wrote. Nothing here
re-implements the provisioner's selection rules.

`python -m aio.catalogue --node-types` prints {tile: [node types]} for the
image build, which decides from it which node packs to bake.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import config as config_mod

SCHEMA_VERSION = 2  # 2: the "aio" source. Older images crash on a source they lack, so they keep their baked gut.json.
DUMMY_HF_TOKEN = "hf_resolve_only"  # gated entries are readiness's job, never dropped here


@dataclass
class Source:
    id: str
    repo: str
    dir: Path
    template: dict
    registry: dict
    error: str | None = None   # plain sentence for State.catalogue.source_errors


@dataclass
class ResolvedFile:
    name: str
    rel: str            # path under models/, e.g. "diffusion_models/x.safetensors"
    url: str
    min_size_mb: float | None
    gated: bool


@dataclass
class Resolved:
    files: list[ResolvedFile]
    workflows: dict[str, bytes]      # rel path under user workflows -> content
    node_types: list[str]
    hash: str
    precision: dict[str, str]        # swap env -> profile used
    error: str | None = None


@dataclass
class Tile:
    id: str
    section: str
    title: str
    logo: str
    source: str
    flag: str
    workflows: list[str] | None
    about_url: str | None
    raw: dict = field(default_factory=dict)
    parts: list[dict] = field(default_factory=list)  # [{id, title, models}] a user installs one by one


# --- pure helpers ------------------------------------------------------------

def assign_workflows(files: list[str], rules: list[tuple[str, str]], exclude: str | None) -> tuple[dict, list]:
    """Files (relative to a tile folder) -> {tile id: [files]} by the first
    matching rule in gut.json order (case-insensitive regex search); returns the
    unmatched rest for the section's catch-all tile."""
    out: dict = {tid: [] for tid, _ in rules}
    rest = []
    for f in sorted(files):
        if exclude and re.search(exclude, f, re.I):
            continue
        tid = next((t for t, rx in rules if re.search(rx, f, re.I)), None)
        (out[tid] if tid else rest).append(f)
    return out, rest


def build_tiles(gut: dict, wf_roots: dict[str, Path]) -> list[Tile]:
    """gut.json tiles, with folder+match tiles expanded from the source's
    workflows tree and a catch-all "more" tile per section (hidden when empty)."""
    sections = {s["id"]: s for s in gut.get("sections") or []}
    raw = gut.get("tiles") or []
    matched: dict[str, list[str]] = {}
    more: dict[str, tuple[dict, list[str]]] = {}
    keys = []
    for t in raw:
        if "folder" in t:
            k = (t["section"], t["source"], t["folder"])
            if k not in keys:
                keys.append(k)
    for sec, src, folder in keys:
        root = wf_roots.get(src, Path("/nonexistent")) / folder
        files = [str(p.relative_to(root)) for p in root.rglob("*.json")] if root.is_dir() else []
        group = [t for t in raw if t.get("folder") == folder and t["section"] == sec and t["source"] == src]
        got, rest = assign_workflows(files, [(t["id"], t["match"]) for t in group],
                                     sections.get(sec, {}).get("exclude"))
        for tid, fs in got.items():
            matched[tid] = [f"{folder}/{f}" for f in fs]
        if rest and sections.get(sec, {}).get("more"):
            more[sec] = (group[0], [f"{folder}/{f}" for f in rest])
    tiles = []
    for t in raw:
        wfs = matched.get(t["id"]) if "folder" in t else t.get("workflows")
        tiles.append(Tile(id=t["id"], section=t["section"], title=t["title"], logo=t.get("logo", ""),
                          source=t["source"], flag=t["flag"], workflows=wfs,
                          about_url=t.get("about_url"), raw=t, parts=list(t.get("parts") or [])))
    for sec, (proto, fs) in more.items():
        m = sections[sec]["more"]
        last = max(i for i, t in enumerate(tiles) if t.section == sec)
        tiles.insert(last + 1, Tile(id=m["id"], section=sec, title=m["title"], logo=proto.get("logo", ""),
                                    source=proto["source"], flag=proto["flag"], workflows=fs,
                                    about_url=None, raw={}))
    return tiles


def merge_registries(registries: dict[str, dict], aliases: dict) -> tuple[dict, set]:
    """One name -> entry map over every source. A name served by two different
    URLs is a clash unless gut.json lists it in `aliases` (byte-identical
    files); clashes disable the tiles that use them, not the app."""
    merged: dict = {}
    clashes: set = set()
    for sid in sorted(registries):
        for name, entry in registries[sid].items():
            prev = merged.get(name)
            if prev is None:
                merged[name] = dict(entry, _source=sid)
            elif prev["url"] != entry["url"] and name not in aliases:
                clashes.add(name)
    return merged, clashes


def node_types(doc) -> set[str]:
    """Every node `type` a workflow uses, subgraph definitions included, minus
    the subgraph instance ids (they are not node classes)."""
    if not isinstance(doc, dict):
        return set()
    subgraphs = (doc.get("definitions") or {}).get("subgraphs") or []
    sg_ids = {sg.get("id") for sg in subgraphs}
    out: set = set()
    for group in [doc.get("nodes") or []] + [sg.get("nodes") or [] for sg in subgraphs]:
        for n in group:
            t = n.get("type") if isinstance(n, dict) else None
            if isinstance(t, str) and t not in sg_ids:
                out.add(t)
    return out


def loader_values(text: str) -> str:
    """The widget values of a workflow's nodes (subgraphs included), notes left
    out: a model a note or a download link only mentions is not loaded."""
    try:
        doc = json.loads(text)
    except ValueError:
        return text
    if not isinstance(doc, dict):
        return ""
    subgraphs = (doc.get("definitions") or {}).get("subgraphs") or []
    out = []
    for group in [doc.get("nodes") or []] + [sg.get("nodes") or [] for sg in subgraphs]:
        for n in group:
            if isinstance(n, dict) and n.get("type") not in ("MarkdownNote", "Note"):
                out.append(json.dumps(n.get("widgets_values")))
    return "\n".join(out)


def part_files(files: list, parts: list[dict], chosen) -> list:
    """The files a kit installs for the chosen parts. A file no part lists is
    always installed."""
    if not parts:
        return list(files)
    listed = {m for p in parts for m in p.get("models") or []}
    want = {m for p in parts if p["id"] in chosen for m in p.get("models") or []}
    return [f for f in files if f.name in want or f.name not in listed]


def tile_swap_groups(template: dict, flag: str, wf_texts: list[str] | None) -> list[dict]:
    """The source's swap groups that apply to this flag. For a per-workflow tile
    a role is kept only if one of its profile files is loaded by the tile's own
    workflows, so the T2V tile does not pull the R2V model."""
    groups = []
    for g in template.get("swap_groups") or []:
        if flag not in (g.get("flags") or []):
            continue
        if wf_texts is not None:
            blob = "\n".join(loader_values(t) for t in wf_texts)
            roles = {role for prof in g["profiles"].values() for role, f in prof.items()
                     if f in blob}
            if not roles:
                continue
            g = dict(g, profiles={p: {r: f for r, f in prof.items() if r in roles}
                                  for p, prof in g["profiles"].items()})
        groups.append(g)
    return groups


def resolve_env(source: Source, flag: str, precision: dict[str, str]) -> dict:
    """Explicit provisioner env: only this flag on, every other flag /
    on_by_default off (ltx2's select() would otherwise add LTX 2.3), other
    sets' disable_flags set, a dummy HF_TOKEN, no PROVISION_STATUS_FILE."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HF_TOKEN": DUMMY_HF_TOKEN}
    for name in source.template.get("flags") or {}:
        env[name] = "false"
    for name in source.template.get("deprecated_flags") or {}:
        env[name] = "false"
    ours_disable = set()
    for e in source.registry.values():
        if e.get("flag") == flag and e.get("disable_flag"):
            ours_disable.add(e["disable_flag"])
    for e in source.registry.values():
        if e.get("flag") and e["flag"] != flag:
            env[e["flag"]] = "false"
        d = e.get("disable_flag")
        if d and e.get("flag") != flag and d not in ours_disable:
            env[d] = "true"
    env[flag] = "true"
    env.update(precision)
    return env


def default_precision(groups: list[dict]) -> dict[str, str]:
    return {g["env"]: g["default"] for g in groups}


def is_blackwell(compute_cap: float | None) -> bool:
    return compute_cap is not None and int(compute_cap) in (10, 12)


def recommended_profile(group: dict, compute_cap: float | None, defaults: dict | None = None) -> str:
    """Family default: gut.json precision_defaults[env], else the source
    template's default. nvfp4 is never the default off Blackwell (emulated
    there); it falls back to the template default, then int8, then bf16."""
    profiles = group["profiles"]
    want = (defaults or {}).get(group["env"])
    for p in (want, group["default"], "int8", "bf16"):
        if p in profiles and ("nvfp4" not in p or is_blackwell(compute_cap)):
            return p
    return group["default"]


# --- loading -----------------------------------------------------------------

def load_gut(paths: list[Path]) -> dict:
    """First gut.json with a schema this backend knows; the baked one is last."""
    for p in paths:
        try:
            gut = json.loads(Path(p).read_text())
        except (OSError, ValueError):
            continue
        if isinstance(gut, dict) and int(gut.get("schema_version", 0)) <= SCHEMA_VERSION:
            return gut
    raise RuntimeError("no usable gut.json")


def refresh_source(repo_dir: Path, branch: str, tries: int = 3) -> str | None:
    """Shallow-fetch a baked source checkout to its branch head; on failure keep
    the on-disk copy (start_script.sh's rule). Returns a plain error or None."""
    if not (repo_dir / ".git").exists():
        return None
    for i in range(tries):
        fetched = subprocess.run(
            ["git", "-C", str(repo_dir), "fetch", "--depth=1", "origin",
             f"+refs/heads/{branch}:refs/remotes/origin/{branch}"],
            capture_output=True, timeout=120)
        if fetched.returncode == 0:
            subprocess.run(["git", "-C", str(repo_dir), "reset", "--hard", "-q",
                            f"origin/{branch}"], capture_output=True, timeout=60)
            return None
        time.sleep(2 ** i)
    return f"{repo_dir.name}: GitHub unreachable, using the copy baked into the image"


def load_source(sid: str, spec: dict, repo_dir: Path) -> Source:
    try:
        template = json.loads((repo_dir / "template.json").read_text())
        registry = json.loads((repo_dir / "src/models_registry.json").read_text())
        return Source(sid, spec["repo"], repo_dir, template, registry)
    except (OSError, ValueError):
        return Source(sid, spec["repo"], repo_dir, {}, {},
                      error=f"{spec['repo'].split('/')[-1]}: its files could not be read, so its tiles are unavailable")


class Catalogue:
    def __init__(self, cfg: config_mod.Config, refresh: bool = False):
        self.cfg = cfg
        self.gut = load_gut(cfg.gut_paths)
        self.aliases = self.gut.get("aliases") or {}
        self.sections = self.gut.get("sections") or []
        self.source_errors: list[str] = []
        self.sources: dict[str, Source] = {}
        for sid, spec in (self.gut.get("sources") or {}).items():
            d = cfg.source_dirs[sid]
            if refresh:
                err = refresh_source(d, spec.get("branch", "master"))
                if err:
                    self.source_errors.append(err)
            src = load_source(sid, spec, d)
            if src.error:
                self.source_errors.append(src.error)
            self.sources[sid] = src
        self.merged, self.clashes = merge_registries(
            {sid: s.registry for sid, s in self.sources.items()}, self.aliases)
        self.tiles = build_tiles(self.gut, {sid: s.dir / "workflows" for sid, s in self.sources.items()})
        self.by_id = {t.id: t for t in self.tiles}
        self.loaded_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._cache: dict = {}

    def groups(self, tile: Tile) -> list[dict]:
        src = self.sources[tile.source]
        return tile_swap_groups(src.template, tile.flag, self._wf_texts(tile))

    def precision_groups(self, tile: Tile) -> list[dict]:
        """Swap groups, one per env (minimax declares minimax_quant twice)."""
        seen, out = set(), []
        for g in self.groups(tile):
            if g["env"] not in seen:
                seen.add(g["env"])
                out.append(g)
        return out

    def packs_for(self, tile: Tile, precision: dict[str, str] | None = None) -> list[str]:
        """On-demand node pack repos (`url|sha`) the tile's flag asks for."""
        nodes = self.sources[tile.source].template.get("custom_nodes") or {}
        repos = list((nodes.get("flag_repos") or {}).get(tile.flag, []))
        for g in self.precision_groups(tile):
            prof = (precision or {}).get(g["env"], g["default"])
            repos += ((nodes.get("profile_repos") or {}).get(g["env"]) or {}).get(prof, [])
        return repos

    def _wf_texts(self, tile: Tile) -> list[str] | None:
        if tile.workflows is None:
            return None
        root = self.sources[tile.source].dir / "workflows"
        out = []
        for rel in tile.workflows:
            try:
                out.append((root / rel).read_text())
            except OSError:
                out.append("")
        return out

    def resolve(self, tile_id: str, precision: dict[str, str] | None = None) -> Resolved:
        tile = self.by_id[tile_id]
        groups = self.groups(tile)
        prec = default_precision(groups)
        prec.update({k: v for k, v in (precision or {}).items() if k in prec})
        key = (tile_id, tuple(sorted(prec.items())))
        if key not in self._cache:
            self._cache[key] = self._resolve(tile, groups, prec)
        return self._cache[key]

    def invalidate(self) -> None:
        self._cache.clear()

    def _resolve(self, tile: Tile, groups: list[dict], prec: dict) -> Resolved:
        src = self.sources[tile.source]
        if src.error or tile.flag not in (src.template.get("flags") or {}):
            return Resolved([], {}, [], "", prec,
                            error="This tile's source template is unavailable right now.")
        mode = src.template.get("provisioning_mode", "walk")
        src_flag = src.template["flags"][tile.flag]
        if tile.workflows is None:
            flag_cfg = dict(src_flag)
        elif mode == "registry":
            flag_cfg = {"copy": list(tile.workflows)}
        else:
            blob = "\n".join(self._wf_texts(tile) or [])
            flag_cfg = {"workflows": list(tile.workflows),
                        "extra_models": [m for m in src_flag.get("extra_models", []) if m in blob]}
        synthetic = {"provisioning_mode": mode, "flags": {tile.flag: flag_cfg},
                     "swap_groups": groups}
        for k in ("deprecated_flags", "auto_download", "image_baked", "variant_env"):
            if k in src.template:
                synthetic[k] = src.template[k]
        env = resolve_env(src, tile.flag, prec)
        with tempfile.TemporaryDirectory(prefix="aio-resolve-") as tmp:
            t = Path(tmp)
            (t / "template.json").write_text(json.dumps(synthetic))
            proc = subprocess.run(
                [sys.executable, str(self.cfg.runtime_dir / "src/provisioner.py"),
                 "--template", str(t / "template.json"),
                 "--registry", str(src.dir / "src/models_registry.json"),
                 "--workflows-src", str(src.dir / "workflows"),
                 "--workflows-dst", str(t / "wf"),
                 "--models-root", str(t / "models"),
                 "--manifest", str(t / "manifest.tsv")],
                env=env, capture_output=True, text=True, timeout=120)
            if proc.returncode != 0:
                return Resolved([], {}, [], "", prec,
                                error="This tile could not be resolved from its template.")
            # A registry key may hold a folder ("text_encoder/config.json").
            keys = {f"{e.get('subdir')}/{k}": k for k, e in src.registry.items()}
            files = []
            for line in (t / "manifest.tsv").read_text().splitlines():
                parts = line.split("\t")
                if len(parts) < 2:
                    continue
                rel = str(Path(parts[1]).relative_to(t / "models"))
                name = keys.get(rel, Path(rel).name)
                entry = src.registry.get(name, {})
                files.append(ResolvedFile(name, rel, parts[0],
                                          float(parts[2]) if len(parts) > 2 else None,
                                          bool(entry.get("gated"))))
            # A swap-group model the tile's workflows never load (a note or link
            # only names it) is left out, though the provisioner found the name.
            if tile.workflows is not None:
                every = {f for g in src.template.get("swap_groups") or [] if tile.flag in (g.get("flags") or [])
                         for prof in g["profiles"].values() for f in prof.values()}
                kept = {f for g in groups for prof in g["profiles"].values() for f in prof.values()}
                files = [f for f in files if f.name not in every - kept]
            workflows, types = {}, set()
            wf_root = t / "wf"
            for p in sorted(wf_root.rglob("*.json")) if wf_root.is_dir() else []:
                data = p.read_bytes()
                workflows[str(p.relative_to(wf_root))] = data
                try:
                    types |= node_types(json.loads(data))
                except ValueError:
                    pass
        h = hashlib.sha256()
        for f in sorted(files, key=lambda f: f.rel):
            h.update(f"{f.rel}\t{f.url}\n".encode())
        for rel in sorted(workflows):
            h.update(f"{rel}\t{hashlib.sha256(workflows[rel]).hexdigest()}\n".encode())
        err = None
        clashing = sorted(f.name for f in files if f.name in self.clashes)
        if clashing:
            err = "Two templates publish different files under the same name, so this tile is held back."
        return Resolved(files, workflows, sorted(types), h.hexdigest()[:16], prec, err)


def main(argv: list[str]) -> int:
    cfg = config_mod.load()
    cat = Catalogue(cfg)
    if "--node-types" in argv:
        print(json.dumps({t.id: cat.resolve(t.id).node_types for t in cat.tiles}, indent=1))
        return 0
    out = {}
    for t in cat.tiles:
        r = cat.resolve(t.id)
        out[t.id] = {"error": r.error, "files": [f.rel for f in r.files],
                     "workflows": sorted(r.workflows)}
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
