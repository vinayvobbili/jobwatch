"""The on-form suggestions video: a real Chrome window, the real unpacked extension and its real side panel.

    python chrome-extension/tools/suggest_video.py rehearse        # headless, now: a still per beat and a preview video
    chrome-extension/tools/record-suggestions-video                 # unattended, when nobody uses the Mac: the video

The story, about 90 seconds: press Fill this application, and the sure answers and jobwatch's suggestions go into the
application, each suggestion tagged on the form (green "From you", orange "Check"); hover a tag to see why (the pay
figure explains the posted range and the target); a green tag's source link opens the quoted story on jobwatch's page;
Looks right and Undo; the one question left, answered on the page, leaves the panel's "Need you"; the person presses
Submit, which jobwatch never does; What you sent, and an edit feeding the next draft. Pip,
jobwatch's mascot, carries the slides between the clips, with a prop for each idea.

`record` opens a real, visible Chrome window (real_chrome.py: Playwright's Chromium with the extension loaded unpacked,
its toolbar button pressed through Chrome's own Extensions.triggerAction) and films the window's part of the screen
with toolbelt's `screen-rec`, moving the real pointer to what it presses. It needs the Screen Recording permission for
the app it runs in, checked first without a prompt (`screen-rec check`); without it, it stops and says so. Each beat's
start and end go to marks.json beside raw.mp4. `assemble` cuts the beats out of raw.mp4, narrates them (Kokoro, the
house voice) between Pip's slides and writes the MP4. `rehearse` drives the same story headless, keeps a still per
beat and assembles a preview from the stills: nothing appears on screen and nothing is recorded.

Made-up data only: the fake jobwatch's Jordan Rivera, Initech, the demo form (demo/suggest.html), round pay figures.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import ctypes
import json
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import harness
import make_pip
import real_chrome
import store_assets
from demo_video import make_tts, sentence_lines

REPO_DIR = store_assets.REPO_DIR
sys.path.insert(0, str(REPO_DIR / "scripts"))
import pip_gallery  # noqa: E402

FPS = 30
POSTER_AT = 2.0  # seconds: the title slide, its name and headline in place
SIZE = real_chrome.WINDOW  # the window in points, and the video in pixels
FORM_PATH = ("jobs.ashbyhq.com", "/initech/5d1a/application")
OUT = REPO_DIR / "dist" / "store" / "jobwatch-on-form-suggestions.mp4"
SHOTS = ("screenshot-1-on-form.png", "screenshot-2-why.png", "screenshot-3-check.png")  # the store listing's
STORE_URL = "https://chromewebstore.google.com/detail/jobwatch-application-fill/abackmpdpfflgiaccgfkababjplgolfi"
REPO_URL = "github.com/vinayvobbili/jobwatch"
TAIL_PAD = 0.5
FORM_ZOOM = 1.5  # the application's tab, big enough to read in the video (the side panel stays at 100%)
LOCK = "screen"  # toolbelt serial's line for anything that films the screen (the attestq video takes it too)

# The pay figure and its reason, as jobwatch/paysuggest.py words them: the posting's range against the target.
PAY = 170000
PAY_WHY = "The posting's range is $150K to $190K, so I chose the midpoint, $170K, which is within your target."
PAY_PANEL = PAY_WHY + " It is at or over your floor of $140K."
ESSAY = ("Initech's platform team builds the road every product team ships on, and that is the work I like most. "
         "At Globex I moved 40 services onto one deploy pipeline and cut release time from a day to an hour.")

# What the voice says, beat by beat (spoken forms: the slides write "$150K", the voice says the words).
NARRATION = {
    "problem": "Every application asks the same things again.",
    "turn": "The jobwatch Chrome extension answers them right on the form, for you to check.",
    "open": "Open an application and click the jobwatch icon.",
    "start": "Its side panel has one button: Fill this application.",
    "fill": "With that one press, your sure answers go in.",
    "suggest": "For the rest, it suggests answers. Green says: From you. Orange says: Check.",
    "essay": "Long answers are drafted from your resume and stories.",
    "pay": "Your pay figure waits for your click: Put in form.",
    "why": "Hover a tag to see where its answer came from.",  # the line itself is on screen
    "source": "A green tag links to its source. One click, and there is your own story.",
    "keep": "Looks right keeps an answer. Undo empties the field.",
    "answer": "One question needs you. Answer it on the page, and it leaves the list.",
    "submit": "Then you press Submit. jobwatch never does.",
    # what autofill.submitted does: the form's answers kept with the job, the job marked applied
    "sent": "jobwatch keeps what you sent with the job, every answer.",
    # pastfacts: kept answers (edits included) back a later draft of a like question; never pay, legal or self-ID
    "usp": ("Change anything before you submit. jobwatch keeps your version, "
            "and uses it to draft your next application."),
    "end": "jobwatch is free, open source, and runs on your own computer.",
}
MIN_SECONDS = {"open": 4.5, "start": 5.5, "fill": 3.0, "suggest": 5.5, "pay": 5.5, "why": 5.0, "source": 7.0,
               "keep": 5.0, "answer": 6.0, "submit": 4.0}
CLIPS = ("open", "start", "fill", "suggest", "pay", "why", "source", "keep", "answer", "submit")
SOURCE_LINK = "Your story ↗"  # page.js's button on a green tag that quotes a story
# the made-up story behind that tag: its words hold the fake jobwatch's quote, so the page marks them
CITED_STORY = """\
- id: on-call
  title: Ran the on-call rotation at Globex
  did: I ran the on-call rotation for the platform team, wrote the runbooks and led the reviews after each incident.
  hard: Most pages came from one noisy deploy check, so I rebuilt it before touching the schedule.
  result: Night pages fell from about ten a week to two.
  skills: [Kubernetes, on-call]
"""


# --- Pip's slides ---------------------------------------------------------------------------------------------------

SLIDE_CSS = """
  html, body { margin: 0; width: __W__px; height: __H__px; overflow: hidden; }
  body { color: #f4f3ff; font: 15px/1.35 -apple-system, "SF Pro Display", system-ui, sans-serif;
         background: radial-gradient(1100px 640px at 88% -12%, #4b2bb8 0%, transparent 60%),
                     radial-gradient(900px 600px at -10% 112%, #1f3fb0 0%, transparent 55%), #0e0d1f;
         display: flex; align-items: center; justify-content: center; gap: 90px; }
  .glow { position: absolute; left: 18%; top: 50%; width: 760px; height: 560px; margin: -280px 0 0 -380px;
          background: radial-gradient(closest-side, rgb(176 92 246 / 0.34), transparent); filter: blur(34px); }
  .pip { position: relative; animation: pop .7s cubic-bezier(.2,1.4,.4,1) both; }
  .pip .mascot { width: 520px; height: auto; filter: drop-shadow(0 24px 40px rgb(0 0 0 / .45)); }
  .copy { position: relative; max-width: 900px; }
  h1 { margin: 0; font-size: 104px; line-height: 1.04; font-weight: 800; letter-spacing: -0.03em;
       animation: rise .7s .15s cubic-bezier(.2,.8,.2,1) both; }
  h1 b, .name b { background: __GRAD__; -webkit-background-clip: text;
                  color: transparent; }
  p { margin: 26px 0 0; font-size: 46px; color: #cfcbe8; animation: rise .7s .45s cubic-bezier(.2,.8,.2,1) both; }
  .chips { display: flex; flex-wrap: wrap; gap: 16px; margin-top: 40px; }
  .chips span { border: 2px solid rgb(185 168 255 / 0.5); color: #e6e0ff; border-radius: 999px; padding: 10px 26px;
                font-size: 34px; font-weight: 600; background: rgb(109 92 255 / 0.18);
                animation: rise .6s cubic-bezier(.2,.8,.2,1) both; }
  .chips span:nth-child(1) { animation-delay: .8s } .chips span:nth-child(2) { animation-delay: 1.4s }
  .chips span:nth-child(3) { animation-delay: 2.0s } .chips span:nth-child(4) { animation-delay: 2.6s }
  .name { display: flex; align-items: center; gap: 22px; font-size: 64px; font-weight: 800; margin-bottom: 24px;
          animation: rise .7s cubic-bezier(.2,.8,.2,1) both; }
  .name img { width: 84px; height: 84px; border-radius: 22px; background: #fff; padding: 6px;
              box-shadow: 0 0 50px rgb(176 92 246 / .55); }
  code { display: inline-block; margin-top: 34px; font: 600 34px ui-monospace, Menlo, monospace; color: #7ee2a8;
         background: rgb(0 0 0 / 0.35); border: 1px solid rgb(255 255 255 / 0.15); border-radius: 14px;
         padding: 12px 28px;
         animation: rise .7s .7s cubic-bezier(.2,.8,.2,1) both; }
  .shotwrap { position: relative; }
  .shot { display: block; width: 940px; border-radius: 22px; box-shadow: 0 30px 80px rgb(0 0 0 / .55);
          animation: rise .8s .3s cubic-bezier(.2,.8,.2,1) both; }
  .shotwrap .pip { position: absolute; right: -60px; top: calc(100% + 16px); }  /* under the picture, never on it */
  .shotwrap .pip .mascot { width: 220px; }
  body:has(.shotwrap) .copy { max-width: 680px; }
  body:has(.shotwrap) h1 { font-size: 88px; }
  @keyframes rise { from { opacity: 0; transform: translateY(40px); } to { opacity: 1; transform: none; } }
  @keyframes pop { from { opacity: 0; transform: scale(.6) rotate(-6deg); } to { opacity: 1; transform: none; } }
"""


@dataclass
class Slide:
    key: str
    pose: str  # one of Pip's poses (jobwatch/static/index.html's PIP_MOODS; the props are PIP_STAND_INS' poses)
    headline: str  # HTML: <b> marks the key phrase, in the accent gradient
    line: str = ""
    chips: tuple = ()
    seconds: float = 4.0  # how long its animation plays; the last frame holds while the voice finishes
    name: bool = False  # the logo and the name above the headline
    code: str = ""
    shot: bool = False  # a picture of jobwatch's page (assemble's sent.png) stands where Pip does


SLIDES = {
    "title": Slide("title", "launching", "Answers on the form.", "You check them. You press Submit.", name=True,
                   seconds=2.5),
    "problem": Slide("problem", "drizzle", "Same questions.<br><b>Every form.</b>", "",
                     ("Your details", "Your pay", "Why us?"), seconds=3.5),
    "turn": Slide("turn", "letter", f"{store_assets.wordmark()} fills them in.",
                  "Right on the form, tagged for you to check.", seconds=4.0),  # the headline names it
    "sent": Slide("sent", "peering", "Kept under<br><b>What you sent</b>.", "Every answer, with the job.",
                  seconds=3.5, shot=True),
    "end": Slide("end", "floating", "Less typing.<br><b>More applying.</b>", "Your edits teach the next draft.", (),
                 seconds=4.5, name=True,
                 code=REPO_URL),
}


def slide_html(slide: Slide, size=SIZE, shot: Path | None = None) -> str:
    """One of Pip's slides: Pip in a pose with a prop on the left, one idea in big type on the right. With `shot` (a
    picture of jobwatch's page) the idea is on the left and the picture on the right, Pip peering at it."""
    page = make_pip.page_text()
    drawing = make_pip.script(page)
    icon = store_assets.data_uri(harness.EXTENSION_DIR / "icons" / "icon128.png")
    name = f'<div class="name"><img src="{icon}" alt="">{store_assets.wordmark()}</div>' if slide.name else ""
    chips = "".join(f"<span>{c}</span>" for c in slide.chips)
    css = (SLIDE_CSS.replace("__W__", str(size[0])).replace("__H__", str(size[1]))
           .replace("__GRAD__", store_assets.NAME_GRAD))
    copy = f"""<div class="copy">{name}<h1>{slide.headline}</h1>{f'<p>{slide.line}</p>' if slide.line else ''}
{f'<div class="chips">{chips}</div>' if chips else ''}{f'<code>{slide.code}</code>' if slide.code else ''}</div>"""
    if shot:
        stage = (f'{copy}<div class="shotwrap"><img class="shot" src="{store_assets.data_uri(shot)}" alt="">'
                 f'<div class="pip" id="pip"></div></div>')
    else:
        stage = f'<div class="pip" id="pip"></div>{copy}'
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{pip_gallery.tokens(page)}
{make_pip.rules(page)}{css}</style></head><body class="dark"><div class="glow"></div>
{stage}
<script>{drawing}
document.getElementById("pip").append(mascot({json.dumps(slide.pose)}, {300 if shot else 520}));
</script></body></html>"""


def slide_stills(work: Path) -> list[Path]:
    """Each slide once its animation is done, to check by eye (the "What you sent" one only with sent.png there)."""
    from playwright.sync_api import sync_playwright

    done = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for key, slide in SLIDES.items():
                if slide.shot and not (work / "sent.png").is_file():
                    continue
                page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
                page.set_content(slide_html(slide, shot=work / "sent.png" if slide.shot else None))
                page.wait_for_timeout(int((slide.seconds + 1) * 1000))
                done.append(work / f"slide-{key}.png")
                page.screenshot(path=str(done[-1]))
                page.close()
        finally:
            browser.close()
    return done


# --- the pointer on the real screen ---------------------------------------------------------------------------------

class Pointer:
    """Moves the real mouse pointer so the recording shows it gliding to what is pressed. Clicks and hovers themselves
    go through Playwright."""

    def __init__(self, enabled: bool):
        self.cg = None
        self.at = None
        self.events = False
        if enabled:
            with contextlib.suppress(OSError):
                self.cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
                self.cg.CGWarpMouseCursorPosition.argtypes = [Point]
                self.cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
                self.cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, Point, ctypes.c_uint32]
                self.cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
                self.cg.CFRelease.argtypes = [ctypes.c_void_p]
                ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
                ax.AXIsProcessTrusted.restype = ctypes.c_bool
                # with Accessibility, a real "mouse moved" event: Chrome then knows where the pointer is (a warp alone
                # leaves a toolbar tooltip up long after the pointer moved on). Moves only, never a click.
                self.events = bool(ax.AXIsProcessTrusted())

    def _move(self, x: float, y: float) -> None:
        if self.events:
            event = self.cg.CGEventCreateMouseEvent(None, 5, Point(x, y), 0)  # kCGEventMouseMoved
            if event:
                self.cg.CGEventPost(0, event)  # kCGHIDEventTap
                self.cg.CFRelease(event)
                return
        self.cg.CGWarpMouseCursorPosition(Point(x, y))

    def glide(self, x: float, y: float, seconds: float = 0.7) -> None:
        if self.cg is None:
            return
        x0, y0 = self.at or (x - 200, y + 120)
        steps = max(1, round(seconds * 60))
        for i in range(1, steps + 1):
            t = i / steps
            e = t * t * (3 - 2 * t)
            self._move(x0 + (x - x0) * e, y0 + (y - y0) * e)
            time.sleep(seconds / steps)
        self.at = (x, y)


class Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


# --- the story, driven in the real window ---------------------------------------------------------------------------

@dataclass
class Director:
    """Drives the story and keeps time: `beat` starts a narrated piece, `end` holds it until its voice is done."""

    win: object
    form: object
    durations: dict
    live: bool
    stills: Path | None = None
    zoom: float = FORM_ZOOM  # the form's tab; the panel stays at 100%
    panel: object = None
    cover: object = None  # a tab opened over the form (the cited story): what a still shows meanwhile
    marks: list = field(default_factory=list)
    t0: float = 0.0
    pointer: Pointer = None
    _beat: tuple = None

    def now(self) -> float:
        return time.monotonic() - self.t0

    def beat(self, key: str) -> None:
        self._beat = (key, self.now())

    def hold(self, seconds: float) -> None:
        if self.live:
            time.sleep(seconds)
        else:
            self.form.wait_for_timeout(min(seconds, 0.3) * 1000)

    def end(self) -> None:
        key, start = self._beat
        if self.live:
            left = start + self.durations[key] - self.now()
            if left > 0:
                time.sleep(left)
        self.marks.append({"key": key, "start": round(start, 3), "end": round(self.now(), 3)})
        if self.stills is not None:
            self.still(self.stills / f"{key}.png")

    def still(self, path: Path) -> None:
        """The form and the side panel side by side at the window's size: what the recording shows at this moment."""
        from PIL import Image

        shots = []
        for page in (self.cover,) if self.cover else (self.form, self.panel):
            if page is not None:
                target = path.with_suffix(f".{len(shots)}.png")
                page.screenshot(path=str(target))
                shots.append(target)
        frame = Image.new("RGB", SIZE, "#dfe1ea")
        x = 0
        for i, shot in enumerate(shots):
            with Image.open(shot) as im:
                im = im.convert("RGB")  # in device pixels: screen points at 1x, whatever the tab's zoom
                w = im.width
                h = im.height
                if i == 1:
                    x = SIZE[0] - w
                frame.paste(im, (x, SIZE[1] - h))
            shot.unlink()
        frame.save(path)

    # where things are on the screen, in points
    def _origin(self, page) -> tuple:
        b = self.win.bounds(self.form)
        z = self.zoom_of(page)
        inner = page.evaluate("() => [innerWidth, innerHeight]")
        left = b["left"] + (b["width"] - inner[0] * z if page is self.panel else 0)
        return left, b["top"] + b["height"] - inner[1] * z

    def zoom_of(self, page) -> float:
        return self.zoom if page is self.form else 1.0

    def point(self, page, box: dict, seconds: float = 0.7) -> tuple:
        """Glide the real pointer to the middle of `box` (CSS pixels in `page`); returns the box's middle in CSS."""
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        if self.live:
            ox, oy = self._origin(page)
            z = self.zoom_of(page)
            self.pointer.glide(ox + cx * z, oy + cy * z, seconds)
        return cx, cy

    def click(self, page, selector: str, after: float = 0.6) -> None:
        loc = page.locator(selector).first
        loc.scroll_into_view_if_needed()
        self.point(page, loc.bounding_box())
        loc.click()
        if page is self.panel:  # the panel redraws under a resting pointer: it would sit on text as an I-beam
            self.park()
        self.hold(after)

    def park(self, seconds: float = 0.6) -> None:
        """Glide the pointer off what is being shown, to the empty margin between the form and the side panel."""
        if not self.live:
            return
        b = self.win.bounds(self.form)
        right = self._origin(self.panel)[0] if self.panel is not None else b["left"] + b["width"] - 400
        self.pointer.glide(right - 150, b["top"] + b["height"] * 0.62, seconds)

    def tags(self) -> list:
        return tags(self.win, self.form)

    def tag(self, why: str) -> dict:
        return tag(self.win, self.form, why)

    def scroll_form(self, selector: str, block: str = "center", seconds: float = 0.9) -> None:
        """Ease the form so `selector` is at `block`, as a person scrolls."""
        target = self.form.locator(selector).first.evaluate(
            "(e, block) => { const r = e.getBoundingClientRect(); const y = scrollY + r.top;"
            " return block === 'start' ? y - 90 : y - innerHeight / 2 + r.height / 2; }", block)
        start = self.form.evaluate("() => scrollY")
        steps = max(1, round(seconds * 30))
        for i in range(1, steps + 1):
            t = i / steps
            self.form.evaluate("(y) => scrollTo(0, y)", start + (target - start) * t * t * (3 - 2 * t))
            if self.live:
                time.sleep(seconds / steps)


# The filmed panel without the card about reading postings in the background, which this story doesn't use (it shows
# whenever the panel is paired). Nothing else of the panel is changed.
PANEL_CALM = """() => { const s = document.createElement('style'); s.id = 'film-calm';
  s.textContent = '#auto-read { display: none !important; }'; document.head.append(s); }"""

# A spotlight on one element of the panel: the rest dims, the element is ringed. "" takes it away.
SPOTLIGHT = """(sel) => {
  const old = document.getElementById('film-spot');
  if (!sel) { if (old) { old.style.opacity = '0'; setTimeout(() => old.remove(), 500); } return; }
  const r = document.querySelector(sel).getBoundingClientRect();
  const spot = old || Object.assign(document.createElement('div'), { id: 'film-spot' });
  Object.assign(spot.style, { position: 'fixed', left: `${r.left - 8}px`, top: `${r.top - 8}px`,
    width: `${r.width + 16}px`, height: `${r.height + 16}px`, borderRadius: '14px', pointerEvents: 'none',
    zIndex: 2147483647, outline: '3px solid #8b5cf6', outlineOffset: '0',
    boxShadow: '0 0 0 9999px rgb(20 14 48 / .58), 0 0 32px 8px rgb(139 92 246 / .55)',
    opacity: '0', transition: 'opacity .5s' });
  document.body.append(spot);
  requestAnimationFrame(() => { spot.style.opacity = '1'; });
}"""


def wait_until(page, test, timeout: float = 30, what: str = "the page") -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if test():
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"timed out waiting for {what}")


def story(d: Director) -> None:
    """The beats the clips are cut at, in order."""
    form, win = d.form, d.win
    d.beat("open")
    d.hold(0.8)
    if d.live:  # toward the toolbar's pinned icon, at its right end; pressed before its tooltip shows
        b = win.bounds(form)
        d.pointer.glide(b["left"] + b["width"] - 148, b["top"] + 62, 0.8)
    d.panel = win.press_toolbar_button(form)
    d.park(0.5)  # off the icon at once: its tooltip ("Allowed to read and change...") would cover the panel
    d.panel.emulate_media(color_scheme="light")
    d.panel.evaluate(PANEL_CALM)
    d.panel.wait_for_selector("#lead-go")
    d.hold(0.6)
    d.end()

    d.beat("start")  # one button, in the spotlight, long enough to take in
    d.panel.evaluate(SPOTLIGHT, "#lead-go")
    d.hold(3.8)
    if d.stills is not None:  # a rehearsal's look at the spotlight itself
        d.still(d.stills / "start-spot.png")
    d.panel.evaluate(SPOTLIGHT, "")
    d.hold(0.4)
    d.click(d.panel, "#lead-go")
    d.panel.wait_for_selector(".row", state="attached", timeout=20000)
    d.end()

    d.beat("fill")  # that one press fills: no second click
    wait_until(form, lambda: form.input_value("#_systemfield_email") != "", what="the sure answers")
    d.hold(0.6)
    d.end()

    d.beat("suggest")
    if d.panel.locator("#suggest-always").count():  # asked once, saying what goes to which AI
        d.hold(0.8)
        d.click(d.panel, "#suggest-always")
    wait_until(form, lambda: len(d.tags()) >= 3, timeout=40, what="the suggestions on the form")
    d.scroll_form("#sal", "start", 1.4)
    d.hold(0.6)
    d.end()

    d.beat("pay")  # Settings > Wait for my click, Pay ticked (the default): the figure waits on the panel's card
    d.panel.locator("#waiting .put").first.scroll_into_view_if_needed()
    d.point(d.panel, d.panel.locator("#waiting .wrow").first.bounding_box(), 0.7)
    d.hold(1.0)
    d.click(d.panel, "#waiting .put", after=0.4)
    wait_until(form, lambda: form.input_value("#sal") == str(PAY), what="the pay figure, put in")
    d.hold(0.8)
    d.end()

    d.beat("why")
    pay = d.tag("midpoint")
    box = {"x": pay["left"], "y": pay["top"], "width": min(140, pay["right"] - pay["left"]),
           "height": pay["bottom"] - pay["top"]}
    x, y = d.point(form, box, 0.8)
    form.mouse.move(x, y)  # the popover is the tag's :hover
    d.hold(1.0)
    d.end()

    def pick(says):  # the essay's tag quotes no fact; the others say what they are based on
        return next(t for t in d.tags() if (says in t["why"] if says else
                                            "Based on" not in t["why"] and "midpoint" not in t["why"]))

    def over(box):  # the real pointer and the page's, to the middle of a box
        x, y = d.point(form, box, 0.6)
        form.mouse.move(x, y)
        return x, y

    def words(t):
        return {"x": t["left"], "y": t["top"], "width": t["right"] - t["left"], "height": t["bottom"] - t["top"]}

    d.beat("source")  # the green tag's link to what it quotes, opened on jobwatch's page in a new tab
    form.mouse.move(5, 5)
    d.scroll_form("#why", "start", 1.0)
    over(words(pick("on-call")))
    d.hold(1.2)
    link = (pick("on-call").get("boxes") or {}).get(SOURCE_LINK)
    if not link:
        raise AssertionError("the green tag shows no source link")
    x, y = over(link)
    with win.context.expect_page(timeout=15000) as opened:
        form.mouse.click(x, y)
    story_page = opened.value
    story_page.emulate_media(color_scheme="light")
    story_page.wait_for_selector(".story-dialog mark", timeout=15000)
    d.park(0.5)
    d.hold(3.0)
    d.cover = story_page
    d.end()
    d.cover = None
    story_page.close()
    form.bring_to_front()

    d.beat("keep")
    form.mouse.move(5, 5)

    for label, says in (("Looks right", None), ("Undo", "on-call")):
        tag = pick(says)
        # over the tag first: its buttons show only on hover
        x, y = d.point(form, {"x": tag["left"], "y": tag["top"], "width": tag["right"] - tag["left"],
                              "height": tag["bottom"] - tag["top"]}, 0.7)
        form.mouse.move(x, y)
        d.hold(0.7)
        b = (pick(says).get("boxes") or {}).get(label)
        if not b:
            raise AssertionError(f"the tag's {label} button isn't showing")
        x, y = d.point(form, b, 0.4)
        form.mouse.move(x, y)
        form.mouse.click(x, y)
        d.hold(1.4)
    d.end()

    d.beat("answer")  # the one question jobwatch can't answer: answered on the page, it leaves "Need you"
    form.mouse.move(5, 5)
    d.scroll_form("button[type=submit]", "center", 1.0)
    d.panel.locator("#blanks").first.scroll_into_view_if_needed()
    d.panel.evaluate(SPOTLIGHT, "#blanks")
    d.hold(1.8)
    if d.stills is not None:
        d.still(d.stills / "answer-need.png")
    d.panel.evaluate(SPOTLIGHT, "")
    d.click(form, "._yesno_[data-name=flux] button:nth-child(2)", after=0.2)
    wait_until(form, lambda: d.panel.evaluate("() => document.getElementById('blanks').hidden"),
               what="the answered question leaving Need you")
    line = d.panel.locator("#summary-line")
    line.evaluate("(e) => { e.style.transition = 'box-shadow .5s'; e.style.borderRadius = '10px';"
                  " e.style.boxShadow = '0 0 0 3px #8b5cf6, 0 0 28px 6px rgb(176 92 246 / .45)'; }")
    d.hold(1.4)
    d.end()

    d.beat("submit")
    d.panel.evaluate("() => { const e = document.getElementById('summary-line'); if (e) e.style.boxShadow = ''; }")
    form.evaluate("() => { window.__thanksDelay = 1500; }")
    d.click(form, "button[type=submit]", after=0.4)
    d.park(0.6)
    wait_until(form, lambda: form.evaluate("() => window.__submits") == 1, what="the person's Submit")
    d.hold(1.4)
    d.end()


def in_page_world(win, form, call: str, *args):
    """JWPage.<call>(...args) in page.js's own world on the form's tab (the tags' roots are closed to everything else),
    through the extension's service worker (no tab opens), as the end-to-end tests do."""
    return win.tab_call(form, "async (tab, call, args) => (await chrome.scripting.executeScript({"
                              " target: { tabId: tab }, func: (c, a) => globalThis.JWPage[c](...a),"
                              " args: [call, args] }))[0].result",
                        call, list(args))


def tags(win, form) -> list:
    """The suggestion tags on the form, as drawn: where, why, and where each of their buttons is."""
    return in_page_world(win, form, "tags") or []


def tag(win, form, why: str) -> dict:
    found = [t for t in tags(win, form) if why in t["why"]]
    if not found:
        raise AssertionError(f"no tag says {why!r}")
    return found[0]


def fill_and_suggest(win, form, panel, click) -> None:
    """Fill this application (one press reads the form and fills it), and (asked once) Yes, always: the sure answers
    and the suggestions go in."""
    click(panel, "#scan")
    wait_until(form, lambda: form.input_value("#_systemfield_email") != "", what="the sure answers")
    if panel.locator("#suggest-always").count():
        click(panel, "#suggest-always")
    try:
        wait_until(form, lambda: len(tags(win, form)) >= 4, timeout=40, what="the suggestions on the form")
    except AssertionError as exc:  # say what the panel and the form show instead
        shown = panel.evaluate("() => document.body.innerText.replace(/\\s+/g, ' ').slice(0, 600)")
        raise AssertionError(f"{exc}: {len(tags(win, form))} tags; the panel says: {shown}") from None


def prepare(win, hold_pay: bool = False) -> None:
    """The fake jobwatch's answers for this story: the pay figure and its reason, a drafted essay that reads like one,
    suggestions written by a model on this computer, and suggestions turned on. hold_pay: Settings > Wait for my click
    as it comes (Pay ticked: the figure waits on the panel's card for Put in form), for the film; the still pictures
    untick it, so the figure goes in with Fill."""
    win.server.pay = {"value": PAY, "why": PAY_WHY, "panel": PAY_PANEL}
    win.server.draft_answer = ESSAY
    win.server.draft_rules = {"how many years": YEARS_DRAFT}
    win.server.draft_delay = 0.6  # a model takes a moment: the progress line shows
    win.server.tailored, win.server.auto_draft = True, False  # the job's own resume, which the one press attaches
    win.worker.evaluate("(pay) => chrome.storage.local.set({ autoDraft: true, hold: { pay, selfId: false } })",
                        hold_pay)


def essay_stills(work: Path, playwright) -> list:
    """The essay question close up, from the real extension in a headless window on the demo form: empty, then
    with the answer drafted from the made-up person's resume and stories and its tag, then that tag hovered, saying
    what the draft is. Each moment twice, at twice the pixels: the form close up, and the side panel beside it (the
    panel stays in frame while the answers land). Returns [(form, panel)] for the essay's beat."""
    names = ("essay-empty.png", "essay-drafted.png", "essay-why.png")
    with real_chrome.open_window(playwright, headless=True, window=SIZE, zoom=1.0) as win:
        prepare(win)
        form = win.context.pages[0]
        form.emulate_media(color_scheme="light")
        form.goto(win.url(*FORM_PATH))
        cdp = form.context.new_cdp_session(form)
        panel = win.press_toolbar_button(form)
        panel.emulate_media(color_scheme="light")
        panel.evaluate(PANEL_CALM)
        panel.wait_for_selector("#scan")

        def shot(name, wait=700):
            pair = form_shot(name, wait)
            side = work / name.replace(".png", "-panel.png")
            panel.screenshot(str(side), scale=2)
            return pair, side

        def form_shot(name, wait):
            form.wait_for_timeout(wait)
            # the question, its box, and room below for the tag's line, drawn at twice the pixels (DevTools' own
            # capture: the layout, and so the tags, stay as they are)
            box = form.evaluate("""() => {
                const f = document.getElementById('why'), r = f.getBoundingClientRect();
                const top = (f.labels[0] || f).getBoundingClientRect().top;
                return {x: r.left - 28 + scrollX, y: top - 28 + scrollY, width: r.width + 460,
                        height: r.bottom - top + 150, scale: 2}; }""")
            png = cdp.send("Page.captureScreenshot", {"format": "png", "clip": box})["data"]
            (work / name).write_bytes(base64.b64decode(png))
            return work / name

        def centre():
            form.evaluate("() => document.getElementById('why').scrollIntoView({block: 'center'})")

        centre()
        shots = [shot(names[0])]
        fill_and_suggest(win, form, panel, lambda page, sel: page.locator(sel).first.click())
        form.mouse.move(5, 5)
        centre()
        shots.append(shot(names[1]))
        essay = next(t for t in tags(win, form) if "Based on" not in t["why"] and "midpoint" not in t["why"])
        form.mouse.move(essay["left"] + 40, (essay["top"] + essay["bottom"]) / 2)
        shots.append(shot(names[2], wait=900))
    return shots


ESSAY_CSS = """
  html, body { margin: 0; width: __W__px; height: __H__px; overflow: hidden; background: #0e0d1f;
               display: flex; align-items: center; justify-content: center; gap: 44px; }
  .stack { position: relative; }
  .form { width: 1340px; } .panel { height: 1100px; }
  .stack img { display: block; border-radius: 22px; box-shadow: 0 30px 80px rgb(0 0 0 / .55); }
  .form img { width: 100%; } .panel img { height: 100%; }
  .stack img + img { position: absolute; inset: 0; opacity: 0; animation: show .5s both; }
  .stack img:nth-child(2) { animation-delay: 1.4s; } .stack img:nth-child(3) { animation-delay: 3.2s; }
  @keyframes show { to { opacity: 1; } }
"""


def essay_html(stills: list, size=SIZE) -> str:
    """The essay's beat: the question empty, the drafted answer coming in with its tag, then the tag's line, with
    the side panel beside the form all the while."""
    css = ESSAY_CSS.replace("__W__", str(size[0])).replace("__H__", str(size[1]))

    def stack(kind, paths):
        return f'<div class="stack {kind}">' + "".join(
            f'<img src="{store_assets.data_uri(p)}" alt="">' for p in paths) + "</div>"

    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body>'
            f'{stack("form", [f for f, _ in stills])}{stack("panel", [p for _, p in stills])}</body></html>')


YEARS_Q = "How many years have you run production systems?"
YEARS_DRAFT = ("5 years", "ran production systems for five years")  # drafted, with the resume's line behind it
EDITED = "Six years, the last two leading the on-call rotation"  # the person's own version, before Submit
NEXT_PATH = ("jobs.ashbyhq.com", "/globex/7c2e/application")  # the next application, a while later
NEXT_DRAFT = "Six years; for the last two I have led the on-call rotation"  # drafted from the edit, not pasted


def crop(form, cdp, selector: str, out: Path, below: int = 150, right: int = 460) -> Path:
    """`selector`'s question close up (its label, the box, room for its tag and line), at twice the pixels, through
    DevTools' own capture (the layout, and so the tags, stay as they are)."""
    box = form.evaluate("""([sel, below, right]) => {
        const f = document.querySelector(sel), r = f.getBoundingClientRect();
        const top = (f.labels && f.labels[0] || f).getBoundingClientRect().top;
        return {x: r.left - 28 + scrollX, y: top - 28 + scrollY, width: r.width + 56 + right,
                height: r.bottom - top + below, scale: 2}; }""", [selector, below, right])
    out.write_bytes(base64.b64decode(cdp.send("Page.captureScreenshot", {"format": "png", "clip": box})["data"]))
    return out


def edit_stills(work: Path, playwright) -> list:
    """Your edit feeds the next draft, from the real extension in a headless window: a short answer drafted on the
    Initech form, the person's own version typed over it before Submit, and, on a later application (Globex) asking
    the same thing in other words, the draft taken from that version, its tag naming the earlier answer as
    pastfacts.source does. Returns the three close-ups."""
    with real_chrome.open_window(playwright, headless=True, window=SIZE, zoom=1.0) as win:
        prepare(win)
        form = win.context.pages[0]
        form.emulate_media(color_scheme="light")
        form.goto(win.url(*FORM_PATH))
        cdp = form.context.new_cdp_session(form)
        panel = win.press_toolbar_button(form)
        panel.emulate_media(color_scheme="light")
        panel.evaluate(PANEL_CALM)
        panel.wait_for_selector("#scan")
        fill_and_suggest(win, form, panel, lambda page, sel: page.locator(sel).first.click())
        form.mouse.move(5, 5)
        form.evaluate("() => document.getElementById('years').scrollIntoView({block: 'center'})")
        form.wait_for_timeout(700)
        shots = [crop(form, cdp, "#years", work / "edit-drafted.png")]
        form.locator("#years").fill("")
        form.locator("#years").press_sequentially(EDITED, delay=20)
        form.mouse.move(5, 5)
        form.wait_for_timeout(700)
        shots.append(crop(form, cdp, "#years", work / "edit-yours.png"))

        win.server.draft_rules = {"how long have you been running production":
                                  (NEXT_DRAFT, f'Your earlier answer to "{YEARS_Q}": "{EDITED}"')}
        form.goto(win.url(*NEXT_PATH))
        panel.wait_for_selector("#scan", timeout=20000)
        panel.locator("#scan").first.click()
        wait_until(form, lambda: len(tags(win, form)) >= 1, timeout=40, what="the next application's draft")
        form.evaluate("() => document.getElementById('prod').scrollIntoView({block: 'center'})")
        form.wait_for_timeout(700)
        tag_box = tags(win, form)[0]
        form.mouse.move(tag_box["left"] + 40, (tag_box["top"] + tag_box["bottom"]) / 2)
        form.wait_for_timeout(900)
        shots.append(crop(form, cdp, "#prod", work / "edit-next.png", below=190))
    return shots


USP_CSS = """
  html, body { margin: 0; width: __W__px; height: __H__px; overflow: hidden; color: #f4f3ff;
               font: 15px/1.3 -apple-system, "SF Pro Display", system-ui, sans-serif;
               background: radial-gradient(1100px 640px at 88% -12%, #4b2bb8 0%, transparent 60%),
                           radial-gradient(900px 600px at -10% 112%, #1f3fb0 0%, transparent 55%), #0e0d1f; }
  body { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 26px; }
  h1 { margin: 0 0 14px; font-size: 92px; font-weight: 800; letter-spacing: -0.03em;
       animation: rise .7s cubic-bezier(.2,.8,.2,1) both; }
  h1 b { background: __GRAD__; -webkit-background-clip: text; color: transparent; }
  .step { display: flex; align-items: center; gap: 36px; animation: rise .7s cubic-bezier(.2,.8,.2,1) both; }
  .step.next { animation-delay: 3.6s; }
  .label { width: 360px; font-size: 40px; font-weight: 700; text-align: right; color: #e6e0ff; }
  .label small { display: block; font-size: 28px; font-weight: 500; color: #b9b3dc; margin-top: 6px; }
  .pics { position: relative; width: 1240px; }
  .pics img { display: block; width: 100%; border-radius: 20px; box-shadow: 0 26px 70px rgb(0 0 0 / .55); }
  .pics img + img { position: absolute; inset: 0; opacity: 0; animation: show .5s 1.8s both; }
  .note { font-size: 28px; color: #b9b3dc; animation: rise .7s 5s cubic-bezier(.2,.8,.2,1) both; }
  @keyframes rise { from { opacity: 0; transform: translateY(40px); } to { opacity: 1; transform: none; } }
  @keyframes show { to { opacity: 1; } }
"""


def usp_html(stills: list, size=SIZE) -> str:
    """Your edit feeds the next draft, in big words: the drafted answer changed to the person's own before Submit,
    then the later application's draft taken from that version, its line naming the earlier answer."""
    drafted, yours, later = (store_assets.data_uri(p) for p in stills)
    css = (USP_CSS.replace("__W__", str(size[0])).replace("__H__", str(size[1]))
           .replace("__GRAD__", store_assets.NAME_GRAD))
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body>
<h1>Your edits <b>teach the next draft.</b></h1>
<div class="step"><div class="label">You change it<small>before you press Submit</small></div>
  <div class="pics"><img src="{drafted}" alt=""><img src="{yours}" alt=""></div></div>
<div class="step next"><div class="label">Next application<small>drafted from your version</small></div>
  <div class="pics"><img src="{later}" alt=""></div></div>
<div class="note">Kept from submits made with the extension. Never pay, work authorization, self-identification
or consent answers.</div>
</body></html>"""


SENT = [  # what the demo form carried when the person pressed Submit (the story's answers)
    {"question": "Are you authorized to work in the US?", "answer": "Yes"},
    {"question": "Desired salary", "answer": str(PAY)},
    {"question": "Why Initech?", "answer": ESSAY},
    {"question": "Which way of working suits you best?", "answer": "Remote"},
    {"question": YEARS_Q, "answer": "5 years"},  # as the filmed form was sent; EDITED is the next slide's story
    {"question": "Have you worked with Initech's flux capacitors?", "answer": "No"},
]


def sent_shot(work: Path, browser) -> Path:
    """The job's "What you sent" in a jobwatch page, as the application left it: the demo's made-up watchlist
    (scripts/demo/seed.py) on its own page, with the form's answers kept the way the extension's Submit keeps them
    (autofill.submitted). Headless; nothing of the person's own jobwatch is read."""
    from demo import seed
    from screenshots import serving

    from jobwatch import autofill, config
    from jobwatch.store import Store

    folder = work / "sent-demo"
    watchlist = seed.seed(folder)
    store = Store(folder / "state" / "state.db")
    link = "https://jobs.ashbyhq.com/initech/5d1a"
    store.add("Initech", "Platform Engineer", link, status="queued", location="Boulder, CO or Remote")  # saved first:
    # submitted() would otherwise read the posting from its link
    autofill.submitted(config.load(watchlist), store, {"url": link + "/application", "company": "Initech",
                                                       "title": "Platform Engineer", "answers": SENT})
    out = work / "sent.png"
    with serving(watchlist, band=False) as url:
        page = browser.new_page(viewport={"width": 1280, "height": 1000}, device_scale_factor=2,
                                color_scheme="light")
        try:
            page.goto(f"{url}#applied")
            page.wait_for_load_state("networkidle")
            page.get_by_placeholder("Search companies, roles, notes").fill("Platform Engineer")
            card = page.locator(".card", has_text="Initech").filter(has_not_text="Senior").first
            card.get_by_role("button", name="Details").click(timeout=10000)
            sent = page.locator(".sent", has_text="Why Initech?").first
            sent.wait_for(timeout=10000)
            page.wait_for_timeout(800)
            sent.screenshot(path=str(out))
        finally:
            page.close()
    return out


def cited_demo(work: Path) -> Path:
    """The made-up watchlist of the jobwatch page a tag's source link opens, with the story it cites."""
    from demo import seed

    folder = work / "cite-demo"
    shutil.rmtree(folder, ignore_errors=True)
    watchlist = seed.seed(folder, more=True)
    with (folder / "stories.yaml").open("a", encoding="utf-8") as out:
        out.write(CITED_STORY)
    return watchlist


def measure(tts, work: Path) -> dict:
    """Seconds each beat's voice takes, plus its tail: the live story holds each beat at least that long."""
    seconds = {}
    for key in CLIPS:
        spoken = tts.synthesize(NARRATION[key], work / f"measure-{key}.wav")
        seconds[key] = max((spoken or 0) + TAIL_PAD, MIN_SECONDS.get(key, 0))
    return seconds


def run_story(work: Path, *, live: bool, voice: str) -> dict:
    """Open the window, (live: film it), play the story; writes marks.json (and stills when rehearsing)."""
    from playwright.sync_api import sync_playwright
    from screenshots import serving

    work.mkdir(parents=True, exist_ok=True)
    watchlist = cited_demo(work)
    tts = make_tts(voice)
    durations = measure(tts, work)
    stills = None if live else work / "stills"
    if stills:
        stills.mkdir(exist_ok=True)
    if live:  # off the window before it opens: no hover, tooltip or I-beam from wherever the pointer was left
        Pointer(True).glide(SIZE[0] + 300, SIZE[1] + 150, 0.1)
    with sync_playwright() as p, real_chrome.open_window(p, headless=not live) as win, contextlib.ExitStack() as scope:
        prepare(win, hold_pay=True)
        page_url = scope.enter_context(serving(watchlist, band=False))
        win.server.page_url = page_url.replace("127.0.0.1", "jobwatch.localhost")
        # zoom that page's host before filming: Chrome keeps it, so the story's tab opens big, with no zoom bubble
        visit = win.context.new_page()
        visit.goto(win.server.page_url)
        win.set_zoom(visit, FORM_ZOOM)
        visit.close()
        win.pin_icon()
        form = win.context.pages[0]
        form.emulate_media(color_scheme="light")
        form.goto(win.url(*FORM_PATH))
        form.bring_to_front()
        win.set_zoom(form, FORM_ZOOM)
        form.wait_for_timeout(3000)  # the zoom's bubble in the address bar goes away
        d = Director(win, form, durations, live, stills=stills, pointer=Pointer(live))
        if live:
            recorder = scope.enter_context(screen_recording(win.bounds(form), work / "raw.mp4"))
            d.t0 = recorder
        else:
            d.t0 = time.monotonic()
        story(d)
        d.hold(0.5)
    marks = {"live": live, "beats": d.marks, "durations": durations}
    (work / "marks.json").write_text(json.dumps(marks, indent=1))
    return marks


class NoScreenRecording(RuntimeError):
    """screen-rec can't film the screen here (no permission, a locked screen, or no ffmpeg)."""


@contextlib.contextmanager
def screen_recording(bounds: dict, out: Path):
    """toolbelt's `screen-rec record` on the window's rectangle, from its first frame until the block ends (stopped by
    its PID). Yields the monotonic time its recording began."""
    tool = shutil.which("screen-rec")
    if not tool:
        raise NoScreenRecording("toolbelt's screen-rec is not installed (uv tool install --editable toolbelt)")
    rect = f"{bounds['left']},{bounds['top']},{bounds['width']},{bounds['height']}"
    proc = subprocess.Popen([tool, "record", "--rect", rect, "--out", str(out), "--size", f"{SIZE[0]}x{SIZE[1]}",
                             "--fps", str(FPS)], stdout=subprocess.PIPE, text=True)
    try:
        for line in proc.stdout:
            if line.startswith("recording"):
                break
        else:
            raise NoScreenRecording(f"screen-rec stopped with code {proc.wait()} before recording")
        yield time.monotonic()
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        proc.wait(timeout=60)


# --- assembling the video --------------------------------------------------------------------------------------------

def cut(ffmpeg: str, raw: Path, start: float, end: float, out: Path) -> Path:
    """One beat out of the screen recording, at the reel's size and frame rate."""
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{max(0.0, start):.3f}", "-to", f"{end:.3f}",
                    "-i", str(raw), "-vf", f"scale={SIZE[0]}:{SIZE[1]}:flags=lanczos,fps={FPS},format=yuv420p",
                    "-an", "-c:v", "libx264", "-crf", "16", str(out)], check=True)
    return out


def hold_still(ffmpeg: str, still: Path, seconds: float, out: Path) -> Path:
    """A rehearsal still held as a clip, standing in for the recording."""
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{seconds:.3f}",
                    "-i", str(still), "-vf", f"scale={SIZE[0]}:{SIZE[1]},format=yuv420p", "-c:v", "libx264",
                    "-tune", "stillimage", str(out)], check=True)
    return out


def frames(work: Path, at: tuple = (0.25, 0.95), video: Path | None = None, seconds: tuple = ()) -> list[Path]:
    """Stills to check by eye: out of raw.mp4 for each beat (at these fractions of it), or out of `video` at
    `seconds`."""
    import slidecast

    ffmpeg = slidecast.find_ffmpeg()
    if video:
        wanted = [(t, work / "frames" / f"{video.stem}-{t:06.2f}.jpg") for t in seconds]
    else:
        marks = json.loads((work / "marks.json").read_text())
        video = work / "raw.mp4"
        wanted = [(b["start"] + (b["end"] - b["start"]) * f, work / "frames" / f"{b['key']}-{round(f * 100):02d}.jpg")
                  for b in marks["beats"] for f in at]
    for t, path in wanted:
        path.parent.mkdir(exist_ok=True)
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", "scale=960:-2", str(path)], check=True)
    return [path for _, path in wanted]


def keep_old(*paths: Path) -> list:
    """Move each existing file aside as <name>.old.<ext> (.old-2 and so on, never over an earlier one) before a new
    one is written in its place. Returns the new names."""
    kept = []
    for path in paths:
        if not path.exists():
            continue
        old, n = path.with_name(f"{path.stem}.old{path.suffix}"), 2
        while old.exists():
            old, n = path.with_name(f"{path.stem}.old-{n}{path.suffix}"), n + 1
        path.rename(old)
        kept.append(old)
    return kept


def assemble(work: Path, target: Path, voice: str = "kokoro") -> Path:
    """Pip's slides and the beats, narrated, into `target`."""
    import slidecast
    from playwright.sync_api import sync_playwright

    marks = json.loads((work / "marks.json").read_text())
    ffmpeg = slidecast.find_ffmpeg()
    clips = {}
    for beat in marks["beats"]:
        out = work / f"clip-{beat['key']}.mp4"
        if marks["live"]:
            clips[beat["key"]] = cut(ffmpeg, work / "raw.mp4", beat["start"], beat["end"], out)
        else:
            clips[beat["key"]] = hold_still(ffmpeg, work / "stills" / f"{beat['key']}.png",
                                            marks["durations"][beat["key"]], out)
    target.parent.mkdir(parents=True, exist_ok=True)
    tts = make_tts(voice)
    with sync_playwright() as p:
        essay = essay_stills(work, p)  # the take never shows the essay come in close up: a headless window does
        edits = edit_stills(work, p)  # nor an edit feeding a later draft
        browser = p.chromium.launch()
        try:
            reel = slidecast.Reel(width=SIZE[0], height=SIZE[1], fps=FPS, tts=tts,
                                  renderer=slidecast.PlaywrightRenderer(browser=browser),
                                  music=slidecast.Music("compose", volume=0.3, fade_in=1.0, fade_out=3.0, duck=True,
                                                        style="upbeat"),
                                  intro=slidecast.Sting("compose", volume=0.5),
                                  outro=slidecast.Sting("compose", volume=0.7), lead_in=0, loudness=-16,
                                  close_on_title=False)
            reel.add_animated(sentence_lines(slide_html(SLIDES["title"])), seconds=SLIDES["title"].seconds,
                              min_duration=SLIDES["title"].seconds)
            for key in ("problem", "turn"):
                reel.add_animated(slide_html(SLIDES[key]), NARRATION[key], seconds=SLIDES[key].seconds,
                                  tail_pad=0.4)
            for key in CLIPS:
                reel.add_clip(clips[key], NARRATION[key], tail_pad=TAIL_PAD, min_duration=MIN_SECONDS.get(key, 0))
                if key == "suggest":  # empty, drafted, its line: held long enough to read the line
                    reel.add_animated(essay_html(essay), NARRATION["essay"], seconds=4.0, min_duration=6.0,
                                      tail_pad=0.4)
            reel.add_animated(slide_html(SLIDES["sent"], shot=sent_shot(work, browser)), NARRATION["sent"],
                              seconds=SLIDES["sent"].seconds, min_duration=5.0, tail_pad=0.4)
            reel.add_animated(usp_html(edits), NARRATION["usp"], seconds=6.0, min_duration=8.5, tail_pad=0.6)
            tile = slidecast.qr.qr_tile(STORE_URL, "Get it on the Chrome Web Store")
            end = slide_html(SLIDES["end"]).replace("</body>", tile + "</body>", 1)
            reel.add_animated(end, NARRATION["end"], seconds=SLIDES["end"].seconds,
                              min_duration=SLIDES["end"].seconds, tail_pad=0.8)
            out = reel.render(target, ffmpeg=ffmpeg)
        finally:
            browser.close()
    # the poster is the title slide once it has risen in (slidecast's own is frame 0: the bare background)
    image = slidecast.video.poster(out, out.with_name(out.stem + "_poster.jpg"), at=POSTER_AT, ffmpeg=ffmpeg)
    slidecast.video.embed_poster(out, image, ffmpeg=ffmpeg)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, text in (("rehearse", "headless: a still per beat and a preview video"),
                       ("record", "a real, visible window filmed from the screen (only when nobody uses the Mac)"),
                       ("assemble", "the video from a recorded (or rehearsed) work folder"),
                       ("frames", "stills from raw.mp4 at each beat, to check the recording"),
                       ("sent", "only the \"What you sent\" picture (sent.png), from the demo's jobwatch page"),
                       ("essay", "only the essay's three close-ups (essay-*.png), from a headless window"),
                       ("edit", "only the your-edit-feeds-the-next-draft close-ups (edit-*.png), headless"),
                       ("shots", "the three store screenshots of the suggestions, keeping the old ones; headless"),
                       ("slides", "a still of each of Pip's slides (slide-*.png), headless")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--work", type=Path, default=REPO_DIR / "dist" / "suggest-video",
                       help="the work folder (raw.mp4, marks.json, stills; default dist/suggest-video)")
        p.add_argument("--voice", default="kokoro", help="'kokoro' (the house voice), a macOS voice, or 'silent'")
        p.add_argument("--out", type=Path, default=None, help=f"the video (default {OUT.relative_to(REPO_DIR)}, "
                                                              "or preview.mp4 in the work folder when rehearsing)")
        if name == "rehearse":
            p.add_argument("--stills-only", action="store_true", help="play the story and keep the stills; no video")
        if name == "frames":
            p.add_argument("--video", type=Path, help="stills from this video instead of raw.mp4")
            p.add_argument("--at", default="", help="with --video: seconds, comma-separated")
    args = parser.parse_args(argv)
    work = args.work.expanduser().resolve()
    if args.cmd == "frames":
        seconds = tuple(float(s) for s in args.at.split(",") if s)
        for path in frames(work, video=args.video, seconds=seconds):
            print(path)
        return 0
    if args.cmd == "sent":
        from playwright.sync_api import sync_playwright

        work.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                print(sent_shot(work, browser))
            finally:
                browser.close()
        return 0
    if args.cmd == "slides":
        work.mkdir(parents=True, exist_ok=True)
        for path in slide_stills(work):
            print(path)
        return 0
    if args.cmd == "shots":
        from playwright.sync_api import sync_playwright

        out = (args.out or OUT.parent).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
        for old in keep_old(*(out / name for name in SHOTS)):
            print(f"Kept {old}")
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            for path in store_assets.suggestion_shots(p, Path(tmp), out, headless=True)[0]:
                print(path)
        return 0
    if args.cmd in ("essay", "edit"):
        from playwright.sync_api import sync_playwright

        work.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            for path in (essay_stills if args.cmd == "essay" else edit_stills)(work, p):
                print(path)
        return 0
    if args.cmd in ("rehearse", "record"):
        try:
            marks = run_story(work, live=args.cmd == "record", voice=args.voice)
        except NoScreenRecording as exc:
            print(f"Not recorded: {exc}", file=sys.stderr)
            return 3
        print(f"{len(marks['beats'])} beats in {work / 'marks.json'}")
    if args.cmd == "assemble" or (args.cmd == "rehearse" and not args.stills_only):
        target = (args.out or (work / "preview.mp4" if args.cmd == "rehearse" else OUT)).expanduser().resolve()
        if args.cmd == "assemble":
            for old in keep_old(target, target.with_name(target.stem + "_poster.jpg")):
                print(f"Kept {old}")
        print(f"Wrote {assemble(work, target, voice=args.voice)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
