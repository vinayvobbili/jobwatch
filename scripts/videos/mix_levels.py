"""How a mix sits: the voice against the bed. From a reel's narration-only cut and the sound tour_mix gives it, the
bed is mixed alone (the narration silenced, the chimes muted, the same ducking), and the loudness (LUFS) of each is
measured while the voice speaks and in the pauses between the chimes:

- voice: the narration while it speaks;
- bed under the voice, and bed in the pauses (each pause less the duck's ramps, so it is the bed at its full level);
- duck: bed in the pauses less bed under the voice;
- voice over bed: voice less bed under the voice, the clarity margin (the voice stays on top above about 10 LU,
  and the upbeat bed's speech band is carved out besides).

remix.py --levels prints it for a reel; `levels` is the function.
"""

from __future__ import annotations

import dataclasses
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sound_probe

DUCK_ATTACK, DUCK_RELEASE = 0.25, 0.6  # slidecast's ramps into and out of each dip


def pauses(speech: list[tuple[float, float]], start: float, end: float,
           least: float = 0.3) -> list[tuple[float, float]]:
    """The stretches between `start` and `end` where the bed is fully up: outside every spoken span widened by the
    duck's ramps, at least `least` seconds long."""
    out, at = [], start
    for a, b in sorted(speech):
        if a - DUCK_ATTACK - at >= least:
            out.append((round(at, 3), round(a - DUCK_ATTACK, 3)))
        at = max(at, b + DUCK_RELEASE)
    if end - at >= least:
        out.append((round(at, 3), round(end, 3)))
    return out


def silent_copy(video: Path, out: Path, ffmpeg: str = "ffmpeg") -> Path:
    """`video` with its sound replaced by silence of the same length."""
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(video), "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-shortest",
                    str(out)], check=True)
    return out


def levels(narration: Path, sound: dict, speech: list[tuple[float, float]], work: Path, opening: float,
           closing: float) -> dict:
    """The voice and the bed's loudness (LUFS) under the voice and in the pauses between the end of the opening chime
    (`opening` s) and the start of the closing one (`closing` s before the end)."""
    from slidecast import video as media
    from slidecast.ffmpeg import find_ffmpeg

    ffmpeg = find_ffmpeg()
    muted = {k: dataclasses.replace(v, volume=0.0) for k, v in sound.items() if k in ("intro", "outro")}
    bed = media.mix_music(silent_copy(narration, work / "silent.mp4", ffmpeg), work / "bed-only.mp4",
                          music=sound["music"], **muted, ffmpeg=ffmpeg, speech=speech)
    voice, alone = sound_probe.read(narration), sound_probe.read(Path(bed))
    gaps = pauses(speech, opening, sound_probe.duration(narration) - closing)
    found = {"voice": sound_probe.loudness(sound_probe.pick(voice, speech)),
             "bed_under_voice": sound_probe.loudness(sound_probe.pick(alone, speech)),
             "bed_in_pauses": sound_probe.loudness(sound_probe.pick(alone, gaps)),
             "pause_seconds": round(sum(b - a for a, b in gaps), 1)}
    found["duck"] = round(found["bed_in_pauses"] - found["bed_under_voice"], 1)
    found["voice_over_bed"] = round(found["voice"] - found["bed_under_voice"], 1)
    return found


def say(found: dict) -> str:
    return (f"voice {found['voice']:g} LUFS; bed {found['bed_under_voice']:g} under it, {found['bed_in_pauses']:g} in "
            f"the pauses ({found['pause_seconds']:g} s): a {found['duck']:g} dB duck, the voice "
            f"{found['voice_over_bed']:g} LU over the bed")
