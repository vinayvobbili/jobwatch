"""Layers for a vertical Short: an HTML page's animation stepped into frames (with or without a see-through
background), and the layering of background, recording and overlay into a beat's clip with ffmpeg.

The overlay's frames are PNGs with alpha, the background's a slower sequence (its glow drifts slowly), and the recording
sits between them with rounded corners. Nothing here knows what the Short says.
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

import short_layout as layout


def animate(browser, page_html: str, out_dir: Path, *, seconds: float, fps: int, transparent: bool,
            first: int = 0) -> int:
    """The page's animations paused and set to each frame's time, one PNG per frame (`f00000.png` ...) in `out_dir`;
    returns the frame count. transparent: the page's own background is left out of the pictures. Frame k shows the page
    `(first + k) / fps` seconds after load."""
    from slidecast.render import _PAUSE_ANIMATIONS, _SEEK_ANIMATIONS

    out_dir.mkdir(parents=True, exist_ok=True)
    frames = max(1, math.ceil(seconds * fps - 1e-6))
    page = browser.new_context(viewport={"width": layout.W, "height": layout.H}).new_page()
    try:
        page.set_content(page_html, wait_until="load")
        page.evaluate("() => document.fonts.ready")
        page.evaluate(_PAUSE_ANIMATIONS)
        for k in range(frames):
            page.evaluate(_SEEK_ANIMATIONS, (first + k) * 1000.0 / fps)
            page.screenshot(path=str(out_dir / f"f{k:05d}.png"), omit_background=transparent)
    finally:
        page.context.close()
    return frames


def corner_mask(path: Path, size: tuple[int, int], radius: int) -> Path:
    """A grey picture that is white where the recording shows: the page's rectangle, its bottom corners rounded."""
    from PIL import Image, ImageDraw

    scale = 4  # drawn big and shrunk: smooth edges
    image = Image.new("L", (size[0] * scale, size[1] * scale), 0)
    ImageDraw.Draw(image).rounded_rectangle((0, -radius * scale, size[0] * scale - 1, size[1] * scale - 1),
                                            radius=radius * scale, fill=255)
    image.resize(size, Image.LANCZOS).save(path)
    return path


def split(clip: Path, at: float) -> tuple[Path, Path]:
    """A silent clip cut in two at `at` seconds (to the frame): NAME-a.mp4 and NAME-b.mp4 beside it."""
    parts = clip.with_stem(clip.stem + "-a"), clip.with_stem(clip.stem + "-b")
    for out, window in zip(parts, (["-t", f"{at:.3f}"], ["-ss", f"{at:.3f}"]), strict=True):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), *window, "-c:v", "libx264", "-preset",
                        "medium", "-crf", "15", "-pix_fmt", "yuv420p", "-an", str(out)], check=True, timeout=900)
    return parts


def compose(out: Path, *, seconds: float, fps: int, background: Path, background_fps: int, overlay: Path,
            start: float, recording: Path | None = None, recording_start: float = 0.0,
            mask: Path | None = None) -> Path:
    """One beat as a silent clip: `seconds` of the background and overlay frames from `start` (on the Short's clock),
    and the recording from `recording_start` between them (held on its last frame if it ends first).

    background and overlay are folders of f00000.png... from animate(): the background at `background_fps`, the overlay
    at `fps`, each counted from the Short's start."""
    inputs = ["-framerate", str(background_fps), "-start_number", str(int(start * background_fps)), "-i",
              str(background / "f%05d.png"),
              "-framerate", str(fps), "-start_number", str(round(start * fps)), "-i", str(overlay / "f%05d.png")]
    chain = [f"[0:v]fps={fps},format=yuv420p[bg]"]
    top = "[bg]"
    if recording is not None:
        inputs += ["-ss", f"{recording_start:.3f}", "-i", str(recording), "-loop", "1", "-i", str(mask)]
        chain += [f"[2:v]setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=3,fps={fps},format=yuva420p[ui]",
                  "[3:v]format=gray[m]", "[ui][m]alphamerge[card]",
                  f"[bg][card]overlay={layout.PAGE_AT[0]}:{layout.PAGE_AT[1]}:shortest=0[under]"]
        top = "[under]"
    chain.append(f"{top}[1:v]overlay=0:0:format=auto,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chain), "-map", "[v]",
                    "-frames:v", str(round(seconds * fps)), "-r", str(fps), "-c:v", "libx264", "-preset", "medium",
                    "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(out)],
                   check=True, timeout=900)
    return out
