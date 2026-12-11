"""Pull still frames out of a rendered video for review: one at every scene change, plus one every few seconds.

    python scripts/videos/review_frames.py VIDEO.mp4 OUTDIR [--every 5] [--threshold 0.3]

OUTDIR must not exist yet or be empty. Frames are named `<mm>m<ss>s-<kind>.jpg` (kind: `cut` or `tick`), scaled to 960
wide so they are cheap to look at. Prints one line per frame. Needs ffmpeg on the PATH.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

CUT = re.compile(r"pts_time:([0-9.]+)")


def cut_times(video: Path, threshold: float) -> list[float]:
    """Seconds at which the picture changes by more than `threshold` (0 to 1)."""
    run = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(video), "-vf", f"select='gt(scene,{threshold})',showinfo", "-an",
         "-f", "null", "-"], capture_output=True, text=True, check=True)
    return [float(m.group(1)) for m in CUT.finditer(run.stderr)]


def duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def plan(cuts: list[float], total: float, every: float) -> list[tuple[float, str]]:
    """(second, kind) for every frame to take, in time order. A tick within 1 s of a cut is dropped."""
    ticks = []
    t = 0.0
    while t < total - 0.3:
        ticks.append(t)
        t += every
    marks = {round(c, 1): "cut" for c in cuts}
    for t in ticks:
        if all(abs(t - c) > 1.0 for c in cuts):
            marks[round(t, 1)] = "tick"
    return sorted((s, k) for s, k in marks.items() if s < total)


def name(second: float, kind: str) -> str:
    whole = int(second)
    return f"{whole // 60:02d}m{whole % 60:02d}s-{kind}.jpg" if kind == "tick" else \
        f"{whole // 60:02d}m{whole % 60:02d}.{int((second - whole) * 10)}s-{kind}.jpg"


def extract(video: Path, out: Path, every: float = 5.0, threshold: float = 0.3) -> list[Path]:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    frames = []
    for second, kind in plan(cut_times(video, threshold), duration(video), every):
        target = out / name(second, kind)
        subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{second}",
                        "-i", str(video), "-frames:v", "1", "-vf", "scale=960:-1", "-q:v", "4", str(target)],
                       check=True)
        frames.append(target)
    return frames


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--every", type=float, default=5.0)
    ap.add_argument("--threshold", type=float, default=0.3)
    args = ap.parse_args(argv)
    for frame in extract(args.video, args.out, args.every, args.threshold):
        print(frame)
    return 0


if __name__ == "__main__":
    sys.exit(main())
