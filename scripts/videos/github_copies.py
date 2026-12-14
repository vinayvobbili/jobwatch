"""Copies of rendered videos small enough to attach on GitHub (10 MB on a free account), at the same frame size.

    python scripts/videos/github_copies.py OUTDIR VIDEO.mp4 [VIDEO.mp4 ...]

A video already under the limit is copied as it is. A bigger one is encoded again with x264 in two passes, at the
bit rate that fills the limit, keeping its frame size so text stays readable. Originals are never written to.
Needs ffmpeg on the PATH.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

LIMIT = 9_800_000  # bytes: under GitHub's 10 MB with room for the container
AUDIO_KBPS = 96


def video_kbps(seconds: float, limit: int = LIMIT) -> int:
    """The video bit rate that keeps picture plus sound under `limit` bytes, with 3% spare for the muxing."""
    return int(limit * 8 * 0.97 / seconds / 1000) - AUDIO_KBPS


def duration(video: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def encode(source: Path, out: Path, kbps: int) -> None:
    base = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), "-c:v", "libx264",
            "-preset", "slow", "-b:v", f"{kbps}k", "-pix_fmt", "yuv420p"]
    with tempfile.TemporaryDirectory() as tmp:
        log = str(Path(tmp) / "pass")
        subprocess.run([*base, "-pass", "1", "-passlogfile", log, "-an", "-f", "null", os.devnull], check=True)
        subprocess.run([*base, "-pass", "2", "-passlogfile", log, "-c:a", "aac", "-b:a", f"{AUDIO_KBPS}k",
                        "-movflags", "+faststart", str(out)], check=True)


def copy_for_github(source: Path, outdir: Path, limit: int = LIMIT) -> Path:
    out = outdir / source.name
    if out.resolve() == source.resolve():
        raise SystemExit(f"{source}: the copy would overwrite the original")
    outdir.mkdir(parents=True, exist_ok=True)
    if source.stat().st_size <= limit:
        shutil.copyfile(source, out)
    else:
        encode(source, out, video_kbps(duration(source), limit))
    if out.stat().st_size > limit:
        raise SystemExit(f"{out}: still {out.stat().st_size / 1e6:.1f} MB")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("videos", type=Path, nargs="+")
    args = ap.parse_args(argv)
    for source in args.videos:
        out = copy_for_github(source, args.out)
        print(f"{out}  {source.stat().st_size / 1e6:.1f} MB -> {out.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
