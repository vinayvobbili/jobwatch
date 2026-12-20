"""A Short's thumbnail: a designed 1080 x 1920 card, not a frame of the video. A very big name, a smaller line under
it, a chat (a question bubble and Pip's typing dots), Pip and the jobwatch name, on the Shorts' background, readable at
phone-grid size.

    python scripts/videos/short_pip.py thumbnail [--out MP4]     # NAME_thumbnail.jpg beside the Short

Everything that must be seen sits in the middle 4:5 of the frame (y 285 to 1635), which is what a grid crop keeps.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from pathlib import Path

import short_art as art
import short_layout as layout

CSS = (Path(__file__).with_suffix(".css")).read_text(encoding="utf-8")
SAFE_TOP, SAFE_BOTTOM = 285, 1635  # the middle 4:5


@dataclass
class Thumb:
    """What a thumbnail says: the name in the biggest letters (accent gradient), the smaller lines under it, the
    question in the chat bubble (Pip's typing dots answer it), and Pip's pose."""

    name: str
    under: tuple
    question: str
    pose: str = "waving"


def page(thumb: Thumb) -> str:
    """The thumbnail as HTML."""
    under = "".join(f"<span>{html.escape(line)}</span>" for line in thumb.under)
    body = (f'<style>{CSS}</style><i class="blob a"></i><i class="blob b"></i><i class="blob c"></i>'
            f'<div class="thumb"><div class="who"><img src="{art.ICON}" alt="">{art.store_assets.wordmark()}</div>'
            f'<h1 style="font-size:{min(280, int(1000 / (0.6 * len(thumb.name))))}px">'  # long names shrink to fit
            f'<b>{html.escape(thumb.name)}</b></h1><p>{under}</p>'
            f'<div class="ask">{html.escape(thumb.question)}</div>'
            f'<div class="reply"><div class="mascotbox" data-pose="{thumb.pose}" data-size="440"></div>'
            f'<div class="typing"><i></i><i></i><i></i></div></div></div>')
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
