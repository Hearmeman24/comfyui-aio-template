# syntax=docker/dockerfile:1
# ============================================================================
# HearmemanAI All-in-One template image, built FROM the shared base
# (hearmeman/comfyui-base, comfyui-runtime/base/Dockerfile).
#
# The base owns python 3.12 + /opt/venv, the pinned torch trio and
# /torch-constraint.txt (ENV PIP_CONSTRAINT), ComfyUI, ComfyUI-Manager, both
# SageAttention wheels, hf_xet and ENV ORT_INDEX_ARGS. BASE_IMAGE is passed by
# CI from pins.json "base_image"; the default below mirrors that pin.
#
# This layer adds: the light node packs the v1 tiles need (see below), the
# onnxruntime-gpu reassert, the All-in-One app (aio/ + gut.json + the static
# web export) under /opt/aio, a snapshot of the four source template repos
# (the catalogue's offline fallback), and the entrypoint.
#
# Heavy packs (Impact-Pack, essentials, MAGI-2, the InfluencerMaxxing 101 packs) are NOT
# baked: the app installs them on demand onto the volume. HF_TOKEN is never
# baked; the user types it into the app.
# ============================================================================
ARG BASE_IMAGE=hearmeman/comfyui-base:cu130-comfy0.48.0-96489a73-torch2.11.0

# ---- web: static Next.js export ------------------------------------------
FROM node:22.23.2-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ---- final image ---------------------------------------------------------
FROM ${BASE_IMAGE}

# Light node packs, one ADD per unpinned pack. Without it docker_layer_caching
# serves the first build's cached clone forever. Pinned packs (a full sha) need
# none: the sha is the cache key. Pins are copied from the source templates:
# RES4LYF and Nvidia_VFX_Nodes (minimax template.json), MiniMaxH3Mod (minimax
# template.json). Which tile needs which pack:
#   KJNodes            Get/SetNode, ImageResizeKJv2, PathchSageAttentionKJ, ... (minimax, qwen, wan)
#   rgthree            Power Lora Loader, Display Any, Image Comparer (minimax, qwen, wan, ideogram, moss)
#   VideoHelperSuite   VHS_VideoCombine/LoadVideo/VideoInfo (minimax, wan SCAIL-2, ltx25)
#   RES4LYF            ClownsharKSampler_Beta (qwen 2512, wan t2i)
#   MiniMaxRefPack     MiniMaxH3ReferencePack, MiniMaxH3ImageReferencePack (R2V, H3 Image)
#   MiniMaxH3Mod       MiniMaxH3RefMod* (RefMods)
#   QwenImageRefPack   QwenImageReferencePack (Qwen Image 2.1, Ideogram 4.6, Ming Image), MatchReferenceShapes (Ming Image)
#   Comfyroll          CR Image Grid Panel, CR Prompt List (Qwen Image Edit)
#   JPS-Nodes          Text Prompt (JPS) (Qwen Image 2512, Z-Image)
#   ComfyLiterals      Float (Qwen Image 2512, Z-Image)
#   UltimateSDUpscale  UltimateSDUpscale (Qwen Image 2512, Z-Image)
#   cg-use-everywhere  Anything Everywhere, Prompts Everywhere (Wan 2.2 text to image)
#   Nvidia_VFX_Nodes   RTXVideoSuperResolution, RTXVideoFrameGeneration (MiniMax upscaling)
#   Spectrum-MiniMax-H3, VAE-Utils: inherited from the minimax and qwen images, no v1
#   workflow imports them.
# ComfyUI-OpenRouter-Simple is installed by the runtime (runtime_nodes.json).
ADD https://api.github.com/repos/kijai/ComfyUI-KJNodes/git/refs/heads/main /pack-refs/ComfyUI-KJNodes.json
ADD https://api.github.com/repos/rgthree/rgthree-comfy/git/refs/heads/main /pack-refs/rgthree-comfy.json
ADD https://api.github.com/repos/Kosinkadink/ComfyUI-VideoHelperSuite/git/refs/heads/main /pack-refs/ComfyUI-VideoHelperSuite.json
ADD https://api.github.com/repos/Hearmeman24/ComfyUI-MiniMaxRefPack/git/refs/heads/main /pack-refs/ComfyUI-MiniMaxRefPack.json
ADD https://api.github.com/repos/xmarre/ComfyUI-Spectrum-MiniMax-H3/git/refs/heads/main /pack-refs/ComfyUI-Spectrum-MiniMax-H3.json
ADD https://api.github.com/repos/Hearmeman24/ComfyUI-QwenImageRefPack/git/refs/heads/main /pack-refs/ComfyUI-QwenImageRefPack.json
ADD https://api.github.com/repos/spacepxl/ComfyUI-VAE-Utils/git/refs/heads/main /pack-refs/ComfyUI-VAE-Utils.json
ADD https://api.github.com/repos/Suzie1/ComfyUI_Comfyroll_CustomNodes/git/refs/heads/main /pack-refs/ComfyUI_Comfyroll_CustomNodes.json
ADD https://api.github.com/repos/JPS-GER/ComfyUI_JPS-Nodes/git/refs/heads/main /pack-refs/ComfyUI_JPS-Nodes.json
ADD https://api.github.com/repos/M1kep/ComfyLiterals/git/refs/heads/master /pack-refs/ComfyLiterals.json
ADD https://api.github.com/repos/ssitu/ComfyUI_UltimateSDUpscale/git/refs/heads/main /pack-refs/ComfyUI_UltimateSDUpscale.json
ADD https://api.github.com/repos/chrisgoringe/cg-use-everywhere/git/refs/heads/main /pack-refs/cg-use-everywhere.json

# PIP_CONSTRAINT (base-owned) applies to every requirements install below.
# "url|sha" entries are checked out at that sha. nvidia-vfx is the VFX pack's
# own requirement, named here so the build fails loudly if it ever stops
# resolving.
RUN set -e; \
    cd /ComfyUI/custom_nodes; \
    for entry in \
        https://github.com/kijai/ComfyUI-KJNodes.git \
        https://github.com/rgthree/rgthree-comfy.git \
        https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git \
        "https://github.com/ClownsharkBatwing/RES4LYF.git|56e44755d866c87ff9cb4b6608c8e42155db6ecc" \
        https://github.com/Hearmeman24/ComfyUI-MiniMaxRefPack.git \
        "https://github.com/Luisacaotica/ComfyUI-MiniMaxH3Mod.git|22ca77e247375dd47fc7340286b5f391887d3410" \
        https://github.com/xmarre/ComfyUI-Spectrum-MiniMax-H3.git \
        https://github.com/Hearmeman24/ComfyUI-QwenImageRefPack.git \
        https://github.com/spacepxl/ComfyUI-VAE-Utils.git \
        https://github.com/Suzie1/ComfyUI_Comfyroll_CustomNodes.git \
        https://github.com/JPS-GER/ComfyUI_JPS-Nodes.git \
        https://github.com/M1kep/ComfyLiterals.git \
        https://github.com/ssitu/ComfyUI_UltimateSDUpscale.git \
        https://github.com/chrisgoringe/cg-use-everywhere.git \
        "https://github.com/Comfy-Org/ComfyUI_Nvidia_VFX_Nodes.git|38d790ded00650681fa3645362efe28c8560cf40"; \
    do \
        url="${entry%%|*}"; sha=""; \
        case "$entry" in *"|"*) sha="${entry#*|}";; esac; \
        dir=$(basename "$url" .git); \
        git clone --recursive "$url" "$dir"; \
        if [ -n "$sha" ]; then git -C "$dir" checkout --quiet "$sha"; git -C "$dir" submodule update --init --recursive; fi; \
        if [ -f "$dir/requirements.txt" ]; then pip install -r "$dir/requirements.txt"; fi; \
        if [ -f "$dir/install.py" ]; then python "$dir/install.py"; fi; \
    done; \
    pip install nvidia-vfx

# Force GPU onnxruntime. A node requirements file can pull in plain
# `onnxruntime` (CPU), which shadows the GPU install. This reassert therefore
# comes AFTER the clone loop, and no later RUN may pip install anything
# (comfyui-runtime base Dockerfile, onnxruntime ordering trap). ORT_INDEX_ARGS
# is base-owned data: empty on cu130 where PyPI's onnxruntime-gpu links CUDA 13.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip uninstall -y onnxruntime onnxruntime-gpu 2>/dev/null || true; \
    pip install onnxruntime-gpu $ORT_INDEX_ARGS

# Build-time gate: the shipped image must expose the CUDA provider. CI greps
# this Dockerfile for the assertion and for the no-pip-install-after-it rule.
RUN python3 -c "import onnxruntime; p = onnxruntime.get_available_providers(); assert 'CUDAExecutionProvider' in p, p; print('onnxruntime providers OK:', p)"

# ComfyUI v0.48.0 ignores the prompt in P-H3 Image: its text encoder's last layer
# reaches the connector un-normalized (Comfy-Org/ComfyUI#18362). This is upstream's
# one-line fix (#18368, first released in v0.49.0) on top of the base's pin.
# Committed, and written to /comfyui-approved-ref, because COMFYUI_VERSION=approved
# resets /ComfyUI to that ref at boot. A base that already has the fix fails this
# step (empty cherry-pick): delete the step then.
RUN set -e; cd /ComfyUI; \
    git fetch --quiet --depth=2 origin 9e5ee761936faf42fea4fe90de5021e26c26caba; \
    GIT_COMMITTER_NAME=HearmemanAI GIT_COMMITTER_EMAIL=noreply@hearmemanai.com \
    GIT_COMMITTER_DATE=2026-12-21T00:00:00Z \
        git cherry-pick 9e5ee761936faf42fea4fe90de5021e26c26caba; \
    grep -q 'hidden_states\[:, -1\] = x' comfy/text_encoders/minimax.py; \
    git rev-parse HEAD > /comfyui-approved-ref

# Offline fallback for the catalogue: a snapshot of the four source template
# repos and this one (MAGI-2). The app refreshes these at start when GitHub answers. One ADD each
# so a rebuild takes the current head (branches from gut.json "sources").
ADD https://api.github.com/repos/Hearmeman24/comfyui-minimax/git/refs/heads/master /pack-refs/src-minimax.json
ADD https://api.github.com/repos/Hearmeman24/comfyui-qwen-template/git/refs/heads/master /pack-refs/src-qwen.json
ADD https://api.github.com/repos/Hearmeman24/comfyui-wan/git/refs/heads/master /pack-refs/src-wan.json
ADD https://api.github.com/repos/Hearmeman24/comfyui-ltx2/git/refs/heads/main /pack-refs/src-ltx2.json
ADD https://api.github.com/repos/Hearmeman24/comfyui-aio-template/git/refs/heads/master /pack-refs/src-aio.json
RUN set -e; mkdir -p /opt/aio/sources; \
    git clone --depth 1 --branch master https://github.com/Hearmeman24/comfyui-minimax.git /opt/aio/sources/comfyui-minimax; \
    git clone --depth 1 --branch master https://github.com/Hearmeman24/comfyui-qwen-template.git /opt/aio/sources/comfyui-qwen-template; \
    git clone --depth 1 --branch master https://github.com/Hearmeman24/comfyui-wan.git /opt/aio/sources/comfyui-wan; \
    git clone --depth 1 --branch main https://github.com/Hearmeman24/comfyui-ltx2.git /opt/aio/sources/comfyui-ltx2; \
    git clone --depth 1 --branch master https://github.com/Hearmeman24/comfyui-aio-template.git /opt/aio/sources/comfyui-aio-template

# The app. aiohttp is already in ComfyUI's environment. Copied last so an app
# change never rebuilds the pack layers above.
COPY aio /opt/aio/aio
COPY gut.json /opt/aio/gut.json
COPY --from=web /web/out /opt/aio/web/out

COPY src/start_script.sh /start_script.sh
RUN chmod +x /start_script.sh

# 3000 the All-in-One app, 8188 ComfyUI, 8888 JupyterLab.
EXPOSE 3000 8188 8888
CMD ["/start_script.sh"]
