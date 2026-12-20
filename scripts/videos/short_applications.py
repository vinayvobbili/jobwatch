"""YouTube Short 7: "Applications". About 35 seconds, 1080 x 1920, narrated; captions are the .vtt.

    python scripts/videos/short_applications.py build [--work DIR] [--out MP4] [--voice kokoro|silent]
                                                      [--reuse-recording] [--burn-captions]
    python scripts/videos/short_applications.py dry         # a still after each beat, to check the framing
    python scripts/videos/short_applications.py thumbnail   # only thumbnail.jpg, beside the MP4

The story: losing track of who owes whom after a dozen applications (the hook), the Applications tab with every one
grouped by whose move it is, a card's next step and date, and a quiet application's follow-up, written as a draft
for you to send. The pictures are the real jobwatch page on the made-up demo (short_page.py).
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
AS_OF = "2027-01-04"

NARRATION = {
    "hook": "A dozen applications out. Who owes whom a reply?",
    "tiles": "With jobwatch, every application sits on one page, sorted by whose move it is. Yours come first.",
    "card": "Each card shows what happens next, and when.",
    "quiet": "Time to check in? jobwatch drafts the note, and you send it.",
    "end": "",  # the end card's chips and link say it; the voice says only the tagline
}
HEADLINES = {
    "hook": "Who owes<br><b>whom?</b>",
    "tiles": "Every application.<br><b>One page.</b>",
    "card": "Your next step.<br><b>And the date.</b>",
    "quiet": "A check-in,<br><b>drafted for you.</b>",
}
POSES = {"hook": "worried", "tiles": "counting", "card": "detective", "quiet": "cheering"}
SECONDS = {"hook": 3.0, "tiles": 7.0, "card": 5.5, "quiet": 6.0}


def stickers(key: str) -> list:
    S = art.Sticker
    return {"hook": [S("\U0001F937 Lost track?", "pink", 0.8)],
            "tiles": [S("Your move", "green", 1.6), S("In progress", "violet", 3.4),
                      S("Awaiting reply", "orange", 5.0)],
            "card": [S("\U0001F4C5 Next step", "violet", 0.9)],
            "quiet": [S("\u270D Only a draft", "green", 0.9), S("You send it", "violet", 2.8)]}[key]


SPEC = build.Spec(slug="jobwatch-short-07-applications", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, rings={"tiles": [("tiles", 1.2)], "card": [("card", 0.6)],
                                            "quiet": [("quiet", 0.8)]},
                  seconds=SECONDS, poster=("tiles", 3.0), address=ADDRESS, end_link=LINK,
                  tagline="Nothing slips, with jobwatch!", end_headline="Every application,<br><b>one page.</b>",
                  bed="bounce",
                  thumbnail=short_thumb.Thumb("Applications", ("who owes", "whom a reply?"), "Where do I stand?"))


def story(t: page.Take, seconds: dict) -> None:
    rec = t.rec
    t.beat("hook")
    t.hold_to(seconds["hook"])
    t.end()

    card = rec.page.locator(".card").filter(has_text="Panel / onsite loop").first
    event = card.get_by_text("Next event").locator("xpath=../..")
    draft = card.get_by_role("button", name="Draft follow-up")
    tiles = rec.page.locator(".pipeline").locator("xpath=preceding-sibling::*[1]")

    t.beat("tiles")
    t.note("tiles", tiles)
    rec.point_at(tiles)
    t.hold_to(seconds["tiles"])
    t.end()

    t.beat("card")
    rec.scroll_to(event, margin=330)
    rec.hold(0.4)
    t.note("card", event)
    rec.point_at(event)
    t.hold_to(seconds["card"])
    t.end()

    t.beat("quiet")
    rec.scroll_to(draft, margin=420)
    rec.hold(0.4)
    t.note("quiet", draft)
    rec.point_at(draft)
    t.hold_to(seconds["quiet"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    return page.record_page(work, seconds, story, kind="more", start="applied", dry=dry, as_of=AS_OF)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record, argv, __doc__)


if __name__ == "__main__":
    main()
