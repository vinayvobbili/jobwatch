"""The README's and the site's animated demo, site/demo.gif: about 25 silent seconds, each part named by a caption.

    python scripts/videos/gif.py              # record, compose and write site/demo.gif
    python scripts/videos/gif.py --dry        # a screenshot after each action, to check framing
    python scripts/videos/gif.py --compose    # again from the clips already recorded (captions, size)

Today's ranked jobs, the extension on a company's application (its sure answers, the suggestions tagged "check", the
drafted essay, the panel's next step, the person's own Submit), then the tracked applications. Real `jobwatch ui` and
real extension on made-up data (the side panel docked as extension.py docks it); nothing calls a model or a board.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import extension
from beside import beside
from common import EXTENSION_TOOLS, demo_running

ROOT = Path(__file__).resolve().parent.parent.parent
WORK = ROOT / "scripts" / "demo" / "out" / "gif"
DEST = ROOT / "site" / "demo.gif"

VIEW = {"viewport": {"width": 1200, "height": 750}, "device_scale_factor": 2, "color_scheme": "light"}
PANEL = 390
WIDTH, HEIGHT = 960, 600  # the page in the GIF; the caption band sits above it
BAND = 72
FPS = 7
COLORS = 80
LOSSY = 90  # gifsicle's: at this level the text stays clean
MAX_BYTES = 5 * 1024 * 1024  # GitHub's image proxy won't show a README picture over 5 MB
END_SECONDS = 2.5

CAPTIONS = {
    "today": "New roles at the companies you watch, <b>ranked by fit</b>",
    "open": "On the company's own form, <b>one button</b> reads it",
    "fill": "Your sure answers <b>go straight in</b>",
    "suggest": "Suggestions are written on the form, tagged <b>check</b>",
    "essay": "Essays drafted from <b>your resume and stories</b>",
    "next": "The panel says what's next. <b>You press Submit.</b>",
    "track": "Then every application is <b>tracked</b>",
}

BAND_HTML = """<!doctype html><meta charset="utf-8"><style>
html, body { margin: 0; width: __W__px; height: __H__px; overflow: hidden; color: #f4f3ff;
  font: 25px/1 -apple-system, "SF Pro Display", system-ui, sans-serif;
  background: linear-gradient(90deg, #1b1740, #2a1d63 55%, #43228f); }
body { display: flex; align-items: center; gap: 22px; padding: 0 24px; box-sizing: border-box;
  border-bottom: 3px solid #8b5cf6; }
.wordmark { font-weight: 800; font-size: 27px; padding-right: 22px; border-right: 1px solid rgb(255 255 255 / .22); }
.wordmark b, p b { background: __GRAD__; -webkit-background-clip: text; color: transparent; }
p { margin: 0; font-weight: 600; white-space: nowrap; }
</style>__MARK__<p>__TEXT__</p>"""

END_HTML = """<!doctype html><meta charset="utf-8"><style>
html, body { margin: 0; width: __W__px; height: __H__px; overflow: hidden; color: #f4f3ff;
  font-family: -apple-system, "SF Pro Display", system-ui, sans-serif;
  background: radial-gradient(700px 420px at 88% -12%, #4b2bb8 0%, transparent 60%),
              radial-gradient(600px 400px at -10% 112%, #1f3fb0 0%, transparent 55%), #0e0d1f; }
body { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 24px; }
.wordmark { font-weight: 800; font-size: 96px; letter-spacing: -.03em; }
.wordmark b, p b { background: __GRAD__; -webkit-background-clip: text; color: transparent; }
p { margin: 0; font-size: 38px; font-weight: 600; }
.chips { display: flex; gap: 14px; margin-top: 18px; }
.chips span { border: 2px solid rgb(185 168 255 / .5); color: #e6e0ff; border-radius: 999px; padding: 9px 22px;
  font-size: 24px; font-weight: 600; background: rgb(109 92 255 / .18); }
</style>__MARK__<p>Your edits <b>teach the next draft.</b></p>
<div class="chips"><span>Free</span><span>Open source</span><span>Runs on your computer</span></div>"""


def page_html(template: str, text: str = "", size: tuple[int, int] = (WIDTH, BAND)) -> str:
    """A caption band or the end card, with the wordmark the way the app writes it ("watch" alone in colour)."""
    import store_assets  # chrome-extension/tools, on the path since demo_running(extension=True)

    return (template.replace("__W__", str(size[0])).replace("__H__", str(size[1]))
            .replace("__GRAD__", store_assets.NAME_GRAD).replace("__MARK__", store_assets.wordmark())
            .replace("__TEXT__", text))


# -- the three recordings --------------------------------------------------------------------------------------------

def today(rec, demo, cap) -> None:
    cap("today")
    rec.hold(0.9)
    rec.scroll(130, seconds=0.9)  # the best fit's pay, why and gaps, in frame
    rec.glide(1080, 290)  # its fit score
    rec.hold(1.2)


def apply(both, demo, cap) -> None:
    panel = both.panel_side()
    panel.page.locator("#lead-go").wait_for(timeout=20000)
    cap("open")
    panel.hold(0.6)
    panel.click("#lead-go", after=0.2)
    panel.page.locator("#fill").wait_for(timeout=20000)
    panel.hold(0.4)
    cap("fill")
    panel.click("#fill", after=0.8)
    cap("suggest")
    form = both.page_side()
    extension.wait_for_tags(demo, form, 4)
    form.scroll_to("label[for=sal]", margin=24)
    form.hold(1.4)

    cap("essay")
    extension.hover_essay_tag(demo, form)
    form.hold(2.2)
    form.page.mouse.move(2, 2)

    cap("next")  # Settings > Wait for my click, as it comes: the pay figure waits for the person
    panel = both.panel_side()
    panel.point_at("#next")
    panel.hold(0.8)
    panel.click("#waiting .put", after=1.2)
    form = both.page_side()
    form.scroll_to("label[for=years]", margin=60)
    form.click("._yesno_[data-name=flux] button:nth-child(2)", after=0.5)
    form.click("button[type=submit]", after=1.2)


def track(rec, demo, cap) -> None:
    cap("track")
    rec.hold(0.9)
    rec.scroll(220, seconds=0.9)
    rec.hold(1.4)


PARTS = (("today", today, lambda demo: f"{demo.url}#today"),
         ("apply", apply, extension.form_url),
         ("track", track, lambda demo: f"{demo.url}#applied"))


def record(work: Path, dry: bool) -> None:
    """Each part to work/NAME.mp4 (dry: screenshots under work/dry), and marks.json: when each caption starts."""
    from slidecast.recorder import Recorder

    raw = None if dry else work / "raw"
    shutil.rmtree(work / "raw", ignore_errors=True)
    shutil.rmtree(work / "dry", ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    if raw:
        raw.mkdir()
    marks: dict[str, list] = {}
    size = VIEW["viewport"]
    with demo_running(more=True, extension=True, record=raw, view=VIEW) as demo:
        for name, run, url in PARTS:
            clip = None if dry else work / f"{name}.mp4"
            shots = work / "dry" / name if dry else None
            if name == "apply":
                extension.prepare_suggestions(demo)
                opened = beside(demo, url(demo), clip, view=(size["width"], size["height"]), size=(WIDTH, HEIGHT),
                                panel_width=PANEL, shots=shots)
            else:
                opened = Recorder.open(demo.browser, url(demo), clip, width=size["width"], height=size["height"],
                                       scale=VIEW["device_scale_factor"], size=(WIDTH, HEIGHT), check=False,
                                       shots=shots)
            with opened as rec:
                found = marks.setdefault(name, [])
                run(rec, demo, lambda key, rec=rec, found=found: found.append([round(rec.elapsed, 2), key]))
        (work / "marks.json").write_text(json.dumps(marks, indent=1))


def spans(marks: list) -> list[tuple[str, float, float]]:
    """(caption, from, to) for one clip's marks: each caption stays until the next one, the last to the end."""
    starts = [at for at, _ in marks]
    ends = [*starts[1:], 10_000.0]
    return [(key, 0.0 if i == 0 else start, end)
            for i, ((_, key), start, end) in enumerate(zip(marks, starts, ends, strict=True))]


def overlay_filter(marks: list) -> str:
    """ffmpeg's filter for one clip: room for the band above it, and each caption's picture while it is its turn
    (input 0 is the clip, input i the i-th caption)."""
    chain = [f"[0:v]fps={FPS},pad={WIDTH}:{HEIGHT + BAND}:0:{BAND}:color=#1b1740[v0]"]
    for i, (_, start, end) in enumerate(spans(marks), 1):
        chain.append(f"[v{i - 1}][{i}:v]overlay=0:0:enable='gte(t,{start})*lt(t,{end})'[v{i}]")
    return ";".join(chain)


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def compose(work: Path, dest: Path) -> Path:
    """The recorded parts with their captions, then the end card, as one looping GIF."""
    from playwright.sync_api import sync_playwright

    marks = json.loads((work / "marks.json").read_text())
    pictures = work / "captions"
    pictures.mkdir(exist_ok=True)
    sys.path.insert(0, str(EXTENSION_TOOLS))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            def shot(html: str, size: tuple[int, int], out: Path) -> None:
                page = browser.new_page(viewport={"width": size[0], "height": size[1]})
                page.set_content(html)
                page.screenshot(path=str(out))
                page.close()

            for key, text in CAPTIONS.items():
                shot(page_html(BAND_HTML, text), (WIDTH, BAND), pictures / f"{key}.png")
            end = (WIDTH, HEIGHT + BAND)
            shot(page_html(END_HTML, size=end), end, pictures / "end.png")
        finally:
            browser.close()

    lossless = ["-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv444p"]
    parts = []
    for name, _, _ in PARTS:
        inputs = ["-i", str(work / f"{name}.mp4")]
        for key, _, _ in spans(marks[name]):
            inputs += ["-i", str(pictures / f"{key}.png")]
        out = work / f"part-{name}.mp4"
        ffmpeg(*inputs, "-filter_complex", overlay_filter(marks[name]), "-map", f"[v{len(marks[name])}]",
               *lossless, str(out))
        parts.append(out)
    ffmpeg("-loop", "1", "-framerate", str(FPS), "-t", str(END_SECONDS), "-i", str(pictures / "end.png"),
           *lossless, str(work / "part-end.mp4"))
    parts.append(work / "part-end.mp4")
    listing = work / "parts.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts))
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(listing), "-vf",
           f"split[a][b];[a]palettegen=max_colors={COLORS}:stats_mode=diff[p];"
           "[b][p]paletteuse=dither=none:diff_mode=rectangle", "-loop", "0", str(dest))
    if shutil.which("gifsicle"):
        subprocess.run(["gifsicle", "-O3", f"--lossy={LOSSY}", "-b", str(dest)], check=True)
    else:
        print("gifsicle is not installed (brew install gifsicle): the GIF is left unoptimised, a third larger")
    return dest


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", type=Path, default=WORK, help="clips and captions (git ignores the default)")
    ap.add_argument("--out", type=Path, default=DEST, help="the GIF (default site/demo.gif)")
    ap.add_argument("--dry", action="store_true", help="screenshot each action instead of recording")
    ap.add_argument("--compose", action="store_true", help="only compose, from the clips already in --work")
    args = ap.parse_args(argv)
    work = args.work.expanduser().resolve()
    if not args.compose:
        record(work, args.dry)
    if not args.dry:
        out = compose(work, args.out.expanduser().resolve())
        size = out.stat().st_size
        print(f"Wrote {out} ({size / 1e6:.1f} MB)")
        if size > MAX_BYTES:
            sys.exit(f"{out.name} is over 5 MB: GitHub's image proxy would not show it in the README")


if __name__ == "__main__":
    main()
