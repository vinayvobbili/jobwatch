"""The videos' two chimes, the same bytes every time: four bells going up to open on, the same four going down to
close on. `write` makes the pair; `check` fails a finished video that doesn't open on the rising one and close on the
falling one.

    python scripts/videos/chimes.py VIDEO.mp4     # how well its start and end match them, and the notes heard there
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

UP = (523.25, 659.25, 783.99, 1046.50)  # C5 E5 G5 C6
DOWN = UP[::-1]
RATE = 44100
INTRO_SECONDS, OUTRO_SECONDS = 2.0, 2.5  # a Short's voice starts when the opening one ends
INTRO_GAP, OUTRO_GAP = 0.16, 0.22  # between one note and the next
FADE = 0.7
MATCH = 0.5  # the least a video's start or end may match its chime
MATCH_RATE = 8000


def chime(notes: tuple, gap: float, seconds: float):
    """The notes as bells struck `gap` apart, ringing out over `seconds`: mono floats at RATE. Each new strike is the
    loudest thing sounding, so the melody's direction is heard (and measured)."""
    import numpy as np

    out = np.zeros(int(seconds * RATE))
    for k, note in enumerate(notes):
        start = int(k * gap * RATE)
        t = np.arange(len(out) - start) / RATE
        bell = sum(a * np.sin(2 * np.pi * note * m * t) * np.exp(-t * d)
                   for m, a, d in ((1, 1.0, 2.6), (2.0, 0.3, 5), (3.01, 0.12, 8)))
        out[start:] += bell * np.minimum(t / 0.004, 1.0)
    out *= np.clip((seconds - np.arange(len(out)) / RATE) / FADE, 0.0, 1.0)
    return out / np.max(np.abs(out)) * 0.89


def write(folder: Path) -> tuple[Path, Path]:
    """(the rising opening chime, the falling closing one) as WAV files in `folder`."""
    from slidecast import write_wav

    folder.mkdir(parents=True, exist_ok=True)
    up, down = folder / "chime_up.wav", folder / "chime_down.wav"
    write_wav(up, chime(UP, INTRO_GAP, INTRO_SECONDS))
    write_wav(down, chime(DOWN, OUTRO_GAP, OUTRO_SECONDS))
    return up, down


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
    """The strongest frequency (400 to 1200 Hz) just after each of the four strikes of a chime beginning at `at`."""
    import numpy as np

    found = []
    for k in range(len(UP)):
        start = at + int((k * gap + 0.01) * MATCH_RATE)
        piece = sound[start:start + int((gap - 0.02) * MATCH_RATE)]
        spectrum = np.abs(np.fft.rfft(piece * np.hanning(len(piece)), 1 << 14))
        hz = np.fft.rfftfreq(1 << 14, 1 / MATCH_RATE)
        spectrum[(hz < 400) | (hz > 1200)] = 0
        found.append(round(float(hz[np.argmax(spectrum)])))
    return found


def measure(video: Path, up: Path, down: Path) -> list[tuple[str, float, list, bool]]:
    """(which, match, the notes heard, whether they go the right way) for the video's opening and closing."""
    sound = samples(video)
    out = []
    for which, path, gap, closing in (("opening", up, INTRO_GAP, False), ("closing", down, OUTRO_GAP, True)):
        score, at = find(sound, samples(path), closing=closing)
        heard = pitches(sound, at, gap) if score >= MATCH else []
        out.append((which, score, heard, bool(heard) and heard == sorted(set(heard), reverse=closing)))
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
