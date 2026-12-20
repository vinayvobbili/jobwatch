"""The videos' music bed, as `slidecast compose` writes it (the same bytes every time): the calm 84 BPM bed the tour
plays under, used by every video (the Shorts and the extension's videos too, through `tour_mix`). The opening and
closing chimes are chimes.py's.

A render without it is silent where it should play, so a missing bed is an error, never a quiet fallback: the builder
finds it (an explicit folder, the repo's demo out/, or a stable cache that a fresh worktree shares), composes it into
the cache when nobody has it, and checks the finished video's first seconds are not silent."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

FILES = ("music_bed.wav",)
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
    """The folder holding the bed. An explicit `requested` folder must have them (exit with the missing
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


def tour_mix(work: Path, folder: Path | None = None, closing: str | None = None) -> dict:
    """Every video's sound, as the tour (rendered 12/11) mixed it: the calm bed (music_dir's, or `folder`'s) at 0.3,
    faded 1 s in and 16 dB down under the voice and the chimes, with chimes.py's opening and closing (`closing`: its
    kind, chimes.CLOSING by default) written to `work`. The bed fades out across the whole closing chime, so the
    chime's last chord is what rings out at the end. Keywords for slidecast's Reel (or mix_music)."""
    import chimes
    from slidecast import Music

    intro, outro = chimes.stings(work, closing or chimes.CLOSING)
    bed = Music(str(music_dir(folder) / "music_bed.wav"), volume=0.3, fade_in=1.0, fade_out=chimes.OUTRO_SECONDS,
                duck=True, duck_db=16)
    return {"music": bed, "intro": intro, "outro": outro}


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
