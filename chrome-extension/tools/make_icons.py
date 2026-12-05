"""Render the extension's toolbar/store icons: Pip, jobwatch's mascot.

    python chrome-extension/tools/make_icons.py            # writes chrome-extension/icons/

Pip's shapes and proportions are the page's drawing (jobwatch/static/index.html), in the same 160-wide coordinates.
The small sizes are drawn for their pixels, not scaled down: bigger eyes, a thicker tuft and fewer details, so the
bird still reads at 16px. Pure standard library, so it runs anywhere Python does. Rerun it after changing the shapes
or colours; the PNGs it writes are committed.
"""

from __future__ import annotations

import argparse
import math
import struct
import zlib
from pathlib import Path

SIZES = (16, 32, 48, 128)
ICONS_DIR = Path(__file__).resolve().parents[1] / "icons"
SUPERSAMPLE = 4
FROM, TO = (104, 104, 250), (162, 74, 240)  # the body: the gradient jobwatch's own icon uses, a shade lighter
WING, TUFT = (82, 70, 205), (112, 96, 246)
WHITE, INK, CHEEK = (255, 255, 255), (27, 31, 58), (236, 120, 214)

CURLS = (((72, 36), (68, 19), (76, 24)), ((84, 35), (88, 17), (97, 23)))  # the tuft: two curls (start, bend, end)

# What each size draws. view: the square of the drawing shown (left, top, side); eye: (distance from the middle,
# radius, pupil radius, glint radius); tuft: stroke width; the rest is drawn only where there are pixels for it.
# 128 leaves the transparent margin the store asks for around its icon.
LOOKS = {
    16: {"view": (30.0, 24.0, 100.0), "eye": (18.75, 16.5, 8.5, 0.0), "tuft": 9.0, "look": 0.0,
         "curls": (((73, 37), (70, 28), (63, 29)), ((87, 37), (90, 28), (97, 29)))},
    32: {"view": (29.0, 20.0, 104.0), "eye": (16.5, 13.5, 7.5, 2.8), "tuft": 8.0, "wings": True, "smile": 5.5},
    48: {"view": (27.0, 15.0, 111.0), "eye": (15.5, 12.0, 6.5, 2.3), "tuft": 6.5, "wings": True, "smile": 4.2,
         "cheeks": True, "sheen": True},
    128: {"view": (15.0, 5.0, 130.0), "eye": (15.0, 11.0, 5.5, 1.9), "tuft": 5.0, "wings": True, "smile": 3.0,
          "cheeks": True, "sheen": True},
}


def ellipse(cx, cy, rx, ry, paint, alpha=1.0, turn=0.0):
    """A filled ellipse, turned `turn` degrees about its middle: (bounding box, test, paint, alpha)."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    reach = max(rx, ry)

    def inside(u, v):
        x, y = (u - cx) * c + (v - cy) * s, (v - cy) * c - (u - cx) * s
        return (x / rx) ** 2 + (y / ry) ** 2 <= 1.0

    return (cx - reach, cy - reach, cx + reach, cy + reach), inside, paint, alpha


def curve(start, control, end, width, paint):
    """A round-capped stroke along a quadratic Bezier."""
    points = []
    for i in range(17):
        t = i / 16
        points.append(tuple((1 - t) ** 2 * start[k] + 2 * (1 - t) * t * control[k] + t * t * end[k] for k in (0, 1)))
    half = width / 2

    def inside(u, v):
        return any(_segment_distance(u, v, points[i], points[i + 1]) <= half for i in range(len(points) - 1))

    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return (min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half), inside, paint, 1.0


def _segment_distance(px, py, a, b):
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy or 1.0)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _body(u, v):
    t = max(0.0, min(1.0, ((u - 36) + (v - 32)) / 180))
    return tuple(a + (b - a) * t for a, b in zip(FROM, TO, strict=True))


def pip(size: int) -> list:
    """The layers of the icon at `size`, back to front."""
    look = LOOKS[size]
    apart, eye, pupil, glint = look["eye"]
    aside = look.get("look", 1.5)  # how far the pupils sit off the middle of the eyes
    layers = [curve(*curl, look["tuft"], TUFT) for curl in look.get("curls", CURLS)]
    layers.append(ellipse(80, 78, 44, 46, _body))
    if look.get("wings"):
        layers += [ellipse(39, 93, 8.5, 15, WING, turn=18), ellipse(121, 93, 8.5, 15, WING, turn=-18)]
    if look.get("sheen"):
        layers.append(ellipse(62, 47, 16, 8, WHITE, alpha=0.3, turn=-28))
    if look.get("cheeks"):
        layers += [ellipse(51, 84, 6.5, 4.2, CHEEK, alpha=0.8), ellipse(109, 84, 6.5, 4.2, CHEEK, alpha=0.8)]
    for side in (-1, 1):
        x = 80 + side * apart
        layers += [ellipse(x, 68, eye, eye, WHITE), ellipse(x + aside, 68 + aside, pupil, pupil, INK)]
        if glint:
            layers.append(ellipse(x + 3.6, 67.2, glint, glint, WHITE))
    if look.get("smile"):
        layers.append(curve((72, 90), (80, 99), (88, 90), look["smile"], WHITE))
    return layers


def render_png(size: int) -> bytes:
    """An antialiased RGBA PNG of the icon at `size` x `size`."""
    left, top, side = LOOKS[size]["view"]
    n = size * SUPERSAMPLE
    step = side / n
    samples = [[None] * n for _ in range(n)]  # (r, g, b) where something is drawn
    for (x0, y0, x1, y1), inside, paint, alpha in pip(size):
        for j in range(max(0, int((y0 - top) / step)), min(n, int((y1 - top) / step) + 2)):
            v = top + (j + 0.5) * step
            for i in range(max(0, int((x0 - left) / step)), min(n, int((x1 - left) / step) + 2)):
                u = left + (i + 0.5) * step
                if not inside(u, v):
                    continue
                colour = paint(u, v) if callable(paint) else paint
                under = samples[j][i]
                if alpha < 1 and under:
                    colour = tuple(c * alpha + b * (1 - alpha) for c, b in zip(colour, under, strict=True))
                samples[j][i] = colour
    rows = []
    for y in range(size):
        row = bytearray(b"\x00")  # filter type: none
        for x in range(size):
            drawn = [c for line in samples[y * SUPERSAMPLE:(y + 1) * SUPERSAMPLE]
                     for c in line[x * SUPERSAMPLE:(x + 1) * SUPERSAMPLE] if c]
            if not drawn:
                row += bytes(4)
                continue
            row += bytes([round(sum(c[k] for c in drawn) / len(drawn)) for k in range(3)])
            row.append(255 * len(drawn) // SUPERSAMPLE**2)
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ICONS_DIR, help="output directory")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        (args.out / f"icon{size}.png").write_bytes(render_png(size))
    print(f"Wrote {len(SIZES)} icons to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
