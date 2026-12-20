"""The Fill Short's pages: the background, the overlay and the end card, as HTML on the Short's clock.

Each page is 1080 x 1920 and every moving part carries when it appears and when it goes (`--t`, `--e`, seconds on the
Short's own clock), so short_layers.py can step the whole thing frame by frame. The look is jobwatch's: its deep indigo
with violet and pink glows and the accent gradient, Pip the mascot, green for "From you" and orange for "Check" as the
extension's tags draw them. Pip's drawing and colours come from the page itself (chrome-extension/tools/make_pip.py).
"""

from __future__ import annotations

import html
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import short_layout as layout
from common import EXTENSION_TOOLS

sys.path.insert(0, str(EXTENSION_TOOLS))
sys.path.insert(0, str(EXTENSION_TOOLS.parents[1] / "scripts"))
import harness
import make_pip
import pip_gallery
import store_assets

CSS = (Path(__file__).with_suffix(".css")).read_text(encoding="utf-8")
ICON = store_assets.data_uri(harness.EXTENSION_DIR / "icons" / "icon128.png")
FORM_ADDRESS = "jobs.ashbyhq.com/initech/5d1a/application"


@dataclass
class Sticker:
    """A pill under the card: its text, colour, and when (seconds into its beat) it pops in."""

    text: str
    colour: str = "violet"
    at: float = 0.4


@dataclass
class Ring:
    box: dict  # in the frame's pixels
    at: float = 0.3
    until: float | None = None


@dataclass
class Beat:
    key: str
    focus: str  # "panel" or "form": the page the card shows
    start: float  # on the Short's clock
    seconds: float
    headline: str  # HTML: <b> marks the phrase in the accent gradient
    pose: str  # Pip's pose (chrome-extension/pip.js)
    cues: list = field(default_factory=list)  # (start, end, text), seconds into the beat
    stickers: list = field(default_factory=list)
    rings: list = field(default_factory=list)
    address: str = ""  # the bar's address for a page that is not the side panel (default: the demo form's)

    @property
    def end(self) -> float:
        return self.start + self.seconds


def chrome(rest: str, body_class: str) -> str:
    """The page's head, with Pip's drawing and colours, and its body."""
    page = make_pip.page_text()
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{pip_gallery.tokens(page)}'
            f'{make_pip.rules(page)}{CSS}</style></head><body class="{body_class} dark" '
            f'style="--row:{layout.ROW_Y}px;--cap:{layout.CAPTION_Y}px;--cx:{layout.CARD_X}px;--cy:{layout.CARD_Y}px;'
            f'--cw:{layout.CARD[0]}px;--ch:{layout.CARD[1]}px">{rest}'
            f'<script>{make_pip.script(page)}\n'
            f'document.querySelectorAll("[data-pose]").forEach((e) => e.append(mascot(e.dataset.pose, '
            f'+e.dataset.size)));</script></body></html>')


def when(start: float, end: float) -> str:
    """The style attribute that puts an element on the clock: in at `start`, gone (after a fade) by `end`."""
    return f'style="--t:{start:.3f}s;--e:{max(start, end - .25):.3f}s"'


def background() -> str:
    """The backdrop under the recordings: the glow, drifting, and the card's white backing with its bar."""
    sparks = "".join(f'<i class="spark" style="left:{x}px;top:{y}px;animation-delay:-{d}s"></i>'
                     for x, y, d in ((70, 640, .4), (990, 520, 1.6), (60, 1010, 2.2), (1010, 1180, .9), (520, 130, 1.2),
                                     (930, 140, 2.5), (150, 1500, 1.9)))
    card = (f'<div class="card" style="left:{layout.CARD_X}px;top:{layout.CARD_Y}px;width:{layout.CARD[0]}px;'
            f'height:{layout.CARD[1]}px"><div class="bar"></div></div>')
    return chrome(f'<i class="blob a"></i><i class="blob b"></i><i class="blob c"></i>{sparks}{card}', "bg")


def bar(beat: Beat) -> str:
    """The card's bar: the form's address, or the side panel's title with the extension's icon."""
    dots = '<i class="dot"></i><i class="dot y"></i><i class="dot g"></i>'
    if beat.focus == "panel":
        inside = (f'<div class="panel-title"><img src="{ICON}" alt="">jobwatch <small>side panel</small></div>')
    else:
        inside = (f'<div class="url"><i>&#128274;</i>{beat.address or FORM_ADDRESS}</div>'
                  f'<div class="puzzle"><img src="{ICON}" alt=""></div>')
    return f'<div class="at bar-fg" {when(beat.start, beat.end)}>{dots}{inside}</div>'


def sticker_row(beat: Beat) -> str:
    items = "".join(f'<div class="at pop" style="--t:{beat.start + s.at:.3f}s;--e:{beat.end - .25:.3f}s;'
                    f'position:static"><span class="sticker {s.colour}">{html.escape(s.text)}</span></div>'
                    for s in beat.stickers)
    return f'<div class="slot" style="position:absolute"><div class="stickers">{items}</div></div>'


def ring(beat: Beat, r: Ring) -> str:
    b = r.box
    end = beat.start + (r.until if r.until is not None else beat.seconds)
    return (f'<div class="at ring" style="left:{b["x"]:.0f}px;top:{b["y"]:.0f}px;width:{b["width"]:.0f}px;'
            f'height:{b["height"]:.0f}px;--t:{beat.start + r.at:.3f}s;--e:{end - .25:.3f}s"></div>')


def captions(cues: list, offset: float) -> str:
    return "".join(f'<div class="at cap" style="--t:{offset + a:.3f}s;--e:{offset + b:.3f}s"><span>'
                   f'{html.escape(text)}</span></div>' for a, b, text in cues)


def overlay(beats: list[Beat], total: float, burn_captions: bool = False) -> str:
    """Everything above the recordings, for the whole Short: brand, headlines, the card's bar, rings, Pip, stickers,
    the sweep between beats, and (burn_captions) the captions."""
    parts = [f'<div class="at brand" style="--t:0s;--e:{total + 5:.2f}s"><img src="{ICON}" alt="">'
             f'{store_assets.wordmark()}</div>']
    for i, beat in enumerate(beats):
        t = when(beat.start + .05, beat.end)
        parts.append(f'<h1 class="at" {t}>{beat.headline}</h1>')
        parts.append(bar(beat))
        parts += [ring(beat, r) for r in beat.rings]
        parts.append(f'<div class="at pip" {when(beat.start + .1, beat.end)}><div data-pose="{beat.pose}" '
                     f'data-size="200"></div></div>')
        parts.append(sticker_row(beat))
        if i:
            parts.append(f'<div class="wipe" style="--t:{beat.start - .05:.3f}s"></div>')
        if burn_captions:
            parts.append(captions(beat.cues, beat.start))
    return chrome("".join(parts), "fg")


def end_card(headline: str, chips: tuple, cues: list, link: str = "", tagline: str = "") -> str:
    """The closing card: Pip waving, the name, the `tagline` big as the voice says it, what it is, what it costs and
    (`link`) where to get it."""
    where = f'<div class="link">{html.escape(link)}</div>' if link else ""
    said = f'<div class="tagline">{html.escape(tagline)}</div>' if tagline else ""
    body = (f'<div class="end"><div class="pipbig" data-pose="waving" data-size="520"></div>'
            f'<div class="name"><img src="{ICON}" alt="">{store_assets.wordmark()}</div>{said}<h2>{headline}</h2>'
            f'<div class="chips">{"".join(f"<span>{html.escape(c)}</span>" for c in chips)}</div>{where}</div>'
            f'{captions(cues, 0)}')
    return chrome(f'<i class="blob a"></i><i class="blob b"></i><i class="blob c"></i>{body}', "bg")


def dumps(beats: list[Beat]) -> str:
    """The plan as JSON, for a person to read."""
    return json.dumps([{**b.__dict__, "stickers": [s.__dict__ for s in b.stickers],
                        "rings": [r.__dict__ for r in b.rings]} for b in beats], indent=1)
