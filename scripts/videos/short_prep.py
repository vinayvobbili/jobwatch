"""YouTube Short 4: "Interview prep, and a mock interview". About 40 seconds, 1080 x 1920, narrated;
captions are the .vtt.

    python scripts/videos/short_prep.py build [--work DIR] [--out MP4] [--voice kokoro|silent] [--reuse-recording]
                                                [--burn-captions]
    python scripts/videos/short_prep.py dry     # a still after each beat, to check the framing

The story: walking into an interview cold (the hook), the round's prep sheet (what the job asks, next to your closest
resume line), a mock interview question, and feedback on the typed answer. The pictures are the real jobwatch page on
the made-up demo; the model's feedback is canned (prepare_demo.py), so nothing is called. Made-up data only (Initech,
round figures).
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
ANSWER = "I built the serving layer for our models, in Python, over five years."

NARRATION = {
    "hook": "Walking into an interview cold is a bad feeling.",
    "sheet": "With jobwatch, every round gets a prep sheet.",
    "asks": "It lines up what the job asks for with the closest lines of your resume.",
    "mock": "Then practise. A mock interview asks you one question at a time.",
    "feedback": "Answer the way you'd say it, and get feedback on what landed and what's missing.",
    "end": "",  # the end card's chips (Free, Open source, On your computer) say it; the voice says only the tagline
}
HEADLINES = {
    "hook": "Interview<br><b>tomorrow?</b>",
    "sheet": "A prep sheet<br><b>for every round.</b>",
    "asks": "Their asks.<br><b>Your closest lines.</b>",
    "mock": "Practise with<br><b>a mock interview.</b>",
    "feedback": "Feedback<br><b>on your answer.</b>",
}
POSES = {"hook": "worried", "sheet": "studying", "asks": "reading", "mock": "talking", "feedback": "cheering"}
SECONDS = {"hook": 2.4, "sheet": 4.5, "asks": 4.5, "mock": 4.5, "feedback": 7.5}


def stickers(key: str) -> list:
    S = art.Sticker
    return {"hook": [S("\U0001F630 Going in cold", "pink", 0.8)],
            "sheet": [S("\U0001F4CB Prep sheet", "violet", 0.9)],
            "asks": [S("✓ What they ask", "green", 1.0), S("Your resume lines", "violet", 2.4)],
            "mock": [S("\U0001F3A4 One question at a time", "violet", 0.9)],
            "feedback": [S("✓ What landed", "green", 3.0), S("! What's missing", "orange", 4.2)]}[key]


SPEC = build.Spec(slug="jobwatch-short-04-interview-prep", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, seconds=SECONDS, poster=("feedback", -0.4), address=ADDRESS,
                  tagline="Walk in ready, with jobwatch!", bed="anthem")


def details(rec):
    return rec.page.locator(".card:has-text('Initech')").first.get_by_role("button", name="Details").first


def practice(rec):
    return rec.page.get_by_role("button", name="Practice").first


def story(t: page.Take, seconds: dict) -> None:
    rec = t.rec
    t.beat("hook")
    details(rec).scroll_into_view_if_needed()
    t.hold_to(seconds["hook"])
    t.end()

    t.beat("sheet")
    rec.point_at(details(rec))
    rec.click(details(rec), after=1.0)
    rec.wheel(900, at=(500, 450))
    practice(rec).scroll_into_view_if_needed()
    rec.point_at(practice(rec))
    t.hold_to(2.6)
    rec.click(practice(rec), after=0.6)
    t.hold_to(seconds["sheet"])
    t.end()

    t.beat("asks")
    asks = rec.page.get_by_role("heading", name="Their asks and your closest line").first
    asks.evaluate("el => el.scrollIntoView({ block: 'start', behavior: 'smooth' })")
    rec.hold(1.2)
    t.look("asks")
    t.hold_to(seconds["asks"])
    t.end()

    t.beat("mock")
    mock = rec.page.get_by_role("button", name="Mock interview", exact=False).first
    mock.evaluate("el => el.scrollIntoView({ block: 'center', behavior: 'smooth' })")
    rec.hold(0.8)
    rec.point_at(mock)
    t.hold_to(1.4)
    rec.click(mock, after=0.6)
    t.look("mock-open")
    rec.page.get_by_placeholder("Your answer, as you'd say it").wait_for(timeout=15000)
    t.hold_to(seconds["mock"])
    t.end()

    t.beat("feedback")
    box = rec.page.get_by_placeholder("Your answer, as you'd say it")
    rec.type(box, ANSWER, delay=0.03, after=0.5)
    go = rec.page.get_by_role("button", name="Get feedback")
    rec.click(go, after=0.4)
    rec.page.get_by_text("Tightened answer").first.wait_for(timeout=20000)
    rec.page.get_by_text("Tightened answer").first.evaluate(
        "el => el.scrollIntoView({ block: 'center', behavior: 'smooth' })")
    t.look("fb")
    t.hold_to(seconds["feedback"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    return page.record_page(work, seconds, story, kind="more", start="applied", dry=dry)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record, argv, __doc__)


if __name__ == "__main__":
    main()
