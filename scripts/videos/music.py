"""The videos' music: the bed and the two stings that `slidecast compose` writes (the same bytes every time).

A render without them is silent where it should chime, so a missing set is an error, never a quiet fallback: the
builder finds the set (an explicit folder, the repo's demo out/, or a stable cache that a fresh worktree shares),
composes it into the cache when nobody has it, and checks the finished video's first seconds are not silent."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

FILES = ("music_bed.wav", "intro_sting.wav", "outro_sting.wav")
REPO_OUT = Path(__file__).resolve().parent.parent / "demo" / "out"
HOME = Path.home() / ".cache" / "jobwatch-videos" / "music"
SILENT_DB = -60.0  # the opening of a video with its sting measures about -20 dB; no music at all, about -91


def complete(folder: Path) -> bool:
    return all((folder / name).is_file() for name in FILES)


def compose(folder: Path) -> None:
    """Write the set with slidecast's own command (the venv's, next to this Python)."""
    exe = Path(sys.executable).parent / "slidecast"
    cmd = [str(exe) if exe.exists() else shutil.which("slidecast") or "slidecast", "compose", "-o", str(folder)]
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(cmd, check=True)


def music_dir(requested: Path | None = None, make: Callable[[Path], None] = compose,
              candidates: tuple[Path, ...] | None = None) -> Path:
    """The folder holding the three files. An explicit `requested` folder must have them (exit with the missing
    names otherwise); with none, the repo's out/ or the cache, and the cache is composed when neither has them."""
    if requested is not None:
        if not complete(requested):
            missing = ", ".join(n for n in FILES if not (requested / n).is_file())
            sys.exit(f"music files missing in {requested}: {missing}. Run `slidecast compose -o {requested}`, "
                     "or pass --no-music for a silent render.")
        return requested
    candidates = candidates if candidates is not None else (REPO_OUT, HOME)
    for folder in candidates:
        if complete(folder):
            return folder
    target = candidates[-1]
    print(f"music: composing the bed and stings into {target}", flush=True)
    make(target)
    if not complete(target):
        sys.exit(f"music files still missing in {target} after `slidecast compose`; pass --no-music to render silent.")
    return target


def trim_sting(source: Path, target: Path, seconds: float = 2.5, fade: float = 1.2) -> Path:
    """A copy of a sting cut to `seconds`, fading out over its last `fade`. The reel holds its last card for the whole
    outro sting, so a shorter one keeps the closing card from lingering."""
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), "-t",
                    f"{seconds}", "-af", f"afade=t=out:st={seconds - fade}:d={fade}", str(target)], check=True)
    return target


def opening_db(video: Path, seconds: float = 3.0) -> float:
    """The mean volume (dB) of the video's first `seconds`, by ffmpeg's volumedetect."""
    run = subprocess.run(["ffmpeg", "-hide_banner", "-t", str(seconds), "-i", str(video), "-vn", "-af", "volumedetect",
                          "-f", "null", "-"], capture_output=True, text=True)
    found = re.search(r"mean_volume:\s*(-?[\d.]+) dB", run.stderr)
    return float(found.group(1)) if found else float("-inf")


def check_opening(video: Path, seconds: float = 3.0) -> float:
    """Exit loudly if the first seconds are silent (the opening sting is missing); returns the level."""
    level = opening_db(video, seconds)
    if level < SILENT_DB:
        sys.exit(f"{video.name}: the first {seconds:g} s are silent ({level:g} dB): the music did not make it in.")
    return level
