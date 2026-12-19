"""Where everything lives. Read once from the environment the runtime sets."""
import json
import os
import socket
from dataclasses import dataclass, field
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    root: Path                 # /workspace with a volume, else /
    runtime_dir: Path
    comfy_dir: Path
    container_dir: Path        # this container's own disk (lost with the pod)
    local_stage: Path          # hf_download_manager's LOCAL_STAGE
    pod_id: str
    gut_paths: list            # first readable, known-schema gut.json wins
    source_dirs: dict          # source id -> template repo checkout
    web_dir: Path
    comfy_url: str = "http://127.0.0.1:8188"
    extra: dict = field(default_factory=dict)

    @property
    def volume_present(self) -> bool:
        return self.root != Path("/")

    @property
    def persist(self) -> Path:
        return self.root / "ComfyUI"

    @property
    def models(self) -> Path:
        return self.persist / "models"

    @property
    def loras(self) -> Path:
        return self.models / "loras"

    @property
    def workflows(self) -> Path:
        return self.persist / "user/default/workflows"

    @property
    def outputs(self) -> Path:
        return self.persist / "output"

    @property
    def volume_custom_nodes(self) -> Path:
        return self.persist / "custom_nodes"

    @property
    def state_dir(self) -> Path:
        return self.root / ".hearmeman/aio"

    @property
    def stage_local(self) -> bool:
        """NVMe staging only pays when the destination is another filesystem
        (runtime start.sh exports HF_STAGE_LOCAL=0 without a volume)."""
        return self.volume_present


def load(env=os.environ) -> Config:
    if env.get("AIO_ROOT") or env.get("NETWORK_VOLUME"):
        root = Path(env.get("AIO_ROOT") or env["NETWORK_VOLUME"])
    else:
        root = Path("/workspace") if Path("/workspace").is_dir() else Path("/")
    gut_paths = []
    if env.get("TEMPLATE_DIR"):
        gut_paths.append(Path(env["TEMPLATE_DIR"]) / "gut.json")
    gut_paths.append(REPO_DIR / "gut.json")
    sources_root = Path(env.get("AIO_SOURCES") or "/opt/aio/sources")
    gut = _read_json(gut_paths[-1]) or {}
    # source id -> <sources>/<repo name>; AIO_SOURCE_DIRS (JSON) overrides any.
    source_dirs = {sid: sources_root / s["repo"].split("/")[-1]
                   for sid, s in (gut.get("sources") or {}).items()}
    if env.get("AIO_SOURCE_DIRS"):
        source_dirs.update({k: Path(v) for k, v in json.loads(env["AIO_SOURCE_DIRS"]).items()})
    return Config(
        root=root,
        runtime_dir=Path(env.get("RUNTIME_DIR") or "/comfyui-runtime"),
        comfy_dir=Path(env.get("COMFYUI_DIR") or "/ComfyUI"),
        container_dir=Path(env.get("AIO_CONTAINER_DIR") or "/tmp/aio"),
        local_stage=Path(env.get("HF_LOCAL_STAGE") or "/hf_stage"),
        pod_id=env.get("RUNPOD_POD_ID") or socket.gethostname(),
        gut_paths=gut_paths,
        source_dirs=source_dirs,
        web_dir=Path(env.get("AIO_WEB_DIR") or REPO_DIR / "web/out"),
    )


def _read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None
