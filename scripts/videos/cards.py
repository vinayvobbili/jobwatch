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
TITLE_SUBTITLE_MOST = 21 # the title card's subtitle sits beside its picture, large enough to read in the README's grid
SUBTITLE_MOST, TAGLINE_MOST, CLOSING_MOST, HOW_MOST, BRIDGE_MOST = 62, 46, 38, 68, 24


# A player's picture: Pip and the wordmark centred on top; under them the words (thumb_art.LINES) on the left and the
# picture on the right, level with each other and apart, clear of the middle, where the play button goes. All of it
# stays above GitHub's control bar, which covers the bottom third of a player.
PLAYER_CSS = """
body { display: block; padding: 0; }
.brand { justify-content: center; height: 240px; }
.band { display: flex; align-items: center; justify-content: space-between; height: 494px; padding: 0 70px 0 50px; }
p { font-size: 108px; margin: 0; line-height: 1.1; letter-spacing: -.02em; }
.art { flex: 0 0 640px; }
.art svg { width: 640px; }
.play { position: absolute; left: 855px; top: 435px; width: 210px; height: 210px;
  filter: drop-shadow(0 14px 26px rgb(0 0 0 / .55)); }
.length { position: absolute; right: 36px; bottom: 36px; padding: 10px 24px; border-radius: 16px;
  background: rgb(0 0 0 / .82); color: #fff; font-size: 62px; font-weight: 700; line-height: 1.2; }
"""
PLAY_BUTTON = """<svg class="play" viewBox="0 0 200 200"><defs><linearGradient id="gloss" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#d9d4f5"/></linearGradient></defs>
<circle cx="100" cy="100" r="94" fill="url(#gloss)" stroke="#7c5cff" stroke-width="8"/>
<path d="M78 56 L150 100 L78 144 Z" fill="#4a2fd0" stroke="#4a2fd0" stroke-width="10" stroke-linejoin="round"/></svg>"""


def title_card(subtitle: str | tuple[str, ...], picture: str, length: str = "", first_frame: bool = False) -> str:
    """The opening card, shown silent for about 3 s, and so a video's thumbnail (GitHub shows the first frame): Pip and
    the wordmark with the subtitle on the left, `picture` (thumb_art.art(name): what the video is about) on the right.
    With `length` ("1:50", shown in the corner) it is a web page's picture of the video, with a play button in its very
    middle. With `first_frame` it is the same picture for GitHub's player, which shows its own controls: no button, no
    length, and slightly bigger words."""
    css = """
    body { display: flex; align-items: center; justify-content: center; gap: 40px; padding: 0 60px 30px; }
    .copy { flex: 0 0 990px; }
    .brand { display: flex; align-items: center; gap: 26px; }
    h1 { font-size: 140px; letter-spacing: -.03em; line-height: 1; }
    p { font-size: 96px; margin-top: 44px; color: #fff; line-height: 1.16; font-weight: 800; letter-spacing: -.015em; }
    .art { flex: 0 0 770px; filter: drop-shadow(0 30px 50px rgb(0 0 0 / .4)); }
    .art svg { width: 770px; height: auto; display: block; }
    """
    drawing, mascot = pip("waving", 250)
    words = (lines(subtitle, TITLE_SUBTITLE_MOST) if isinstance(subtitle, str)
             else "".join(f'<span class="ln">{html.escape(line)}</span>' for line in subtitle))
    brand = f'<div class="brand">{mascot}<h1>job{THEME.accent("watch")}</h1></div>'
    body = f'<div class="copy">{brand}<p>{words}</p></div><div class="art">{picture}</div>'
    if length or first_frame:
        body = f'{brand}<div class="band"><p>{words}</p><div class="art">{picture}</div></div>'
    if length:
        css, body = css + PLAYER_CSS, body + PLAY_BUTTON + f'<span class="length">{length}</span>'
    elif first_frame:
        css += PLAYER_CSS + "p { font-size: 122px; }"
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


def opener_scene(pictures: list[tuple[str, str]], delays: list[float], hero: str = "",
                 shots: list[str] | None = None) -> str:
    """The warm opening: the problem in the middle, drawn as the voice says it, and a small Pip in a corner.

    `pictures` are (name in pictures.PICTURES, label); `delays` are when each drops in (seconds, in step with the
    narration). `hero` ("gears": the moving parts) is drawn big for the first line and leaves as the first picture
    arrives; without one the first picture is there from the start. Animated with CSS only (slidecast steps the
    animations frame by frame); the last frame holds for as long as the narration runs. `shots` are the real pictures
    of application forms that the "form" picture shows (realpages.opening_shots)."""
    import pictures as art

    delays = opening_delays(delays, hero)
    cells = "".join(
        f'<figure class="pic" style="animation-delay:{delays[i]:.2f}s">{art.art(key, shots)}'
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
    """The very last card, the on-form suggestions video's closing slide: logo, headline, `line`, the repo link and Pip
    with a balloon. No QR code to the Web Store here: the tour is about a desktop app and has not introduced the
    extension."""
    if str(EXTENSION_TOOLS) not in sys.path:
        sys.path.insert(0, str(EXTENSION_TOOLS))
    import pip_slide

    return pip_slide.slide_html(pip_slide.end_slide(html.escape(line)), (1920, 1080))


def closing_card(now: str, upnext: str, ways: tuple[tuple[str, str], ...] = ()) -> str:
    """The closing card: what to do now, and which video comes next. Pip cheers; `ways` are the ways to install it,
    (name, what to do) lettered A and B under the headline."""
    css = """
    body { display: flex; align-items: center; justify-content: center; gap: 60px; }
    h1 { font-size: 72px; line-height: 1.16; letter-spacing: -.02em; animation: rise .7s .3s both; }
    .how { margin-top: 34px; font-size: 40px; line-height: 1.45; color: #7ee2a8; animation: rise .7s 1s both; }
    .how b { display: block; color: #cfcbe8; }
    .how p { display: flex; gap: 22px; margin-top: 18px; } .how i { font-style: normal; font-weight: 750; }
    .how em { font-style: normal; display: block; font-weight: 750; color: #f4f3ff; }
    .next { display: inline-block; margin-top: 44px; font-size: 56px; font-weight: 750; padding: 16px 44px;
      white-space: nowrap; border-radius: 50px; background: linear-gradient(135deg, #7c5cff, #c55cff);
      animation: rise .7s 1.5s both; }
    .pip { animation: pop .7s cubic-bezier(.2,1.4,.4,1) both; }
    """
    drawing, mascot = pip("cheering", 340)
    items = "".join(f"<p><i>{letter}</i><span><em>{html.escape(name)}</em>{lines(do, HOW_MOST)}</span></p>"
                    for letter, (name, do) in zip("AB", ways, strict=False))
    more = f'<div class="how"><b>Two ways to install</b>{items}</div>' if ways else ""
    body = (f'{mascot}<div class="words"><h1>{lines(now, CLOSING_MOST, accent=True)}</h1>{more}'
            f'<span class="next">{html.escape(upnext)}</span></div>')
    return _page(css, body, drawing)


def icon_uri() -> str:
    """The extension's toolbar icon, to put in a page."""
    return "data:image/png;base64," + base64.b64encode(ICON.read_bytes()).decode()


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
    import realpages
    import thumb_art

    pages = {"title": title_card(video.subtitle, thumb_art.art(name)),
             "opener": opener_scene(video.problem_art, delays, video.problem_hero,
                                    realpages.opening_shots(video.problem_art, out / "stills")),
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
