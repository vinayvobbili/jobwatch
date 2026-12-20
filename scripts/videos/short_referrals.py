"""YouTube Short 8: "Referrals". About 35 seconds, 1080 x 1920, narrated; captions are the .vtt.

    python scripts/videos/short_referrals.py build [--work DIR] [--out MP4] [--voice kokoro|silent]
                                                   [--reuse-recording] [--burn-captions]
    python scripts/videos/short_referrals.py dry         # a still after each beat, to check the framing
    python scripts/videos/short_referrals.py thumbnail   # only thumbnail.jpg, beside the MP4

The story: a cold application going unread (the hook), the Referrals tab with the people you know at the companies
you're tracking, how well you know each one, and choosing whom to ask first. The pictures are the real jobwatch page
on the made-up demo (short_page.py).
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
    "hook": "A cold application is easy to miss. A referral gets read first.",
    "people": "With jobwatch, you see who you know at each company you're tracking.",
    "close": "It shows how well you know them, so you can pick the closest person.",
    "ask": "Mark whom to ask first, then reach out. The message is yours to send.",
    "end": "",  # the end card's chips and link say it; the voice says only the tagline
}
HEADLINES = {
    "hook": "Get read<br><b>first.</b>",
    "people": "Who you know,<br><b>at every company.</b>",
    "close": "The closest<br><b>person first.</b>",
    "ask": "Pick whom<br><b>to ask.</b>",
}
POSES = {"hook": "worried", "people": "detective", "close": "counting", "ask": "cheering"}
SECONDS = {"hook": 3.0, "people": 6.5, "close": 6.0, "ask": 6.0}


def stickers(key: str) -> list:
    S = art.Sticker
    return {"hook": [S("\U0001F4E8 Cold or warm?", "pink", 0.8)],
            "people": [S("\U0001F465 People you know", "violet", 0.9)],
            "close": [S("Know well", "green", 1.0), S("Know a little", "orange", 2.6)],
            "ask": [S("\u2B50 Ask first", "violet", 0.9), S("You send it", "green", 3.0)]}[key]


SPEC = build.Spec(slug="jobwatch-short-08-referrals", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, rings={"people": [("people", 1.2)], "close": [("close", 0.6)],
                                            "ask": [("ask", 4.0)]},  # once the dialog is open
                  seconds=SECONDS, poster=("people", 3.0), address=ADDRESS, end_link=LINK,
                  tagline="Get your foot in the door, with jobwatch!",
                  end_headline="Find who can<br><b>refer you.</b>", bed="spark",
                  thumbnail=short_thumb.Thumb("Referrals", ("who can", "refer you?"), "Do I know anyone there?"))


def story(t: page.Take, seconds: dict) -> None:
    rec = t.rec
    t.beat("hook")
    t.hold_to(seconds["hook"])
    t.end()

    company = rec.page.locator("article.card.ref").filter(has_text="Initech").first
    maya = company.locator(".ref-p").filter(has_text="Maya Okafor")
    pill = rec.page.get_by_role("button", name="Priya Raman: no preference", exact=False).first

    t.beat("people")
    rec.scroll_to(company, margin=170)
    rec.hold(0.4)
    t.note("people", company)
    rec.point_at(company)
    t.hold_to(seconds["people"])
    t.end()

    t.beat("close")
    t.note("close", maya)
    rec.point_at(maya)
    t.look("close")
    t.hold_to(seconds["close"])
    t.end()

    t.beat("ask")
    rec.scroll_to(pill, margin=300)
    rec.point_at(pill)
    rec.click(pill, after=1.2)
    ask = rec.page.locator("[role=dialog] .ref-opt").first  # the Ask first card
    t.note("ask", ask)
    rec.point_at(ask)
    rec.click(ask, after=0.6)
    t.look("ask")
    t.hold_to(seconds["ask"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    return page.record_page(work, seconds, story, kind="more", start="referrals", dry=dry)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record, argv, __doc__)


if __name__ == "__main__":
    main()
