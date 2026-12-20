"""A video's last frame against another's: whether a remix still ends on the original's end card, with all of its
details (12/20: a remix held the card's first frame, before its headline and chips had come in).

`last` reads the final frame small and grey; `gap` is the mean difference of two such frames (0 to 255). A frame
re-encoded from the same picture differs by about 1; a card missing its headline and chips by well over 5.

    python scripts/videos/end_frame.py VIDEO.mp4 ORIGINAL.mp4 [MORE.mp4 ...]   # each one's gap from ORIGINAL's
"""

from __future__ import annotations

import subprocess
from pathlib import Path

SIZE = (108, 192)  # a 9:16 frame, small: enough to see a headline or a row of chips come and go
MOST = 5.0  # the most a remix's last frame may differ from the original's


def last(video: Path, size: tuple[int, int] = SIZE):
    """The final frame of `video`, scaled to `size` (any shape is squeezed to it), as grey levels."""
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-sseof", "-0.5", "-i", str(video), "-an", "-vf",
                          f"scale={size[0]}:{size[1]},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    frame = size[0] * size[1]
    if len(raw) < frame:
        raise ValueError(f"{video}: no frame in its last half second")
    return np.frombuffer(raw[-frame:], dtype=np.uint8).reshape(size[1], size[0]).astype(float)


def gap(a, b) -> float:
    return round(float(abs(a - b).mean()), 2)


def same_ending(video: Path, original: Path) -> float:
    """How far `video`'s last frame is from `original`'s (gap); exits when it is past MOST."""
    found = gap(last(video), last(original))
    if found > MOST:
        raise SystemExit(f"{video.name}: its last frame is not the original's end card (they differ by {found:g}, "
                         f"at most {MOST:g}): a detail of the card is missing")
    return found


def main(argv: list[str] | None = None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description="How far each video's last frame is from the original's (mean grey "
                                             f"difference; above {MOST:g} a detail of the end card is missing).")
    ap.add_argument("video", type=Path)
    ap.add_argument("original", type=Path)
    ap.add_argument("more", type=Path, nargs="*", help="more videos, each against the same original")
    args = ap.parse_args(argv)
    reference = last(args.original)
    for video in (args.video, *args.more):
        found = gap(last(video), reference)
        print(f"{video.name}: {found:g}{'  MISSING DETAILS' if found > MOST else ''}")


if __name__ == "__main__":
    main()
