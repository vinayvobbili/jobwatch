"""The Fill Short's pictures: the real extension, on the demo form, recorded one page at a time.

    python scripts/videos/short_record.py WORKDIR [--dry]      # WORKDIR/form.mp4, panel.mp4 and marks.json

Headless Chromium with the real unpacked extension, paired to the stand-in jobwatch (chrome-extension/tools), on made-up
data: the Initech form, a made-up applicant, round figures. The form's tab and the side panel's page (pinned to that
tab, as beside.py does) are recorded side by side on one clock, each at the size the Short's card shows (short_layout),
so a beat is cut from whichever page it is about. The demo form's own Submit button shows a made-up confirmation;
nothing here touches a real site. `--dry` keeps a still after each beat instead of recording.

marks.json holds the beats (key, the page it is about, start and end on that clock) and the boxes worth a ring, in
the recorded page's CSS pixels.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import extension  # noqa: E402
import short_layout as layout  # noqa: E402
from beside import TAB_STRIP, taller  # noqa: E402
from common import EXTENSION_TOOLS, Demo  # noqa: E402
from slidecast.recorder import Recorder  # noqa: E402

sys.path.insert(0, str(EXTENSION_TOOLS))
import harness  # noqa: E402
import suggest_video as film  # noqa: E402

FORM = ("jobs.ashbyhq.com", "/initech/5d1a/application")
NEXT = ("jobs.ashbyhq.com", "/globex/7c2e/application")
EDITED = film.EDITED
NEXT_DRAFT = film.NEXT_DRAFT
CALM = "#auto-read { display: none !important; }"  # the panel's card about reading postings: not this story's
SETTLE = 1.2
SECONDS = {"hook": 3.0, "press": 3.6, "fill": 6.5, "why": 4.5, "edit": 8.0, "next": 5.0}  # at least this long; see short_fill


@dataclass
class Take:
    """The form's recorder and the panel's, one clock, and the beats marked on it."""

    demo: Demo
    form: Recorder
    panel: Recorder
    marks: list = field(default_factory=list)
    boxes: list = field(default_factory=list)
    _beat: tuple | None = None
    stills: Path | None = None

    @property
    def clock(self) -> float:
        return self.form.elapsed

    def beat(self, key: str, focus: str) -> None:
        self._beat = (key, focus, self.clock)

    def end(self) -> None:
        key, focus, start = self._beat
        self.marks.append({"key": key, "focus": focus, "start": round(start, 3), "end": round(self.clock, 3)})
        if self.stills:
            (self.form if focus == "form" else self.panel).shot(f"{len(self.marks):02d}-{key}")

    def note(self, name: str, box: dict) -> None:
        """A box of the page now showing (CSS pixels) that the Short rings, with the time it was seen."""
        self.boxes.append({"name": name, "at": round(self.clock, 3), "box": box})

    def hold_to(self, seconds_into_beat: float) -> None:
        """Rest until this long after the beat began (an action that ran long leaves nothing to wait for)."""
        self.form.hold(self._beat[2] + seconds_into_beat - self.clock)

    def tags(self) -> list:
        return extension.tags(self.demo, self.form)

    def tag(self, why: str) -> dict:
        found = [t for t in self.tags() if why in t["why"]]
        if not found:
            raise AssertionError(f"no tag says {why!r}")
        return found[0]


def box_of(tag: dict) -> dict:
    return {"x": tag["left"], "y": tag["top"], "width": tag["right"] - tag["left"],
            "height": tag["bottom"] - tag["top"]}


def hover(rec: Recorder, tag: dict, dx: float = 40) -> None:
    """Glide onto a tag, so its line shows (the popover is the tag's :hover)."""
    rec.glide(tag["left"] + dx, (tag["top"] + tag["bottom"]) / 2, seconds=0.7)


def scroll_above(rec: Recorder, element: str, room: float, seconds: float) -> None:
    """Scroll so `element` (an id) sits `room` CSS pixels under the top of the page."""
    rec.scroll(rec.page.evaluate("(id) => document.getElementById(id).getBoundingClientRect().top + scrollY",
                                 element) - room, seconds=seconds)


def story(t: Take, seconds: dict) -> None:
    """The beats, in order. `seconds` is how long each lasts (its narration and a breath)."""
    f, p = t.form, t.panel
    t.beat("hook", "form")  # the empty form, while the pain is named
    t.hold_to(seconds["hook"])
    t.end()

    t.beat("press", "panel")  # the one button, then the press
    button = p._locator("#lead-go").bounding_box()
    t.note("press", button)
    p.glide(button["x"] + button["width"] * 0.55, button["y"] + button["height"] * 0.5, seconds=1.1)
    t.hold_to(seconds["press"] - 1.0)
    p.click("#lead-go", after=0.1)
    t.end()

    t.beat("fill", "form")  # the sure answers go in, then the suggestions arrive, tagged
    f.page.wait_for_function("() => document.getElementById('_systemfield_email').value !== ''", timeout=20000)
    t.hold_to(2.2)
    extension.wait_for_tags(t.demo, f, 3)
    scroll_above(f, "sal", 60, 1.4)
    t.hold_to(seconds["fill"])
    t.end()

    t.beat("why", "form")  # the pay figure's tag, and the reason it carries
    f.glide(20, 20, seconds=0.3)
    pay = t.tag("midpoint")
    t.note("tag", box_of(pay))
    t.hold_to(0.6)
    hover(f, pay)
    t.hold_to(seconds["why"])
    t.end()

    # off camera: the one question jobwatch can't answer, answered before the edit
    f.page.evaluate("() => document.querySelector('._yesno_[data-name=flux] button:nth-child(2)').click()")
    f.page.mouse.move(5, 5)
    f.page.evaluate("() => window.__slMove && window.__slMove(-200, -200)")  # the drawn cursor leaves too
    f._x, f._y = -100.0, -100.0  # and the next glide starts from a corner, not from the tag
    f.page.wait_for_timeout(500)

    t.beat("edit", "form")  # your own version, then your own press of Submit
    scroll_above(f, "years", 190, 1.0)
    f.page.evaluate("() => { document.getElementById('years').value = ''; }")
    f.type("#years", EDITED, delay=0.03, after=0.3)
    t.hold_to(seconds["edit"] - 2.0)
    f.page.evaluate("() => { window.__thanksDelay = 1200; }")
    f.click("button[type=submit]", after=0.3)
    t.hold_to(seconds["edit"])
    t.end()

    # off camera: the next application, a while later, drafted from the edit
    t.demo.stack.server.draft_rules = {"how long have you been running production":
                                       (NEXT_DRAFT, f'Your earlier answer to "{film.YEARS_Q}": "{EDITED}"')}
    f.page.goto(t.demo.stack.url(*NEXT))
    f.page.wait_for_load_state("networkidle")
    p.page.reload()
    p.page.add_style_tag(content=CALM)
    p.page.wait_for_selector("#lead-go")
    p.page.evaluate("() => document.getElementById('lead-go').click()")
    extension.wait_for_tags(t.demo, f, 1)
    f.page.wait_for_timeout(600)

    t.beat("next", "form")
    scroll_above(f, "prod", 190, 0.8)
    hover(f, t.tags()[0])
    t.hold_to(seconds["next"])
    t.end()


def record(work: Path, seconds: dict, dry: bool = False) -> dict:
    """Record the story into `work`; returns what marks.json holds. dry: stills instead of videos."""
    from playwright.sync_api import sync_playwright

    work.mkdir(parents=True, exist_ok=True)
    raw = work / "raw"
    shutil.rmtree(raw, ignore_errors=True)
    raw.mkdir()
    # Playwright records the viewport at its pixel size and never scales it up, so the viewport is the card's size in
    # pixels and the pages are zoomed in Chrome (the Ctrl-plus a person presses): the text is drawn at its final size
    options = {"viewport": {"width": layout.PAGE_PX[0], "height": layout.PAGE_PX[1]}, "color_scheme": "light"}
    if not dry:
        options.update(record_video_dir=str(raw), record_video_size={"width": layout.PAGE_PX[0],
                                                                     "height": layout.PAGE_PX[1]})
    with sync_playwright() as p, harness.demo_stack(p, **options) as stack:
        demo = Demo(url="", folder=work, browser=stack.context, extra={"stack": stack})
        extension.prepare_suggestions(demo)
        extension.helper(demo).evaluate("() => chrome.storage.local.set({ autoDraft: true, hold: { pay: false,"
                                        " selfId: false } })")
        form = Recorder(stack.context.new_page(), check=False)
        form.page.emulate_media(color_scheme="light")
        form.page.goto(stack.url(*FORM))
        form.page.wait_for_load_state("networkidle")
        helper = extension.helper(demo)
        tab = harness.tab_id_for(helper, form.page.url)
        panel = Recorder(stack.context.new_page(), check=False)
        panel.page.emulate_media(color_scheme="light")
        panel.page.goto(f"chrome-extension://{stack.extension_id}/sidepanel.html?tab={tab}")
        panel.page.add_style_tag(content=CALM)
        panel.page.wait_for_selector("#lead-go")
        for page in (form.page, panel.page):
            helper.evaluate("([id, z]) => chrome.tabs.setZoom(id, z)",
                            [harness.tab_id_for(helper, page.url), layout.SCALE])
        # a tab is drawn no taller than the window left under its tab strip: make the window leave the whole page
        taller(stack.context, helper, layout.PAGE_PX[0], layout.PAGE_PX[1] + TAB_STRIP)
        for page in (form.page, panel.page, helper, form.page):  # each takes a turn in front, so both are drawn whole
            page.bring_to_front()
            page.wait_for_timeout(200)
        form.page.wait_for_timeout(int(SETTLE * 1000))
        form.begin()
        panel._begun = form._begun
        take = Take(demo, form, panel, stills=work / "stills" if dry else None)
        if dry:
            take.stills.mkdir(parents=True, exist_ok=True)
            form.shots = panel.shots = take.stills
        story(take, seconds)
        videos = [rec.page.video for rec in (form, panel)]
        offsets = [rec.started for rec in (form, panel)]
        for rec in (form, panel):
            rec.page.close()
        if not dry:
            for name, video, offset in zip(("form", "panel"), videos, offsets, strict=True):
                crop(Path(video.path()), work / f"{name}.mp4", offset)
    marks = {"beats": take.marks, "boxes": take.boxes}
    (work / "marks.json").write_text(json.dumps(marks, indent=1))
    shutil.rmtree(raw, ignore_errors=True)
    return marks


def crop(src: Path, out: Path, start: float) -> None:
    """A Playwright recording as an MP4 from `start`, cut to the page (it pads a recording the page doesn't fill)."""
    w, h = layout.PAGE_PX
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(src), "-vf",
                    f"fps={layout.FPS},crop={w}:{h}:0:0,format=yuv420p", "-an", "-c:v", "libx264", "-crf", "14",
                    "-movflags", "+faststart", str(out)], check=True, timeout=600)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work", type=Path)
    ap.add_argument("--dry", action="store_true", help="a still after each beat, no video")
    ap.add_argument("--seconds", default="", help="beat=seconds,... to override the beats' lengths")
    args = ap.parse_args(argv)
    seconds = dict(SECONDS)
    for pair in filter(None, args.seconds.split(",")):
        key, value = pair.split("=")
        seconds[key] = float(value)
    work = args.work.expanduser().resolve()
    started = time.monotonic()
    marks = record(work, seconds, args.dry)
    print(f"{len(marks['beats'])} beats in {time.monotonic() - started:.0f} s: {work / 'marks.json'}")
    for m in marks["beats"]:
        print(f"  {m['key']:6} {m['focus']:5} {m['start']:6.2f} - {m['end']:6.2f}")


if __name__ == "__main__":
    main()
