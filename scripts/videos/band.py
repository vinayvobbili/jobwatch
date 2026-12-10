"""Find the flat grey strip Playwright leaves at the bottom of a screen recording whose frames came out shorter than
the record size. It happens now and then, to a whole clip, so build.py records the video again when it does.

    python scripts/videos/band.py CLIP.mp4 ...     # one line per clip: "grey band" or "ok"; exit 1 if any has one
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

WIDTH, ROWS = 96, 4  # the bottom strip of each sampled frame, shrunk: 96 x 4 pixels of the lowest 12 of 1080 lines
LINES = 12


def banded(strip: bytes) -> bool:
    """Whether one strip (RGB bytes) is the padding: every pixel the same neutral mid grey. A page there has text,
    borders or a tint of its own."""
    if not strip or len(strip) % 3:
        return False
    pixels = [strip[i:i + 3] for i in range(0, len(strip), 3)]
    first = pixels[0][0]
    return 112 <= first <= 144 and all(max(p) - min(p) <= 3 and abs(p[0] - first) <= 3 for p in pixels)


def has_band(clip: Path) -> bool:
    """Whether any frame of the clip, sampled once a second, ends in the grey strip."""
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(clip), "-vf",
         f"fps=1,crop=iw:{LINES}:0:ih-{LINES},scale={WIDTH}:{ROWS}:flags=area", "-f", "rawvideo", "-pix_fmt",
         "rgb24", "-"], check=True, capture_output=True).stdout
    size = WIDTH * ROWS * 3
    return any(banded(out[i:i + size]) for i in range(0, len(out) - size + 1, size))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("clips", nargs="+", type=Path)
    bad = 0
    for clip in parser.parse_args(argv).clips:
        found = has_band(clip)
        bad += found
        print(f"{clip.name}: {'grey band' if found else 'ok'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
