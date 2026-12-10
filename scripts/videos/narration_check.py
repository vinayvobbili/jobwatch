"""Fail when a rendered video does not say what its script and captions say.

    python scripts/videos/narration_check.py [NAME ...] [--out DIR]   # default: every video

Three checks. Each segment's spoken line must be long enough, and not far too long, for its words. Each segment must
last at least as long as its line. And with the toolbelt's `media-text` (local Whisper) installed, the words heard in
each line's audio, and in the finished mp4, must be the script's. build.py runs the first three after every render;
this command also listens to the finished mp4.
"""

from __future__ import annotations

import argparse
import difflib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import captions

OUT = Path(__file__).resolve().parent.parent / "demo" / "out" / "videos"
FASTEST, SLOWEST = 4.5, 1.2  # words a second; the voice speaks about 2.7
HEARD = 0.75  # the share of a line's letters the transcript must hold


def letters(text: str) -> str:
    """Only the letters, so "job watch" and "jobwatch", or "M C P" and "MCP", compare as equal."""
    return re.sub(r"[^a-z]", "", text.lower())


def heard_share(said: str, heard: str) -> float:
    """How much of `said` is in `heard`, in order, by runs of four letters or more."""
    want, got = letters(said), letters(heard)
    if not want:
        return 1.0
    blocks = difflib.SequenceMatcher(None, want, got, autojunk=False).get_matching_blocks()
    return sum(b.size for b in blocks if b.size >= 4) / len(want)


def length_problems(lines: list[str], speech: list[float], segments: list[float]) -> list[str]:
    """Lines whose audio cannot be theirs by length, or whose segment cuts them off. `speech` and `segments` are
    seconds per narration; a silent segment's line is ""."""
    found = []
    for n, (text, spoken, length) in enumerate(zip(lines, speech, segments, strict=True), 1):
        if not text.strip():
            continue
        words = len(text.split())
        if not words / FASTEST <= spoken <= words / SLOWEST + 2:
            found.append(f"segment {n}: {words} words in {spoken:.1f} s of audio: {text[:60]!r}")
        if length < spoken - 0.1:
            found.append(f"segment {n}: lasts {length:.1f} s, its narration {spoken:.1f} s: {text[:60]!r}")
    return found


def transcribe(path: Path) -> str:
    return subprocess.run(["media-text", "--language", "en", str(path)], capture_output=True, text=True,
                          check=True).stdout


def check(video, where: Path, mp4: bool = False) -> list[str]:
    """Every narration problem of the video rendered in `where` (an empty list: none)."""
    work = where / "work"
    lines = captions.narrations(video)
    wavs = [work / f"s{i:03d}.wav" for i in range(1, len(lines) + 1)]
    speech = [captions.seconds_of(w) if t.strip() else 0.0 for t, w in zip(lines, wavs, strict=True)]
    segments = [captions.seconds_of(w.with_suffix(".mkv")) for w in wavs]
    found = length_problems(lines, speech, segments)
    if not shutil.which("media-text"):
        print("  narration check: media-text is not installed, so only the lengths were checked")
        return found
    for n, (text, wav) in enumerate(zip(lines, wavs, strict=True), 1):
        if text.strip() and (share := heard_share(text, heard := transcribe(wav))) < HEARD:
            found.append(f"segment {n}: heard {share:.0%} of {text[:60]!r}; heard {heard.strip()[:80]!r}")
    if mp4:
        whole = transcribe(where / f"{video.name}.mp4")
        for n, text in enumerate(lines, 1):
            if text.strip() and (share := heard_share(text, whole)) < HEARD:
                found.append(f"mp4, segment {n}: heard {share:.0%} of {text[:60]!r}")
    return found


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from stories import VIDEOS as TOUR
    from tutorials import TUTORIALS

    videos = {**TOUR, **TUTORIALS}
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help=f"which videos (default all): {', '.join(videos)}")
    ap.add_argument("--out", type=Path, default=OUT, help="where the videos were rendered")
    args = ap.parse_args()
    bad = 0
    for name in args.names or list(videos):
        found = check(videos[name], args.out.expanduser().resolve() / name, mp4=True)
        print(f"{name}: {'ok' if not found else f'{len(found)} problems'}")
        for line in found:
            print(f"  {line}")
        bad += bool(found)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
