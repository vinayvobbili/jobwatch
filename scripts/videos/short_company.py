"""YouTube Short 10: "Company". About 35 seconds, 1080 x 1920, narrated; captions are the .vtt.

    python scripts/videos/short_company.py build [--work DIR] [--out MP4] [--voice kokoro|silent]
                                                 [--reuse-recording] [--burn-captions]
    python scripts/videos/short_company.py dry         # a still after each beat, to check the framing
    python scripts/videos/short_company.py thumbnail   # only thumbnail.jpg, beside the MP4

The story: facts about one company scattered over a dozen tabs (the hook), the Company tab and its search box, the
people you know and the jobs at that company on one page, and a job's reasons: why it fits, and who you know there.
The pictures are the real jobwatch page on the made-up demo (short_page.py).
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
    "hook": "Jobs here, a contact there, notes somewhere else. All for one company.",
    "search": "With jobwatch, type a company's name on the Company tab.",
    "page": "The people you know there, and every job, all on one page.",
    "why": "Each job says why it fits, and whether you know someone there.",
    "end": "",  # the end card's chips and link say it; the voice says only the tagline
}
HEADLINES = {
    "hook": "One company.<br><b>Scattered.</b>",
    "search": "Type<br><b>a name.</b>",
    "page": "One company.<br><b>One page.</b>",
    "why": "Why it fits.<br><b>Who you know.</b>",
}
POSES = {"hook": "worried", "search": "eager", "page": "detective", "why": "cheering"}
SECONDS = {"hook": 3.0, "search": 5.0, "page": 7.0, "why": 6.0}


def stickers(key: str) -> list:
    S = art.Sticker
    return {"hook": [S("\U0001F5C2 Scattered", "pink", 0.8)],
            "search": [S("\U0001F50E Any company", "violet", 0.9)],
            "page": [S("People", "orange", 0.9), S("Jobs", "green", 3.0)],
            "why": [S("✓ Why it fits", "green", 0.9), S("\U0001F465 You know them", "violet", 2.8)]}[key]


SPEC = build.Spec(slug="jobwatch-short-10-company", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, rings={"search": [("search", 0.6)], "page": [("page", 1.0)],
                                            "why": [("why", 0.8)]},
                  seconds=SECONDS, poster=("page", 3.0), address=ADDRESS, end_link=LINK,
                  tagline="Everything in one place, with jobwatch!", end_headline="One company,<br><b>one page.</b>",
                  bed="pulse",
                  thumbnail=short_thumb.Thumb("Company", ("one company,", "one page"), "Tell me about Acme"))


def story(t: page.Take, seconds: dict) -> None:
    rec = t.rec
    search = rec.page.locator("#jump")
    people = rec.page.get_by_text("People you know").first.locator("xpath=../..")
    job = rec.page.locator(".card").filter(has_text="Staff Data Engineer").first
    why = job.get_by_text("Strong match").first.locator("xpath=..")

    t.beat("hook")
    t.hold_to(seconds["hook"])
    t.end()

    t.beat("search")
    t.note("search", search)
    rec.click(search, after=0.3)
    rec.type(search, "acme", delay=0.09, after=0.6)
    rec.press("ArrowDown", after=0.3)
    rec.press("Enter", after=1.2)
    t.hold_to(seconds["search"])
    t.end()

    t.beat("page")
    t.note("page", people)
    rec.point_at(people)
    t.hold_to(seconds["page"])
    t.end()

    t.beat("why")
    rec.scroll_to(job, margin=150)
    rec.hold(0.4)
    t.note("why", why)
    rec.point_at(why)
    t.hold_to(seconds["why"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    return page.record_page(work, seconds, story, kind="more", start="company/Umbrella", dry=dry)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record, argv, __doc__)


if __name__ == "__main__":
    main()
