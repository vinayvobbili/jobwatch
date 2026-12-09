"""The cards around the screen recordings: the title card (also the closing card's base) and the animated problem
scene. 1920 x 1080, jobwatch's violet look; accent text takes slidecast's brand gradient."""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path

from slidecast import Theme

THEME = Theme()
SCRIPTS = Path(__file__).resolve().parent.parent

BASE = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { width: 1920px; height: 1080px; overflow: hidden; color: #f4f3ff; position: relative;
  font-family: -apple-system, "SF Pro Display", "Helvetica Neue", Arial, sans-serif;
  background: radial-gradient(1500px 900px at 85% -10%, #4b2bb8 0%, transparent 60%),
              radial-gradient(1200px 800px at -10% 110%, #1f3fb0 0%, transparent 55%), #0e0d1f; }
.pip { display: grid; place-items: center; }
.pip .mascot { filter: drop-shadow(0 24px 40px rgb(0 0 0 / .45)); }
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
    """The opening card, shown silent for about 3 s, and again at the end under the tagline."""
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
    """The turn from the problem to the product: Pip, the product by name, then its tagline."""
    css = """
    body { display: flex; align-items: center; justify-content: center; gap: 80px; }
    h1 { font-size: 112px; letter-spacing: -.03em; line-height: 1.05; animation: rise .7s .1s both; }
    p { font-size: 52px; margin-top: 30px; color: #cfcbe8; max-width: 900px; line-height: 1.3;
      animation: rise .7s .9s both; }
    .pip { animation: pop .7s cubic-bezier(.2,1.4,.4,1) both; }
    @keyframes rise { from { opacity: 0; transform: translateY(40px); } to { opacity: 1; transform: none; } }
    @keyframes pop { from { opacity: 0; transform: scale(.6) rotate(-6deg); } to { opacity: 1; transform: none; } }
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
    @keyframes rise { from { opacity: 0; transform: translateY(40px); } to { opacity: 1; transform: none; } }
    @keyframes pop { from { opacity: 0; transform: scale(.6) rotate(-6deg); } to { opacity: 1; transform: none; } }
    """
    drawing, mascot = pip("eager", 380)
    return _page(css, f"{mascot}<p>{THEME.accent(html.escape(text))}</p>", drawing)


def problem_scene(lines: list[str], seconds: float, delays: list[float] | None = None, mood: str = "") -> str:
    """The pain, before the payoff: each line drops in as a card, one after another, and the pile gets heavier.

    `delays` are when each line drops in (seconds), to match the narration; without them the lines fall at even
    gaps over `seconds`. Animated with CSS only (slidecast steps the animations frame by frame); the last frame
    holds for as long as the narration runs. `mood` is an emoji showing the feeling of the framing line the voice says
    first (the line itself is not written): it pops in at the top at once and sways, with the lines dropping in
    below it."""
    gap = max(0.9, (seconds - 1.5) / max(1, len(lines)))
    delays = delays or [0.4 + i * gap for i in range(len(lines))]
    cards = "".join(
        f'<div class="line" style="animation-delay:{delays[i]:.2f}s;--tilt:{(-1) ** i * (1 + i % 3) * .35:.2f}deg">'
        f"{html.escape(line)}</div>" for i, line in enumerate(lines))
    css = """
    .pip { position: absolute; left: 60px; bottom: 40px; }
    .stack { position: absolute; inset: 0 0 0 220px; display: flex; flex-direction: column; align-items: center;
      justify-content: center; gap: 26px; }
    .line { font-size: 54px; font-weight: 650; letter-spacing: -.01em; padding: 26px 56px; border-radius: 24px;
      background: rgba(255,255,255,.07); border: 1px solid rgba(185,168,255,.35); opacity: 0;
      transform: translateY(-60px) rotate(var(--tilt)); animation: drop .7s cubic-bezier(.2,.9,.3,1.2) forwards;
      box-shadow: 0 24px 60px rgba(0,0,0,.35); }
    @keyframes drop { to { opacity: 1; transform: translateY(0) rotate(var(--tilt)); } }
    .mood { position: absolute; top: 40px; left: 220px; right: 0; text-align: center; font-size: 210px;
      line-height: 1.1; opacity: 0; filter: drop-shadow(0 18px 30px rgba(0,0,0,.4));
      animation: pop .7s .2s cubic-bezier(.2,1.4,.4,1) forwards, sway 3.2s 1s ease-in-out infinite; }
    .has-mood .stack { top: 300px; }
    @keyframes pop { from { opacity: 0; transform: scale(.4) rotate(-12deg); } to { opacity: 1; transform: none; } }
    @keyframes sway { 0%, 100% { transform: rotate(-4deg); } 50% { transform: rotate(4deg) translateY(-6px); } }
    @media (prefers-reduced-motion: reduce) { .mood { animation: pop .01s forwards; } }
    """
    drawing, mascot = pip("drizzle", 320)
    head = f'<div class="mood" role="img">{html.escape(mood)}</div>' if mood else ""
    wrap = "has-mood" if mood else ""
    return _page(css, f'<div class="{wrap}">{head}<div class="stack">{cards}</div></div>{mascot}', drawing)


def preview(out: Path, name: str = "jobwatch-demo") -> list[Path]:
    """`name`'s cards as pictures, each once its animation is done: the title, the problem, the turn, and any card
    scene of its own (the ones made at build time too), to check them by eye without rendering the video."""
    sys.path.insert(0, str(SCRIPTS / "videos"))
    from common import EXTENSION_TOOLS, TAGLINE
    from playwright.sync_api import sync_playwright
    from stories import VIDEOS as TOUR
    from tutorials import TUTORIALS

    video = {**TOUR, **TUTORIALS}[name]
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(EXTENSION_TOOLS))
    problem = problem_scene(video.problem, 7.0, mood=video.problem_mood)
    pages = {"title": title_card(video.subtitle), "problem": problem,
             "turn": turn_card(TAGLINE)}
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
                page.wait_for_timeout(8000)
                done.append(out / f"{key}.png")
                page.screenshot(path=str(done[-1]))
                page.close()
        finally:
            browser.close()
    return done


if __name__ == "__main__":
    for path in preview(Path(sys.argv[1] if len(sys.argv) > 1 else "cards"), *sys.argv[2:3]):
        print(path)
