"""Where things sit in a vertical Short (1080 x 1920), and the recordings' sizes that follow from it.

A Short shows one real page at a time (the jobwatch side panel, or the application form) in a browser-like card under
a headline, with a row for Pip and a sticker below it and burned-in captions under that. The card holds a recording
of a page that is `STAGE` CSS pixels wide and tall, drawn at `SCALE` device pixels per CSS pixel, so its text is drawn
at the size it ends in (never a small recording scaled up). The player's own buttons cover the right edge and the
bottom of the frame, so nothing that must be read sits in the last 240 pixels.
"""

from __future__ import annotations

W, H = 1080, 1920
FPS = 30

SCALE = 1.8
STAGE = (560, 500)  # the recorded page, in CSS pixels
PAGE_PX = (round(STAGE[0] * SCALE), round(STAGE[1] * SCALE))  # the page as the card shows it: 1008 x 900
CARD_X, CARD_Y = (W - PAGE_PX[0]) // 2, 366  # the card's left and top edge (its bar is on top, the page under it)
BAR = 64  # the card's address bar
RADIUS = 30  # the card's corners
CARD = (PAGE_PX[0], BAR + PAGE_PX[1])
PAGE_AT = (CARD_X, CARD_Y + BAR)  # where the page's top left lands in the frame
ROW_Y = CARD_Y + CARD[1] + 14  # Pip and the sticker, under the card
CAPTION_Y = ROW_Y + 190  # top of the burned-in captions
CAPTION_W = 860


def to_frame(box: dict) -> dict:
    """A box of the recorded page (x, y, width, height in CSS pixels) as a box of the finished frame (pixels)."""
    return {"x": PAGE_AT[0] + box["x"] * SCALE, "y": PAGE_AT[1] + box["y"] * SCALE,
            "width": box["width"] * SCALE, "height": box["height"] * SCALE}


def beat_seconds(spoken: float, floor: float = 0.0, tail: float = 0.5) -> float:
    """How long a beat lasts: its line of narration and a breath after it, but at least `floor` seconds."""
    return max(spoken + tail, floor)
