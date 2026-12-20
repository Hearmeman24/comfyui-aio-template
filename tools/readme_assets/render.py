"""Render the README's images into .github/assets/.

Run from the repo root:  python3 tools/readme_assets/render.py
Needs Playwright with Chromium (pip install playwright && playwright install chromium).

- deploy-on-runpod.png: the "Deploy on Runpod" button, the same pill as on hearmemanai.com
  (Runpod Purple #5D29F0, Runpod's mark, Sora). README shows it at 48px tall.
- hero.png (2560x1280) and social-preview.png (1280x640): the banner at the top of the README, and the
  same picture at GitHub's social-preview size (Settings > General > Social preview).

Screenshots come from internal_docs/marketing-v12/ (not committed); the copies the README uses are in
.github/assets/screenshots/.
"""

import base64
import pathlib

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / ".github" / "assets"

RUNPOD_PATH = (
    "M164.54 160.76C174.716 154.899 180.985 144.067 180.985 132.344L180.985 67.656C180.985 55.9334 174.716 45.1013 164.54 39.24L108.387 6.89597C98.2105 1.03467 85.6731 1.03468 75.497 6.89598L19.3432 39.24C9.16714 45.1013 2.89844 55.9334 2.89844 67.656L2.89844 132.344C2.89844 144.067 9.16716 154.899 19.3432 160.76L75.497 193.104C85.6731 198.965 98.2105 198.965 108.387 193.104L164.54 160.76ZM164.54 132.344C164.54 138.205 161.406 143.621 156.318 146.552L126.928 163.48C124.338 164.972 123.043 165.718 121.98 165.607C121.053 165.51 120.211 165.025 119.663 164.272C119.035 163.41 119.035 161.918 119.035 158.934L119.035 125.078C119.035 119.217 122.169 113.801 127.257 110.87L142.993 101.806C145.154 100.562 146.234 99.9392 147.02 99.0683C147.714 98.2978 148.239 97.39 148.558 96.404C148.92 95.2895 148.918 94.0449 148.913 91.5556L148.912 90.8078C148.905 87.0844 148.902 85.2227 148.116 84.1465C147.431 83.2077 146.379 82.6029 145.221 82.4821C143.893 82.3436 142.277 83.2745 139.045 85.1362L119.035 96.662C108.859 102.523 102.59 113.355 102.59 125.078V174.704C102.59 176.434 101.665 178.031 100.164 178.896C95.0761 181.827 88.8074 181.827 83.7194 178.896L27.5656 146.552C22.4776 143.621 19.3432 138.205 19.3432 132.344L19.3432 99.0007C19.3432 96.0167 19.3432 94.5248 19.9713 93.6622C20.5192 92.9099 21.3613 92.4249 22.2883 92.3277C23.3511 92.2162 24.6462 92.9621 27.2366 94.454L56.018 111.031C61.1059 113.961 64.2403 119.378 64.2403 125.239L64.2403 142.503C64.2403 144.992 64.2403 146.237 64.6037 147.35C64.9253 148.336 65.4512 149.243 66.1472 150.012C66.9339 150.881 68.0155 151.502 70.1786 152.743L70.8283 153.115C74.0638 154.971 75.6816 155.9 77.0087 155.759C78.1663 155.636 79.2175 155.029 79.9012 154.089C80.6851 153.012 80.6851 151.15 80.6851 147.426L80.6851 125.239C80.6851 113.516 74.4164 102.684 64.2403 96.8227L22.2149 72.6181C20.4379 71.5947 19.3432 69.7031 19.3432 67.656C19.3432 61.7947 22.4775 56.3786 27.5656 53.448L83.7194 21.104C88.8074 18.1733 95.0761 18.1733 100.164 21.104L129.234 37.8481C131.825 39.3402 133.12 40.0862 133.555 41.0601C133.934 41.9096 133.934 42.8798 133.555 43.7293C133.12 44.7032 131.825 45.4492 129.234 46.9413L99.7095 63.9473C94.6215 66.8779 88.3528 66.8779 83.2647 63.9473L66.7226 54.4192C65.076 53.4708 64.2527 52.9965 63.3765 52.8061C62.6011 52.6376 61.7992 52.6309 61.0211 52.7864C60.1419 52.962 59.3107 53.4224 57.6483 54.343L55.5974 55.4789C52.2726 57.3202 50.6103 58.2409 50.0478 59.4623C49.5574 60.5273 49.5471 61.7507 50.0195 62.8238C50.5613 64.0545 52.2079 65.0029 55.5011 66.8997L75.0424 78.1553C85.2184 84.0166 97.7558 84.0166 107.932 78.1553L150.827 53.448C152.526 52.4695 154.619 52.4695 156.318 53.448C161.406 56.3786 164.54 61.7947 164.54 67.656V132.344Z"
)


def data_uri(path: pathlib.Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


FONT = data_uri(HERE / "sora.woff2", "font/woff2")
LOGO = data_uri(HERE / "logo.png", "image/png")
SHOT = data_uri(OUT / "screenshots" / "image-models.png", "image/png")

BASE_CSS = f"""
@font-face {{ font-family: Sora; src: url({FONT}) format('woff2'); font-weight: 100 800; }}
* {{ margin: 0; box-sizing: border-box; }}
body {{ font-family: Sora, sans-serif; -webkit-font-smoothing: antialiased; }}
.runpod {{ display: inline-flex; align-items: center; gap: 12px; height: 48px; padding: 0 26px 0 22px;
  border-radius: 999px; background: #5D29F0; color: #fff; font-size: 17px; font-weight: 500;
  letter-spacing: -0.01em; white-space: nowrap; }}
.runpod svg {{ width: 22px; height: 22px; fill: currentColor; }}
"""

BUTTON = f'<span class="runpod"><svg viewBox="2 1 180 198"><path fill-rule="evenodd" d="{RUNPOD_PATH}"/></svg>Deploy on Runpod</span>'

BUTTON_HTML = f"""<!doctype html><html><head><style>{BASE_CSS}
body {{ background: transparent; display: inline-block; }}</style></head><body>{BUTTON}</body></html>"""

HERO_HTML = f"""<!doctype html><html><head><style>{BASE_CSS}
body {{ width: 1280px; height: 640px; overflow: hidden; color: #F4F4F5;
  background: radial-gradient(900px 520px at 85% 15%, #2a1458 0%, transparent 60%),
              radial-gradient(700px 500px at 0% 100%, #3a0f2e 0%, transparent 60%), #0B0B0D; }}
.copy {{ position: absolute; left: 72px; top: 0; bottom: 0; width: 640px; display: flex;
  flex-direction: column; justify-content: center; gap: 22px; }}
.brand {{ display: flex; align-items: center; gap: 12px; font-size: 20px; font-weight: 600; color: #D4D4D8; }}
.brand img {{ width: 40px; height: 40px; }}
.brand b {{ background: linear-gradient(90deg, #C040E0, #F0287A, #F5822A); -webkit-background-clip: text;
  color: transparent; font-weight: 700; }}
h1 {{ font-size: 44px; white-space: nowrap; line-height: 1.04; font-weight: 700; letter-spacing: -0.035em; }}
p {{ font-size: 19px; line-height: 1.45; color: #A1A1AA; }}
.models {{ font-size: 15px; color: #BFA3FA; font-weight: 500; letter-spacing: 0.01em; }}
.shot {{ position: absolute; left: 750px; top: 70px; width: 760px; border-radius: 16px; overflow: hidden;
  border: 1px solid #2B2C31; box-shadow: 0 30px 80px rgba(0,0,0,.6), 0 0 0 8px rgba(255,255,255,.03); }}
.shot img {{ display: block; width: 100%; }}
</style></head><body>
<div class="copy">
  <div class="brand"><img src="{LOGO}"><span>Hearmeman<b>AI</b> · All-in-One</span></div>
  <h1>One ComfyUI deployment.<br>All models.</h1>
  <p>Deploy ComfyUI on Runpod, pick your models in a web app<br>and start generating. No terminal, no env vars.</p>
  <div class="models">MiniMax H3 · Wan 2.2 · LTX 2.5 · Qwen Image · Krea 2 · MOSS</div>
  <div>{BUTTON}</div>
</div>
<div class="shot"><img src="{SHOT}"></div>
</body></html>"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        page = browser.new_page(device_scale_factor=2)
        page.set_content(BUTTON_HTML)
        page.wait_for_timeout(200)
        page.locator(".runpod").screenshot(path=str(OUT / "deploy-on-runpod.png"), omit_background=True)
        page.close()

        for name, scale in (("hero.png", 2), ("social-preview.png", 1)):
            page = browser.new_page(viewport={"width": 1280, "height": 640}, device_scale_factor=scale)
            page.set_content(HERO_HTML)
            page.wait_for_timeout(300)
            page.screenshot(path=str(OUT / name))
            page.close()

        browser.close()
    for f in sorted(OUT.glob("*.png")):
        print(f.relative_to(ROOT), f.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
