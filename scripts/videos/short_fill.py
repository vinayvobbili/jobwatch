"""YouTube Short 1: "One-press Fill on a form". About 35 seconds, 1080 x 1920, narrated; captions are the .vtt.

    python scripts/videos/short_fill.py build [--work DIR] [--out MP4] [--voice kokoro|silent] [--reuse-recording]
                                              [--burn-captions]

The story: the pain (filling applications by hand), press Fill this application (the side panel), the answers go into
the form and the ones to check wear an orange tag, hover a tag to see why, change an answer and review it all and
submit it yourself, and the next application's draft comes from that edit. The pictures are the real extension on the
demo form (short_record.py); the build is short_build.py. Made-up data only (Initech, Globex, Boulder, round figures).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import short_art as art  # noqa: E402
import short_build as build  # noqa: E402
import short_record as record  # noqa: E402

CUE_CHARS = build.CUE_CHARS
END_FLOOR = build.END_FLOOR
frames_of = build.frames_of
cues_for = build.cues_for

NARRATION = {
    "hook": "Filling in job applications by hand is slow.",
    "press": "With the jobwatch extension, one press fills the whole application.",
    "fill": "Your answers go in. The ones to check wear an orange tag.",
    "why": "Tap a tag to see where its answer came from.",
    "edit": "Change anything you like. You review, and you submit!",
    "next": "Your edits teach the next draft.",
    "end": "",  # the end card's chips (Free, Open source, On your computer) say it; the voice says only the tagline
}
HEADLINES = {
    "hook": "Applications<br><b>by hand are slow.</b>",
    "press": "One press<br><b>fills the form.</b>",
    "fill": "Answers go in.<br><b>Orange means check.</b>",
    "why": "Tap a tag.<br><b>See why.</b>",
    "edit": "Edit freely.<br><b>You submit!</b>",
    "next": "Your edits<br><b>teach the next draft.</b>",
}
POSES = {"hook": "worried", "press": "eager", "fill": "ready", "why": "detective", "edit": "focused",
         "next": "studying"}


def stickers(key: str) -> list:
    """The pills under the card, and when in the beat each pops in."""
    S = art.Sticker
    return {"hook": [S("⌨ Typing it all again", "pink", 0.8)],
            "press": [S("\U0001F446 Press once", "violet", 0.5)],
            "fill": [S("✓ From you", "green", 2.7), S("! Check", "orange", 3.4)],
            "why": [S("\U0001F50D Where it came from", "violet", 0.9)],
            "edit": [S("✋ You review", "pink", 3.0), S("\U0001F680 You submit!", "violet", 4.2)],
            "next": [S("↻ Learned from your edit", "green", 1.0)]}[key]


SPEC = build.Spec(slug="jobwatch-short-01-fill", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, rings={"press": [("press", 0.7)], "why": [("tag", 0.5)]},
                  seconds=record.SECONDS, poster=("fill", 3.2), address=art.FORM_ADDRESS,
                  tagline="One press. More applying!", bed="sunrise")


def plan(marks: dict, spoken: dict) -> tuple[list, float]:
    return build.plan(SPEC, marks, spoken)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record.record, argv, __doc__)


if __name__ == "__main__":
    main()
