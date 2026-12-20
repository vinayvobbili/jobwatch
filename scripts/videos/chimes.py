"""The videos' two chimes, the same bytes every time, made of the tour's own sound: the bells, kick, low boom and
reverb of slidecast's calm stings, which the jobwatch tour (rendered 12/11) opened and closed on, under the calm bed
music.py uses. To open, four bells climb C5 E5 G5 C6 out of the tour's rising swoosh and land on its Cmaj9 bell chord;
to close, the tour's own ending: G5 E5 C5 G4 falling onto a wide Cmaj7. Both are in the bed's key (C major: Fmaj7 G6
Em7 Am7) and ring through the same kind of reverb as its keys and pad, so they sound like its first and last bars,
not a sound laid on top. `write` makes the pair; `check` fails a finished video that doesn't open on the rising one and
close on the falling one.

    python scripts/videos/chimes.py VIDEO.mp4     # how well its start and end match them, and the notes heard there
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

UP = (523.25, 659.25, 783.99, 1046.50)  # C5 E5 G5 C6, then the Cmaj9 chord
DOWN = (783.99, 659.25, 523.25, 392.00)  # G5 E5 C5 G4, then the wide Cmaj7: slidecast's calm outro, as the tour's
RATE = 44100  # slidecast.sound's
GAP = 0.16  # between one bell and the next, as in the tour's closing
HIT = 0.75  # when the chord lands, after the fourth bell (the tour's closing chord lands here too)
TOUR_HIT = 1.0  # where slidecast's calm opening lands its chord
INTRO_SECONDS, OUTRO_SECONDS = 2.25, 2.5  # a Short's voice starts when the opening one ends
# Each one's ring fades over its last seconds (the tour cut its closing so: 2.5 s, 1.2). The opening keeps more of its
# ring, as the tour's uncut one rang on under its title card, so there is no hole before the first word.
INTRO_FADE, OUTRO_FADE = 0.5, 1.2
BELL, BELL_SECONDS = 0.25, 2.0  # a bell's level and ring, as the tour's closing bells
MATCH = 0.5  # the least a video's start or end may match its chime
MATCH_RATE = 8000
PITCH_BAND = (350, 1200)  # where pitches() looks for each bell (G4 is 392 Hz)
PARTIALS = (1, 2, 3.01)  # a bell's lowest partials (slidecast's bell)


def fade_out(x, seconds: float):
    """`x` with its last `seconds` faded to nothing."""
    import numpy as np

    ramp = np.clip((len(x) - np.arange(len(x))) / (seconds * RATE), 0.0, 1.0)
    return x * (ramp[:, None] if x.ndim == 2 else ramp)


def opening():
    """The tour's opening sting brought forward so its chord lands at HIT, with four bells climbing to it through
    the swoosh: stereo floats at RATE, INTRO_SECONDS long."""
    import numpy as np
    from slidecast import sound  # the bell and the reverb are the stings' own, so the chimes share their timbre

    n = int(INTRO_SECONDS * RATE)
    lead = int((TOUR_HIT - HIT) * RATE)
    out = sound.intro_sting(style="calm")[lead:lead + n].copy()
    bells = np.zeros(n)
    for k, hz in enumerate(UP):
        sound._place(bells, BELL * sound._bell(hz, BELL_SECONDS), k * GAP)
    out += sound._reverb(bells, 2.0, 0.4, seed=2)[:n]
    return fade_out(out, INTRO_FADE)


def closing():
    """The tour's closing sting, cut to OUTRO_SECONDS and faded as the tour cut it: stereo floats at RATE."""
    from slidecast import sound

    return fade_out(sound.outro_sting(style="calm")[:int(OUTRO_SECONDS * RATE)].copy(), OUTRO_FADE)


def write(folder: Path) -> tuple[Path, Path]:
    """(the rising opening chime, the falling closing one) as WAV files in `folder`."""
    from slidecast import write_wav

    folder.mkdir(parents=True, exist_ok=True)
    up, down = folder / "chime_up.wav", folder / "chime_down.wav"
    write_wav(up, opening())
    write_wav(down, closing())
    return up, down


def stings(folder: Path):
    """The pair as slidecast Stings at the tour's levels (the opening 0.75, the closing 0.7), written to `folder`."""
    from slidecast import Sting

    up, down = write(folder)
    return Sting(str(up), volume=0.75), Sting(str(down), volume=0.7)


def samples(path: Path):
    """A file's sound as mono floats at MATCH_RATE."""
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar",
                          str(MATCH_RATE), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<f4").astype("float64")


def find(sound, want, *, closing: bool) -> tuple[float, int]:
    """(how much of the sound's start, or end when closing, is `want`, 0 to 1; where it begins): the best normalised
    correlation there, give or take half a second. Loudness doesn't change it; other sound lowers it."""
    import numpy as np

    reach = len(want) + MATCH_RATE // 2
    first = max(0, len(sound) - reach) if closing else 0
    near = sound[first:first + reach]
    if len(near) < len(want):
        return 0.0, 0
    dots = np.correlate(near, want, mode="valid")
    power = np.concatenate(([0.0], np.cumsum(near * near)))
    norms = np.sqrt(np.maximum(power[len(want):] - power[:-len(want)], 1e-12) * float(want @ want))
    scores = np.abs(dots) / np.maximum(norms, 1e-12)
    best = int(np.argmax(scores))
    return float(scores[best]), first + best


def pitches(sound, at: int, gap: float) -> list[float]:
    """The note each of the four strikes of a chime beginning at `at` adds: the frequency in PITCH_BAND that grew the
    most, as a ratio, from just before the strike to just after it. The bells before it still ring (with their
    reverb) and the bed plays on underneath, often on the same notes, so the loudest frequency after a strike is not
    always the new one."""
    import numpy as np

    size = int((gap - 0.02) * MATCH_RATE)
    hz = np.fft.rfftfreq(1 << 14, 1 / MATCH_RATE)
    band = (hz >= PITCH_BAND[0]) & (hz <= PITCH_BAND[1])

    def spectrum(first: int):
        piece = sound[first:first + size] if first >= at else np.zeros(size)  # before the chime: nothing of it
        return np.abs(np.fft.rfft(piece * np.hanning(len(piece)), 1 << 14))[band]

    found = []
    for k in range(len(UP)):
        strike = at + int(k * gap * MATCH_RATE)
        after, before = spectrum(strike + int(0.01 * MATCH_RATE)), spectrum(strike - size)
        grown = after / (before + 0.1 * after.max() + 1e-12)
        found.append(round(float(hz[band][np.argmax(grown)])))
    return found


def heard_as(hz: float, note: float) -> bool:
    """Is `hz` that bell: its note or one of its next partials (2x, 3.01x), within a quarter tone? A low bell under
    the ones still ringing is sometimes heard by its octave, as the tour's closing G4 is."""
    import math

    return any(abs(12 * math.log2(hz / (note * m))) < 0.5 for m in PARTIALS)


def measure(video: Path, up: Path, down: Path) -> list[tuple[str, float, list, bool]]:
    """(which, match, the notes heard, whether they are its bells in order) for the video's opening and closing."""
    sound = samples(video)
    out = []
    for which, path, notes, closing in (("opening", up, UP, False), ("closing", down, DOWN, True)):
        score, at = find(sound, samples(path), closing=closing)
        heard = pitches(sound, at, GAP) if score >= MATCH else []
        right = bool(heard) and all(heard_as(hz, note) for hz, note in zip(heard, notes, strict=True))
        out.append((which, score, heard, right))
    return out


def report(rows: list) -> str:
    return "; ".join(f"{which} chime {score:.2f}, notes {' '.join(map(str, heard)) or 'none'} Hz"
                     for which, score, heard, _ in rows)


def check(video: Path, up: Path, down: Path) -> str:
    """Exit loudly unless the video opens on the rising chime and closes on the falling one; returns what was heard."""
    rows = measure(video, up, down)
    if wrong := [which for which, _, _, right in rows if not right]:
        sys.exit(f"{video.name}: the {' and '.join(wrong)} chime is missing or wrong: {report(rows)}")
    return report(rows)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="How a video opens and closes: its match with the chimes and the notes.")
    ap.add_argument("video", type=Path)
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        print(report(measure(args.video, *write(Path(tmp)))))


if __name__ == "__main__":
    main()
