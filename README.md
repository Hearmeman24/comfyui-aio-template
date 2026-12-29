<p align="center">
  <a href="https://get.runpod.io/comfyui-all-in-one"><img src=".github/assets/hero.png" alt="HearmemanAI All-in-One: one ComfyUI deployment on Runpod with every model" width="100%"></a>
</p>

<h1 align="center">ComfyUI on Runpod: the All-in-One template</h1>

<p align="center">
  <b>One ComfyUI deployment. All models.</b><br>
  MiniMax H3, MAGI-2, Wan 2.2, LTX 2.5, Qwen Image, Krea 2, Z-Image, MOSS, Ideogram, Ming Image and Flux Klein on one Runpod pod.<br>
  Pick models in a web app and they download with their workflows. No terminal, no environment variables.
</p>

<p align="center">
  <a href="https://get.runpod.io/comfyui-all-in-one"><img src=".github/assets/deploy-on-runpod.png" alt="Deploy on Runpod" height="48"></a>
</p>

<p align="center">
  <a href="https://hearmemanai.com/runpod-templates/"><img src="https://img.shields.io/badge/website-hearmemanai.com-BFA3FA?style=flat-square" alt="Website"></a>
  <a href="https://discord.gg/ZVWVhT43GW"><img src="https://img.shields.io/badge/Discord-join-5865F2?style=flat-square&logo=discord&logoColor=white" alt="Discord"></a>
  <a href="https://hub.docker.com/r/hearmeman/comfyui-aio-template"><img src="https://img.shields.io/docker/pulls/hearmeman/comfyui-aio-template?style=flat-square&logo=docker&logoColor=white" alt="Docker pulls"></a>
  <img src="https://img.shields.io/badge/CUDA-13.0%2B-76B900?style=flat-square&logo=nvidia&logoColor=white" alt="CUDA 13.0+">
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#models">Models</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#recommended-gpus">GPUs</a> ·
  <a href="#storage">Storage</a> ·
  <a href="#faq">FAQ</a>
</p>

---

Most ComfyUI templates on Runpod give you one model family and a page of environment variables. This one gives
you all of mine. You deploy once, open the All-in-One app, and press **Install** on the models you want. The app
downloads the weights, the node packs and my tested workflows, and ComfyUI is ready to use while the rest
downloads.

Built and maintained by [HearmemanAI](https://hearmemanai.com). New workflows I add to my other Runpod templates
show up here too.

## Quickstart

1. **[Deploy on Runpod](https://get.runpod.io/comfyui-all-in-one).** Attach a network volume if you want your
   models to survive a pod stop (see [Storage](#storage)).
2. **Open port 3000** from the pod's Connect tab. That is the All-in-One app.
3. **Press Install** on a model. Its card shows the size, a live progress bar and a ready state.
4. **Open ComfyUI** (port 8188, or the button in the app) and load the workflow from ComfyUI's workflow browser.

## Models

Each card in the app installs one model set with its workflows. Install, remove and update them at any time.

| Family | What you get |
| --- | --- |
| **MiniMax H3** | Text and image to video, reference to video with RefMods, H3 Image, P-H3 Image, plus upscaling versions of the video workflows |
| **Image models** | Qwen Image 2512, Qwen Image Edit, Qwen Image 2.1, Z-Image Turbo, Krea 2, Boogu, MOSS Image, Ideogram 4.6, Ming Image 0.2, Flux Klein 3 |
| **Wan 2.2** | Text to video, image to video, text to image, SCAIL-2 motion transfer |
| **LTX 2.5** | Text and image to video |
| **MAGI-2 (alpha)** | Very experimental. Text and image to video with sound, 480p, with [my fast node pack](https://github.com/Hearmeman24/Magi2-ComfyUI-HmAI). About 305 GB of files. Non-commercial license |
| **InfluencerMaxxing 101** | The models and node packs the [InfluencerMaxxing 101 kit](https://hearmemanai.com/influencer-maxxing/?utm_source=github&utm_medium=aio-readme&utm_campaign=im101)'s workflows need. Kit owners load their workflows straight into the pod |

Some Hugging Face models are gated. Accept the license on the model's page and add a Hugging Face token in the
app. The card tells you when a token is missing.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src=".github/assets/screenshots/models-page.png" alt="ComfyUI model manager on Runpod: MiniMax H3 model cards and the system panel"><br><sub><b>Models:</b> install any model with one click</sub></td>
    <td width="50%"><img src=".github/assets/screenshots/download-progress.png" alt="Model download progress in the All-in-One app"><br><sub><b>Downloads:</b> live progress for every file</sub></td>
  </tr>
  <tr>
    <td><img src=".github/assets/screenshots/gpu-fit.png" alt="GPU fit check showing whether the Runpod GPU can run a model"><br><sub><b>GPU fit:</b> know before you download</sub></td>
    <td><img src=".github/assets/screenshots/model-details.png" alt="Model details with workflows and files"><br><sub><b>Details:</b> every workflow and file a model installs</sub></td>
  </tr>
  <tr>
    <td><img src=".github/assets/screenshots/lora-manager.png" alt="LoRA manager downloading from CivitAI and Hugging Face"><br><sub><b>LoRAs:</b> add from CivitAI, Hugging Face or any URL</sub></td>
    <td><img src=".github/assets/screenshots/outputs-gallery.png" alt="ComfyUI outputs gallery with zip download"><br><sub><b>Outputs:</b> browse and download your generations</sub></td>
  </tr>
</table>

## Features

- **One-click model installs** with live progress. ComfyUI keeps working while other models download.
- **Tested workflows** come with every model and appear in ComfyUI's workflow browser.
- **Check for updates** fetches new workflows without restarting the pod.
- **GPU fit check.** The GPU icon on each card is green when your GPU is recommended for that model, and amber
  when it will still run but slower, with part of the model in system RAM. It never blocks an install.
- **Precision per family.** The gear next to a section's title switches between precisions. Defaults are int8
  for MiniMax and fp8 for Qwen Image and Boogu.
- **LoRA manager.** Add a LoRA from a CivitAI ID or link, a Hugging Face link or a direct URL. CivitAI links
  show the preview, base model and trigger words.
- **Outputs gallery.** Browse what ComfyUI generated and download a selection as a zip.
- **Status and restart.** GPU, disk, ComfyUI state, the boot log, and a safe restart that waits for running
  jobs.
- **Clean removal.** Removing a model deletes only the files the app downloaded for it, and keeps anything
  another installed model still needs. Files you added yourself are never touched.

## Recommended GPUs

| Family | Recommended | Smallest recommended VRAM |
| --- | --- | --- |
| MiniMax H3, InfluencerMaxxing 101 | RTX PRO 6000, H200, H100 | 80 GB |
| Wan 2.2 | H100, RTX PRO 6000, H200 | 80 GB |
| Image models, LTX 2.5 | RTX 5090, RTX PRO 6000, H100, H200 | 32 GB |
| MAGI-2 | RTX PRO 6000, on a pod with about 256 GB of system RAM | 96 GB (smaller cards are not tested) |

The RTX PRO 6000 runs everything here. The image is built for CUDA 13.0 and above.

## Storage

A network volume is optional.

- **With one**, models and the app's records live on the volume and survive a pod stop. Several pods can share
  a volume, and the app warns you before deleting something another pod uses.
- **Without one**, everything is on the container disk and is gone when the pod is terminated. The app shows a
  banner.

The template sets a 250 GB container disk and a 350 GB volume. MAGI-2 needs about 305 GB, so it nearly fills that
volume: use a larger one if you want other models next to it. The other model sets are 90 GB or less.

New files are written to the pod's local disk first, so ComfyUI can use them right away, and then copied to the
volume. A card shows "Saving to volume" until that finishes. Keep the pod running until it does.

## Ports

| Port | Service |
| --- | --- |
| 3000 | The All-in-One app. Open this first |
| 8188 | ComfyUI |
| 8888 | JupyterLab, with no password. Keep the pod's URLs to yourself |

## FAQ

<details>
<summary><b>Where do I put my Hugging Face, CivitAI or OpenRouter key?</b></summary>

In the app's system panel. Keys are kept in the app's memory only: nothing is written to disk, and you enter
them again after the pod restarts.
</details>

<details>
<summary><b>Do I need to set environment variables?</b></summary>

No. Everything is chosen in the app.
</details>

<details>
<summary><b>Why does the app ask me to restart ComfyUI?</b></summary>

Installing a node pack or setting an OpenRouter key needs a ComfyUI restart. The app will not restart it while a
job is running.
</details>

<details>
<summary><b>How do I get the newest MAGI-2 node pack?</b></summary>

Every pod start fetches it. On a running pod, open Status, click Check next to Updates, then open the MAGI-2 tile
and click Update. Restart ComfyUI when the app asks.
</details>

<details>
<summary><b>How do I get new workflows?</b></summary>

Press **Check for updates** in the app. New workflows I add to my MiniMax, Qwen Image, Wan and LTX templates are
fetched without restarting the pod.
</details>

<details>
<summary><b>Something is broken. Where do I get help?</b></summary>

Ask in help-and-support on [my Discord](https://discord.gg/ZVWVhT43GW). That is the only place I do support, and
where new releases are announced.
</details>

---

<p align="center">
  If this template saves you time, a ⭐ helps other people find it.<br>
  More workflows, LoRAs and guides on <a href="https://hearmemanai.com">hearmemanai.com</a>.
</p>
