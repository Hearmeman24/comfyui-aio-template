#!/usr/bin/env bash
# Sourced by the runtime's start.sh just before ComfyUI launches (CONTRACTS
# section 7). Never `exit` here; use `return`. Runs on every boot, so it is
# idempotent. Env from the runtime: NETWORK_VOLUME, PERSIST_ROOT, COMFYUI_DIR,
# PIP_CONSTRAINT.

aio_pre_launch() {
    local root="${PERSIST_ROOT:-}"
    if [ -z "$root" ]; then
        if test -d /workspace; then root=/workspace/ComfyUI; else root=/ComfyUI; fi
    fi

    # (a) RefMod Studio folder loaders resolve these names under input/.
    mkdir -p "$root/input/refmod_images" "$root/input/refmod_video"

    # (b) On-demand packs recorded in the AIO ledger: their source lives on the
    # volume, their Python deps live in this container's disk, so a restarted pod
    # or a second pod on the volume has to reinstall them before ComfyUI imports
    # the pack. Offline, from the wheel cache the app filled when it installed
    # the pack. A pack that fails or times out is skipped; the app shows it as
    # needing a reinstall.
    # The ledger sits at the volume root (/workspace, or / without a volume),
    # beside ComfyUI/, the same place the app writes it (contract.md).
    local aio_dir="${NETWORK_VOLUME:-${root%/ComfyUI}}/.hearmeman/aio"
    local ledger="$aio_dir/ledger.json"
    local wheels="$aio_dir/wheels"
    local constraint="${PIP_CONSTRAINT:-/torch-constraint.txt}"
    local limit=180 packs name req rc
    # The app reads these markers to know a pack's deps are in this container
    # (aio/packs.py, AIO_CONTAINER_DIR default /tmp/aio).
    local marks="${AIO_CONTAINER_DIR:-/tmp/aio}/packs"
    mkdir -p "$marks"
    if [ -f "$ledger" ]; then
        packs="$(python3 - "$ledger" <<'PY' 2>/dev/null
import json, sys
try:
    for name in (json.load(open(sys.argv[1])).get("packs") or {}):
        print(name)
except Exception:
    pass
PY
)"
        for name in $packs; do
            req="$root/custom_nodes/$name/requirements.txt"
            if [ ! -d "$root/custom_nodes/$name" ]; then
                echo "❌ pack $name: not on the volume, skipped"
                continue
            fi
            # Our own unpinned pack: newest version at every start, no image needed.
            if [ "$name" = Magi2-ComfyUI-HmAI ]; then
                if timeout 60 git -c safe.directory='*' -C "$root/custom_nodes/$name" fetch -q --depth=1 origin HEAD &&
                   git -c safe.directory='*' -C "$root/custom_nodes/$name" reset -q --hard FETCH_HEAD; then
                    echo "✅ pack $name: up to date"
                else
                    echo "⚠️  pack $name: could not update, using the version on the volume"
                fi
            fi
            if [ ! -f "$req" ]; then
                echo "✅ pack $name: no requirements"
                touch "$marks/$name.deps_ok"
                continue
            fi
            rc=0
            timeout "$limit" pip install -q --no-index --find-links "$wheels" \
                --constraint "$constraint" -r "$req" >/tmp/aio_pack_"$name".log 2>&1 || rc=$?
            if [ "$rc" -eq 0 ]; then
                echo "✅ pack $name: dependencies installed"
                touch "$marks/$name.deps_ok"
            elif [ "$rc" -eq 124 ]; then
                echo "❌ pack $name: timed out after ${limit}s, skipped"
            else
                echo "❌ pack $name: install failed (see /tmp/aio_pack_$name.log)"
                tail -n 5 /tmp/aio_pack_"$name".log
            fi
        done
    fi

    # (c) The All-in-One app on port 3000, restarted if it dies. Detached from
    # the boot log tee: own session, output to /tmp/aio.log.
    if pgrep -f "python3 -m aio --port 3000" >/dev/null 2>&1; then
        echo "✅ All-in-One app already running"
    else
        local run='cd /opt/aio && while :; do python3 -m aio --port 3000; sleep 2; done >> /tmp/aio.log 2>&1'
        if command -v setsid >/dev/null 2>&1; then
            setsid nohup bash -c "$run" </dev/null >/dev/null 2>&1 &
        else
            nohup bash -c "$run" </dev/null >/dev/null 2>&1 &
        fi
        echo "✅ All-in-One app starting on port 3000 (log: /tmp/aio.log)"
    fi
}

aio_pre_launch
unset -f aio_pre_launch
