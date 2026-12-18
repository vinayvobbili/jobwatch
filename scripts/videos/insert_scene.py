"""Add one new scene to an already rendered video, without recording or narrating the others again.

    python scripts/videos/insert_scene.py NAME SCENE --old DIR/NAME --out OUTDIR [--as-of 2026-12-11]

NAME's story (stories.py, tutorials.py) holds the new scene; DIR/NAME is the render it goes into, with its work/
segments. Only SCENE is recorded and narrated. It is joined between the old segments, the music bed, stings and
loudness are mixed again over the whole, and OUTDIR/NAME gets the video, its poster, captions and (for the tour) the
1440p copy, plus OUTDIR/review-with-subtitles. DIR is only read. --as-of records on that date, so the dates on screen
match the old scenes'.
"""

from __future__ import annotations

import argparse
import contextlib
import shutil
import sys
from datetime import datetime
from pathlib import Path

import build
import captions
import cards
import frame
import narration_check
import time_machine
from common import Video
from music import check_opening, music_dir
from playwright.sync_api import sync_playwright
from slidecast import MLXKokoroTTS, Music, Reel, Sting
from slidecast import video as media
from slidecast.ffmpeg import find_ffmpeg
from slidecast.models import Clip

FPS = 25


def plan(video: Video, scene: str) -> tuple[int, int]:
    """(the new scene's place among the story's scenes, its segment number in the new reel). A reel is the title card,
    the opening, the turn, then a segment per scene (captions.narrations)."""
    names = [s.name for s in video.scenes]
    if scene not in names:
        raise SystemExit(f"{video.name} has no scene {scene}: {', '.join(names)}")
    at = names.index(scene)
    return at, 3 + at + 1


def arrange(old: Path, work: Path, new: int, total: int) -> None:
    """Copy the old render's segments (and their sound) into `work`, numbered to leave segment `new` free."""
    found = sorted((old / "work").glob("s[0-9][0-9][0-9].mkv"))
    if len(found) != total - 1:
        raise SystemExit(f"{old}: {len(found)} segments, but the story without the new scene has {total - 1}")
    work.mkdir(parents=True, exist_ok=True)
    for n, segment in enumerate(found, 1):
        to = n if n < new else n + 1
        shutil.copyfile(segment, work / f"s{to:03d}.mkv")
        shutil.copyfile(segment.with_suffix(".wav"), work / f"s{to:03d}.wav")


def spans(lines: list[str], lengths: list[float], speech: list[float]) -> list[tuple[float, float]]:
    """When each narrated segment is spoken, on the reel's clock: what the music ducks under."""
    found, clock = [], 0.0
    for line, length, spoken in zip(lines, lengths, speech, strict=True):
        if line.strip():
            found.append((clock, clock + spoken))
        clock += length
    return found


@contextlib.contextmanager
def dated(as_of: str):
    """Python's clock, and every recorded page's, set to the morning of `as_of` (and running on from there)."""
    if not as_of:
        yield
        return
    when = datetime.fromisoformat(f"{as_of}T09:00:00").astimezone()
    opened = build.open_page

    def open_page(rec, demo, url):
        rec.page.clock.install(time=when)
        opened(rec, demo, url)

    build.open_page = open_page
    try:
        with time_machine.travel(when, tick=True):
            yield
    finally:
        build.open_page = opened


def segment(video: Video, at: int, new: int, clip: Path, where: Path) -> None:
    """The recorded clip in its browser window, narrated, as segment `new` (the same way Reel.render makes one)."""
    scene, work, ffmpeg = video.scenes[at], where / "work", find_ffmpeg()
    with sync_playwright() as p:
        window = frame.still(p, frame.window_html(frame.address_for(scene)), where / "framed" / "window.png")
    framed = frame.framed(clip, window, where / "framed" / clip.name)
    reel = Reel(fps=FPS, tts=MLXKokoroTTS(voice="af_heart", phonetic=build.PHONETIC), theme=cards.THEME)
    audio = work / f"s{new:03d}.wav"
    duration, hold = reel._clip_duration(Clip(video=framed, narration=scene.say, tail_pad=0.3), audio, ffmpeg)
    whole = -(-duration * FPS // 1) / FPS  # whole frames, as reel.py rounds them
    media.build_clip_segment(framed, audio, work / f"s{new:03d}.mkv", width=1920, height=1080, fps=FPS,
                             duration=whole, hold=hold + whole - duration, delay=0.0, crf=None, ffmpeg=ffmpeg)


def join(video: Video, where: Path, music: Path, old_poster: Path, youtube: bool) -> Path:
    """Every segment joined and mixed as build.py does it, with captions; returns the video."""
    work, ffmpeg = where / "work", find_ffmpeg()
    lines = captions.narrations(video)
    segments = [work / f"s{i:03d}.mkv" for i in range(1, len(lines) + 1)]
    lengths = [captions.seconds_of(s) for s in segments]
    speech = [captions.seconds_of(s.with_suffix(".wav")) if line.strip() else 0.0
              for line, s in zip(lines, segments, strict=True)]
    out = where / f"{video.name}.mp4"
    media.concat(segments, work / "_concat.mp4", ffmpeg=ffmpeg)
    media.mix_music(
        work / "_concat.mp4", out,
        Music(str(music / "music_bed.wav"), volume=0.3, fade_in=1.0, fade_out=3.0, duck=True, duck_db=16),
        intro=Sting(str(music / "intro_sting.wav"), volume=0.75),
        outro=Sting(str(build.trim_sting(music / "outro_sting.wav", work / "outro_short.wav")), volume=0.7),
        loudness=-16, ffmpeg=ffmpeg, speech=spans(lines, lengths, speech))
    poster = where / f"{video.name}_poster.jpg"
    shutil.copyfile(old_poster, poster)
    media.embed_poster(out, poster, ffmpeg=ffmpeg)
    if youtube:
        media.youtube_copy(out, ffmpeg=ffmpeg)
    vtt = captions.write_for(video, where)
    captions.embed(out, vtt, where.parent / "review-with-subtitles" / out.name)
    return out


def main(argv: list[str] | None = None) -> int:
    from stories import VIDEOS as TOUR
    from tutorials import TUTORIALS

    videos = {**TOUR, **TUTORIALS}
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("name", choices=list(videos))
    ap.add_argument("scene", help="the new scene's name in the story")
    ap.add_argument("--old", type=Path, required=True, help="the rendered video's folder, with its work/")
    ap.add_argument("--out", type=Path, required=True, help="where the new render goes")
    ap.add_argument("--as-of", default="", metavar="YYYY-MM-DD", help="record as on this day (the old render's)")
    ap.add_argument("--music", type=Path, default=None)
    args = ap.parse_args(argv)
    video, old, out = videos[args.name], args.old.expanduser().resolve(), args.out.expanduser().resolve()
    where = out / video.name
    if where.resolve() == old:
        sys.exit("--out must not be the old render's own folder")
    at, new = plan(video, args.scene)
    music = music_dir(args.music)
    shutil.rmtree(where / "work", ignore_errors=True)
    arrange(old, where / "work", new, len(captions.narrations(video)))
    with dated(args.as_of):
        clip = build.record(video, out, dry=False, only=[args.scene])[at]
    segment(video, at, new, clip, where)
    made = join(video, where, music, old / f"{video.name}_poster.jpg", youtube=video.name == "jobwatch-demo")
    if wrong := narration_check.check(video, where):
        sys.exit("the narration does not match its script:\n  " + "\n  ".join(wrong))
    start = sum(captions.seconds_of(where / "work" / f"s{i:03d}.mkv") for i in range(1, new))
    length = captions.seconds_of(where / "work" / f"s{new:03d}.mkv")
    print(f"Wrote {made} (opening {check_opening(made):g} dB); {args.scene} from {start:.1f} s to "
          f"{start + length:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
