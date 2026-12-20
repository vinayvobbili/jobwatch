"""What every video's scenes share: a seeded demo served by `jobwatch ui`, a scene (what is said, and what the
mouse does while it is said), and the timing that keeps a clip as long as its narration.

Everything is made up (Acme, Globex, Initech...): nothing reads a real watchlist, reaches a job board or calls a model.
"""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))  # screenshots.py, demo/seed.py

from demo import seed  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from screenshots import canned_chat, hide_folder, serving  # noqa: E402
from videos import apply_demo, prepare_demo  # noqa: E402

from jobwatch import localmodel  # noqa: E402

WORDS_PER_SECOND = 2.55  # Kokoro's af_heart, a little slower than it speaks, so a clip never ends before its line
LEAD = 0.6  # a beat before the voice has anything to look at
SPEECH_WPS = 3.0  # what af_heart really does (the problem card's 63 words took 21.3 s): for a card that must not linger


def seconds_to_say(text: str) -> float:
    """How long a narration takes, about: the clip is held at least this long."""
    return len(text.split()) / WORDS_PER_SECOND + LEAD


@dataclass
class Demo:
    """A served demo: its address, its watchlist folder, and the browser to record it in."""

    url: str
    folder: Path
    browser: object
    extra: dict = field(default_factory=dict)

    @property
    def stack(self):
        """The extension's demo stack (see demo_running(extension=True))."""
        return self.extra["stack"]

    def hide_path(self, page) -> None:
        hide_folder(page, self.folder.resolve())  # macOS: the page says /private/var/..., so that one first
        hide_folder(page, self.folder)


def problem_seconds(say: str, minimum: float = 7.0) -> float:
    """How long the problem card runs: about its narration at the voice's real pace. It is a floor, not a cap: if the
    voice runs longer, the card's last frame holds until it is done."""
    return max(minimum, len(say.split()) / SPEECH_WPS)


def cue_times(say: str, cues: tuple[str, ...] | list[str], lead: float = 0.3) -> list[float]:
    """When each cue phrase of a narration is spoken, about: seconds from its start, `lead` early so a card that
    takes a moment to land is in place as the words are said."""
    return [max(0.0, len(say[:say.index(cue)].split()) / SPEECH_WPS - lead) for cue in cues]


@dataclass
class Scene:
    """One narrated clip: open `start` (a tab, or a path in the page), say `say`, and do `run(rec, demo)` meanwhile."""

    say: str
    run: Callable | None = None
    start: str | Callable = "today"  # a tab ("today", "settings/ai"), a URL, or a function of the Demo giving one
    min_seconds: float = 0.0
    name: str = ""
    demo: str | None = None  # "plain", "more", "apply" or "empty": which demo it runs on (default: the video's)
    # a card instead of a recording: an animated page, shown for `seconds`. Or a function of (playwright, work folder)
    # that makes the page when the video is put together (a card holding close-ups taken then)
    html: str | Callable = ""
    seconds: float = 5.0
    side: bool = False  # an application's form with the side panel beside it (beside.py); `run` gets both recorders
    address: str = ""  # what the browser frame's address bar says (default: the app's, or the company form's if `side`)

    def url(self, demo: Demo) -> str:
        start = self.start(demo) if callable(self.start) else self.start
        return start if start.startswith("http") else f"{demo.url}#{start}"


TAGLINE = "Your job hunt shouldn't be a full-time job."
TURN_SAY = f"Meet jobwatch. {TAGLINE}"  # the turn from the problem to the product: named, then the tagline
SIDE_VIEW = (1280, 720)  # a form and the side panel: a smaller window than VIEW, so the form reads big


@dataclass
class Video:
    """A video: its title card, the problem it opens on, and the scenes of the walkthrough.

    name: the file stem (`jobwatch-demo`, `jobwatch-01-getting-started`). subtitle: under the title card's logo.
    problem_art: the opening's drawn pictures with their labels, and `problem_say` is its narration (context first,
    then the problem in one matter-of-fact beat); `problem_cues` are the phrases of that narration where each picture
    drops in. demo: which demo to seed (see demo_running), unless a scene says otherwise. extension: load the Chrome
    extension. max_seconds: the length this video must stay under. closing: the closing card's text (what to do now,
    what comes next, optionally the ways to install it and a line under them) and `closing_say` what the voice says
    over it. finale: for a video that ends on the shared "Less typing. More applying." card after the closing one,
    the line under its headline, and `finale_say` what the voice says over it.
    """

    name: str
    subtitle: str
    problem_art: list[tuple[str, str]]  # (a picture in pictures.PICTURES, its label of at most two words)
    problem_say: str
    scenes: list[Scene]
    # "plain", "more" (comps, contacts, interviews, a package), "apply" (more, with the job the video applies to queued:
    # apply_demo.py) or "empty" (first-run onboarding)
    demo: str = "plain"
    extension: bool = False
    max_seconds: float = 120.0
    problem_cues: tuple[str, ...] = ()
    problem_hero: str = ""  # a drawing for the first line (pictures.gears); else the first picture is there at once
    tagline: str = "Your job hunt shouldn't be a full-time job."  # on the turn card
    turn_say: str = ""  # what the voice says over it (default: "Meet jobwatch." and the tagline)
    closing: tuple = ("", "")
    closing_say: str = ""
    finale: str = ""
    finale_say: str = ""
    bed: str = "upbeat"  # its music (music.BPM names them); neighbouring videos get different ones

    @property
    def problem_intro(self) -> str:
        """The framing line said before the first picture drops in: the narration up to the first cue."""
        return self.problem_say[:self.problem_say.index(self.problem_cues[0])].strip() if self.problem_cues else ""

    @property
    def turn(self) -> str:
        return self.turn_say or f"Meet jobwatch. {self.tagline}"

    def kind(self, scene: Scene) -> str:
        return scene.demo or self.demo


# A 1280 x 720 page scaled to the 1080p frame: the app's text comes out 1.5 times its size (it was too small to read
# at 1.25), and the page still lays out as the desktop one.
VIEW = {"viewport": {"width": 1280, "height": 720}, "device_scale_factor": 1.5, "color_scheme": "light"}
VIDEO_SIZE = {"width": 1920, "height": 1080}  # the reel's frame; the capture is scaled up to it on saving
# Playwright records the viewport at its CSS size and never scales it up, so the recording is made at the viewport's
# size (a 1920x1080 record size left the 1536x864 page in a corner of a grey frame); Recorder scales it to VIDEO_SIZE.
RECORD_SIZE = dict(VIEW["viewport"])
assert RECORD_SIZE["width"] * VIDEO_SIZE["height"] == RECORD_SIZE["height"] * VIDEO_SIZE["width"], "aspect mismatch"
EXTENSION_TOOLS = SCRIPTS.parent / "chrome-extension" / "tools"


@contextmanager
def demo_running(more: bool = False, empty: bool = False, extension: bool = False, record: Path | None = None,
                 view: dict | None = None, applying: bool = False) -> Iterator[Demo]:
    """The demo seeded into a fresh folder and served on a free port, with Chromium ready.

    more: the tutorials' extra records (comps, contacts, interviews, a saved package). empty: no companies, so the
    page opens on first-run onboarding. extension: Chromium with the jobwatch extension loaded and paired to the
    extension's stand-in jobwatch (chrome-extension/tools), and the demo form and LinkedIn list pages served: the
    stack is `demo.stack`. record: a folder for the screen recordings (omit it for a dry run). view: the extension
    browser's viewport and scale, when not VIEW (the README's GIF records a smaller page, so its text stays big).
    The chat shows a canned reply and nothing calls a model or a board.
    """
    with tempfile.TemporaryDirectory(prefix="jobwatch-video-") as tmp:
        folder = Path(tmp) / "demo"
        if empty:
            folder.mkdir()
            (folder / "jobwatch.yaml").write_text(
                "companies: []\nfilters:\n  titles: []\ndisplay:\n  theme: light\nstate: state/state.db\n"
                "cache: cache\nfetch_every: off\n")
            config = folder / "jobwatch.yaml"
        else:
            config = seed.seed(folder, more=more or applying)
            if applying:
                apply_demo.stage(folder)
        canned_chat((SCRIPTS / "demo" / "chat-reply.md").read_text(encoding="utf-8"))
        # Settings shows the model the app itself suggests as running, never what this computer really serves.
        localmodel.running_model = lambda url, timeout=1.5: "Qwen3.5-9B-MLX-4bit"
        prepare_demo.stub()  # the Prepare dialog's resume, keyword check and letter are made up too
        with serving(config, band=False) as url, sync_playwright() as p:  # public recordings: no DEMO strip
            if not extension:
                browser = p.chromium.launch()
                try:
                    yield Demo(url=url, folder=folder, browser=browser)
                finally:
                    browser.close()
                return
            sys.path.insert(0, str(EXTENSION_TOOLS))
            import harness  # chrome-extension/tools: the demo forms, the stand-in jobwatch, Chromium with the extension

            options = dict(view or VIEW, expose_panel=True, fast_lists=True)  # a list is read in seconds on camera
            if record:
                options.update(record_video_dir=str(record), record_video_size=dict(options["viewport"]))
            with harness.demo_stack(p, **options) as stack:
                yield Demo(url=url, folder=folder, browser=stack.context, extra={"stack": stack})
