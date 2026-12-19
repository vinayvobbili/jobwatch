"""Copies of rendered videos small enough to attach on GitHub (10 MB on a free account), at the same frame size.

    python scripts/videos/github_copies.py OUTDIR VIDEO.mp4 [VIDEO.mp4 ...] [--thumbs DIR]

A video already under the limit is copied as it is. A bigger one is encoded again with x264 in two passes, at the
bit rate that fills the limit, keeping its frame size so text stays readable. Originals are never written to.

Each of our videos is copied under its title (TITLES), since GitHub's player shows the uploaded file's name in the bar
above the video.

With --thumbs,DIR/<the video's name>.jpg covers the picture for the first tenth of a second: GitHub's player shows
a video's first frame before it is played. Sound and length stay as they were.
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
COVER_SECONDS = 0.1  # how long the thumbnail covers the picture at the start
TRIES = 3  # encodes of one video before giving up on the limit
TITLES = {
    "jobwatch-demo": "Full-tour",  # hyphens: GitHub turns a name's spaces into periods
    "jobwatch-01-getting-started": "Getting-started",
    "jobwatch-02-daily-routine": "Daily-routine",
    "jobwatch-03-where-the-ai-runs": "Where-the-AI-runs",
    "jobwatch-04-applying": "Applying",
    "jobwatch-05-tracking": "Tracking",
    "jobwatch-06-interview-prep": "Interview-prep",
    "jobwatch-07-comps-and-contacts": "Comps-and-contacts",
}


def video_kbps(seconds: float, limit: int = LIMIT) -> int:
    """The video bit rate that keeps picture plus sound under `limit` bytes, with 3% spare for the muxing."""
    return int(limit * 8 * 0.97 / seconds / 1000) - AUDIO_KBPS


def duration(video: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def cover(thumb: Path) -> list[str]:
    """ffmpeg's arguments that lay `thumb`, scaled to the frame, over the first COVER_SECONDS of the picture."""
    graph = (f"[1:v][0:v:0]scale=rw:rh[t];"
             f"[0:v:0][t]overlay=eof_action=repeat:enable='lt(t,{COVER_SECONDS})'[v]")
    return ["-i", str(thumb), "-filter_complex", graph, "-map", "[v]"]


def encode(source: Path, out: Path, kbps: int, thumb: Path | None = None) -> None:
    picture = [*cover(thumb)] if thumb else ["-map", "0:v:0"]
    base = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), *picture,
            "-c:v", "libx264", "-preset", "slow", "-b:v", f"{kbps}k", "-pix_fmt", "yuv420p"]
    with tempfile.TemporaryDirectory() as tmp:
        log = str(Path(tmp) / "pass")
        subprocess.run([*base, "-pass", "1", "-passlogfile", log, "-an", "-f", "null", os.devnull], check=True)
        subprocess.run([*base, "-pass", "2", "-passlogfile", log, "-map", "0:a?", "-c:a", "aac",
                        "-b:a", f"{AUDIO_KBPS}k", "-movflags", "+faststart", str(out)], check=True)


def copy_for_github(source: Path, outdir: Path, limit: int = LIMIT, thumbs: Path | None = None) -> Path:
    out = outdir / f"{TITLES.get(source.stem, source.stem)}{source.suffix}"
    if out.resolve() == source.resolve():
        raise SystemExit(f"{source}: the copy would overwrite the original")
    thumb = thumbs / f"{source.stem}.jpg" if thumbs else None
    if thumb and not thumb.is_file():
        raise SystemExit(f"{thumb}: no thumbnail for {source.name}")
    outdir.mkdir(parents=True, exist_ok=True)
    if not thumb and source.stat().st_size <= limit:
        shutil.copyfile(source, out)
    else:
        kbps = video_kbps(duration(source), limit)
        for _ in range(TRIES):
            encode(source, out, kbps, thumb)
            if out.stat().st_size <= limit:
                break
            kbps = int(kbps * limit / out.stat().st_size * 0.98)  # x264 can overshoot a short video's bit rate
    if out.stat().st_size > limit:
        raise SystemExit(f"{out}: still {out.stat().st_size / 1e6:.1f} MB")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("videos", type=Path, nargs="+")
    ap.add_argument("--thumbs", type=Path, help="a folder of NAME.jpg, each shown as NAME.mp4's first frame")
    args = ap.parse_args(argv)
    for source in args.videos:
        out = copy_for_github(source, args.out, thumbs=args.thumbs)
        print(f"{out}  {source.stat().st_size / 1e6:.1f} MB -> {out.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
