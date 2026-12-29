#!/usr/bin/env bash
# CI: fetch what the app tests run against, the same things a pod reads:
# comfyui-runtime at pins.json runtime_ref, and the four source template repos
# at the branches gut.json names. Prints export lines for $BASH_ENV.
set -euo pipefail
dest="${1:-/tmp/aio-test-sources}"
mkdir -p "$dest"
ref=$(python3 -c 'import json;print(json.load(open("pins.json"))["runtime_ref"])')
git clone -q --depth 1 --branch "$ref" https://github.com/Hearmeman24/comfyui-runtime.git "$dest/runtime"
python3 - "$dest" <<'PY'
import json, os, subprocess, sys
dest = sys.argv[1]
dirs = {}
for sid, s in json.load(open("gut.json"))["sources"].items():
    if s["repo"].endswith("/comfyui-aio-template"):  # this repo: test the checkout, not master
        dirs[sid] = os.getcwd()
        continue
    path = f"{dest}/{sid}"
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", s["branch"],
                    f"https://github.com/{s['repo']}.git", path], check=True)
    dirs[sid] = path
print(f"export RUNTIME_DIR={dest}/runtime")
print(f"export AIO_SOURCE_DIRS='{json.dumps(dirs)}'")
PY
