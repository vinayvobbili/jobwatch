"""Generate the Chrome Web Store listing images from the real extension.

    python chrome-extension/tools/store_assets.py          # -> dist/store/

Screenshots 1 to 3 come from a real Chrome with the real side panel, opened by its toolbar button (real_chrome.py), on
the suggestions demo form (demo/suggest.html). The rest run the demo stack (see harness.py): the fake jobwatch with its
made-up details, the demo forms served under the boards' addresses, and Chromium with the extension loaded. It
captures what a person sees and composes the images the store asks for:

    screenshot-1-on-form.png   1280x800   sure answers and suggestions in the form, tagged to check; the slim panel
    screenshot-2-why.png       1280x800   a tag's why on hover: the pay figure against the posted range and the target
    screenshot-3-check.png     1280x800   Looks right / Undo on the form, the reasons under the panel's Details
    screenshot-4-pairing.png   1280x800   the options page, where the extension is paired
    screenshot-5-list-import.png 1280x800  a LinkedIn list of jobs, with the import button and passive mode
    screenshot-6-imported.png  1280x800   what the import did: coverage per site
    promo-small.png           440x280    small promo tile
    promo-marquee.png          1400x560   marquee promo tile (used if the store features it)
    icon128.png                128x128    store icon

Needs Playwright with Chromium. Everything shown is the fake server's data (Jordan Rivera, Initech); nothing real.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import shutil
import tempfile
from pathlib import Path

import harness

REPO_DIR = harness.EXTENSION_DIR.parent
SCREEN = (1280, 800)
PROMO = (440, 280)
MARQUEE = (1400, 560)
CAPTION_H = 88
PANEL_W = 400  # a realistic docked width for Chrome's side panel
BODY_H = SCREEN[1] - CAPTION_H
FORM_W = SCREEN[0] - PANEL_W
PITCH = "Fills job applications from your own jobwatch, and leaves the Submit button to you."
# the name's gradient on a dark ground, as site/index.html's dark theme has it (--name-grad)
NAME_GRAD = "linear-gradient(90deg, #b9a8ff, #f08cff)"


def wordmark() -> str:
    """jobwatch's name as the site, the app's header and the side panel write it: "job" in the text colour and only
    "watch" in the accent gradient (the page's own `b` rule colours it). Every picture and slide takes it from here."""
    return '<span class="wordmark" aria-label="jobwatch">job<b>watch</b></span>'


STAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
  html, body {{ margin: 0; width: {w}px; height: {h}px; overflow: hidden; }}
  body {{ background: linear-gradient(120deg, #5a5cf2, #a24af0); font: 15px/1.4 system-ui, sans-serif; color: #fff; }}
  header {{ height: {cap}px; display: flex; flex-direction: column; justify-content: center; padding: 0 36px; }}
  h1 {{ margin: 0; font-size: 27px; font-weight: 700; letter-spacing: -0.01em; }}
  p {{ margin: 4px 0 0; font-size: 16px; opacity: 0.92; }}
  .shots {{ display: flex; height: {body}px; justify-content: center; background: #fff; overflow: hidden; }}
  .shots.one {{ background: linear-gradient(180deg, #e9eafc, #f3e9fb); align-items: flex-start; padding-top: 28px;
               box-sizing: border-box; }}
  img {{ display: block; }}
  .one img {{ border-radius: 12px; box-shadow: 0 12px 36px rgb(60 40 140 / 0.3); }}
  .split img + img {{ box-shadow: -1px 0 0 #d9dcea; }}
  img.mark {{ position: absolute; top: 11px; right: 32px; width: 56px; height: 56px; padding: 5px; border-radius: 50%;
              background: #fff; box-shadow: 0 8px 20px -8px rgb(30 20 90 / 0.7); }}
</style></head><body>
  <header><h1>{title}</h1><p>{subtitle}</p></header><img class="mark" src="{mark}" alt="">
  <div class="shots {kind}">{images}</div>
</body></html>"""

BRAND_CSS = """
  html, body {{ margin: 0; width: {w}px; height: {h}px; overflow: hidden; }}
  body {{ background: radial-gradient(520px 300px at 85% -10%, rgb(236 72 153 / 0.35), transparent 65%),
                      linear-gradient(135deg, #4f52e8, #9b3fe8); color: #fff;
          font: 15px/1.35 -apple-system, "Segoe UI", system-ui, sans-serif; box-sizing: border-box; }}
  .brand img {{ background: #fff; border-radius: 50%; box-sizing: border-box;
                box-shadow: 0 10px 24px -10px rgb(30 20 90 / 0.8); }}
  h1 {{ margin: 0; font-weight: 800; letter-spacing: -0.02em; }}
  h1 b {{ background: {grad}; -webkit-background-clip: text; background-clip: text; color: transparent; }}
"""

PROMO_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>""" + BRAND_CSS + """
  body {{ display: flex; flex-direction: column; justify-content: center; padding: 0 32px; }}
  .brand {{ display: flex; align-items: center; gap: 14px; }}
  .brand img {{ width: 72px; height: 72px; padding: 6px; }}
  h1 {{ font-size: 36px; }}
  p {{ margin: 18px 0 0; font-size: 17px; }}
  .never {{ margin-top: 14px; font-size: 13px; font-weight: 700; letter-spacing: 0.04em; opacity: 0.85; }}
</style></head><body>
  <div class="brand"><img src="{icon}"><h1>{name}</h1></div>
  <p>{pitch}</p>
  <div class="never">NEVER SUBMITS. NOTHING LEAVES YOUR COMPUTER.</div>
</body></html>"""

MARQUEE_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>""" + BRAND_CSS + """
  body {{ display: flex; gap: 72px; padding: 0 88px; }}
  .copy {{ flex: 1; display: flex; flex-direction: column; justify-content: center; }}
  .brand {{ display: flex; align-items: center; gap: 22px; }}
  .brand img {{ width: 104px; height: 104px; padding: 9px; }}
  .halo {{ position: absolute; left: 636px; bottom: 22px; width: 172px; height: 172px; border-radius: 50%;
           display: grid; place-items: center; background: rgb(255 255 255 / 0.94);
           box-shadow: 0 18px 40px -16px rgb(30 20 90 / 0.8); }}
  h1 {{ font-size: 64px; }}
  p {{ margin: 30px 0 0; font-size: 28px; line-height: 1.3; max-width: 640px; }}
  .shot {{ margin-top: 56px; width: {panel}px; height: {shot_h}px; object-fit: cover; object-position: top;
           border-radius: 12px 12px 0 0; box-shadow: 0 12px 40px rgb(0 0 0 / 0.35); align-self: flex-start; }}
</style></head><body>
  <div class="copy">
    <div class="brand"><img src="{icon}"><h1>{name}</h1></div>
    <p>{pitch}</p>
  </div>
  <img class="shot" src="{shot}">
  <div class="halo">{wave}</div>
</body></html>"""

# Pip's colours on a white halo (pip.css takes them from the page's theme), standing still for the picture
PIP_COLOURS = (":root { --accent: #5457f0; --accent-2: #a14cf2; --good: #0c9468; --warn: #f59e0b; --panel-solid: #fff; "
               "--text: #141a2e; --line: #e2e5f0; } .mascot, .mascot * { animation: none !important; }")


def data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def stage_html(title: str, subtitle: str, shots, size=SCREEN) -> str:
    """A caption band over one capture, or over two side by side (the form, then the side panel)."""
    images = "".join(f'<img src="{data_uri(p)}">' for p in shots)
    return STAGE.format(w=size[0], h=size[1], cap=CAPTION_H, body=size[1] - CAPTION_H, title=title,
                        subtitle=subtitle, images=images, kind="split" if len(shots) > 1 else "one",
                        mark=data_uri(harness.EXTENSION_DIR / "icons" / "icon128.png"))


def pip_art(mood: str, width: int) -> str:
    """Pip in a pose, drawn by the extension's own copy (pip.js, pip.css), as markup for one composed image."""
    css = (harness.EXTENSION_DIR / "pip.css").read_text(encoding="utf-8")
    js = (harness.EXTENSION_DIR / "pip.js").read_text(encoding="utf-8")
    return (f'<style>{css}{PIP_COLOURS}</style><div id="pip-art"></div><script>{js}</script>'
            f'<script>document.getElementById("pip-art").append(JWPip.mascot("{mood}", {width}))</script>')


def render(context, html: str, size, target: Path) -> Path:
    page = context.new_page()
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.set_content(html)
    page.screenshot(path=str(target))
    page.close()
    return target


def compose(context, title: str, subtitle: str, shots, target: Path) -> Path:
    """One 1280x800 store screenshot."""
    return render(context, stage_html(title, subtitle, shots), SCREEN, target)


def promo_small_html(icon: Path) -> str:
    return PROMO_HTML.format(w=PROMO[0], h=PROMO[1], icon=data_uri(icon), pitch=PITCH, name=wordmark(),
                             grad=NAME_GRAD)


def promo_marquee_html(icon: Path, shot: Path) -> str:
    return MARQUEE_HTML.format(w=MARQUEE[0], h=MARQUEE[1], panel=PANEL_W, shot_h=MARQUEE[1] - 56,
                               icon=data_uri(icon), shot=data_uri(shot), pitch=PITCH, wave=pip_art("waving", 140),
                               name=wordmark(), grad=NAME_GRAD)


def scroll_to(page, selector: str, text: str, block: str = "start") -> None:
    """Scroll the first `selector` element containing `text` into view (inside any scrolling ancestor)."""
    page.evaluate("""([sel, text, block]) => {
        const el = [...document.querySelectorAll(sel)].find((e) => e.textContent.includes(text));
        el.scrollIntoView({block});
    }""", [selector, text, block])


def build(out_dir: Path, headless: bool = True, playwright=None) -> list:
    """Write every listing image into `out_dir`. Pass `playwright` to reuse a running one."""
    with contextlib.ExitStack() as scope:
        if playwright is None:
            from playwright.sync_api import sync_playwright

            playwright = scope.enter_context(sync_playwright())
        return _capture(playwright, out_dir, headless)


def suggestion_shots(pw, tmp: Path, out_dir: Path, headless: bool) -> tuple[list, Path]:
    """Screenshots 1 to 3, from a real Chrome with the real side panel (real_chrome.py) on the suggestions demo form:
    the answers and their tags on the form, a tag's why on hover, and Looks right / Undo beside the panel's reasons.
    Returns them and the panel's top, for the marquee."""
    import real_chrome
    import suggest_video as sv

    written = []
    # taller than the stage: the window's own toolbar takes about 100 px, and both pages must still fill BODY_H
    with real_chrome.open_window(pw, headless=headless, window=(SCREEN[0], BODY_H + 200), panel_width=PANEL_W,
                                 zoom=1.0) as win:
        sv.prepare(win)
        form = win.context.pages[0]
        form.emulate_media(color_scheme="light")
        form.goto(win.url(*sv.FORM_PATH))
        panel = win.press_toolbar_button(form)
        panel.emulate_media(color_scheme="light")
        panel.wait_for_selector("#scan")
        sv.fill_and_suggest(win, form, panel, lambda page, sel: page.locator(sel).first.click())

        panel.evaluate("() => document.getElementById('toast')?.remove()")  # Fill's note, over the rows

        def shot(page, name):
            """The page, fitted to its side of the stage: the form FORM_W wide, the panel PANEL_W (Chrome draws the
            real panel at its own width and scale)."""
            from PIL import Image

            page.wait_for_timeout(1500)  # rows rise in, tags settle beside their fields
            page.screenshot(path=str(tmp / name))
            width = PANEL_W if page is panel else FORM_W
            with Image.open(tmp / name) as im:
                if page is panel:
                    im = im.resize((width, round(im.height * width / im.width)))
                im.crop((0, 0, width, BODY_H)).save(tmp / name)
            return tmp / name

        # 1. sure answers filled, suggestions in the form and tagged; the panel's one line on top
        scroll_to(form, "label", "Desired salary")
        top = shot(panel, "panel-top.png")
        written.append(compose(
            win.context, "Answers go right into the application",
            "Sure answers are filled. Suggestions go in too, each tagged on the form for you to check.",
            [shot(form, "form-1.png"), top], out_dir / "screenshot-1-on-form.png"))

        # 2. the pay figure's reason, on hover over its tag
        pay = sv.tag(win, form, "midpoint")
        form.mouse.move(pay["left"] + 30, (pay["top"] + pay["bottom"]) / 2)
        written.append(compose(
            win.context, "Hover a tag to see why",
            "The pay figure weighs the posting's range against your target. You keep it, change it or undo it.",
            [shot(form, "form-2.png"), shot(panel, "panel-2.png")], out_dir / "screenshot-2-why.png"))

        # 3. Looks right and Undo on the form; every row's reason under Details in the panel
        form.mouse.move(5, 5)
        scroll_to(form, "label", "Why Initech")
        panel.evaluate("() => document.querySelectorAll('#details, details.tier').forEach((d) => { d.open = true; })")
        scroll_to(panel, ".row", "Desired salary")
        written.append(compose(
            win.context, "Looks right, or Undo",
            "Check each suggestion where it sits. Your pay floor is named only here, never on the employer's page.",
            [shot(form, "form-3.png"), shot(panel, "panel-3.png")], out_dir / "screenshot-3-check.png"))
    return written, top


def _capture(pw, out_dir: Path, headless: bool) -> list:
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        written, top = suggestion_shots(pw, tmp, out_dir, headless)  # top: the marquee's panel, at the end
        return _capture_rest(pw, tmp, out_dir, headless, written, top)


def _capture_rest(pw, tmp: Path, out_dir: Path, headless: bool, written: list, top: Path) -> list:
    with harness.demo_stack(pw, headless) as stack:
        ctx = stack.context

        def shot(page, name):
            page.wait_for_timeout(500)  # rows rise in; let them settle
            page.screenshot(path=str(tmp / name))
            return tmp / name

        # 4. the options page: paired with the local jobwatch
        options = stack.extension_page("options.html")
        options.emulate_media(color_scheme="light")
        options.set_viewport_size({"width": 760, "height": 640})  # tall enough for the whole of Pip's answer
        options.click("#test")
        options.wait_for_selector("#result.ok", timeout=10000)
        options.fill("#serverUrl", "http://127.0.0.1:8765")  # the usual address, not the fake server's random port
        options.wait_for_timeout(500)
        options.screenshot(path=str(tmp / "options.png"))
        written.append(compose(
            ctx, "Paired with the jobwatch on your own computer",
            "Paste the token from jobwatch's Settings once. The extension talks only to 127.0.0.1.",
            [tmp / "options.png"], out_dir / "screenshot-4-pairing.png"))

        # 5 and 6. a LinkedIn list of made-up jobs: passive mode has noted them, then Import sends them to jobwatch
        stack.server.features = ["posting", "import-list"]
        list_url = stack.url("www.linkedin.com", "/jobs/collections/recommended")
        options.evaluate("() => chrome.storage.local.set({ passiveOn: true })")  # passive mode is opt-in: tick it
        jobs = ctx.new_page()
        jobs.emulate_media(color_scheme="light")
        jobs.set_viewport_size({"width": FORM_W, "height": BODY_H})
        jobs.goto(list_url)
        side = harness.side_panel(stack, list_url)
        side.emulate_media(color_scheme="light")
        side.set_viewport_size({"width": PANEL_W, "height": BODY_H})
        side.wait_for_selector("#passive-import", state="visible", timeout=20000)  # passive mode noted the cards
        written.append(compose(
            ctx, "Import the jobs on a LinkedIn or Indeed list",
            "Press the button on a list you have open, or import the jobs noted while you browsed.",
            [shot(jobs, "list-5.png"), shot(side, "side-5.png")], out_dir / "screenshot-5-list-import.png"))
        side.locator("#passive-import").click()
        side.wait_for_selector(".row .badge", timeout=20000)
        written.append(compose(
            ctx, "See which jobs jobwatch already had",
            "The jobs go only to the jobwatch on your own computer, which tracks the new ones.",
            [shot(jobs, "list-6.png"), shot(side, "side-6.png")], out_dir / "screenshot-6-imported.png"))

        icon = harness.EXTENSION_DIR / "icons" / "icon128.png"
        written.append(render(ctx, promo_small_html(icon), PROMO, out_dir / "promo-small.png"))
        written.append(render(ctx, promo_marquee_html(icon, top), MARQUEE, out_dir / "promo-marquee.png"))
        written.append(Path(shutil.copy(icon, out_dir / "icon128.png")))
    return written


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=REPO_DIR / "dist" / "store",
                        help="output directory (default: dist/store/)")
    parser.add_argument("--headed", action="store_true", help="show the browser while capturing")
    args = parser.parse_args(argv)
    for path in build(args.out, headless=not args.headed):
        print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
