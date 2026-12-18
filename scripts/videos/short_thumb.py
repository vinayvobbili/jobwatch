"""A Short's thumbnail: a designed 1080 x 1920 card, not a frame of the video. A few very big words, one question
bubble, Pip and the jobwatch name, on the Shorts' background, readable at phone-grid size.

    python scripts/videos/short_pip.py thumbnail [--out MP4]     # thumbnail.jpg beside the Short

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
    """What a thumbnail says: the headline's lines (the last in the accent gradient), the question in the bubble, and
    Pip's pose."""

    lines: tuple
    question: str
    pose: str = "waving"


def page(thumb: Thumb) -> str:
    """The thumbnail as HTML."""
    *plain, last = (html.escape(line) for line in thumb.lines)
    headline = "".join(f"<span>{line}</span>" for line in plain) + f"<span><b>{last}</b></span>"
    body = (f'<style>{CSS}</style><i class="blob a"></i><i class="blob b"></i><i class="blob c"></i>'
            f'<div class="thumb"><div class="who"><img src="{art.ICON}" alt="">{art.store_assets.wordmark()}</div>'
            f'<h1>{headline}</h1><div class="ask">{html.escape(thumb.question)}</div>'
            f'<div class="mascotbox" data-pose="{thumb.pose}" data-size="500"></div></div>')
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
