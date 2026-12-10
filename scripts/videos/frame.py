"""Put a recorded clip inside a drawn browser window, so a first-time viewer sees where the app runs.

The window is a still picture (traffic lights and an address bar); ffmpeg lays the clip, scaled a little, into it. A
clip that follows a card can start as that card fading away (`fade_from`), so the screen doesn't jump.
"""

from __future__ import annotations

import html
import subprocess
from pathlib import Path

import cards

APP_ADDRESS = "jobwatch.localhost:8765"
FORM_ADDRESS = "careers.initech.example/jobs/platform-engineer/apply"
WIDTH, HEIGHT, FPS = 1920, 1080, 25
BOX = (80, 78, 1760, 990)  # where the clip goes: x, y, width, height (16:9)
FADE = 0.6


def address_for(scene) -> str:
    return scene.address or (FORM_ADDRESS if scene.side else APP_ADDRESS)


def window_html(address: str) -> str:
    x, y, w, h = BOX
    # on someone else's page the extension's icon sits in the toolbar, so the side panel is no surprise
    tool = "" if address == APP_ADDRESS else (f'<img src="{cards.icon_uri()}" alt="" style="position:absolute;'
                                              'left:1762px;top:23px;width:46px;height:46px;border-radius:12px">')
    return f"""<!doctype html><meta charset="utf-8"><style>
* {{ margin: 0; box-sizing: border-box }}
body {{ width: {WIDTH}px; height: {HEIGHT}px; overflow: hidden; position: relative;
  font-family: -apple-system, sans-serif;
  background: radial-gradient(1500px 900px at 85% -10%, #4b2bb8 0%, transparent 60%), #0e0d1f }}
.win {{ position: absolute; left: {x - 2}px; top: 12px; width: {w + 4}px; height: {y + h + 2 - 12}px;
  border-radius: 20px; background: #e9e6fb; box-shadow: 0 30px 80px rgba(0,0,0,.55) }}
.dot {{ position: absolute; top: 37px; width: 18px; height: 18px; border-radius: 50% }}
.bar {{ position: absolute; left: 230px; top: 22px; width: 1000px; height: 48px; border-radius: 24px; background: #fff;
  color: #2a2150; font-size: 28px; line-height: 48px; padding: 0 28px; white-space: nowrap }}
</style><div class="win"></div>
<i class="dot" style="left:108px;background:#ff5f57"></i><i class="dot" style="left:138px;background:#febc2e"></i>
<i class="dot" style="left:168px;background:#28c840"></i><div class="bar">{html.escape(address)}</div>{tool}"""


def still(playwright, page_html: str, out: Path, wait: float = 0.3) -> Path:
    """A screenshot of `page_html` at the video's size, after `wait` seconds (long enough for its animations)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    browser = playwright.chromium.launch()
    try:
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.set_content(page_html)
        page.wait_for_timeout(wait * 1000)
        page.screenshot(path=str(out))
    finally:
        browser.close()
    return out


def framed(clip: Path, window: Path, out: Path, fade_from: Path | None = None) -> Path:
    """`clip` laid into the `window` picture, written to `out` (no sound); `fade_from` fades away over its start."""
    x, y, w, h = BOX
    out.parent.mkdir(parents=True, exist_ok=True)
    inputs = ["-loop", "1", "-framerate", str(FPS), "-i", str(window), "-i", str(clip)]
    graph = f"[1:v]fps={FPS},scale={w}:{h}:flags=lanczos[c];[0:v][c]overlay={x}:{y}:shortest=1[v]"
    if fade_from:
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", str(FADE), "-i", str(fade_from)]
        fading = f"[2:v]format=rgba,fade=t=out:st=0:d={FADE}:alpha=1[t]"
        graph = f"{graph.removesuffix('[v]')}[f];{fading};[f][t]overlay=eof_action=pass[v]"
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *inputs, "-filter_complex",
                    graph, "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-r",
                    str(FPS), str(out)], check=True)
    return out
