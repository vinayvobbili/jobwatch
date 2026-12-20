"""YouTube Short 6: "The Apply queue". About 35 seconds, 1080 x 1920, narrated; captions are the .vtt.

    python scripts/videos/short_queue.py build [--work DIR] [--out MP4] [--voice kokoro|silent] [--reuse-recording]
                                                [--burn-captions]
    python scripts/videos/short_queue.py dry     # a still after each beat, to check the framing

The story: not knowing which job to apply to next (the hook), the Queue tab with the jobs you picked in the order to
apply (the Apply next, Oldest first and Worth it orders), the steps for each job, and the daily goal. The pictures are
the real jobwatch page on the made-up demo (short_page.py). Made-up data only (Hooli, Globex, round figures).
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

NARRATION = {
    "hook": "So many jobs picked. Which one do you apply to first?",
    "order": "With jobwatch, the jobs you pick wait on your Queue, in the order to apply.",
    "steps": "Every job gets the same four steps: a referral, a tailored resume, apply, and it's recorded.",
    "goal": "And a daily goal keeps you moving, one job at a time.",
    "end": "",  # the end card's chips (Free, Open source, On your computer) say it; the voice says only the tagline
}
HEADLINES = {
    "hook": "Which job<br><b>first?</b>",
    "order": "Your Queue.<br><b>In order.</b>",
    "steps": "Four steps<br><b>for every job.</b>",
    "goal": "A daily goal.<br><b>One at a time.</b>",
}
POSES = {"hook": "worried", "order": "counting", "steps": "tinkering", "goal": "cheering"}
SECONDS = {"hook": 3.0, "order": 6.5, "steps": 8.0, "goal": 5.5}


def stickers(key: str) -> list:
    S = art.Sticker
    return {"hook": [S("\U0001F937 Where to start?", "pink", 0.8)],
            "order": [S("\U0001F516 Your short list", "violet", 0.9), S("Apply next", "green", 2.6)],
            "steps": [S("1 Referral", "violet", 0.8), S("2 Resume", "violet", 2.0), S("3 Apply", "green", 3.2),
                      S("4 Recorded", "orange", 4.4)],
            "goal": [S("\U0001F3AF 3 a day", "green", 0.9)]}[key]


SPEC = build.Spec(slug="jobwatch-short-06-apply-queue", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, rings={"order": [("sorts", 1.2)], "steps": [("steps", 1.0)],
                                            "goal": [("goal", 0.6)]},
                  seconds=SECONDS, poster=("order", 3.0), address=ADDRESS,
                  tagline="That's how you apply with jobwatch!", bed="upbeat")  # as approved in its v4


def story(t: page.Take, seconds: dict) -> None:
    rec = t.rec
    sorts = rec.page.get_by_role("button", name="Apply next", exact=True).first.locator("xpath=..")
    steps = rec.page.locator("h4", has_text="For each job").locator("xpath=..").first
    goal = rec.page.get_by_text("Applied today", exact=False).first

    t.beat("hook")
    t.hold_to(seconds["hook"])
    t.end()

    t.beat("order")
    t.note("sorts", sorts)
    rec.point_at(sorts)
    t.hold_to(seconds["order"])
    t.end()

    t.beat("steps")
    rec.scroll_to(steps, margin=100)
    rec.hold(0.4)
    t.note("steps", steps)
    rec.point_at(steps)
    t.hold_to(seconds["steps"])
    t.end()

    t.beat("goal")
    rec.scroll_to(goal, margin=200)
    rec.hold(0.4)
    t.note("goal", goal)
    rec.point_at(goal)
    t.hold_to(seconds["goal"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    return page.record_page(work, seconds, story, kind="more", start="queue", dry=dry)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record, argv, __doc__)


if __name__ == "__main__":
    main()
