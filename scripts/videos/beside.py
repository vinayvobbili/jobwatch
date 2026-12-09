"""An application's form and the extension's side panel beside it, recorded as the browser shows them.

The side panel is not part of the page: the form's tab is narrower by its width, so jobwatch's "check" tags are laid
out inside the form, as in Chrome. Each is its own page (the panel pinned to the form's tab, as
chrome-extension/tools open it), recorded on its own and put side by side afterwards. One cursor crosses between them.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

PANEL_WIDTH = 390
FPS = 25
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
        # Every tab shares one window, and the one in front is drawn no taller than the window leaves under its tab
        # strip, which cut the panel's foot off. Behind another tab, each is drawn at its whole viewport.
        helper(demo).bring_to_front()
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
