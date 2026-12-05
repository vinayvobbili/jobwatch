"""A page showing the toolbar icons as Chrome draws them, to check they read at 16px on a light and a dark toolbar.

    python chrome-extension/tools/icon_sheet.py --out icons.html      # then open it, or: html-png icons.html icons.png

Each size appears at its own pixels and blown up pixel for pixel. The images are inlined, so the page stands alone.
"""

from __future__ import annotations

import argparse
import base64
from pathlib import Path

from make_icons import ICONS_DIR, SIZES

TOOLBARS = (("Light toolbar", "#ffffff", "#202124"), ("Dark toolbar", "#35363a", "#e8eaed"))
ZOOMED = 128  # every size blown up to this many pixels


def sheet(icons: Path = ICONS_DIR) -> str:
    rows = []
    for name, back, ink in TOOLBARS:
        cells = []
        for size in SIZES:
            src = "data:image/png;base64," + base64.b64encode((icons / f"icon{size}.png").read_bytes()).decode()
            cells.append(f'<figure><img src="{src}" width="{size}" height="{size}">'
                         f'<img class="zoom" src="{src}" width="{ZOOMED}" height="{ZOOMED}">'
                         f"<figcaption>{size}px</figcaption></figure>")
        rows.append(f'<section style="background:{back};color:{ink}"><h2>{name}</h2>'
                    f'<div>{"".join(cells)}</div></section>')
    return ('<!doctype html><meta charset="utf-8"><style>body{margin:0;font:14px system-ui}section{padding:16px 24px}'
            "div{display:flex;gap:32px;align-items:flex-end}figure{margin:0;display:flex;flex-direction:column;"
            "align-items:center;gap:10px}.zoom{image-rendering:pixelated}</style>" + "".join(rows))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="the HTML file to write")
    args = parser.parse_args(argv)
    args.out.write_text(sheet(), encoding="utf-8")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
