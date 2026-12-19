# HearmemanAI All-in-One, ComfyUI on RunPod

Created by HearmemanAI. A question or something broken? Ask in help-and-support on
[my Discord](https://discord.gg/ZVWVhT43GW). That is the only place I do support, and where new
releases are announced. Workflows and guides are on [hearmemanai.com](https://hearmemanai.com).

One pod, the popular workflows from my MiniMax, Qwen Image, Wan 2.2 and LTX templates, and no
environment variables. You open a web app, pick the models you want, and it downloads them.

## What you get

- **ComfyUI** on port 8188.
- **The All-in-One app** on port 3000. This is the page you open first.
- **JupyterLab** on port 8888, with no password. Keep the pod's URLs to yourself.

## Models

Each tile in the app installs one model set with its workflows. You can install, remove and update
tiles at any time.

- **MiniMax H3:** text to video, image to video, reference to video, RefMods, H3 Image and
  P-H3 Image. The upscaling versions of the video workflows come with them.
- **Image models:** Qwen Image 2512, Qwen Image Edit, Qwen Image 2.1, Z-Image Turbo, Krea 2,
  Boogu, MOSS Image, Ideogram 4.6 and Flux Klein 3.
- **Wan 2.2:** text to video, image to video, text to image and SCAIL-2 motion transfer.
- **LTX 2.5:** text and image to video.

Some Hugging Face models are gated. Accept the license on the model's page and enter a Hugging
Face token in Settings. The tile tells you when a token is missing.

### InfluencerMaxxing 101 kit

The app has a separate section for the models used in the InfluencerMaxxing 101 kit. It installs
the models and node packs the kit's workflows need. The kit itself is on
[hearmemanai.com](https://hearmemanai.com/influencer-maxxing/?utm_source=runpod&utm_medium=aio-template&utm_campaign=im101).

## Using the app

1. Deploy the template and open port 3000 from the pod's Connect tab.
2. Open **Models**, expand a tile and press Install. The tile shows its size, a progress bar and,
   once the files are on disk, a ready state. ComfyUI can be used while other tiles download.
3. Open the workflows from ComfyUI's workflow browser on port 8188.

New workflows I add to my MiniMax, Qwen Image, Wan and LTX templates show up in the app too. Press
**Check for updates** on the Models page to fetch them without restarting the pod.

Each section shows whether your GPU is a good fit. A check mark means it is fully supported. "Below
recommended" means the model still runs, but ComfyUI moves part of it to system RAM, which is
slower.

The other pages:

- **LoRAs:** add a LoRA from a CivitAI ID or link, a Hugging Face link or a direct URL. CivitAI
  links show the preview, base model and trigger words. You can delete the LoRAs you added here.
- **Outputs:** browse what ComfyUI generated and download a selection as a zip.
- **Status:** GPU, disk, ComfyUI state, and a restart button.
- **Settings:** your Hugging Face, CivitAI and OpenRouter keys.

Precision is set per model family with the gear next to a section's title. The defaults are int8 for
MiniMax and fp8 for Qwen Image and Boogu. Changing it downloads the other version of the weights.

Removing a tile deletes only the files the app downloaded for it, and keeps any file another
installed tile still needs. Files you put there yourself are never touched.

Installing a node pack, or setting an OpenRouter key, asks you to restart ComfyUI. The app will not
restart it while a job is running.

## Tokens

Hugging Face, CivitAI and OpenRouter keys are entered in the app. They are kept in the app's memory
only: nothing is written to disk, and you enter them again after the pod restarts.

## Storage

A network volume is optional.

- **With one**, models and the app's records live on the volume and survive a pod stop. Several pods
  can share a volume. The app warns you before deleting something another pod uses.
- **Without one**, everything is on the container disk and is gone when the pod is terminated. The
  app shows a banner.

The template sets the container disk to 250 GB. The largest tiles are about 90 GB.

New files are written to the pod's local disk first and then copied to the volume. A tile shows
"Saving to volume" until that finishes. Keep the pod running until it does.

Built for CUDA 13.0 and above.
