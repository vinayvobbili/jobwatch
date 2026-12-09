# ruff: noqa: E501
"""The cards around the screen recordings: the title card, the warm opening with its drawn pictures, the turn to the
product, the bridges between places, and the closing card with the next step. 1920 x 1080, jobwatch's violet look;
accent text takes slidecast's brand gradient. Every picture is original and drawn on made-up data."""

from __future__ import annotations

import base64
import html
import json
import sys
from pathlib import Path

from slidecast import Theme

THEME = Theme()
SCRIPTS = Path(__file__).resolve().parent.parent
ICON = SCRIPTS.parent / "chrome-extension" / "icons" / "icon128.png"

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
@media (prefers-reduced-motion: reduce) { * { animation-duration: .01s !important; animation-delay: 0s !important; } }
"""


def pip(pose: str, size: int) -> tuple[str, str]:
    """Pip, jobwatch's mascot, drawn as the app draws it (its page's own code): (its CSS, its place and script)."""
    for folder in (SCRIPTS, SCRIPTS.parent / "chrome-extension" / "tools"):
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
    import make_pip
    import pip_gallery

    page = make_pip.PAGE.read_text(encoding="utf-8")
    script = (f'<script>{make_pip.script(page)}\ndocument.getElementById("pip").append('
              f"mascot({json.dumps(pose)}, {size}));</script>")
    return pip_gallery.tokens(page) + make_pip.rules(page), f'<div class="pip" id="pip"></div>{script}'


def _page(css: str, body: str, drawing: str = "") -> str:
    head = f'<!doctype html><html><head><meta charset="utf-8"><style>{drawing}{BASE}{css}</style></head>'
    return f'{head}<body class="dark">{body}</body></html>'


def title_card(subtitle: str) -> str:
    """The opening card, shown silent for about 3 s."""
    css = """
    .card { position: absolute; inset: 0 0 100px; display: flex; flex-direction: column; align-items: center;
      justify-content: center; text-align: center; }
    h1 { font-size: 128px; letter-spacing: -.03em; margin-top: 20px; line-height: 1; }
    p { font-size: 44px; margin-top: 30px; color: #cfcbe8; line-height: 1.35; max-width: 1400px; }
    """
    drawing, mascot = pip("waving", 340)
    body = (f'<div class="card">{mascot}<h1>job{THEME.accent("watch")}</h1>'
            f"<p>{html.escape(subtitle)}</p></div>")
    return _page(css, body, drawing)


def turn_card(tagline: str) -> str:
    """The turn from the opening to the product: Pip, the product by name, then its tagline."""
    css = """
    body { display: flex; align-items: center; justify-content: center; gap: 80px; }
    h1 { font-size: 112px; letter-spacing: -.03em; line-height: 1.05; animation: rise .7s .1s both; }
    p { font-size: 52px; margin-top: 30px; color: #cfcbe8; max-width: 900px; line-height: 1.3;
      animation: rise .7s .9s both; }
    .pip { animation: pop .7s cubic-bezier(.2,1.4,.4,1) both; }
    """
    drawing, mascot = pip("launching", 520)
    body = f'{mascot}<div><h1>Meet job{THEME.accent("watch")}</h1><p>{html.escape(tagline)}</p></div>'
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
    return _page(css, f"{mascot}<p>{THEME.accent(html.escape(text))}</p>", drawing)


def opener_scene(pictures: list[tuple[str, str]], delays: list[float], mood: str = "") -> str:
    """The warm opening: a bright emoji and a smiling Pip while the voice sets the scene, then, as the narration
    reaches each part, one drawn picture drops in with a label of at most two words.

    `pictures` are (name in pictures.PICTURES, label); `delays` are when each drops in (seconds, in step with the
    narration). Animated with CSS only (slidecast steps the animations frame by frame); the last frame holds for as
    long as the narration runs. Emoji and Pip tuck into the top-left corner as the first picture arrives."""
    import pictures as art

    cells = "".join(
        f'<figure class="pic" style="animation-delay:{delays[i]:.2f}s">{art.art(key)}'
        f'<figcaption>{html.escape(label)}</figcaption></figure>' for i, (key, label) in enumerate(pictures))
    tuck = max(1.5, delays[0] - 0.9)
    width = {1: 820, 2: 700, 3: 560}[len(pictures)]
    css = f"""
    .hero {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; gap: 70px;
      animation: tuck .9s {tuck:.2f}s cubic-bezier(.5,0,.2,1) forwards; }}
    .mood {{ font-size: 320px; line-height: 1; filter: drop-shadow(0 18px 30px rgba(0,0,0,.4)); opacity: 0;
      animation: pop .7s .2s cubic-bezier(.2,1.4,.4,1) forwards, sway 3.2s 1s ease-in-out infinite; }}
    .hero .pip {{ animation: pop .7s .5s cubic-bezier(.2,1.4,.4,1) both; }}
    @keyframes sway {{ 0%, 100% {{ transform: rotate(-4deg); }} 50% {{ transform: rotate(4deg) translateY(-6px); }} }}
    @keyframes tuck {{ to {{ transform: translate(-690px, -400px) scale(.36); }} }}
    .row {{ position: absolute; left: 60px; right: 60px; top: 230px; bottom: 40px; display: flex;
      justify-content: center; align-items: center; gap: 40px; }}
    .pic {{ width: {width}px; opacity: 0; text-align: center; animation: rise .8s cubic-bezier(.2,.9,.3,1.1) forwards; }}
    .pic svg {{ width: 100%; height: auto; display: block; filter: drop-shadow(0 20px 36px rgba(0,0,0,.4)); }}
    figcaption {{ display: inline-block; margin-top: 6px; font-size: 56px; font-weight: 750; padding: 8px 40px;
      border-radius: 40px; background: linear-gradient(135deg, #7c5cff, #c55cff); }}
    """
    drawing, mascot = pip("waving", 380)
    head = f'<div class="hero"><div class="mood" role="img">{html.escape(mood)}</div>{mascot}</div>'
    return _page(css, f'{head}<div class="row">{cells}</div>', drawing)


def closing_card(now: str, upnext: str, extra: str = "") -> str:
    """The last card: what to do now, and which video comes next (or the one line that says where to get jobwatch).
    Pip cheers; `extra` is an optional line of code under the headline (the install command)."""
    css = """
    body { display: flex; align-items: center; justify-content: center; gap: 90px; }
    .words { max-width: 1050px; }
    h1 { font-size: 78px; line-height: 1.12; letter-spacing: -.02em; animation: rise .7s .3s both; }
    code { display: inline-block; margin-top: 30px; font: 600 44px "SF Mono", Menlo, monospace; color: #7ee2a8;
      background: rgba(255,255,255,.08); padding: 14px 28px; border-radius: 16px; animation: rise .7s 1s both; }
    .next { display: inline-block; margin-top: 44px; font-size: 56px; font-weight: 750; padding: 16px 44px;
      border-radius: 50px; background: linear-gradient(135deg, #7c5cff, #c55cff); animation: rise .7s 1.5s both; }
    .pip { animation: pop .7s cubic-bezier(.2,1.4,.4,1) both; }
    """
    drawing, mascot = pip("cheering", 460)
    more = f"<br><code>{html.escape(extra)}</code>" if extra else ""
    body = (f'{mascot}<div class="words"><h1>{THEME.accent(html.escape(now))}</h1>{more}<br>'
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


def jobboard_card() -> str:
    """A company's own job board opening in a new browser tab: an invented company and a neutral page of our own
    style (no real board's layout or brand), with the Apply button the application starts from."""
    css = WINDOW + """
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
            '<div class="url">careers.initech.example/jobs/platform-engineer</div></div>'
            '<div class="page"><h2>Initech Careers</h2><h1>Platform Engineer</h1>'
            '<div class="meta"><span>Remote</span><span>Full time</span></div>'
            '<div class="bar" style="width:70%"></div><div class="bar" style="width:62%"></div>'
            '<div class="bar" style="width:66%"></div><div class="bar" style="width:48%"></div>'
            '<span class="apply">Apply for this job</span></div></div>')
    return _page(css, body)


def toolbar_card() -> str:
    """Where the side panel comes from: the browser's toolbar with the jobwatch icon ringed, a click, and the panel
    sliding in from the right edge. The real panel (and its glowing Fill button) takes over in the next scene."""
    icon = "data:image/png;base64," + base64.b64encode(ICON.read_bytes()).decode()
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
    from common import EXTENSION_TOOLS, cue_times
    from playwright.sync_api import sync_playwright
    from stories import VIDEOS as TOUR
    from tutorials import TUTORIALS

    video = {**TOUR, **TUTORIALS}[name]
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(EXTENSION_TOOLS))
    delays = cue_times(video.problem_say, video.problem_cues)
    pages = {"title": title_card(video.subtitle),
             "opener": opener_scene(video.problem_art, delays, video.problem_mood),
             "turn": turn_card(video.tagline), "closing": closing_card(*video.closing)}
    done = []
    with sync_playwright() as p:
        for scene in video.scenes:
            if scene.html:
                pages[scene.name] = scene.html(p, out / "stills") if callable(scene.html) else scene.html
        browser = p.chromium.launch()
        try:
            for key, content in pages.items():
                page = browser.new_page(viewport={"width": 1920, "height": 1080})  # fresh: each card has a script
                page.set_content(content)
                page.wait_for_timeout(int((delays[-1] + 1.5) * 1000) if key == "opener" else 8000)
                done.append(out / f"{key}.png")
                page.screenshot(path=str(done[-1]))
                page.close()
        finally:
            browser.close()
    return done


if __name__ == "__main__":
    for path in preview(Path(sys.argv[1] if len(sys.argv) > 1 else "cards"), *sys.argv[2:3]):
        print(path)
