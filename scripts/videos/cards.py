# ruff: noqa: E501
"""The cards around the screen recordings: the title card, the warm opening with its drawn pictures, the turn to the
product, the bridges between places, and the closing card with the next step. 1920 x 1080, jobwatch's violet look;
accent text takes slidecast's brand gradient. Every picture is original and drawn on made-up data."""

from __future__ import annotations

import base64
import html
import json
import re
import sys
from pathlib import Path

from slidecast import Theme

THEME = Theme()
SCRIPTS = Path(__file__).resolve().parent.parent
ICON = SCRIPTS.parent / "chrome-extension" / "icons" / "icon128.png"
EXTENSION_TOOLS = SCRIPTS.parent / "chrome-extension" / "tools"

BASE = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { width: 1920px; height: 1080px; overflow: hidden; color: #f4f3ff; position: relative;
  font-family: -apple-system, "SF Pro Display", "Helvetica Neue", Arial, sans-serif;
  background: radial-gradient(1500px 900px at 85% -10%, #4b2bb8 0%, transparent 60%),
              radial-gradient(1200px 800px at -10% 110%, #1f3fb0 0%, transparent 55%), #0e0d1f; }
.pip { display: grid; place-items: center; }
.pip .mascot { filter: drop-shadow(0 24px 40px rgb(0 0 0 / .45)); }
@keyframes rise { from { opacity: 0; transform: translateY(40px); } to { opacity: 1; transform: none; } }
@keyframes pop { from { opacity: 0; transform: scale(.6) rotate(-6deg); } to { opacity: 1; transform: none; } }
.ln { display: block; white-space: nowrap; }
@media (prefers-reduced-motion: reduce) { * { animation-duration: .01s !important; animation-delay: 0s !important; } }
"""


def pip(pose: str, size: int) -> tuple[str, str]:
    """Pip, jobwatch's mascot, drawn as the app draws it (its page's own code): (its CSS, its place and script)."""
    for folder in (SCRIPTS, SCRIPTS.parent / "chrome-extension" / "tools"):
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
    import make_pip
    import pip_gallery

    page = make_pip.page_text()  # index.html with the parts it links: the drawing lives in static/page/
    script = (f'<script>{make_pip.script(page)}\ndocument.getElementById("pip").append('
              f"mascot({json.dumps(pose)}, {size}));</script>")
    return pip_gallery.tokens(page) + make_pip.rules(page), f'<div class="pip" id="pip"></div>{script}'


def _page(css: str, body: str, drawing: str = "") -> str:
    head = f'<!doctype html><html><head><meta charset="utf-8"><style>{drawing}{BASE}{css}</style></head>'
    return f'{head}<body class="dark">{body}</body></html>'


def _balanced(left_right: list[tuple[str, str]]) -> tuple[str, str]:
    return min(left_right, key=lambda pair: max(len(pair[0]), len(pair[1])))


def fit_lines(text: str, most: int) -> list[str]:
    """Where a title, subtitle or bubble breaks: nowhere if it fits in `most` letters; else each sentence gets its own
    line, and a sentence too long for one breaks after a comma or colon, or, with neither, between two words leaving
    at least three on each side. Never inside a word."""
    text = text.strip()
    if len(text) <= most:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    if len(sentences) > 1:
        return [line for sentence in sentences for line in fit_lines(sentence, most)]
    cuts = [(text[:m.start()], text[m.end():]) for m in re.finditer(r"(?<=[,:;])\s+", text)]
    if not cuts:
        words = text.split()
        edge = 3 if len(words) >= 6 else 1
        cuts = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(edge, len(words) - edge + 1)]
    if not cuts:
        return [text]
    return [line for part in _balanced(cuts) for line in fit_lines(part, most)]


def lines(text: str, most: int, accent: bool = False) -> str:
    """`text` as unbreakable lines (fit_lines), so the browser never picks a break of its own."""
    shown = [html.escape(line) for line in fit_lines(text, most)]
    return "".join(f'<span class="ln">{THEME.accent(line) if accent else line}</span>' for line in shown)


# how many letters a line holds on each card, for its type size and width
SUBTITLE_MOST, TAGLINE_MOST, CLOSING_MOST, HOW_MOST, BRIDGE_MOST = 62, 46, 38, 68, 24


def title_card(subtitle: str) -> str:
    """The opening card, shown silent for about 3 s."""
    css = """
    .card { position: absolute; inset: 0 0 100px; display: flex; flex-direction: column; align-items: center;
      justify-content: center; text-align: center; }
    h1 { font-size: 128px; letter-spacing: -.03em; margin-top: 20px; line-height: 1; }
    p { font-size: 44px; margin-top: 30px; color: #cfcbe8; line-height: 1.35; }
    """
    drawing, mascot = pip("waving", 340)
    body = (f'<div class="card">{mascot}<h1>job{THEME.accent("watch")}</h1>'
            f"<p>{lines(subtitle, SUBTITLE_MOST)}</p></div>")
    return _page(css, body, drawing)


def turn_card(tagline: str) -> str:
    """The turn from the opening to the product: Pip, the product by name, then its tagline."""
    css = """
    body { display: flex; align-items: center; justify-content: center; gap: 70px; }
    h1 { font-size: 112px; letter-spacing: -.03em; line-height: 1.05; animation: rise .7s .1s both; }
    p { font-size: 52px; margin-top: 30px; color: #cfcbe8; line-height: 1.3; animation: rise .7s .9s both; }
    .meet { font-weight: 300; color: #a9a4cc; margin-right: .06em; }
    .pip { animation: pop .7s cubic-bezier(.2,1.4,.4,1) both; }
    """
    drawing, mascot = pip("launching", 440)
    name = f'<span class="meet">Meet</span> job{THEME.accent("watch")}'  # muted, so the name reads as one word
    body = f'{mascot}<div><h1>{name}</h1><p>{lines(tagline, TAGLINE_MOST)}</p></div>'
    return _page(css, body, drawing)


def bridge_card(text: str) -> str:
    """A short transition between two parts of a walkthrough: Pip and one line saying where the next scene is."""
    css = """
    body { display: flex; align-items: center; justify-content: center; gap: 70px; }
    p { font-size: 84px; font-weight: 700; letter-spacing: -.02em; line-height: 1.12; max-width: 1000px;
      animation: rise .7s .2s both; }
    .pip { animation: pop .7s cubic-bezier(.2,1.4,.4,1) both; }
    """
    drawing, mascot = pip("eager", 380)
    return _page(css, f"{mascot}<p>{lines(text, BRIDGE_MOST, accent=True)}</p>", drawing)


def opening_delays(delays: list[float], hero: str = "") -> list[float]:
    """When each picture drops in: at its words; with nothing else on screen meanwhile, the first at once."""
    return list(delays) if hero else [0.4, *delays[1:]]


def opener_scene(pictures: list[tuple[str, str]], delays: list[float], hero: str = "") -> str:
    """The warm opening: the problem in the middle, drawn as the voice says it, and a small Pip in a corner.

    `pictures` are (name in pictures.PICTURES, label); `delays` are when each drops in (seconds, in step with the
    narration). `hero` ("gears": the moving parts) is drawn big for the first line and leaves as the first picture
    arrives; without one the first picture is there from the start. Animated with CSS only (slidecast steps the
    animations frame by frame); the last frame holds for as long as the narration runs."""
    import pictures as art

    delays = opening_delays(delays, hero)
    cells = "".join(
        f'<figure class="pic" style="animation-delay:{delays[i]:.2f}s">{art.art(key)}'
        f'<figcaption>{html.escape(label)}</figcaption></figure>' for i, (key, label) in enumerate(pictures))
    width = {1: 820, 2: 700, 3: 560}[len(pictures)]
    big = f'<div class="hero">{getattr(art, hero)()}</div>' if hero else ""
    css = f"""
    .corner {{ position: absolute; left: 50px; top: 40px; animation: pop .7s .2s cubic-bezier(.2,1.4,.4,1) both; }}
    .hero {{ position: absolute; inset: 120px 0 40px; display: flex; align-items: center; justify-content: center;
      animation: leave .6s {max(1.0, delays[0] - 0.6):.2f}s forwards; }}
    .hero svg {{ width: 1500px; height: auto; filter: drop-shadow(0 24px 40px rgba(0,0,0,.4)); }}
    @keyframes leave {{ to {{ opacity: 0; transform: scale(.7); }} }}
    .row {{ position: absolute; left: 60px; right: 60px; top: 230px; bottom: 40px; display: flex;
      justify-content: center; align-items: center; gap: 40px; }}
    .pic {{ width: {width}px; opacity: 0; text-align: center; animation: rise .8s cubic-bezier(.2,.9,.3,1.1) forwards; }}
    .pic svg {{ width: 100%; height: auto; display: block; filter: drop-shadow(0 20px 36px rgba(0,0,0,.4)); }}
    figcaption {{ display: inline-block; margin-top: 6px; font-size: 56px; font-weight: 750; padding: 8px 40px;
      border-radius: 40px; background: linear-gradient(135deg, #7c5cff, #c55cff); white-space: nowrap; }}
    """
    drawing, mascot = pip("waving", 150)
    return _page(css, f'<div class="corner">{mascot}</div>{big}<div class="row">{cells}</div>', drawing)


def finale_card(line: str) -> str:
    """The very last card, the one the on-form suggestions video ends on: logo, headline, `line`, the repo link, the
    QR code to the extension's Web Store page, and Pip with a balloon."""
    if str(EXTENSION_TOOLS) not in sys.path:
        sys.path.insert(0, str(EXTENSION_TOOLS))
    import pip_slide

    return pip_slide.end_card(pip_slide.end_slide(html.escape(line)), (1920, 1080))


def closing_card(now: str, upnext: str, ways: tuple[tuple[str, str], ...] = (), note: str = "") -> str:
    """The closing card: what to do now, and which video comes next. Pip cheers; `ways` are the ways to install it,
    (name, what to do) lettered A and B under the headline, and `note` a line under them."""
    css = """
    body { display: flex; align-items: center; justify-content: center; gap: 60px; }
    h1 { font-size: 72px; line-height: 1.16; letter-spacing: -.02em; animation: rise .7s .3s both; }
    .how { margin-top: 34px; font-size: 40px; line-height: 1.45; color: #7ee2a8; animation: rise .7s 1s both; }
    .how b { display: block; color: #cfcbe8; }
    .how p { display: flex; gap: 22px; margin-top: 18px; } .how i { font-style: normal; font-weight: 750; }
    .how em { font-style: normal; display: block; font-weight: 750; color: #f4f3ff; }
    .note { margin-top: 30px; font-size: 40px; font-weight: 750; animation: rise .7s 1.2s both; }
    .next { display: inline-block; margin-top: 44px; font-size: 56px; font-weight: 750; padding: 16px 44px;
      white-space: nowrap; border-radius: 50px; background: linear-gradient(135deg, #7c5cff, #c55cff);
      animation: rise .7s 1.5s both; }
    .pip { animation: pop .7s cubic-bezier(.2,1.4,.4,1) both; }
    """
    drawing, mascot = pip("cheering", 340)
    items = "".join(f"<p><i>{letter}</i><span><em>{html.escape(name)}</em>{lines(do, HOW_MOST)}</span></p>"
                    for letter, (name, do) in zip("AB", ways, strict=False))
    more = f'<div class="how"><b>Two ways to install</b>{items}</div>' if ways else ""
    more += f'<p class="note">{html.escape(note)}</p>' if note else ""
    body = (f'{mascot}<div class="words"><h1>{lines(now, CLOSING_MOST, accent=True)}</h1>{more}'
            f'<span class="next">{html.escape(upnext)}</span></div>')
    return _page(css, body, drawing)


WINDOW = """
.win { position: absolute; left: 210px; top: 100px; width: 1500px; height: 880px; border-radius: 22px; overflow: hidden;
  background: #fff; box-shadow: 0 50px 120px rgba(0,0,0,.6); border: 1px solid rgba(255,255,255,.2); color: #2a2150; }
.chrome { height: 84px; background: #e9e6fb; display: flex; align-items: center; gap: 18px; padding: 0 26px; }
.dots { display: flex; gap: 10px; } .dots i { width: 16px; height: 16px; border-radius: 50%; background: #ff5f57; }
.dots i:nth-child(2) { background: #febc2e; } .dots i:nth-child(3) { background: #28c840; }
.url { flex: 1; height: 48px; border-radius: 24px; background: #fff; display: flex; align-items: center; padding: 0 24px;
  font-size: 26px; color: #5b5380; }
.tools { display: flex; align-items: center; gap: 18px; }
.tool { width: 44px; height: 44px; border-radius: 12px; background: #cfc9ee; }
.page { padding: 56px 80px; }
.bar { height: 18px; border-radius: 9px; background: #e6e2fa; margin-top: 20px; }
"""


def icon_uri() -> str:
    """The extension's toolbar icon, to put in a page."""
    return "data:image/png;base64," + base64.b64encode(ICON.read_bytes()).decode()


def jobboard_card() -> str:
    """A company's own job board opening in a new browser tab: an invented company and a neutral page of our own
    style (no real board's layout or brand), with the Apply button the application starts from."""
    css = WINDOW + f"""
    .jwi {{ width: 52px; height: 52px; border-radius: 14px; background: url({icon_uri()}) center/cover; }}""" + """
    .win { animation: grow .9s .2s cubic-bezier(.2,1,.3,1) both; transform-origin: 14% 96%; }
    @keyframes grow { from { opacity: 0; transform: scale(.25); } to { opacity: 1; transform: none; } }
    h2 { font-size: 40px; color: #7c5cff; letter-spacing: -.01em; }
    h1 { font-size: 78px; margin-top: 30px; letter-spacing: -.02em; }
    .meta { margin-top: 20px; display: flex; gap: 16px; }
    .meta span { font-size: 30px; padding: 8px 24px; border-radius: 30px; background: #efecff; font-weight: 650; }
    .apply { display: inline-block; margin-top: 56px; font-size: 40px; font-weight: 750; color: #fff; padding: 20px 54px;
      border-radius: 18px; background: linear-gradient(135deg, #7c5cff, #c55cff); }
    """
    body = ('<div class="win"><div class="chrome"><div class="dots"><i></i><i></i><i></i></div>'
            '<div class="url">careers.initech.example/jobs/platform-engineer</div>'
            '<div class="tools"><div class="tool"></div><div class="tool"></div><div class="jwi"></div></div></div>'
            '<div class="page"><h2>Initech Careers</h2><h1>Platform Engineer</h1>'
            '<div class="meta"><span>Remote</span><span>Full time</span></div>'
            '<div class="bar" style="width:70%"></div><div class="bar" style="width:62%"></div>'
            '<div class="bar" style="width:66%"></div><div class="bar" style="width:48%"></div>'
            '<span class="apply">Apply for this job</span></div></div>')
    return _page(css, body)


def toolbar_card() -> str:
    """Where the side panel comes from: the browser's toolbar with the jobwatch icon ringed, a click, and the panel
    sliding in from the right edge. The real panel (and its glowing Fill button) takes over in the next scene."""
    icon = icon_uri()
    css = WINDOW + """
    .jw { position: relative; width: 52px; height: 52px; border-radius: 14px; background: url(ICON) center/cover;
      animation: ring 1.2s 1.4s 2 ease-out; box-shadow: 0 0 0 0 rgba(124,92,255,0); }
    .jw::after { content: ""; position: absolute; inset: -10px; border-radius: 22px; border: 5px solid #7c5cff;
      box-shadow: 0 0 30px 6px rgba(124,92,255,.7); opacity: 0; animation: show .5s .7s forwards; }
    @keyframes show { to { opacity: 1; } }
    @keyframes ring { 0% { box-shadow: 0 0 0 0 rgba(124,92,255,.7); } 100% { box-shadow: 0 0 0 28px rgba(124,92,255,0); } }
    .cursor { position: absolute; left: 700px; top: 520px; width: 52px; height: 52px; z-index: 5;
      animation: glide 1.3s .3s cubic-bezier(.4,0,.2,1) forwards; }
    @keyframes glide { to { left: 1396px; top: 40px; } }
    .panel { position: absolute; right: 0; top: 84px; bottom: 0; width: 460px; background: #fff; z-index: 4;
      box-shadow: -14px 0 50px rgba(30,20,80,.3); border-left: 2px solid #d9d3ff; transform: translateX(110%);
      animation: slide .8s 1.9s cubic-bezier(.2,1,.3,1) forwards; padding: 30px; }
    @keyframes slide { to { transform: none; } }
    .panel h3 { display: flex; align-items: center; gap: 16px; font-size: 40px; }
    .panel h3 i { width: 52px; height: 52px; border-radius: 14px; background: url(ICON) center/cover; }
    h1 { font-size: 54px; } .field { margin-top: 26px; height: 56px; border-radius: 12px; border: 3px solid #e6e2fa; }
    """.replace("ICON", icon)
    body = ('<div class="win"><div class="chrome"><div class="dots"><i></i><i></i><i></i></div>'
            '<div class="url">careers.initech.example/jobs/platform-engineer/apply</div>'
            '<div class="tools"><div class="tool"></div><div class="tool"></div><div class="jw"></div></div></div>'
            '<div class="page" style="width:1030px"><h1>Apply to Initech</h1><div class="field"></div>'
            '<div class="field"></div><div class="field"></div><div class="field" style="height:140px"></div></div>'
            '<svg class="cursor" viewBox="0 0 24 24"><path d="M3 2 L3 19 L8 15 L11 22 L14 21 L11 14 L18 14 Z" '
            'fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg>'
            '<div class="panel"><h3><i></i>jobwatch</h3>'
            '<div class="bar" style="margin-top:34px"></div><div class="bar" style="width:60%"></div></div></div>')
    return _page(css, body)


def preview(out: Path, name: str = "jobwatch-demo") -> list[Path]:
    """`name`'s cards as pictures, each once its animation is done: the title, the opening, the turn, the closing
    card and any card scene of its own (the ones made at build time too), to check them by eye without rendering."""
    sys.path.insert(0, str(SCRIPTS / "videos"))
    from common import cue_times
    from playwright.sync_api import sync_playwright
    from stories import VIDEOS as TOUR
    from tutorials import TUTORIALS

    video = {**TOUR, **TUTORIALS}[name]
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(EXTENSION_TOOLS))
    delays = cue_times(video.problem_say, video.problem_cues)
    pages = {"title": title_card(video.subtitle),
             "opener": opener_scene(video.problem_art, delays, video.problem_hero),
             "turn": turn_card(video.tagline), "closing": closing_card(*video.closing)}
    if video.finale:
        pages["finale"] = finale_card(video.finale)
    done = []
    held = {}  # a card scene is pictured at its end: its pieces drop in as the narration names them
    with sync_playwright() as p:
        for scene in video.scenes:
            if scene.html:
                held[scene.name] = scene.seconds
                pages[scene.name] = scene.html(p, out / "stills") if callable(scene.html) else scene.html
        browser = p.chromium.launch()
        try:
            for key, content in pages.items():
                page = browser.new_page(viewport={"width": 1920, "height": 1080})  # fresh: each card has a script
                page.set_content(content)
                seconds = delays[-1] + 1.5 if key == "opener" else max(8, held.get(key, 0))
                page.wait_for_timeout(int(seconds * 1000))
                done.append(out / f"{key}.png")
                page.screenshot(path=str(done[-1]))
                page.close()
        finally:
            browser.close()
    return done


if __name__ == "__main__":
    for path in preview(Path(sys.argv[1] if len(sys.argv) > 1 else "cards"), *sys.argv[2:3]):
        print(path)
