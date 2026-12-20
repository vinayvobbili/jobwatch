"""YouTube Short 9: "Comps". About 35 seconds, 1080 x 1920, narrated; captions are the .vtt.

    python scripts/videos/short_comps.py build [--work DIR] [--out MP4] [--voice kokoro|silent]
                                               [--reuse-recording] [--burn-captions]
    python scripts/videos/short_comps.py dry         # a still after each beat, to check the framing
    python scripts/videos/short_comps.py thumbnail   # only thumbnail.jpg, beside the MP4

The story: offers that can't be compared because each one is paid a different way (the hook), the Comps tab putting
the jobs you're still in the running for side by side, each scored on career, pay, fit and health, and its pay set
against your target. The pictures are the real jobwatch page on the made-up demo (short_page.py), round invented
figures only.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import short_art as art  # noqa: E402
import short_build as build  # noqa: E402
import short_page as page  # noqa: E402
import short_thumb  # noqa: E402

ADDRESS = "jobwatch.localhost:8765"
LINK = "github.com/vinayvobbili/jobwatch"

NARRATION = {
    "hook": "Two offers, paid two different ways. Which one is better?",
    "rank": "With jobwatch, the Comps tab puts the jobs you're still in the running for side by side.",
    "score": "Each is scored on career, pay, fit and health, then ranked.",
    "pay": "And its pay is set against your target, so you know before you answer the pay question.",
    "end": "",  # the end card's chips and link say it; the voice says only the tagline
}
HEADLINES = {
    "hook": "Which offer<br><b>is better?</b>",
    "rank": "Your options,<br><b>side by side.</b>",
    "score": "Scored,<br><b>then ranked.</b>",
    "pay": "Pay against<br><b>your target.</b>",
}
POSES = {"hook": "worried", "rank": "counting", "score": "tinkering", "pay": "cheering"}
SECONDS = {"hook": 3.0, "rank": 6.5, "score": 5.5, "pay": 7.0}


def stickers(key: str) -> list:
    S = art.Sticker
    return {"hook": [S("\U0001F937 Apples to oranges?", "pink", 0.8)],
            "rank": [S("\U0001F3C5 Ranked", "violet", 0.9)],
            "score": [S("Career", "green", 0.9), S("Pay", "violet", 1.8), S("Fit", "orange", 2.7),
                      S("Health", "green", 3.6)],
            "pay": [S("\U0001F3AF Your target", "violet", 0.9), S("✓ In range", "green", 3.2)]}[key]


SPEC = build.Spec(slug="jobwatch-short-09-comps", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, rings={"rank": [("rank", 1.0)], "score": [("score", 0.8)],
                                            "pay": [("pay", 0.8)]},
                  seconds=SECONDS, poster=("score", 3.0), address=ADDRESS, end_link=LINK,
                  tagline="Know your worth, with jobwatch!", end_headline="Compare offers,<br><b>side by side.</b>",
                  bed="sunrise",
                  thumbnail=short_thumb.Thumb("Comps", ("compare offers", "side by side"), "Which one pays more?"))


def story(t: page.Take, seconds: dict) -> None:
    rec = t.rec
    tiles = rec.page.locator(".cmp-stat").first.locator("xpath=..")
    card = rec.page.locator(".cmp-card").first
    bars = card.locator(".pbars")
    gauge = card.locator(".pgauge")

    t.beat("hook")
    t.hold_to(seconds["hook"])
    t.end()

    t.beat("rank")
    t.note("rank", tiles)
    rec.point_at(tiles)
    t.hold_to(seconds["rank"])
    t.end()

    t.beat("score")
    rec.scroll_to(card, margin=150)
    rec.hold(0.4)
    t.note("score", bars)
    rec.point_at(bars)
    t.hold_to(seconds["score"])
    t.end()

    t.beat("pay")
    t.note("pay", gauge)
    rec.point_at(gauge)
    t.hold_to(seconds["pay"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    return page.record_page(work, seconds, story, kind="more", start="comps", dry=dry)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record, argv, __doc__)


if __name__ == "__main__":
    main()
