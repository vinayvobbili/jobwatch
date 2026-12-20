"""A Short's thumbnail: a designed 1080 x 1920 card, not a frame of the video. A short bold title in the biggest
letters, a picture of the feature (short_thumb_heroes.py), Pip in a pose that fits it and the jobwatch name, in the
Short's own accent colour, readable at phone-grid size. Ask Pip keeps its chat (a question bubble and typing dots).

    python scripts/videos/short_thumbs.py [NAME ...]     # the thumbnails, all by default (see short_thumbs.py)

Everything that must be seen sits in the middle 4:5 of the frame (y 285 to 1635), which is what a grid crop keeps.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from pathlib import Path

import short_art as art
import short_layout as layout
import short_thumb_heroes as heroes

HERE = Path(__file__).resolve().parent
CSS = ((HERE / "short_thumb.css").read_text(encoding="utf-8")
       + (HERE / "short_thumb_heroes.css").read_text(encoding="utf-8"))
SAFE_TOP, SAFE_BOTTOM = 285, 1635  # the middle 4:5
LINE_WIDTH = 940 # the widest a title line may be, in pixels
BIGGEST = 215


@dataclass
class Thumb:
    """What a thumbnail says: the title's lines (the last in the accent gradient), what the picture is (a key of
    short_thumb_heroes.HEROES), the accent colours, Pip's pose and the words beside Pip. `question` is Ask Pip's."""

    title: tuple
    hero: str
    accent: tuple = ("#8b5cf6", "#f08cff")  # the strong colour, then its light partner
    pose: str = "waving"
    under: tuple = ()
    question: str = ""


def line_size(text: str) -> int:
    """A title line's font size: the biggest that keeps the line inside the frame."""
    return min(BIGGEST, int(LINE_WIDTH / (0.53 * len(text))))


def page(thumb: Thumb) -> str:
    """The thumbnail as HTML."""
    last = len(thumb.title) - 1
    lines = "".join(f'<span style="font-size:{line_size(t)}px">{"<b>" if i == last else ""}{html.escape(t)}'
                    f'{"</b>" if i == last else ""}</span>' for i, t in enumerate(thumb.title))
    under = "".join(f"<span>{html.escape(line)}</span>" for line in thumb.under)
    strong, light = thumb.accent
    body = (f'<style>{CSS}</style><i class="blob a"></i><i class="blob b"></i><i class="blob c"></i>'
            f'<div class="thumb {thumb.hero}" style="--acc:{strong};--lite:{light}">'
            f'<div class="who"><img src="{art.ICON}" alt="">{art.store_assets.wordmark()}</div>'
            f'<h1>{lines}</h1>{heroes.hero(thumb)}'
            f'<div class="mascotbox" data-pose="{thumb.pose}" data-size="{heroes.PIP_SIZE}"></div>'
            f'<p class="under">{under}</p></div>')
    return art.chrome(body, "bg")


def render(thumb: Thumb, out: Path) -> Path:
    """Write the thumbnail as a JPEG (well under YouTube's 2 MB)."""
    from playwright.sync_api import sync_playwright

    out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            shot = browser.new_page(viewport={"width": layout.W, "height": layout.H})
            shot.set_content(page(thumb), wait_until="load")
            shot.evaluate("() => document.fonts.ready")
            shot.screenshot(path=str(out), type="jpeg", quality=92, animations="disabled")
        finally:
            browser.close()
    return out
