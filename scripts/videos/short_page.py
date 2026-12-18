"""The pictures of a Short that is about jobwatch's own page: the real `jobwatch ui`, seeded with the made-up demo
(scripts/demo/seed.py) and served on a free port of its own, recorded in headless Chromium at the size the Short's card
shows (short_layout), the page zoomed so its text is drawn at the size it ends in.

    python scripts/videos/short_page.py     # nothing to run alone: a Short's module calls record_page()

A story is a function `story(take, seconds)` that marks its beats (`take.beat`, `take.end`) while it drives the page
with slidecast's Recorder (`take.rec`). The video is WORKDIR/page.mp4 and the marks are WORKDIR/marks.json, in the shape
short_build.plan() reads (the boxes in the card's pixels over short_layout.SCALE, as to_frame() expects).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import short_layout as layout  # noqa: E402
from build import HIDE_TAGS  # noqa: E402
from common import demo_running  # noqa: E402
from slidecast.recorder import Recorder  # noqa: E402

ZOOM = 1.4  # the page lays out at the card's width over this: 720 CSS px, a narrow desktop window
ZOOM_SCRIPT = ("document.addEventListener('DOMContentLoaded', () => "
               f"{{ document.documentElement.style.zoom = {ZOOM}; }});")
SETTLE = 1.2
# the page's toast would sit over the buttons the story presses (and say "Prepared ..." beside the headline)
NO_TOAST = ("document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); "
            "s.textContent = '#toast { display: none !important }'; document.head.append(s); });")


@dataclass
class Take:
    """The page's recorder and the beats marked on its clock."""

    rec: Recorder
    marks: list = field(default_factory=list)
    boxes: list = field(default_factory=list)
    stills: Path | None = None
    _beat: tuple | None = None

    @property
    def clock(self) -> float:
        return self.rec.elapsed

    def beat(self, key: str, focus: str = "page") -> None:
        self._beat = (key, focus, self.clock)

    def end(self) -> None:
        key, focus, start = self._beat
        self.marks.append({"key": key, "focus": focus, "start": round(start, 3), "end": round(self.clock, 3)})
        if self.stills:
            self.rec.shot(f"{len(self.marks):02d}-{key}")

    def look(self, name: str) -> None:
        """A still of the page now (a dry run only), to see where a story's steps stand."""
        if self.stills:
            self.rec.shot(name)

    def note(self, name: str, target) -> None:
        """A box of the page now showing (a locator or selector) that the Short rings."""
        box = self.rec._locator(target).bounding_box()
        scale = layout.SCALE
        self.boxes.append({"name": name, "at": round(self.clock, 3),
                           "box": {k: box[k] / scale for k in ("x", "y", "width", "height")}})

    def hold_to(self, seconds_into_beat: float) -> None:
        """Rest until this long after the beat began (an action that ran long leaves nothing to wait for)."""
        self.rec.hold(self._beat[2] + seconds_into_beat - self.clock)


def crop(src: Path, out: Path, start: float) -> None:
    """A Playwright recording as an MP4 from `start`, cut to the page."""
    w, h = layout.PAGE_PX
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(src), "-vf",
                    f"fps={layout.FPS},crop={w}:{h}:0:0,format=yuv420p", "-an", "-c:v", "libx264", "-crf", "14",
                    "-movflags", "+faststart", str(out)], check=True, timeout=600)


def _clock(when: datetime | None):
    """Python's clock (the seed's and the server's) running on from `when`; left alone without one."""
    if when is None:
        return nullcontext()
    import time_machine

    return time_machine.travel(when, tick=True)


def record_page(work: Path, seconds: dict, story: Callable, *, kind: str, start: str, prepare: Callable | None = None,
                dry: bool = False, as_of: str = "") -> dict:
    """Seed the demo (`kind`: "plain", "more" or "apply", as common.demo_running), open `start` (a tab) and run the
    story on it; returns what marks.json holds. `prepare(page)` runs off camera once the page has loaded.
    as_of (YYYY-MM-DD): the demo and the page take that morning as now. dry: stills."""
    work.mkdir(parents=True, exist_ok=True)
    raw = work / "raw"
    shutil.rmtree(raw, ignore_errors=True)
    raw.mkdir()
    size = {"width": layout.PAGE_PX[0], "height": layout.PAGE_PX[1]}
    when = datetime.fromisoformat(f"{as_of}T09:00:00").astimezone() if as_of else None
    with _clock(when), demo_running(more=kind == "more", applying=kind == "apply") as demo:
        options = {"viewport": size, "color_scheme": "light"}
        if not dry:
            options.update(record_video_dir=str(raw), record_video_size=size)
        context = demo.browser.new_context(**options)
        if when:
            context.clock.install(time=when)
        page = context.new_page()
        page.add_init_script(HIDE_TAGS)  # the model tags and the temp folder's path stay off camera
        page.add_init_script(ZOOM_SCRIPT)
        page.add_init_script(NO_TOAST)
        rec = Recorder(page, check=False)
        page.goto(f"{demo.url}#{start}")
        page.wait_for_load_state("networkidle")
        demo.hide_path(page)
        if prepare:
            prepare(page)
        page.wait_for_timeout(int(SETTLE * 1000))
        rec.begin()
        take = Take(rec, stills=work / "stills" if dry else None)
        if dry:
            rec.shots = take.stills
            take.stills.mkdir(parents=True, exist_ok=True)
        try:
            story(take, seconds)
        except Exception:
            if dry:  # what the page showed when the story broke
                rec.shot("failed")
            raise
        video, offset = page.video, rec.started
        context.close()
        if not dry:
            crop(Path(video.path()), work / "page.mp4", offset)
    marks = {"beats": take.marks, "boxes": take.boxes}
    (work / "marks.json").write_text(json.dumps(marks, indent=1))
    shutil.rmtree(raw, ignore_errors=True)
    return marks
