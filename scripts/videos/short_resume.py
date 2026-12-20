"""YouTube Short 3: "A tailored resume, and the ATS check". About 34 seconds, 1080 x 1920, narrated;
captions are the .vtt.

    python scripts/videos/short_resume.py build [--work DIR] [--out MP4] [--voice kokoro|silent] [--reuse-recording]
                                                  [--burn-captions]
    python scripts/videos/short_resume.py dry     # a still after each beat, to check the framing

The story: tweaking a resume for every posting (the hook), Prepare on a queued job, the tailored resume built from
confirmed facts, the keyword check with one term missing, and adding it. The pictures are the real jobwatch page and its
Prepare dialog on the made-up demo; what resume-kit and the checker would answer is canned (prepare_demo.py), so no
one's real resume is touched. Made-up data only (Initech, round figures).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import short_art as art  # noqa: E402
import short_build as build  # noqa: E402
import short_page as page  # noqa: E402
from apply_demo import COMPANY, TITLE  # noqa: E402

ADDRESS = "jobwatch.localhost:8765"

NARRATION = {
    "hook": "Tweaking your resume for every posting takes forever.",
    "prepare": "With jobwatch, press Prepare on a job you've queued.",
    "tailor": "It builds a resume tailored to that posting, from facts you've confirmed.",
    "check": "Then it checks the keywords a recruiter's search looks for. One is missing.",
    "add": "Add it, only if it's true, and the resume is rebuilt.",
    "end": "",  # the end card's chips (Free, Open source, On your computer) say it; the voice says only the tagline
}
HEADLINES = {
    "hook": "One resume.<br><b>Every posting.</b>",
    "prepare": "Press<br><b>Prepare.</b>",
    "tailor": "A resume<br><b>tailored to the job.</b>",
    "check": "The keyword<br><b>check.</b>",
    "add": "Add what's true.<br><b>Pass the check.</b>",
}
POSES = {"hook": "worried", "prepare": "eager", "tailor": "tinkering", "check": "detective", "add": "cheering"}
SECONDS = {"hook": 2.8, "prepare": 3.6, "tailor": 5.0, "check": 5.5, "add": 5.0}


def stickers(key: str) -> list:
    S = art.Sticker
    return {"hook": [S("✂ Tweak, again", "pink", 0.8)],
            "prepare": [S("\U0001F446 One press", "violet", 0.8)],
            "tailor": [S("\U0001F4C4 From your facts", "green", 1.2)],
            "check": [S("✓ Found", "green", 1.2), S("! Missing", "orange", 3.2)],
            "add": [S("＋ Add it", "violet", 0.8), S("✓ Passes", "green", 2.8)]}[key]


SPEC = build.Spec(slug="jobwatch-short-03-tailored-resume", narration=NARRATION, headlines=HEADLINES, poses=POSES,
                  stickers=stickers, rings={"prepare": [("prepare", 0.8)], "add": [("missing", 0.2, 1.6)]},
                  seconds=SECONDS, poster=("add", -1.5), address=ADDRESS,
                  tagline="A resume for every job, with jobwatch!", bed="bounce")


def queued_card(rec):
    title = rec.page.get_by_text(TITLE, exact=True)
    return rec.page.locator(".card").filter(has=title).filter(has_text=COMPANY).first


def step(rec, dialog, name: str):
    """The dialog's button for a step, once the step before has finished, scrolled to the middle of the dialog."""
    ready = dialog.locator(f"[data-run='{name}']:enabled")
    ready.wait_for(timeout=15000)
    ready.evaluate("el => el.scrollIntoView({ block: 'center', behavior: 'smooth' })")
    rec.hold(0.5)
    return ready


def story(t: page.Take, seconds: dict) -> None:
    rec = t.rec
    button = queued_card(rec).locator(".prepare-go").first
    t.beat("hook")
    button.scroll_into_view_if_needed(timeout=5000)
    t.hold_to(seconds["hook"])
    t.end()

    t.beat("prepare")
    t.note("prepare", button)
    rec.point_at(button)
    t.hold_to(1.8)
    rec.click(button, after=0.6)
    t.hold_to(seconds["prepare"])
    t.end()

    dialog = rec.page.locator(".prep-dialog")
    t.beat("tailor")
    tailor = step(rec, dialog, "tailor")
    rec.click(tailor, after=0.6)
    dialog.locator("[data-run='ats']:enabled").wait_for(timeout=15000)
    t.hold_to(seconds["tailor"])
    t.end()

    t.beat("check")
    check = step(rec, dialog, "ats")
    rec.click(check, after=0.6)
    found = dialog.get_by_text("7 of 8 real keywords").first
    found.wait_for(timeout=15000)
    found.evaluate("el => el.scrollIntoView({ block: 'center', behavior: 'smooth' })")
    rec.hold(1.2)
    t.note("found", found)
    open_pass = dialog.get_by_role("button", name="Keyword pass").first
    open_pass.evaluate("el => el.scrollIntoView({ block: 'center', behavior: 'smooth' })")
    rec.hold(0.7)
    rec.click(open_pass, after=0.8)
    t.look("pass")
    add = rec.page.get_by_role("button", name="Add Observability")  # the keyword pass opens over the dialog
    add.wait_for(timeout=15000)
    add.evaluate("el => el.scrollIntoView({ block: 'center', behavior: 'smooth' })")
    rec.hold(0.6)
    t.note("missing", add)
    t.hold_to(seconds["check"])
    t.end()

    t.beat("add")
    rec.click(add, after=0.6)
    t.hold_to(seconds["add"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    return page.record_page(work, seconds, story, kind="apply", start="queue", dry=dry)


def main(argv: list[str] | None = None) -> None:
    build.main(SPEC, record, argv, __doc__)


if __name__ == "__main__":
    main()
