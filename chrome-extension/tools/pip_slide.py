"""Pip's slides, and the closing card the videos share: Pip in a pose with a prop on one side, one idea in big type
on the other. The on-form suggestions video (suggest_video.py) is built from them, and the jobwatch tour
(scripts/videos) ends on the same closing slide: the logo, "Less typing. More applying." and the repo link. Only the
suggestions video adds the QR code to the extension's page on the Chrome Web Store (end_card).
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import harness
import make_pip
import real_chrome
import store_assets

sys.path.insert(0, str(store_assets.REPO_DIR / "scripts"))
import pip_gallery

STORE_URL = "https://chromewebstore.google.com/detail/jobwatch-application-fill/abackmpdpfflgiaccgfkababjplgolfi"
STORE_LABEL = "Get it on the Chrome Web Store"  # under the QR code
REPO_URL = "github.com/vinayvobbili/jobwatch"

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


def end_slide(line: str) -> Slide:
    """The closing slide, with `line` under the headline. Pip floats up with a balloon."""
    return Slide("end", "floating", "Less typing.<br><b>More applying.</b>", line, (), seconds=4.5, name=True,
                 code=REPO_URL)


def slide_html(slide: Slide, size=real_chrome.WINDOW, shot: Path | None = None) -> str:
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


def end_card(slide: Slide, size=real_chrome.WINDOW) -> str:
    """The closing card: the closing slide with the QR code to the Web Store beside it."""
    from slidecast.qr import qr_tile

    tile = qr_tile(STORE_URL, STORE_LABEL)  # a viewer scans the install page off the screen
    return slide_html(slide, size).replace("</body>", tile + "</body>", 1)
