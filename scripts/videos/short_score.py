"""YouTube Short 2: "Fit score, and why". About 35 seconds, 1080 x 1920, narrated; captions are the .vtt.

    python scripts/videos/short_score.py build [--work DIR] [--out MP4] [--voice kokoro|silent] [--reuse-recording]
                                                [--burn-captions]
    python scripts/videos/short_score.py dry     # a still after each beat, to check the framing

The story: not knowing why a job scores the way it does (the hook), a job card with its fit score ring, the Why row
(what matches), the Gaps row (what is missing, hard and soft). The pictures are the real jobwatch page on the made-up
demo (short_page.py). Made-up data only (Initech, Globex, Umbrella, Boulder, round figures).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import short_art as art  # noqa: E402
import short_build as build  # noqa: E402
import short_page as page  # noqa: E402

ADDRESS = "jobwatch.localhost:8765"
COMPANY = "Initech"

NARRATION = {
    "hook": "A job scores 82. But why?",
    "score": "With jobwatch, every job gets a fit score, measured against your resume.",
    "why": "Open the card and it says why. Here is what matches.",
    "gap": "And here is what's missing, hard gaps and soft ones, before you apply.",
    "end": "",  # the end card's chips (Free, Open source, On your computer) say it; the voice says only the tagline
}
HEADLINES = {
    "hook": "Scored 82.<br><b>But why?</b>",
    "score": "Every job<br><b>gets a fit score.</b>",
    "why": "The card<br><b>says why.</b>",
    "gap": "And what's<br><b>missing.</b>",
}
POSES = {"hook": "worried", "score": "counting", "why": "detective", "gap": "curious"}
SECONDS = {"hook": 3.0, "score": 6.0, "why": 6.5, "gap": 8.0}


def stickers(key: str) -> list:
    S = art.Sticker
    return {"hook": [S("? Why this number", "pink", 0.8)],
            "score": [S("\U0001F3AF Fit to your resume", "violet", 0.9)],
            "why": [S("✓ What matches", "green", 1.0)],
            "gap": [S("! Hard gaps", "orange", 1.0), S("Soft gaps", "violet", 2.4)]}[key]


SPEC = build.Spec(slug="jobwatch-short-02-fit-score", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, rings={"score": [("ring", 1.0)], "why": [("why", 0.8)], "gap": [("gaps", 0.8)]},
                  seconds=SECONDS, poster=("why", 2.5), address=ADDRESS,
                  tagline="Apply where you fit, with jobwatch!", bed="pulse")


def card(rec):
    return rec.page.locator(f".card:has-text('{COMPANY}')").first


def row(rec, name: str):
    return card(rec).locator(f"[data-row={name}]").first


def story(t: page.Take, seconds: dict) -> None:
    rec = t.rec
    t.beat("hook")
    t.hold_to(seconds["hook"])
    t.end()

    t.beat("score")
    rec.scroll_to(card(rec), margin=16)
    rec.hold(0.4)
    ring = card(rec).locator(".ring").first
    t.note("ring", ring)
    rec.point_at(ring)
    t.hold_to(seconds["score"])
    t.end()

    t.beat("why")
    rec.scroll_to(row(rec, "why"), margin=120)
    rec.hold(0.4)
    t.note("why", row(rec, "why"))
    rec.point_at(row(rec, "why"))
    t.hold_to(seconds["why"])
    t.end()

    t.beat("gap")
    t.note("gaps", row(rec, "gaps"))
    rec.point_at(row(rec, "gaps"))
    t.hold_to(seconds["gap"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    return page.record_page(work, seconds, story, kind="more", start="today", dry=dry)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record, argv, __doc__)


if __name__ == "__main__":
    main()
