"""An application's form and the extension's side panel beside it, recorded as the browser shows them.

The side panel is not part of the page: the form's tab is narrower by its width, so jobwatch's "check" tags are laid
out inside the form, as in Chrome. Each is its own page (the panel pinned to the form's tab, as
chrome-extension/tools open it), recorded on its own and put side by side afterwards. One cursor crosses between them.
A render fails when either side's foot was not drawn; `python scripts/videos/beside.py CLIP.mp4` checks one by hand,
and `--try DIR` records idle takes to see whether the browser draws both whole.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

PANEL_WIDTH = 390
FPS = 25
TAB_STRIP = 87  # Chromium's tab strip and toolbar: a window this much taller leaves a tab exactly its viewport
PADDING = 128  # the grey Playwright puts where a page was not drawn
# The panel's card about reading postings in the background shows whenever it is paired; no scene uses it. Nothing
# else of the panel is changed.
CALM = "#auto-read { display: none !important; }"
HIDE_CURSOR = "() => window.__slMove && window.__slMove(-200, -200)"


class Beside:
    """The two recorders, and which of them the cursor is on (`page_side()` and `panel_side()` move it across)."""

    def __init__(self, form, panel):
        self.form, self.panel = form, panel
        self._on = form

    def _cross(self, to):
        if to is self._on:
            return to
        here = self._on
        width = here.page.viewport_size["width"]
        y = here._y if here._y >= 0 else here.page.viewport_size["height"] / 2
        if here._x >= 0:
            here.glide(width - 2 if to is self.panel else 2, y, seconds=0.3)
        here.page.evaluate(HIDE_CURSOR)
        to._x, to._y = (2.0 if to is self.panel else to.page.viewport_size["width"] - 2.0), y
        self._on = to
        return to

    def page_side(self):
        """The recorder for the form, the cursor now on it."""
        return self._cross(self.form)

    def panel_side(self):
        """The recorder for the side panel, the cursor now on it."""
        return self._cross(self.panel)

    @property
    def elapsed(self) -> float:
        return self.form.elapsed

    def hold(self, seconds: float) -> None:
        self._on.hold(seconds)

    def hold_until(self, seconds: float) -> None:
        self.hold(seconds - self.elapsed)


def join_filter(form: int, panel: int, height: int, size: tuple[int, int]) -> str:
    """ffmpeg's filter: each recording cut to its page (Playwright pads a small page to the recording's size), side by
    side with a hairline between, at `size`."""
    return (f"[0:v]fps={FPS},crop={form}:{height}:0:0[a];[1:v]fps={FPS},crop={panel}:{height}:0:0,"
            f"drawbox=x=0:y=0:w=1:h={height}:color=0xc9cbe0:t=fill[b];[a][b]hstack=shortest=1,"
            f"scale={size[0]}:{size[1]}:flags=lanczos,setsar=1[v]")


def taller(context, page, width: int, height: int) -> None:
    """Size the window `page` is in, leaving its viewport as it is (DevTools' call: no screen-size limit)."""
    session = context.new_cdp_session(page)
    window = session.send("Browser.getWindowForTarget")["windowId"]
    session.send("Browser.setWindowBounds", {"windowId": window, "bounds": {"width": width, "height": height}})
    session.detach()


def padded(row: bytes) -> bool:
    """Whether a row of RGB pixels is (nearly) all Playwright's padding grey: nothing was drawn there."""
    grey = sum(all(abs(c - PADDING) <= 6 for c in row[i:i + 3]) for i in range(0, len(row), 3))
    return grey >= 0.95 * (len(row) // 3)


def check_feet(clip: Path, split: float, at: float = 1.0) -> None:
    """Fail when the foot of the form (left of `split`, a fraction of the width) or of the panel was not drawn."""
    probe = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at}", "-i", str(clip), "-frames:v", "1", "-vf",
                            "crop=iw:2:0:ih-12", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           check=True, capture_output=True, timeout=60).stdout
    row = probe[:len(probe) // 2]
    cut = int(len(row) // 3 * split) * 3
    for side, pixels in (("form", row[:cut]), ("side panel", row[cut:])):
        if padded(pixels):
            raise RuntimeError(f"{clip.name}: the {side}'s foot was not recorded (a grey band)")


@contextmanager
def beside(demo, url: str, out: Path | None, *, view: tuple[int, int], size: tuple[int, int],
           panel_width: int = PANEL_WIDTH, shots: Path | None = None, settle: float = 1.2) -> Iterator[Beside]:
    """The form at `url` with the side panel beside it, `view` CSS pixels in all; on leaving, writes both side by side
    to `out` at `size`. demo: demo_running(extension=True). shots: screenshots after each action instead (a dry run).
    """
    import harness  # chrome-extension/tools, on the path since demo_running(extension=True)
    from extension import helper
    from slidecast.recorder import Recorder

    form_width, height = view[0] - panel_width, view[1]
    context = demo.browser
    helper(demo)  # open before the recording pages, so it never comes to the front during a take
    recorders = []

    def opened(name: str, width: int):
        page = context.new_page()
        rec = Recorder(page, check=False, shots=shots / name if shots else None)  # its clock starts with the page's
        page.set_viewport_size({"width": width, "height": height})
        page.emulate_media(color_scheme="light")
        recorders.append(rec)
        return rec

    failed = True
    try:
        form = opened("form", form_width)
        form.page.goto(url)
        form.page.wait_for_load_state("networkidle")
        tab = harness.tab_id_for(helper(demo), form.page.url)
        panel = opened("panel", panel_width)
        panel.page.goto(f"chrome-extension://{demo.stack.extension_id}/sidepanel.html?tab={tab}")
        # The tabs share one window, which each viewport also sizes, and a tab is drawn no taller than that window left
        # under its tab strip when the tab was last in front: that cut the foot off the form or the panel. So the window
        # is made to leave exactly the recorded height (more, and a smaller recording is shrunk to fit), and each
        # recorded tab takes a turn in front of it.
        taller(context, helper(demo), view[0], height + TAB_STRIP)
        for page in (form.page, panel.page, helper(demo)):
            page.bring_to_front()
            page.wait_for_timeout(150)
        panel.page.add_style_tag(content=CALM)
        panel.page.wait_for_timeout(int(settle * 1000))
        for rec in recorders:
            rec.begin()
        begun = form._begun
        panel._begun = begun  # both recordings are cut at the same moment
        yield Beside(form, panel)
        failed = False
    finally:
        videos = [rec.page.video for rec in recorders]
        for rec in recorders:
            if failed and rec.shots:
                rec.shot("failed")
            rec.page.close()
        if out is not None and not failed:
            with tempfile.TemporaryDirectory() as tmp:
                inputs: list[str] = []
                for i, (rec, video) in enumerate(zip(recorders, videos, strict=True)):
                    raw = Path(tmp) / f"{i}.webm"
                    shutil.copyfile(video.path(), raw)
                    inputs += ["-ss", f"{rec.started:.3f}", "-i", str(raw)]
                out.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex",
                                join_filter(form_width, panel_width, height, size), "-map", "[v]", "-c:v", "libx264",
                                "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(out)],
                               check=True, timeout=600)
                check_feet(out, form_width / view[0])


def try_takes(out: Path, takes: int) -> int:
    """Record the demo's form and panel sitting still, after an app page as in the tutorials, `takes` times; returns
    how many had a foot missing."""
    from common import SIDE_VIEW, demo_running
    from extension import form_url, prepare_suggestions
    from slidecast.recorder import Recorder

    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    cut = 0
    with demo_running(more=True, extension=True, record=raw) as demo:
        with Recorder.open(demo.browser, f"{demo.url}#queue", out / "app.mp4", pace=1.0) as rec:
            rec.hold(1.0)
        prepare_suggestions(demo)
        for take in range(1, takes + 1):
            try:
                with beside(demo, form_url(demo), out / f"{take:02d}.mp4", view=SIDE_VIEW, size=(1920, 1080)) as both:
                    both.hold(2.0)
                print(f"take {take}: whole", flush=True)
            except RuntimeError as exc:
                cut += 1
                print(f"take {take}: {exc}", flush=True)
    return cut


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Check side-by-side recordings: clips already made, or fresh idle takes.")
    ap.add_argument("clips", nargs="*", type=Path)
    ap.add_argument("--try", dest="folder", type=Path, metavar="DIR", help="record idle takes into DIR and check them")
    ap.add_argument("--takes", type=int, default=4)
    args = ap.parse_args(argv)
    if args.folder:
        if cut := try_takes(args.folder, args.takes):
            sys.exit(f"{cut} of {args.takes} takes were cut off")
        return
    from common import SIDE_VIEW

    for clip in args.clips:
        check_feet(clip, (SIDE_VIEW[0] - PANEL_WIDTH) / SIDE_VIEW[0])
        print(f"{clip}: both sides drawn to the foot")


if __name__ == "__main__":
    main()
