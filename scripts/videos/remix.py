"""A rendered reel's sound mixed again with the current bed and chimes (music.tour_mix), recording and rendering
nothing: slidecast leaves the reel's narration-only cut (_concat.mp4) and each segment (sNNN.mkv, its line sNNN.wav)
in its work folder. For hearing a change to the bed, the chimes or a Short's ending before rendering it again.

    python scripts/videos/remix.py WORK/reel OUT.mp4 [--music DIR] [--closing bells|chord] [--tagline TEXT] [--bed NAME]

With --tagline the last segment (a Short's end card) is replaced by its LAST frame (the card with everything on it)
held while the house voice says the tagline, then the closing chime rings out, as short_build times it; the picture
shows the old end card, without the tagline on it (a Short build draws that). The voice keeps the place the reel
gave it everywhere else. Every remix must end on the reel's own last frame (end_frame), or it fails.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import captions  # noqa: E402
import chimes  # noqa: E402
import end_frame  # noqa: E402
import mix_levels  # noqa: E402
import sound_probe  # noqa: E402
from music import BED, BPM, DUCK_DB, VOLUME, tour_mix  # noqa: E402

SILENT_DB = -60.0  # a segment's line quieter than this is the silent title or opening: nothing to duck under


def spans(segments: list[Path]) -> list[tuple[float, float]]:
    """When the voice speaks, on the reel's clock: each spoken line (the .wav beside its segment) from the start of
    its segment."""
    found, clock = [], 0.0
    for segment in segments:
        line = segment.with_suffix(".wav")
        if line.is_file() and sound_probe.db(sound_probe.read(line)) > SILENT_DB:
            found.append((round(clock, 3), round(clock + captions.seconds_of(line), 3)))
        clock += captions.seconds_of(segment)
    return found


def shape(video: Path) -> tuple[int, int, int]:
    """(width, height, frames a second) of a video."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, check=True).stdout.strip().split(",")
    num, den = out[2].split("/")
    return int(out[0]), int(out[1]), round(int(num) / int(den))


def tagline_segment(last: Path, tagline: str, work: Path, voice: str, start: float, closing: str,
                    bed: str = BED) -> Path:
    """`last`'s final frame (its card fully in: headline, chips, link) held while the voice says `tagline` and the
    closing chime then rings out, its chord on a bar line of the bed (the card starts `start` s into the reel)."""
    import short_build
    from slidecast import video as media
    from slidecast.ffmpeg import find_ffmpeg

    ffmpeg = find_ffmpeg()
    still, line, out = work / "end.png", work / "end.wav", work / "end.mkv"
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-sseof", "-0.5", "-i", str(last), "-update", "1",
                    str(still)], check=True)
    spoken = short_build.make_tts(voice).synthesize(tagline, line)
    width, height, fps = shape(last)
    seconds = short_build.end_seconds(short_build.voiced(line, spoken), start, closing, bed)
    return media.build_segment(still, line, out, width=width, height=height, fps=fps, duration=seconds, ffmpeg=ffmpeg)


def remix(reel: Path, out: Path, folder: Path | None = None, closing: str | None = None, tagline: str = "",
          voice: str = "kokoro", volume: float = VOLUME, duck_db: float = DUCK_DB, show_levels: bool = False,
          bed: str = BED) -> Path:
    from slidecast import video as media
    from slidecast.ffmpeg import find_ffmpeg

    out.parent.mkdir(parents=True, exist_ok=True)
    kind = closing or chimes.CLOSING
    segments = sorted(reel.glob("s[0-9][0-9][0-9].mkv"))
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        raw = reel / "_concat.mp4"
        if tagline:
            start = sum(captions.seconds_of(s) for s in segments[:-1])
            segments[-1] = tagline_segment(segments[-1], tagline, work, voice, start, kind, bed)
            raw = media.concat(segments, work / "_concat.mp4", ffmpeg=find_ffmpeg())
        length = sum(captions.seconds_of(s) for s in segments)
        sound = tour_mix(work / "chimes", folder, kind, length, volume, duck_db, bed)
        media.mix_music(raw, out, **sound, loudness=-16, ffmpeg=find_ffmpeg(), speech=spans(segments))
        up, down = Path(sound["intro"].file), Path(sound["outro"].file)
        print(f"heard: {chimes.check(out, up, down, kind)}")
        print(f"last frame: {end_frame.same_ending(out, reel / '_concat.mp4'):g} from the reel's own")
        if show_levels:
            found = mix_levels.levels(raw, sound, spans(segments), work, chimes.OPEN_LENGTH, chimes.OUTRO_SECONDS)
            print(f"levels: {mix_levels.say(found)}")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reel", type=Path, help="the reel's work folder, holding _concat.mp4 and sNNN.mkv/.wav")
    ap.add_argument("out", type=Path)
    ap.add_argument("--music", type=Path, default=None, metavar="DIR", help="the folder with music_bed.wav")
    ap.add_argument("--closing", choices=["bells", "chord"], default=None, help="the closing chime (chimes.CLOSING)")
    ap.add_argument("--tagline", default="", help="a Short's tagline, said on its end card before the closing chime")
    ap.add_argument("--voice", default="kokoro")
    ap.add_argument("--volume", type=float, default=VOLUME, help=f"the bed's level in the pauses (default {VOLUME})")
    ap.add_argument("--duck-db", type=float, default=DUCK_DB, help=f"its dip under the voice (default {DUCK_DB})")
    ap.add_argument("--levels", action="store_true", help="also print the voice and bed loudness (mix_levels)")
    ap.add_argument("--bed", choices=list(BPM), default=BED, help=f"the music bed (default {BED})")
    args = ap.parse_args(argv)
    out = remix(args.reel.expanduser(), args.out.expanduser(), args.music, args.closing, args.tagline, args.voice,
                args.volume, args.duck_db, args.levels, args.bed)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
