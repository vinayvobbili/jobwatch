"""The company's own pages in the videos, from a real Chromium, never drawn: the job posting the Apply button opens,
the application with the extension's side panel coming in beside it, and the opening's "same form" picture.

Everything is made up (Initech, Globex, Maya Lee): the pages are chrome-extension/demo's, served on this computer.
The browser's own toolbar button can't be filmed headless, so `toolbar_card` is real pictures of the form before and
after, in the same window frame as the recordings, with only the pointer on the toolbar's icon drawn over them.
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path

import frame
from common import EXTENSION_TOOLS, SIDE_VIEW, VIEW, Demo, Scene, cue_times, seconds_to_say

POSTING = ("careers.initech.example", "/jobs/platform-engineer")  # chrome-extension/demo/job-posting.html
POSTING_ADDRESS = "".join(POSTING)
APPLY_LINK = "Apply for this job"
ICON_AT = (1785, 46)  # the middle of the extension's icon in frame.window_html
# The opening's two copies of one form: (path on the demo site, what has been typed into it)
SAME_FORMS = (
    ("/globex/7c2e/application", {"#_systemfield_name": "Maya Lee", "#_systemfield_email": "maya@example.com"}),
    ("/initech/5d1a/application", {"#_systemfield_name": "Maya Lee", "#_systemfield_email": "maya@example.com",
                                   "#phone": "(303) 555-0142"}),
)
FORM_VIEW = {"width": 720, "height": 470}


def _tools() -> None:
    if str(EXTENSION_TOOLS) not in sys.path:
        sys.path.insert(0, str(EXTENSION_TOOLS))


def data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def posting_url(demo) -> str:
    return demo.stack.url(*POSTING)


def posting_scene(say: str, click_cue: str = "") -> Scene:
    """The company's job posting, recorded. With `click_cue` the pointer goes to Apply as those words are said and
    presses it at the end (the next scene is the application); without, it only points at it."""

    def run(rec, demo):
        button = rec.page.get_by_text(APPLY_LINK)
        rec.hold(1.2)
        if not click_cue:
            rec.point_at(button)
            return
        rec.hold_until(cue_times(say, (click_cue,))[0])
        rec.point_at(button)
        rec.hold_until(seconds_to_say(say) - 1.0)
        rec.click(button, after=0.4)

    return Scene(say, run, start=posting_url, name="jobboard", address=POSTING_ADDRESS)


def form_stills(work: Path, playwright) -> list[Path]:
    """Close pictures of two real application forms with the same details typed in (SAME_FORMS)."""
    _tools()
    import harness  # chrome-extension/tools: the demo's pages

    work.mkdir(parents=True, exist_ok=True)
    out = []
    with harness.demo_site() as (port, _):
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport=FORM_VIEW, device_scale_factor=2, color_scheme="light")
            for i, (path, typed) in enumerate(SAME_FORMS):
                page.goto(f"http://127.0.0.1:{port}{path}")
                for field, value in typed.items():
                    page.fill(field, value)
                page.evaluate("() => document.activeElement.blur()")
                out.append(work / f"same-form-{i}.png")
                page.screenshot(path=str(out[-1]))
        finally:
            browser.close()
    return out


def opening_shots(pictures: list[tuple[str, str]], work: Path) -> list[str]:
    """The real pictures the opening needs, as data URIs: none unless it shows the "form" picture."""
    if "form" not in [key for key, _ in pictures]:
        return []
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        return [data_uri(path) for path in form_stills(work, p)]


def panel_stills(work: Path, playwright) -> tuple[Path, Path, Path]:
    """The Initech application as the browser shows it: alone, then narrowed with the extension's side panel beside
    it, taken the way the next scene records them. Returns (alone, beside the panel, the panel)."""
    _tools()
    import harness
    from beside import beside
    from extension import form_url, prepare_suggestions

    work.mkdir(parents=True, exist_ok=True)
    alone, form, panel = (work / f"toolbar-{name}.png" for name in ("alone", "form", "panel"))
    with harness.demo_stack(playwright, **dict(VIEW, expose_panel=True)) as stack:
        demo = Demo(url="", folder=work, browser=stack.context, extra={"stack": stack})
        prepare_suggestions(demo)
        page = stack.context.new_page()
        page.set_viewport_size({"width": SIDE_VIEW[0], "height": SIDE_VIEW[1]})
        page.goto(form_url(demo))
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(alone))
        page.close()  # the panel is pinned to a tab by its address: only one such tab may be open
        with beside(demo, form_url(demo), None, view=SIDE_VIEW, size=(1920, 1080)) as both:
            both.panel.page.locator("#lead-go").wait_for(timeout=20000)
            both.form.page.screenshot(path=str(form))
            both.panel.page.screenshot(path=str(panel))
    return alone, form, panel


def toolbar_html(alone: str, form: str, panel: str) -> str:
    """The pointer goes to jobwatch's icon in the toolbar, presses it, and the side panel comes in. The three
    arguments are the pictures' addresses (panel_stills)."""
    x, y, w, h = frame.BOX
    form_width = w * (SIDE_VIEW[0] - 390) / SIDE_VIEW[0]
    panel_width = w - form_width
    icon_x, icon_y = ICON_AT
    return frame.window_html(frame.FORM_ADDRESS) + f"""<style>
.view {{ position: absolute; left: {x}px; top: {y}px; width: {w}px; height: {h}px; overflow: hidden; }}
.view img {{ position: absolute; top: 0; height: {h}px; display: block; }}
.alone {{ left: 0; width: {w}px; }}
/* the page reflows at once, as in Chrome: a fade would show the form twice */
.narrow {{ left: 0; width: {form_width}px; opacity: 0; animation: show .01s 2.05s forwards; }}
.panel {{ left: {form_width}px; width: {panel_width}px; border-left: 2px solid #c9cbe0; transform: translateX(105%);
  animation: slide .7s 2.05s cubic-bezier(.2,.9,.3,1) forwards; box-shadow: -10px 0 30px rgba(30,20,80,.2); }}
.ring {{ position: absolute; left: {icon_x - 34}px; top: {icon_y - 34}px; width: 68px; height: 68px;
  border-radius: 20px; border: 4px solid #7c5cff; box-shadow: 0 0 26px 6px rgba(124,92,255,.7); opacity: 0;
  animation: show .4s .8s forwards, hide .5s 3.6s forwards; }}
.ripple {{ position: absolute; left: {icon_x - 10}px; top: {icon_y - 10}px; width: 20px; height: 20px;
  border-radius: 50%; border: 3px solid #7c5cff; background: rgba(124,92,255,.28); opacity: 0;
  animation: ripple .6s 1.8s ease-out; }}
.pointer {{ position: absolute; left: 1250px; top: 600px; width: 42px; height: 42px; z-index: 5;
  filter: drop-shadow(0 3px 4px rgba(0,0,0,.45));
  animation: glide 1.2s .4s cubic-bezier(.45,0,.25,1) forwards, hide .5s 3.6s forwards; }}
/* the arrow's tip is at (5, 3) of 28: 1.5 times that at this size, so it lands on the icon's middle */
@keyframes glide {{ to {{ left: {icon_x - 7.5}px; top: {icon_y - 4.5}px; }} }}
@keyframes show {{ to {{ opacity: 1; }} }}
@keyframes hide {{ from {{ opacity: 1; }} to {{ opacity: 0; }} }}
@keyframes slide {{ to {{ transform: none; }} }}
@keyframes ripple {{ from {{ opacity: 1; transform: scale(1); }} to {{ opacity: 0; transform: scale(5); }} }}
</style>
<div class="view"><img class="alone" src="{alone}" alt=""><img class="narrow" src="{form}" alt="">
<img class="panel" src="{panel}" alt=""></div><i class="ring"></i><i class="ripple"></i>
<svg class="pointer" viewBox="0 0 28 28"><path d="M5 3 L5 22 L10 17.5 L13.5 25 L17 23.5 L13.6 16.2 L20.5 16 Z"
 fill="#fff" stroke="#14122b" stroke-width="1.6" stroke-linejoin="round"/></svg>"""


def toolbar_card(playwright, work: Path) -> str:
    """The card scene's page, its pictures taken now (see build.card_page)."""
    return toolbar_html(*(data_uri(p) for p in panel_stills(work, playwright)))
