"""A contact sheet to check a video, a GIF or a dry run's screenshots by eye, in one picture.

    python scripts/videos/sheet.py OUT.png VIDEO.mp4 [--every 4]     # a frame every 4 s, each labelled with its time
    python scripts/videos/sheet.py OUT.png VIDEO.mp4 --at 3,12.5     # those seconds only
    python scripts/videos/sheet.py OUT.png clips/*.mp4 --at 0.1      # that second of each clip (how each scene opens)
    python scripts/videos/sheet.py OUT.png shot1.png folder/ ...      # still pictures (a folder: its PNG and JPGs)
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".gif"}


def times(duration: float, every: float) -> list[float]:
    """The seconds to sample: the middle of each `every`-second stretch."""
    count = max(1, int(duration // every) + (1 if duration % every > every / 2 else 0))
    return [round(min(every * i + every / 2, max(0.0, duration - 0.05)), 2) for i in range(count)]


def duration_of(video: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def stills(paths: list[Path]) -> list[tuple[str, Path]]:
    """(label, picture) for each still given, a folder standing for the pictures under it."""
    found = []
    for path in paths:
        if path.is_dir():
            found += [(str(p.relative_to(path)), p) for p in sorted(path.rglob("*"))
                      if p.suffix.lower() in {".png", ".jpg"}]
        else:
            found.append((path.name, path))
    return found


def from_video(video: Path, seconds: list[float], folder: Path) -> list[tuple[str, Path]]:
    shots = []
    for i, t in enumerate(seconds):
        out = folder / f"{i:03d}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                        str(out)], check=True)
        if out.exists():  # a GIF's last frame can start before its stated end
            shots.append((f"{t:g}s", out))
    return shots


def sheet(pictures: list[tuple[str, Path]], out: Path, width: int = 640, columns: int = 3) -> Path:
    """The pictures in a labelled grid, each `width` wide."""
    from PIL import Image, ImageDraw, ImageFont

    cells = []
    for label, path in pictures:
        with Image.open(path) as im:
            im = im.convert("RGB")
            cells.append((label, im.resize((width, round(im.height * width / im.width)))))
    if not cells:
        raise SystemExit("no pictures to put on the sheet")
    band, gap = 26, 6
    height = max(im.height for _, im in cells) + band
    columns = min(columns, len(cells))
    rows = (len(cells) + columns - 1) // columns
    page = Image.new("RGB", (columns * (width + gap), rows * (height + gap)), "#222233")
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=18)
    for i, (label, im) in enumerate(cells):
        x, y = (i % columns) * (width + gap), (i // columns) * (height + gap)
        draw.text((x + 6, y + 3), label, fill="#ffffff", font=font)
        page.paste(im, (x, y + band))
    out.parent.mkdir(parents=True, exist_ok=True)
    page.save(out)
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("sources", type=Path, nargs="+")
    ap.add_argument("--every", type=float, default=4.0, help="a video: a frame this often, in seconds")
    ap.add_argument("--at", default="", help="a video: these seconds only, comma-separated")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--columns", type=int, default=3)
    args = ap.parse_args(argv)
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is needed")
    with tempfile.TemporaryDirectory() as tmp:
        videos = all(p.suffix.lower() in VIDEO_SUFFIXES for p in args.sources)
        if videos and (len(args.sources) == 1 or args.at):  # several clips: the same seconds of each
            pictures = []
            for n, video in enumerate(args.sources):
                seconds = ([float(s) for s in args.at.split(",") if s] if args.at
                           else times(duration_of(video), args.every))
                folder = Path(tmp) / str(n)
                folder.mkdir()
                label = f"{video.stem} " if len(args.sources) > 1 else ""
                pictures += [(label + at, shot) for at, shot in from_video(video, seconds, folder)]
        else:
            pictures = stills(args.sources)
        print(sheet(pictures, args.out, width=args.width, columns=args.columns))


if __name__ == "__main__":
    main()
