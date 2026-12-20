"""The videos' music bed, as `slidecast compose --style upbeat` writes it (the same bytes every time): a 124 BPM dance
bed in C (C G Am F, a build every 8 bars, the 1-4 kHz speech band carved out), under every video (the tour, the
tutorials, the Shorts and the extension's videos, through `tour_mix`). It is there to lift the viewer, so it is heard
as a beat: 9 dB down under the voice, back up in every pause. The opening and closing chimes are chimes.py's.

A mix of known length gets a fitted bed (`fitted`): the long bed entered at the bar that makes the one under the
closing chime's chord a build's landing, on C, so the beat builds into the closing and resolves with it; the Short
build moves its closing onto a bar line for that (`on_bar`). Without a length the long bed plays from its top, its
first downbeat on the opening chime's strike.

A render without it is silent where it should play, so a missing bed is an error, never a quiet fallback: the builder
finds it (an explicit folder, the repo's demo out/, or a stable cache that a fresh worktree shares), composes it into
the cache when nobody has it, and checks the finished video's first seconds are not silent."""

from __future__ import annotations

import math
import re
import shutil
import subprocess
import sys
import wave
from collections.abc import Callable
from pathlib import Path

FILES = ("music_bed.wav",)
REPO_OUT = Path(__file__).resolve().parent.parent / "demo" / "out" / "upbeat"
HOME = Path.home() / ".cache" / "jobwatch-videos" / "music" / "upbeat"
SILENT_DB = -60.0  # the opening of a video with its sting measures about -20 dB; no music at all, about -91
STYLE, BPM = "upbeat", 124.0  # slidecast's upbeat bed
BAR = 4 * 60 / BPM
PHRASE = 8  # bars from one build's landing to the next (slidecast's _BUILD_EVERY)
LENGTH = 420.0  # seconds composed: longer than any video, so the bed never loops (its own fade-out would dip there)
VOLUME, DUCK_DB = 0.5, 9.0  # the bed in the pauses (about -6 dB), and how far it dips under the voice
FADE_IN = 0.5
RING = 1.5  # seconds a fitted bed takes to fade out after it lands on the closing chord


def complete(folder: Path) -> bool:
    return all((folder / name).is_file() for name in FILES)


def compose(folder: Path) -> None:
    """Write the set with slidecast's own command (the venv's, next to this Python)."""
    exe = Path(sys.executable).parent / "slidecast"
    cmd = [str(exe) if exe.exists() else shutil.which("slidecast") or "slidecast", "compose", "-o", str(folder),
           "--style", STYLE, "--length", f"{LENGTH:g}"]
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


def on_bar(seconds: float) -> float:
    """The first bar line of the bed at or after `seconds` (the bed's first downbeat is at 0)."""
    return math.ceil(round(seconds / BAR, 6)) * BAR


def entry_bar(length: float, before_end: float) -> int:
    """The bar of the long bed a mix `length` seconds long enters at, so the bar under its closing chord (struck
    `before_end` s before the end, on a bar line) is a build's landing: a C bar, with the crash, after the fill and
    riser."""
    return -round((length - before_end) / BAR) % PHRASE


def fitted(bed: Path, out: Path, length: float, before_end: float) -> Path:
    """The long `bed` (16-bit) cut to `length` seconds, entered at entry_bar, and faded out over the RING seconds after
    the closing chord lands, so the closing chime rings out alone after it."""
    import numpy as np

    with wave.open(str(bed), "rb") as src:
        rate, channels = src.getframerate(), src.getnchannels()
        src.setpos(round(entry_bar(length, before_end) * BAR * rate))
        x = np.frombuffer(src.readframes(int((length + 1.0) * rate)), dtype="<i2").reshape(-1, channels)
    if len(x) < length * rate:  # slidecast would loop it, and the loop's restart would play over the closing
        sys.exit(f"{bed} is too short for a {length:.0f} s video: compose a longer bed "
                 f"(slidecast compose --style {STYLE} --length {length + PHRASE * BAR + 30:.0f}).")
    t = np.arange(len(x)) / rate
    gain = np.clip(1 - (t - (length - before_end)) / RING, 0.0, 1.0)
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as dst:
        dst.setnchannels(channels)
        dst.setsampwidth(2)
        dst.setframerate(rate)
        dst.writeframes((x * (gain * gain)[:, None]).astype("<i2").tobytes())
    return out


def tour_mix(work: Path, folder: Path | None = None, closing: str | None = None, length: float | None = None,
             volume: float = VOLUME, duck_db: float = DUCK_DB) -> dict:
    """Every video's sound: the upbeat bed (music_dir's, or `folder`'s) at VOLUME, faded FADE_IN s in, DUCK_DB down
    under the voice and the chimes and back up in the pauses, with chimes.py's opening and closing (`closing`: its
    kind, chimes.CLOSING by default) written to `work`. With the mix's `length` the bed is fitted to it (fitted): it
    builds into the closing chord, lands on C with it and fades out after it; without, it fades out across the whole
    closing chime. Either way the chime's last chord is what rings out at the end. Keywords for slidecast's Reel (or
    mix_music)."""
    import chimes
    from slidecast import Music

    kind = closing or chimes.CLOSING
    intro, outro = chimes.stings(work, kind)
    bed, fade_out = music_dir(folder) / "music_bed.wav", chimes.OUTRO_SECONDS
    if length:  # the fitted bed fades itself out after its landing
        bed = fitted(bed, work / "music_bed_fitted.wav", length, chimes.OUTRO_SECONDS - chimes.chord_at(kind))
        fade_out = 0.0
    music = Music(str(bed), volume=volume, fade_in=FADE_IN, fade_out=fade_out, duck=True, duck_db=duck_db)
    return {"music": music, "intro": intro, "outro": outro}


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
