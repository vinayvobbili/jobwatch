"""A page of every Pip pose, each animating, to look at and pick from.

    python scripts/pip_gallery.py                        # writes pip-gallery.html here
    python scripts/pip_gallery.py --out /tmp/pip/gallery.html

The poses with a prop come first, each with the moments it turns up for (PIP_STAND_INS) in light and dark; a click on
one plays what a click plays on the page. The rest of Pip's poses follow. The drawing and its rules are the page's own
(jobwatch/static/index.html), taken out the way chrome-extension/tools/make_pip.py takes them, so the gallery is
always the current Pip. Pure standard library; the file it writes loads nothing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "chrome-extension" / "tools"))
import make_pip  # noqa: E402

PAGE = ROOT / "jobwatch" / "static" / "index.html"


def tokens(page: str) -> str:
    """The page's light and dark colour tokens, as rules for a .light and a .dark tile."""
    out = []
    for name, head in (("light", r":root"), ("dark", r':root\[data-theme="dark"\]')):
        found = re.search(rf"^{head} \{{(.*?)^\}}", page, re.MULTILINE | re.DOTALL)
        if not found:
            raise make_pip.PageChanged(f"the page has no {name} colour tokens")
        out.append(f".{name} {{{found.group(1)}}}")
    return "\n".join(out) + "\n"


STYLE = """
body { margin: 0; padding: 28px 36px 48px; color: #141a2e;
  font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: radial-gradient(1100px 560px at 8% -12%, rgba(99, 102, 241, .16), transparent 62%),
  radial-gradient(900px 520px at 102% -6%, rgba(236, 72, 153, .09), transparent 60%), #f3f4fa; }
header { position: relative; padding-left: 18px; margin-bottom: 22px; }
header::before { content: ""; position: absolute; left: 0; top: 4px; bottom: 4px; width: 5px; border-radius: 999px;
  background: linear-gradient(180deg, #5a5cf2, #a24af0); }
h1 { margin: 0; font-size: 28px; } h2 { margin: 30px 0 12px; font-size: 19px; }
header p { margin: 4px 0 0; color: #626a84; max-width: 80ch; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 16px; }
.grid.rest { grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); }
.card { border: 1px solid #dcdff0; border-top: 3px solid #7c5cf0; border-radius: 16px; background: #fff;
  padding: 14px 16px 16px; box-shadow: 0 10px 28px -16px rgba(20, 26, 46, .2); }
.card h3 { margin: 0; font-size: 16px; }
.card h3 code { font-size: 13px; color: #626a84; font-weight: 500; margin-left: 6px; }
.card .label { margin: 2px 0 10px; color: #626a84; font-size: 13px; }
.tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.tile { display: grid; place-items: center; padding: 10px 0 6px; border: 1px solid var(--line); border-radius: 12px;
  background: var(--panel-solid); cursor: pointer; }
.tile .mascot { width: 128px; height: auto; }
.rest .tiles { grid-template-columns: 1fr; } .rest .tile .mascot { width: 104px; }
.tile span { font-size: 11px; color: var(--muted); }
.moments { margin: 10px 0 0; display: flex; flex-wrap: wrap; gap: 6px; }
.moments b { font-size: 12px; font-weight: 600; padding: 2px 9px; border-radius: 999px;
  background: #eef0ff; color: #3b3fc0; }
.lines { margin: 8px 0 0; padding-left: 18px; color: #3a4160; font-size: 13px; }
@media (prefers-reduced-motion: reduce) { .mascot, .mascot * { animation: none !important; } }
"""

SCRIPT = """
const only = __ONLY__;
const props = [...new Set(Object.values(PIP_STAND_INS).flatMap(s => s.poses))]
  .filter(m => !only.length || only.includes(m));
const moments = mood => Object.entries(PIP_STAND_INS).filter(([, s]) => s.poses.includes(mood))
  .map(([k, s]) => `${s.moment} (with ${k})`);
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text) n.textContent = text;
  return n;
}
function play(svg) {
  svg.removeAttribute("data-play");
  void svg.getBoundingClientRect();
  svg.setAttribute("data-play", "");
  clearTimeout(svg.done);
  svg.done = setTimeout(() => svg.removeAttribute("data-play"), 2600);
}
function card(mood, big) {
  const c = el("article", "card"), h = el("h3", "", mood.charAt(0).toUpperCase() + mood.slice(1));
  h.append(el("code", "", mood));
  const tiles = el("div", "tiles");
  for (const theme of big ? ["light", "dark"] : ["light"]) {
    const t = el("button", `tile ${theme}`);
    t.type = "button";
    t.title = "Click: what a click on Pip plays";
    t.append(mascot(mood, big ? 128 : 104), el("span", "", theme));
    t.onclick = () => play(t.querySelector("svg"));
    tiles.append(t);
  }
  c.append(h, el("p", "label", PIP_MOODS[mood].label.replace(/^Pip, the mascot, /, "")), tiles);
  if (big) {
    const m = el("div", "moments");
    for (const s of moments(mood)) m.append(el("b", "", s));
    const l = el("ul", "lines");
    for (const s of PIP_MOODS[mood].lines || []) l.append(el("li", "", `“${s}”`));
    c.append(m, l);
  }
  return c;
}
document.getElementById("props").append(...props.map(m => card(m, true)));
const rest = only.length ? [] : Object.keys(PIP_MOODS).filter(m => !props.includes(m));
document.getElementById("rest").append(...rest.map(m => card(m, false)));
"""


def build(page: Path = PAGE, only: tuple[str, ...] = ()) -> str:
    """The gallery page; with `only`, just those poses with a prop."""
    text = page.read_text(encoding="utf-8")
    drawing = make_pip.script(text)
    if "</script" in drawing:
        raise make_pip.PageChanged("the drawing holds a closing script tag")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Pip's poses</title>
<style>{tokens(text)}{make_pip.rules(text)}{STYLE}</style></head>
<body>
<header><h1>Pip's poses</h1><p>Every pose, moving as it does on the page. The ones with a prop come first, with the
moments they take turns at; click a Pip for its click reaction. With reduced motion on, each is a still
pose.</p></header>
<h2>Pip with props</h2><section class="grid" id="props"></section>
<h2>Every other pose</h2><section class="grid rest" id="rest"></section>
<script>
{drawing}
{SCRIPT.replace("__ONLY__", json.dumps(list(only)))}
</script>
</body></html>
"""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("pip-gallery.html"), help="the file to write")
    parser.add_argument("--poses", default="", help="only these poses with a prop, comma-separated (to look closer)")
    args = parser.parse_args(argv)
    out = args.out.expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(only=tuple(p for p in args.poses.split(",") if p)), encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
