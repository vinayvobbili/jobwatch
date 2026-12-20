"""YouTube Short 5: "Ask Pip about your job hunt". About 35 seconds, 1080 x 1920, narrated, captions burned in (and
written as the .vtt too).

    python scripts/videos/short_pip.py build [--work DIR] [--out MP4] [--voice kokoro|silent] [--reuse-recording]
    python scripts/videos/short_pip.py dry     # a still after each beat, to check the framing
    python scripts/videos/short_pip.py thumbnail [--out MP4]     # only thumbnail.jpg, beside that MP4

The story: a job hunt you can ask (the hook), the Ask Pip button, one suggested question and its answer, what the
chat reads and cannot do, where its model runs, and where to get jobwatch. The pictures are the real jobwatch page on
the made-up demo; the answer is the tour's canned one (ask_pip.py), so no model is called. The page is recorded as on
a Monday (AS_OF), so the demo's next interviews fall on weekdays.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import ask_pip  # noqa: E402
import short_art as art  # noqa: E402
import short_build as build  # noqa: E402
import short_page as page  # noqa: E402
import short_thumb  # noqa: E402
from screenshots import canned_chat  # noqa: E402  (ask_pip's imports put scripts/ on the path)

ADDRESS = "jobwatch.localhost:8765"
LINK = "github.com/vinayvobbili/jobwatch"
AS_OF = "2027-01-04"

NARRATION = {
    "hook": "Your job hunt can answer you.",
    "pip": "With jobwatch, just ask Pip. It's on every tab.",
    "answer": "Ask what's coming up. It answers from your own applications: interviews, and an offer to decide on.",
    "reads": "It reads your jobs, applications and resume. Applying and sending stay with you.",
    "where": "Run it on a model on your computer, or on Claude if you choose.",
    "end": "jobwatch is a free, open source job search tool.",  # the address is on the card, not spoken
}
HEADLINES = {
    "hook": "Your job hunt<br><b>can answer you.</b>",
    "pip": "Just<br><b>ask Pip.</b>",
    "answer": "Answers from<br><b>your own data.</b>",
    "reads": "It reads.<br><b>You send.</b>",
    "where": "You pick<br><b>the model.</b>",
}
POSES = {"hook": "cheering", "pip": "waving", "answer": "talking", "reads": "reading", "where": "curious"}
SECONDS = {"hook": 2.4, "pip": 3.6, "answer": 7.5, "reads": 5.0, "where": 4.0}

# The panel filling the card, its text drawn half again as large: it has to be read on a phone. The page is 720 x 643
# of its own pixels in the card (short_page.ZOOM), so 480 x 428 of the panel's.
BIG_CHAT = """.cd-pop { zoom: 1.5; left: 7px !important; top: 7px !important; right: auto !important;
  bottom: auto !important; width: 466px !important; height: 414px !important }
.cd-pop .cd-msg.cd-bot { font-size: 15px } .cd-pop .cd-hello-art { display: none }"""


def stickers(key: str) -> list:
    S = art.Sticker
    return {"hook": [S("\u2728 Just ask", "pink", 0.6)],
            "pip": [S("\U0001F4AC On every tab", "violet", 0.9)],
            "answer": [S("✓ Your interviews", "green", 3.5), S("Your offer", "violet", 5.0)],
            "reads": [S("✓ Reads", "green", 0.8), S("✕ Can't send", "orange", 2.4)],
            "where": [S("\U0001F4BB Your computer", "green", 0.9), S("or Claude", "violet", 2.2)]}[key]


SPEC = build.Spec(slug="jobwatch-short-05-ask-pip", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, seconds=SECONDS, poster=("answer", -0.3), address=ADDRESS,
                  rings={"pip": [("fab", 0.3, 1.5)], "where": [("where", 0.5)]},
                  tagline="Just ask Pip, in jobwatch!", end_headline="Your job hunt,<br><b>answered.</b>",
                  end_link=LINK, burn_captions=True, bed="spark",
                  thumbnail=short_thumb.Thumb("Ask Pip", ("anything about", "your job hunt"),
                                              "What's coming up?"))


def story(t: page.Take, seconds: dict) -> None:
    rec = t.rec
    canned_chat(ask_pip.reply(date.fromisoformat(AS_OF)), wait=0.5, every=0.09)
    rec.page.add_style_tag(content=BIG_CHAT)
    fab = rec.page.locator(".cd-fab")
    chat = rec.page.locator(".cd-pop")
    t.beat("hook")
    rec.hold(0.6)
    rec.wheel(260, at=(500, 450))
    t.hold_to(seconds["hook"])
    t.end()

    t.beat("pip")
    t.note("fab", fab)
    rec.point_at(fab)
    t.hold_to(1.5)
    rec.click(fab, after=0.6)
    chat.locator(".cd-suggest").wait_for(timeout=15000)
    t.hold_to(seconds["pip"])
    t.end()

    t.beat("answer")
    question = chat.get_by_role("button", name=ask_pip.QUESTION, exact=True)
    rec.point_at(question)
    rec.click(question, after=0.3)
    chat.get_by_text("Vandelay").first.wait_for(timeout=20000)  # the last line has arrived
    rec.page.mouse.move(1000, 20)
    t.hold_to(seconds["answer"])
    t.end()

    t.beat("reads")
    t.hold_to(seconds["reads"])
    t.end()

    t.beat("where")
    t.note("where", chat.locator(".cd-where").first)
    t.hold_to(seconds["where"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    return page.record_page(work, seconds, story, kind="more", start="interviews", dry=dry, as_of=AS_OF)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record, argv, __doc__)


if __name__ == "__main__":
    main()
