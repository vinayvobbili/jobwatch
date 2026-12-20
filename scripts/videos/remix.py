"""A rendered reel's sound mixed again with the tour's bed and chimes (music.tour_mix), recording and rendering
nothing: slidecast leaves the reel's narration-only cut (_concat.mp4) and each segment (sNNN.mkv, its line sNNN.wav)
in its work folder. For hearing a change to the bed or the chimes on a finished video before rendering it again.

    python scripts/videos/remix.py WORK/reel OUT.mp4 [--music DIR]

The voice keeps the place the reel gave it, even when the new opening chime is a little longer or shorter.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import captions  # noqa: E402
import sound_probe  # noqa: E402
from music import tour_mix  # noqa: E402

SILENT_DB = -60.0  # a segment's line quieter than this is the silent title or opening: nothing to duck under


def spans(reel: Path) -> list[tuple[float, float]]:
    """When the voice speaks, on the reel's clock: each spoken line from the start of its segment."""
    found, clock = [], 0.0
    for segment in sorted(reel.glob("s[0-9][0-9][0-9].mkv")):
        line = segment.with_suffix(".wav")
        if line.is_file() and sound_probe.db(sound_probe.read(line)) > SILENT_DB:
            found.append((round(clock, 3), round(clock + captions.seconds_of(line), 3)))
        clock += captions.seconds_of(segment)
    return found


def remix(reel: Path, out: Path, folder: Path | None = None) -> Path:
    from slidecast import video as media
    from slidecast.ffmpeg import find_ffmpeg

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as chimes:
        media.mix_music(reel / "_concat.mp4", out, **tour_mix(Path(chimes), folder), loudness=-16,
                        ffmpeg=find_ffmpeg(), speech=spans(reel))
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reel", type=Path, help="the reel's work folder, holding _concat.mp4 and sNNN.mkv/.wav")
    ap.add_argument("out", type=Path)
    ap.add_argument("--music", type=Path, default=None, metavar="DIR", help="the folder with music_bed.wav")
    args = ap.parse_args(argv)
    print(f"Wrote {remix(args.reel.expanduser(), args.out.expanduser(), args.music)}")


if __name__ == "__main__":
    main()
